//=============================================================================
// Module: aes_ft245_wrapper.sv
// Directory: realtime_env/rtl/common/
// Description: FT232H FT245 FIFO link in front of the AES-GCM engine, with the
//              tri-state data bus. Simulation uses this module directly;
//              aes{128,256}_ft245_top add the clock buffers.
//
//   SYNC_FIFO = 1: ft245_sync_link. Link and engine run on CLKOUT (60 MHz),
//                  which the FT232H drives only in synchronous FIFO mode. clk
//                  watches CLKOUT and holds that domain in reset whenever it
//                  stops, so a host that reopens the FT232H finds a clean engine.
//   SYNC_FIFO = 0: ft245_async_link on clk (50 MHz). CLKOUT is not used and
//                  OE# is not driven: in this mode the FT232H may use ACBUS5/6.
//
// Target: Microchip PolarFire SoC Discovery Kit (MPFS095T-1FCSG325E)
//=============================================================================

`timescale 1ns / 1ps

module aes_ft245_wrapper #(
    parameter int KEY_BITS       = 256,
    parameter bit SYNC_FIFO      = 1'b1,
    parameter int CLK_FREQ_HZ    = 50_000_000,  // clk, the board oscillator
    parameter int FT_CLK_FREQ_HZ = 60_000_000,  // CLKOUT
    parameter int SIWU_IDLE_CLKS = 256,
    parameter int ALIVE_CLKS     = 64           // clk periods without a CLKOUT edge: CLKOUT stopped
)(
    input  logic       clk,
    input  logic       rst_n,

    // FT232H, ADBUS = data, ACBUS0..6 = RXF# TXE# RD# WR# SIWU# CLKOUT OE#
    input  logic       ft_clk,          // CLKOUT through a global buffer
    inout  wire  [7:0] ft_data,
    input  logic       ft_rxf_n,
    input  logic       ft_txe_n,
    output logic       ft_rd_n,
    output logic       ft_wr_n,
    output wire        ft_oe_n,
    output logic       ft_siwu_n,

    // Status diagnostics
    output logic       led_busy,
    output logic       led_done,
    output logic [4:0] led_unused
);

    logic [7:0] data_out;
    logic       data_oe;

    logic [7:0] rx_byte;
    logic       rx_byte_valid;
    logic       rx_overflow;
    logic       rx_almost_full;

    logic [7:0] tx_byte;
    logic       tx_byte_start;
    logic       tx_byte_busy;

    logic       link_clk;
    logic       link_rst_n;

    assign ft_data = data_oe ? data_out : 8'bz;

    generate
        if (SYNC_FIFO) begin : g_sync
            //-----------------------------------------------------------------
            // CLKOUT watchdog, on clk: a divided copy of CLKOUT must keep moving
            //-----------------------------------------------------------------
            localparam int ALIVE_W = $clog2(ALIVE_CLKS + 1);

            logic [2:0]         ft_div;
            logic [2:0]         div_sync;
            logic [ALIVE_W-1:0] quiet;
            logic               alive;
            logic               domain_arst_n;
            logic [1:0]         rst_sync;
            logic               oe_n;

            always_ff @(posedge ft_clk or negedge rst_n) begin
                if (!rst_n) ft_div <= 3'd0;
                else        ft_div <= ft_div + 1'b1;
            end

            always_ff @(posedge clk or negedge rst_n) begin
                if (!rst_n) begin
                    div_sync <= 3'd0;
                    quiet    <= ALIVE_W'(ALIVE_CLKS);
                    alive    <= 1'b0;
                end else begin
                    div_sync <= {div_sync[1:0], ft_div[2]};
                    if (div_sync[2] != div_sync[1]) quiet <= '0;
                    else if (quiet != ALIVE_CLKS)   quiet <= quiet + 1'b1;
                    alive <= (quiet != ALIVE_CLKS);
                end
            end

            // Asserted at once (CLKOUT may be gone), released on CLKOUT
            assign domain_arst_n = rst_n && alive;

            always_ff @(posedge ft_clk or negedge domain_arst_n) begin
                if (!domain_arst_n) rst_sync <= 2'b00;
                else                rst_sync <= {rst_sync[0], 1'b1};
            end

            assign link_clk   = ft_clk;
            assign link_rst_n = rst_sync[1];
            assign ft_oe_n    = oe_n;

            ft245_sync_link #(
                .SIWU_IDLE_CLKS(SIWU_IDLE_CLKS)
            ) u_link (
                .clk           (link_clk),
                .rst_n         (link_rst_n),
                .ft_data_in    (ft_data),
                .ft_data_out   (data_out),
                .ft_data_oe    (data_oe),
                .ft_rxf_n      (ft_rxf_n),
                .ft_txe_n      (ft_txe_n),
                .ft_rd_n       (ft_rd_n),
                .ft_wr_n       (ft_wr_n),
                .ft_oe_n       (oe_n),
                .ft_siwu_n     (ft_siwu_n),
                .rx_data       (rx_byte),
                .rx_valid      (rx_byte_valid),
                .rx_almost_full(rx_almost_full),
                .tx_data       (tx_byte),
                .tx_start      (tx_byte_start),
                .tx_busy       (tx_byte_busy)
            );
        end else begin : g_async
            logic [1:0] rst_sync;

            always_ff @(posedge clk or negedge rst_n) begin
                if (!rst_n) rst_sync <= 2'b00;
                else        rst_sync <= {rst_sync[0], 1'b1};
            end

            assign link_clk   = clk;
            assign link_rst_n = rst_sync[1];
            assign ft_oe_n    = 1'bz;

            ft245_async_link #(
                .SIWU_IDLE_CLKS(SIWU_IDLE_CLKS)
            ) u_link (
                .clk           (link_clk),
                .rst_n         (link_rst_n),
                .ft_data_in    (ft_data),
                .ft_data_out   (data_out),
                .ft_data_oe    (data_oe),
                .ft_rxf_n      (ft_rxf_n),
                .ft_txe_n      (ft_txe_n),
                .ft_rd_n       (ft_rd_n),
                .ft_wr_n       (ft_wr_n),
                .ft_siwu_n     (ft_siwu_n),
                .rx_data       (rx_byte),
                .rx_valid      (rx_byte_valid),
                .rx_almost_full(rx_almost_full),
                .tx_data       (tx_byte),
                .tx_start      (tx_byte_start),
                .tx_busy       (tx_byte_busy)
            );
        end
    endgenerate

    aes_gcm_engine #(
        .KEY_BITS   (KEY_BITS),
        .CLK_FREQ_HZ(SYNC_FIFO ? FT_CLK_FREQ_HZ : CLK_FREQ_HZ)
    ) u_engine (
        .clk           (link_clk),
        .rst_n         (link_rst_n),
        .rx_data       (rx_byte),
        .rx_valid      (rx_byte_valid),
        .rx_overflow   (rx_overflow),
        .rx_almost_full(rx_almost_full),
        .tx_data       (tx_byte),
        .tx_start      (tx_byte_start),
        .tx_busy       (tx_byte_busy),
        .led_busy      (led_busy),
        .led_done      (led_done),
        .led_unused    (led_unused)
    );

endmodule
