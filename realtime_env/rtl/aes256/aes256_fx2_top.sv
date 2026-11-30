//=============================================================================
// Module: aes256_fx2_top.sv
// Directory: realtime_env/rtl/aes256/
// Description: AES-256 Design Root of the FX2LP bitstream: the 50 MHz
//              oscillator through a global buffer, then aes_fx2_wrapper.
//              IFCLK to the CY7C68013A is 25 MHz.
//
// Target: Microchip PolarFire SoC Discovery Kit (MPFS095T-1FCSG325E)
//=============================================================================

`timescale 1ns / 1ps

module aes256_fx2_top (
    input  logic       clk,
    input  logic       rst_n,

    // CY7C68013A slave FIFO on the Raspberry Pi header J10
    output logic       fx2_ifclk,
    inout  wire  [7:0] fx2_fd,
    output logic       fx2_slrd_n,
    output logic       fx2_slwr_n,
    output logic       fx2_sloe_n,
    output logic       fx2_pktend_n,
    output logic [1:0] fx2_fifoadr,
    input  logic       fx2_flaga,
    input  logic       fx2_flagb,
    input  logic       fx2_ready,

    // Status diagnostics
    output logic       led_busy,
    output logic       led_done,
    output logic [4:0] led_unused
);

    logic clk_global;

    CLKINT u_clk_buffer (
        .A(clk),
        .Y(clk_global)
    );

    aes_fx2_wrapper #(
        .KEY_BITS   (256),
        .CLK_FREQ_HZ(50_000_000)
    ) u_fx2 (
        .clk         (clk_global),
        .rst_n       (rst_n),
        .fx2_ifclk   (fx2_ifclk),
        .fx2_fd      (fx2_fd),
        .fx2_slrd_n  (fx2_slrd_n),
        .fx2_slwr_n  (fx2_slwr_n),
        .fx2_sloe_n  (fx2_sloe_n),
        .fx2_pktend_n(fx2_pktend_n),
        .fx2_fifoadr (fx2_fifoadr),
        .fx2_flaga   (fx2_flaga),
        .fx2_flagb   (fx2_flagb),
        .fx2_ready   (fx2_ready),
        .led_busy    (led_busy),
        .led_done    (led_done),
        .led_unused  (led_unused)
    );

endmodule
