//=============================================================================
// Module: ft245_sync_link.sv
// Directory: realtime_env/rtl/common/
// Description: Link layer for an FTDI FT232H in FT245 synchronous FIFO mode.
//              The FT232H drives the 60 MHz CLKOUT; this module, the TX FIFO
//              and the engine all run on it, so there is one clock domain.
//
//              Reads take a byte on every CLKOUT edge while RXF# is low and the
//              engine RX FIFO has room. Writes take two edges per byte (data and
//              WR# change only while WR# is high), 30 MB/s, twice what
//              aes_gcm_engine gives, and every output stays a plain register.
//
//              The bus is half duplex. Replies wait in the TX FIFO and go out in
//              bursts: when WRITE_BURST bytes are queued or nothing can be read.
//              After SIWU_IDLE_CLKS without a write, a SIWU# strobe sends the
//              short packet left in the FT232H without waiting for its latency timer.
//
// FT232H timing (DS_FT2232H FT_000061 v2.21 Table 4.1, the same FIFO in the
// FT232H): flags and data change 1..7.15 ns after CLKOUT rises; OE#, RD#, WR#
// and data need 8 ns setup and 0 ns hold. A byte moves on a rising edge where
// RD# and RXF# (or WR# and TXE#) are both low.
//=============================================================================

