//=============================================================================
// Module: ft245_async_link.sv
// Directory: realtime_env/rtl/common/
// Description: Link layer for an FTDI FT232H in FT245 asynchronous FIFO mode
//              (the EEPROM "245 FIFO" setting, no CLKOUT). The FPGA times the
//              RD# and WR# strobes on its own clock; RXF# and TXE# go through
//              two-flop synchronizers.
//
//              One access takes 6 clk for a read and 8 for a write: 8.3 and
//              6.25 MB/s at 50 MHz, about the 8 MB/s FTDI gives for this mode.
//              Both directions stop in hardware when full, so nothing is lost.
//
// FT232H timing (DS_FT2232H FT_000061 v2.21 Table 4.2, the same FIFO in the
// FT232H): RD#/WR# pulse >= 30 ns; data valid <= 14 ns after RD# falls; write
// data set up 5 ns before WR# falls and held 5 ns after it rises; RXF#/TXE# go
// high <= 14 ns after the strobe and stay high >= 49 ns.
//
// After each strobe the link waits RECOVER_CLKS before it looks at the flags
// again: by then the synchronized flag shows the high that the strobe caused,
// so the next low is a real new byte or a real free place.
//=============================================================================

`timescale 1ns / 1ps

module ft245_async_link #(
    parameter int STROBE_CLKS     = 2,    // RD#/WR# low time: 40 ns at 50 MHz
    parameter int RECOVER_CLKS    = 3,
    parameter int SIWU_IDLE_CLKS  = 256,  // 0: never strobe SIWU#
    parameter int SIWU_PULSE_CLKS = 4
)(
    input  logic       clk,
    input  logic       rst_n,             // Asynchronous assert, released in step with clk

    // FT232H pins (the top owns the data tri-state)
    input  logic [7:0] ft_data_in,
    output logic [7:0] ft_data_out,
    output logic       ft_data_oe,
    input  logic       ft_rxf_n,
    input  logic       ft_txe_n,
    output logic       ft_rd_n,
    output logic       ft_wr_n,
    output logic       ft_siwu_n,

    // Engine side
    output logic [7:0] rx_data,
    output logic       rx_valid,
    input  logic       rx_almost_full,
    input  logic [7:0] tx_data,
    input  logic       tx_start,
    output logic       tx_busy
);

    localparam int CNT_W   = $clog2((STROBE_CLKS > RECOVER_CLKS ? STROBE_CLKS : RECOVER_CLKS) + 1);
    localparam int IDLE_W  = $clog2(SIWU_IDLE_CLKS + 2);
    localparam int PULSE_W = $clog2(SIWU_PULSE_CLKS + 1);

    typedef enum logic [2:0] {S_IDLE, S_READ, S_WR_SETUP, S_WRITE, S_WR_HOLD, S_RECOVER} state_t;
    state_t state;

    //-------------------------------------------------------------------------
    // Flag synchronizers (the flags rest high: nothing to read, no room)
    //-------------------------------------------------------------------------
    logic [1:0] rxf_sync;
    logic [1:0] txe_sync;

    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            rxf_sync <= 2'b11;
            txe_sync <= 2'b11;
        end else begin
            rxf_sync <= {rxf_sync[0], ft_rxf_n};
            txe_sync <= {txe_sync[0], ft_txe_n};
        end
    end

    //-------------------------------------------------------------------------
    // TX: one byte held until written, as uart_tx holds its byte
    //-------------------------------------------------------------------------
    logic       tx_pending;
    logic [7:0] tx_byte;

    assign tx_busy = tx_pending;

    //-------------------------------------------------------------------------
    // Strobes
    //-------------------------------------------------------------------------
    logic [CNT_W-1:0] count;
    logic             wrote;        // A WR# strobe ended on this edge

    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            state       <= S_IDLE;
            count       <= '0;
            ft_rd_n     <= 1'b1;
            ft_wr_n     <= 1'b1;
            ft_data_oe  <= 1'b0;
            ft_data_out <= 8'h00;
            rx_data     <= 8'h00;
            rx_valid    <= 1'b0;
            tx_pending  <= 1'b0;
            tx_byte     <= 8'h00;
            wrote       <= 1'b0;
        end else begin
            rx_valid <= 1'b0;
            wrote    <= 1'b0;

            if (tx_start) begin
                tx_pending <= 1'b1;
                tx_byte    <= tx_data;
            end

            unique case (state)
                S_IDLE: begin
                    // The engine waits on its reply, so writes go first
                    if (tx_pending && !txe_sync[1]) begin
                        state       <= S_WR_SETUP;
                        ft_data_oe  <= 1'b1;
                        ft_data_out <= tx_byte;
                    end else if (!rxf_sync[1] && !rx_almost_full) begin
                        state   <= S_READ;
                        ft_rd_n <= 1'b0;
                        count   <= CNT_W'(STROBE_CLKS);
                    end
                end

                S_READ: begin
                    count <= count - 1'b1;
                    if (count == 1) begin
                        // Data has been valid for most of the strobe: take it as RD# rises
                        rx_data  <= ft_data_in;
                        rx_valid <= 1'b1;
                        ft_rd_n  <= 1'b1;
                        state    <= S_RECOVER;
                        count    <= CNT_W'(RECOVER_CLKS);
                    end
                end

                S_WR_SETUP: begin
                    state   <= S_WRITE;
                    ft_wr_n <= 1'b0;
                    count   <= CNT_W'(STROBE_CLKS);
                end

                S_WRITE: begin
                    count <= count - 1'b1;
                    if (count == 1) begin
                        ft_wr_n    <= 1'b1;
                        tx_pending <= tx_start;  // A byte arriving now is the next one
                        wrote      <= 1'b1;
                        state      <= S_WR_HOLD;
                    end
                end

                S_WR_HOLD: begin
                    ft_data_oe <= 1'b0;          // Data held one clk past WR# rising
                    state      <= S_RECOVER;
                    count      <= CNT_W'(RECOVER_CLKS);
                end

                S_RECOVER: begin
                    count <= count - 1'b1;
                    if (count == 1) state <= S_IDLE;
                end

                default: state <= S_IDLE;
            endcase
        end
    end

    //-------------------------------------------------------------------------
    // SIWU#: send the short packet once the replies have stopped
    //-------------------------------------------------------------------------
    logic [IDLE_W-1:0]  idle;
    logic [PULSE_W-1:0] pulse;
    logic               unsent;

    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            idle      <= '0;
            pulse     <= '0;
            unsent    <= 1'b0;
            ft_siwu_n <= 1'b1;
        end else begin
            ft_siwu_n <= (pulse == 0);
            if (pulse != 0) pulse <= pulse - 1'b1;

            if (wrote || tx_pending || (state == S_WR_SETUP) || (state == S_WRITE)) begin
                idle <= '0;
                if (wrote) unsent <= 1'b1;
            end else if (idle != SIWU_IDLE_CLKS + 1) begin
                idle <= idle + 1'b1;
            end

            if ((SIWU_IDLE_CLKS != 0) && unsent && (idle == SIWU_IDLE_CLKS)) begin
                pulse  <= PULSE_W'(SIWU_PULSE_CLKS);
                unsent <= 1'b0;
            end
        end
    end

endmodule
