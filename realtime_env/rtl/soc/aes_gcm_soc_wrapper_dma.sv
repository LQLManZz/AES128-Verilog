// AES-128-GCM IP for the PolarFire SoC MSS, DMA version: as aes_gcm_soc_wrapper.sv but with
// axi4_aes_window_dma (1 MB aperture, any beat size, reads wait for data, TLAST from block counts).
// Everything runs on ACLK (FIC0 clock, 125 MHz).
`timescale 1ns/1ps
module aes_gcm_soc_wrapper_dma #(
    parameter int ID_W   = 8,
    parameter int ADDR_W = 38,  // FIC0_INITIATOR address width
    parameter int TIMEOUT = 1 << 20
)(
    input  logic            ACLK,
    input  logic            ARESETN,
    input  logic [ID_W-1:0] AWID,
    input  logic [ADDR_W-1:0] AWADDR,
    input  logic [7:0]      AWLEN,
    input  logic [2:0]      AWSIZE,
    input  logic [1:0]      AWBURST,
    input  logic            AWVALID,
    output logic            AWREADY,
    input  logic [63:0]     WDATA,
    input  logic [7:0]      WSTRB,
    input  logic            WLAST,
    input  logic            WVALID,
    output logic            WREADY,
    output logic [ID_W-1:0] BID,
    output logic [1:0]      BRESP,
    output logic            BVALID,
    input  logic            BREADY,
    input  logic [ID_W-1:0] ARID,
    input  logic [ADDR_W-1:0] ARADDR,
    input  logic [7:0]      ARLEN,
    input  logic [2:0]      ARSIZE,
    input  logic [1:0]      ARBURST,
    input  logic            ARVALID,
    output logic            ARREADY,
    output logic [ID_W-1:0] RID,
    output logic [63:0]     RDATA,
    output logic [1:0]      RRESP,
    output logic            RLAST,
    output logic            RVALID,
    input  logic            RREADY,
    output logic            irq,
    output logic [3:0]      led    // kit LED1..4: heartbeat, data moving, irq pending, last tag check failed
);
    logic        psel, penable, pwrite, pready, pslverr;
    logic [31:0] paddr, pwdata, prdata;
    logic [127:0] s_tdata, m_tdata;
    logic        s_tvalid, s_tready, s_tlast, s_tuser, m_tvalid, m_tready, m_tlast;

    axi4_aes_window_dma #(.ID_W(ID_W), .ADDR_W(ADDR_W), .TIMEOUT(TIMEOUT)) u_window (
        .ACLK, .ARESETN, .AWID, .AWADDR, .AWLEN, .AWSIZE, .AWBURST, .AWVALID, .AWREADY,
        .WDATA, .WSTRB, .WLAST, .WVALID, .WREADY,
        .BID, .BRESP, .BVALID, .BREADY, .ARID, .ARADDR, .ARLEN, .ARSIZE, .ARBURST, .ARVALID, .ARREADY,
        .RID, .RDATA, .RRESP, .RLAST, .RVALID, .RREADY,
        .PSEL(psel), .PENABLE(penable), .PWRITE(pwrite), .PADDR(paddr), .PWDATA(pwdata),
        .PRDATA(prdata), .PREADY(pready), .PSLVERR(pslverr),
        .S_TDATA(s_tdata), .S_TVALID(s_tvalid), .S_TLAST(s_tlast), .S_TUSER(s_tuser), .S_TREADY(s_tready),
        .M_TDATA(m_tdata), .M_TVALID(m_tvalid), .M_TREADY(m_tready),
        .dma_src(), .dma_dst(), .dma_start(), .dma_abort(), .dma_status(3'b000), .dma_attr(), .aad_blocks_o(), .pt_blocks_o());

    aes_128_gcm_apb_axis_top u_ip (
        .clk(ACLK), .rst_n(ARESETN),
        .PSEL(psel), .PENABLE(penable), .PWRITE(pwrite), .PADDR(paddr), .PWDATA(pwdata),
        .PSTRB(4'hF), .PPROT(3'b000), .PRDATA(prdata), .PREADY(pready), .PSLVERR(pslverr), .irq(irq),
        .S_AXIS_TDATA(s_tdata), .S_AXIS_TVALID(s_tvalid), .S_AXIS_TREADY(s_tready),
        .S_AXIS_TLAST(s_tlast), .S_AXIS_TUSER(s_tuser),
        .M_AXIS_TDATA(m_tdata), .M_AXIS_TVALID(m_tvalid), .M_AXIS_TREADY(m_tready), .M_AXIS_TLAST(m_tlast));

    // LEDs for the demo: blink while ACLK runs, light ~67 ms after any block moves
    logic [26:0] beat;
    logic [22:0] busy_cnt;
    logic        tag_fail;
    always_ff @(posedge ACLK or negedge ARESETN)
        if (!ARESETN) begin
            beat <= '0; busy_cnt <= '0; tag_fail <= 1'b0;
        end else begin
            beat <= beat + 1'b1;
            if ((s_tvalid && s_tready) || (m_tvalid && m_tready)) busy_cnt <= '1;
            else if (busy_cnt != 0) busy_cnt <= busy_cnt - 1'b1;
            // INTR_STAT bit 2 (verify failed), seen when software reads it back
            if (psel && penable && pready && !pwrite && paddr[7:0] == 8'h0C) tag_fail <= prdata[2];
        end
    assign led = {tag_fail, irq, busy_cnt != 0, beat[26]};
endmodule
