//=============================================================================
// Module: aes128_ft245_top.sv
// Directory: realtime_env/rtl/aes128/
// Description: AES-128 Design Roots of the FT232H bitstreams: the clocks
//              through global buffers, then aes_ft245_wrapper.
//                aes128_ft245_top       FT245 synchronous FIFO, engine on CLKOUT
//                aes128_ft245_async_top FT245 asynchronous FIFO, engine on clk
//              Both have the same ports, so one aes_ft245.pdc fits both.
//
// Target: Microchip PolarFire SoC Discovery Kit (MPFS095T-1FCSG325E)
//=============================================================================

`timescale 1ns / 1ps

module aes128_ft245_top (
    input  logic       clk,
    input  logic       rst_n,

    // FT232H on the Raspberry Pi header J10
    input  logic       ft_clkout,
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

    logic clk_global;
    logic ft_clk_global;

    CLKINT u_clk_buffer    (.A(clk),       .Y(clk_global));
    CLKINT u_ft_clk_buffer (.A(ft_clkout), .Y(ft_clk_global));

    aes_ft245_wrapper #(
        .KEY_BITS      (128),
        .SYNC_FIFO     (1'b1),
        .SIWU_IDLE_CLKS(0)      // Experiment: SIWU# never strobed, the latency timer flushes
    ) u_ft245 (
        .clk     (clk_global),
        .ft_clk  (ft_clk_global),
        .*
    );

endmodule

module aes128_ft245_async_top (
    input  logic       clk,
    input  logic       rst_n,

    input  logic       ft_clkout,       // Not used: no CLKOUT in this mode
    inout  wire  [7:0] ft_data,
    input  logic       ft_rxf_n,
    input  logic       ft_txe_n,
    output logic       ft_rd_n,
    output logic       ft_wr_n,
    output wire        ft_oe_n,         // Not driven
    output logic       ft_siwu_n,

    output logic       led_busy,
    output logic       led_done,
    output logic [4:0] led_unused
);

    logic clk_global;

    CLKINT u_clk_buffer (.A(clk), .Y(clk_global));

    aes_ft245_wrapper #(
        .KEY_BITS (128),
        .SYNC_FIFO(1'b0)
    ) u_ft245 (
        .clk     (clk_global),
        .ft_clk  (1'b0),
        .*
    );

endmodule