`timescale 1ns / 1ps

module ft245_sync_link #(
    parameter int TX_FIFO_DEPTH   = 1024,
    parameter int WRITE_BURST     = 64,   // Queued reply bytes that interrupt a read burst
    parameter int SIWU_IDLE_CLKS  = 256,  // 0: never strobe SIWU#
    parameter int SIWU_PULSE_CLKS = 4
)(
    input  logic       clk,               // CLKOUT of the FT232H
    input  logic       rst_n,             // Asynchronous assert, released in step with clk

    // FT232H pins (the top owns the data tri-state)
    input  logic [7:0] ft_data_in,
    output logic [7:0] ft_data_out,
    output logic       ft_data_oe,
    input  logic       ft_rxf_n,          // The FT232H holds a byte from the host
    input  logic       ft_txe_n,          // The FT232H has room for a byte to the host
    output logic       ft_rd_n,
    output logic       ft_wr_n,
    output logic       ft_oe_n,           // Low: the FT232H drives the data bus
    output logic       ft_siwu_n,

    // Engine side
    output logic [7:0] rx_data,
    output logic       rx_valid,
    input  logic       rx_almost_full,
    input  logic [7:0] tx_data,
    input  logic       tx_start,
    output logic       tx_busy
);

    localparam int COUNT_W = $clog2(TX_FIFO_DEPTH + 1);
    localparam int IDLE_W  = $clog2(SIWU_IDLE_CLKS + 2);
    localparam int PULSE_W = $clog2(SIWU_PULSE_CLKS + 1);

    typedef enum logic [1:0] {S_IDLE, S_RD_OE, S_READ, S_WRITE} state_t;
    state_t state;

    //-------------------------------------------------------------------------
    // TX FIFO: the engine writes one byte per tx_start, the link drains it
    //-------------------------------------------------------------------------
    logic [7:0]         tx_head;
    logic               tx_empty;
    logic               tx_full;
    logic               tx_pop;
    logic               tx_start_d;
    logic [COUNT_W-1:0] tx_count;   // Mirrors the FIFO count, for the burst threshold

    // uart_tx style handshake: busy for a cycle after each byte, longer while full
    assign tx_busy = tx_start_d | tx_full;

    byte_fifo #(
        .DEPTH(TX_FIFO_DEPTH)
    ) u_tx_fifo (
        .clk        (clk),
        .rst_n      (rst_n),
        .wr_data    (tx_data),
        .wr_en      (tx_start),
        .full       (tx_full),
        .almost_full(),
        .rd_data    (tx_head),
        .rd_en      (tx_pop),
        .empty      (tx_empty)
    );

    //-------------------------------------------------------------------------
    // Decisions: flags as the FT232H shows them at this edge
    //-------------------------------------------------------------------------
    logic can_read;
    logic burst_due;
    logic write_now;

    assign can_read  = !ft_rxf_n && !rx_almost_full;
    assign burst_due = !tx_empty && ((tx_count >= WRITE_BURST) || !can_read);
    // A byte moves on this edge: WR# was low and the FT232H had room
    assign write_now = (state == S_WRITE) && !ft_wr_n && !ft_txe_n;
    assign tx_pop    = write_now;

    //-------------------------------------------------------------------------
    // SIWU#: send the short packet once the replies have stopped
    //-------------------------------------------------------------------------
    logic [IDLE_W-1:0]  idle;
    logic [PULSE_W-1:0] pulse;
    logic               unsent;     // Bytes written since the last SIWU#

    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            idle      <= '0;
            pulse     <= '0;
            unsent    <= 1'b0;
            ft_siwu_n <= 1'b1;
        end else begin
            ft_siwu_n <= (pulse == 0);
            if (pulse != 0) pulse <= pulse - 1'b1;

            if (write_now || tx_start || !tx_empty) begin
                idle <= '0;
                if (write_now) unsent <= 1'b1;
            end else if (idle != SIWU_IDLE_CLKS + 1) begin
                idle <= idle + 1'b1;
            end

            if ((SIWU_IDLE_CLKS != 0) && unsent && (idle == SIWU_IDLE_CLKS)) begin
                pulse  <= PULSE_W'(SIWU_PULSE_CLKS);
                unsent <= 1'b0;
            end
        end
    end

    //-------------------------------------------------------------------------
    // Bus state machine
    //   S_IDLE : nobody drives the bus. Entered for one clock between the two
    //            owners, so OE# and the FPGA drivers never overlap.
    //   S_RD_OE: OE# low one clock before the first RD#, as the datasheet asks.
    //   S_READ : RD# low while a byte can be taken.
    //   S_WRITE: the FPGA drives the bus; WR# low every other clock.
    //-------------------------------------------------------------------------
    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            state       <= S_IDLE;
            ft_rd_n     <= 1'b1;
            ft_wr_n     <= 1'b1;
            ft_oe_n     <= 1'b1;
            ft_data_oe  <= 1'b0;
            ft_data_out <= 8'h00;
            rx_data     <= 8'h00;
            rx_valid    <= 1'b0;
            tx_start_d  <= 1'b0;
            tx_count    <= '0;
        end else begin
            tx_start_d <= tx_start;
            tx_count   <= tx_count + (tx_start && !tx_full) - tx_pop;

            // The byte on the bus moves on this edge if RD# and RXF# are both low
            rx_data  <= ft_data_in;
            rx_valid <= (state == S_READ) && !ft_rd_n && !ft_rxf_n;

            unique case (state)
                S_IDLE: begin
                    if (can_read && !burst_due) begin
                        state   <= S_RD_OE;
                        ft_oe_n <= 1'b0;
                    end else if (!tx_empty) begin
                        state       <= S_WRITE;
                        ft_data_oe  <= 1'b1;
                        ft_data_out <= tx_head;
                        ft_wr_n     <= 1'b0;
                    end
                end

                S_RD_OE: begin
                    state   <= S_READ;
                    ft_rd_n <= !can_read;
                end

                S_READ: begin
                    if (burst_due) begin
                        state   <= S_IDLE;
                        ft_rd_n <= 1'b1;
                        ft_oe_n <= 1'b1;
                    end else begin
                        ft_rd_n <= !can_read;
                    end
                end

                S_WRITE: begin
                    if (!ft_wr_n) begin
                        // Held until the FT232H takes it
                        if (!ft_txe_n) ft_wr_n <= 1'b1;
                    end else if (!tx_empty) begin
                        ft_data_out <= tx_head;
                        ft_wr_n     <= 1'b0;
                    end else begin
                        state      <= S_IDLE;
                        ft_data_oe <= 1'b0;
                    end
                end

                default: state <= S_IDLE;
            endcase
        end
    end

endmodule
