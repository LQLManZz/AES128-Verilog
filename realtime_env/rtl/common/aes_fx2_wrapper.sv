//=============================================================================
// Module: aes_fx2_wrapper.sv
// Directory: realtime_env/rtl/common/
// Description: FX2LP slave FIFO link (fx2_fifo_link) in front of the AES-GCM
//              engine, with the tri-state FD bus. Simulation uses this module
//              directly; aes{128,256}_fx2_top add the clock buffer.
//
// Target: Microchip PolarFire SoC Discovery Kit (MPFS095T-1FCSG325E)
//=============================================================================

`timescale 1ns / 1ps

module aes_fx2_wrapper #(
    parameter int KEY_BITS         = 256,
    parameter int CLK_FREQ_HZ      = 50_000_000,
    parameter int PKTEND_IDLE_CLKS = 256
)(
    input  logic       clk,
    input  logic       rst_n,

    // CY7C68013A slave FIFO, 8-bit, synchronous, IFCLK from the FPGA
    output logic       fx2_ifclk,
    inout  wire  [7:0] fx2_fd,
    output logic       fx2_slrd_n,
    output logic       fx2_slwr_n,
    output logic       fx2_sloe_n,
    output logic       fx2_pktend_n,
    output logic [1:0] fx2_fifoadr,
    input  logic       fx2_flaga,       // EP2 empty, active low
    input  logic       fx2_flagb,       // EP6 full, active low
    input  logic       fx2_ready,       // PA7, driven high by the firmware

    // Status diagnostics
    output logic       led_busy,
    output logic       led_done,
    output logic [4:0] led_unused
);

    logic [7:0] fd_out;
    logic       fd_oe;

    logic [7:0] rx_byte;
    logic       rx_byte_valid;
    logic       rx_overflow;
    logic       rx_almost_full;

    logic [7:0] tx_byte;
    logic       tx_byte_start;
    logic       tx_byte_busy;

    logic       engine_rst_n;

    assign fx2_fd = fd_oe ? fd_out : 8'bz;

    fx2_fifo_link #(
        .PKTEND_IDLE_CLKS(PKTEND_IDLE_CLKS)
    ) u_link (
        .clk            (clk),
        .rst_n          (rst_n),
        .fx2_ifclk      (fx2_ifclk),
        .fd_in          (fx2_fd),
        .fd_out         (fd_out),
        .fd_oe          (fd_oe),
        .fx2_slrd_n     (fx2_slrd_n),
        .fx2_slwr_n     (fx2_slwr_n),
        .fx2_sloe_n     (fx2_sloe_n),
        .fx2_pktend_n   (fx2_pktend_n),
        .fx2_fifoadr    (fx2_fifoadr),
        .fx2_ep2_empty_n(fx2_flaga),
        .fx2_ep6_full_n (fx2_flagb),
        .fx2_ready      (fx2_ready),
        .rx_data        (rx_byte),
        .rx_valid       (rx_byte_valid),
        .rx_almost_full (rx_almost_full),
        .tx_data        (tx_byte),
        .tx_start       (tx_byte_start),
        .tx_busy        (tx_byte_busy),
        .engine_rst_n   (engine_rst_n)
    );

    aes_gcm_engine #(
        .KEY_BITS   (KEY_BITS),
        .CLK_FREQ_HZ(CLK_FREQ_HZ)
    ) u_engine (
        .clk           (clk),
        .rst_n         (engine_rst_n),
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
