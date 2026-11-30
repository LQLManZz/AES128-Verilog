//=============================================================================
// Module: fx2_fifo_link.sv
// Directory: realtime_env/rtl/common/
// Description: Link layer for a CY7C68013A (EZ-USB FX2LP) in synchronous
//              8-bit slave FIFO mode. Host bytes come from EP2 OUT, replies go
//              to EP6 IN. The FPGA drives IFCLK at clk / 2, so the whole link
//              and the engine stay in one clock domain.
//
//              The FX2LP flags arrive one IFCLK after an access, so the link
//              acts on every other IFCLK edge: 4 clk per byte, 12.5 MB/s at
//              50 MHz, above what aes_gcm_engine takes or gives.
//
//              Flow control is in hardware both ways: the link reads only while
//              the engine RX FIFO has room and writes only while EP6 has room;
//              the FX2LP NAKs the host when its own buffers are full.
//
// Timing (clk edges): IFCLK rises on one edge and falls on the next.
//   rise edge: the FX2LP acts on SLRD/SLWR/PKTEND; the link samples FD and
//              the flags as they were before it.
//   fall edge: the link decides the next access. Outputs are stable for a
//              whole clk period before the FX2LP sees them.
//=============================================================================

`timescale 1ns / 1ps

module fx2_fifo_link #(
    parameter int PKTEND_IDLE_CLKS = 256 // No reply byte for this long: commit the short IN packet
)(
    input  logic       clk,
    input  logic       rst_n,           // Board reset; IFCLK runs whenever this is high

    // FX2LP slave FIFO pins (the top owns the FD tri-state)
    output logic       fx2_ifclk,
    input  logic [7:0] fd_in,
    output logic [7:0] fd_out,
    output logic       fd_oe,
    output logic       fx2_slrd_n,
    output logic       fx2_slwr_n,
    output logic       fx2_sloe_n,
    output logic       fx2_pktend_n,
    output logic [1:0] fx2_fifoadr,
    input  logic       fx2_ep2_empty_n, // FLAGA: EP2 OUT has data
    input  logic       fx2_ep6_full_n,  // FLAGB: EP6 IN has room
    input  logic       fx2_ready,       // PA7: the firmware has set the FIFOs up

    // Engine side
    output logic [7:0] rx_data,
    output logic       rx_valid,
    input  logic       rx_almost_full,
    input  logic [7:0] tx_data,
    input  logic       tx_start,
    output logic       tx_busy,
    output logic       engine_rst_n     // Low until the FX2LP is ready, and whenever it is reloaded
);

    localparam logic [1:0] ADDR_EP2 = 2'b00;
    localparam logic [1:0] ADDR_EP6 = 2'b10;
    localparam int         IDLE_W   = $clog2(PKTEND_IDLE_CLKS + 1);

    //-------------------------------------------------------------------------
    // IFCLK and the FX2LP ready line
    //-------------------------------------------------------------------------
    logic ifclk_q;
    logic rise;
    logic fall;
    logic [1:0] ready_sync;
    logic active;

    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            ifclk_q    <= 1'b0;
            ready_sync <= 2'b00;
        end else begin
            ifclk_q    <= ~ifclk_q;
            ready_sync <= {ready_sync[0], fx2_ready};
        end
    end

    assign fx2_ifclk = ifclk_q;
    assign rise      = !ifclk_q;  // IFCLK goes high on this edge
    assign fall      = ifclk_q;   // and low on this one
    assign active    = ready_sync[1];

    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n) engine_rst_n <= 1'b0;
        else        engine_rst_n <= active;
    end

    //-------------------------------------------------------------------------
    // Link state
    //-------------------------------------------------------------------------
    logic             mode_wr;       // 1: FPGA drives FD towards EP6, 0: FX2LP drives FD from EP2
    logic [1:0]       settle;        // IFCLKs left before the first access after a turnaround
    logic             cool;          // An access was just issued: its flags are not visible yet
    logic             ep2_empty_n_q;
    logic             ep6_full_n_q;
    logic             tx_pending;
    logic [7:0]       tx_byte;
    logic [8:0]       since_commit;  // Bytes in the open EP6 packet (512 commits by itself)
    logic [IDLE_W-1:0] idle;
    logic             pktend_due;
    logic             want_write;
    logic             can_read;

    assign tx_busy    = tx_pending;
    assign pktend_due = !tx_pending && (since_commit != 0) && (idle == PKTEND_IDLE_CLKS);
    assign want_write = tx_pending || pktend_due;
    assign can_read   = ep2_empty_n_q && !rx_almost_full;

    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            mode_wr       <= 1'b0;
            settle        <= 2'd2;
            cool          <= 1'b0;
            ep2_empty_n_q <= 1'b0;
            ep6_full_n_q  <= 1'b0;
            tx_pending    <= 1'b0;
            tx_byte       <= 8'h00;
            since_commit  <= '0;
            idle          <= '0;
            rx_data       <= 8'h00;
            rx_valid      <= 1'b0;
            fd_out        <= 8'h00;
            fd_oe         <= 1'b0;
            fx2_slrd_n    <= 1'b1;
            fx2_slwr_n    <= 1'b1;
            fx2_sloe_n    <= 1'b1;
            fx2_pktend_n  <= 1'b1;
            fx2_fifoadr   <= ADDR_EP2;
        end else if (!active) begin
            // FX2LP held in reset or reloading: stay off the bus, forget everything
            mode_wr       <= 1'b0;
            settle        <= 2'd2;
            cool          <= 1'b0;
            ep2_empty_n_q <= 1'b0;
            ep6_full_n_q  <= 1'b0;
            tx_pending    <= 1'b0;
            since_commit  <= '0;
            idle          <= '0;
            rx_valid      <= 1'b0;
            fd_oe         <= 1'b0;
            fx2_slrd_n    <= 1'b1;
            fx2_slwr_n    <= 1'b1;
            fx2_sloe_n    <= 1'b1;
            fx2_pktend_n  <= 1'b1;
            fx2_fifoadr   <= ADDR_EP2;
        end else begin
            rx_valid <= 1'b0;

            // Engine TX handshake: hold the byte until it is written to EP6
            if (tx_start) begin
                tx_pending <= 1'b1;
                tx_byte    <= tx_data;
            end
            if (tx_start || !fx2_slwr_n) idle <= '0;
            else if (idle != PKTEND_IDLE_CLKS) idle <= idle + 1'b1;

            if (rise) begin
                ep2_empty_n_q <= fx2_ep2_empty_n;
                ep6_full_n_q  <= fx2_ep6_full_n;
                if (!fx2_slrd_n) begin            // This edge reads the byte now on FD
                    rx_data  <= fd_in;
                    rx_valid <= 1'b1;
                end
                if (!fx2_slwr_n)   since_commit <= since_commit + 1'b1;
                if (!fx2_pktend_n) since_commit <= '0;
            end

            if (fall) begin
                fx2_slrd_n   <= 1'b1;
                fx2_slwr_n   <= 1'b1;
                fx2_pktend_n <= 1'b1;

                if (cool) begin
                    cool <= 1'b0;
                end else if (want_write) begin
                    if (!mode_wr) begin
                        // Turn the bus around: the FX2LP lets go of FD first
                        mode_wr     <= 1'b1;
                        fx2_sloe_n  <= 1'b1;
                        fx2_fifoadr <= ADDR_EP6;
                        settle      <= 2'd2;
                    end else if (settle != 0) begin
                        settle <= settle - 1'b1;
                        fd_oe  <= 1'b1;
                    end else if (ep6_full_n_q) begin
                        if (tx_pending) begin
                            fd_out     <= tx_byte;
                            fx2_slwr_n <= 1'b0;
                            tx_pending <= 1'b0;
                        end else begin
                            fx2_pktend_n <= 1'b0;
                        end
                        cool <= 1'b1;
                    end
                end else if (can_read) begin
                    if (mode_wr) begin
                        mode_wr     <= 1'b0;
                        fd_oe       <= 1'b0;
                        fx2_sloe_n  <= 1'b0;
                        fx2_fifoadr <= ADDR_EP2;
                        settle      <= 2'd2;
                    end else if (settle != 0) begin
                        settle     <= settle - 1'b1;
                        fx2_sloe_n <= 1'b0;
                    end else begin
                        fx2_slrd_n <= 1'b0;
                        cool       <= 1'b1;
                    end
                end
            end
        end
    end

endmodule
