// AES-128-GCM IP for the PolarFire SoC MSS with a fabric DMA engine: as aes_gcm_soc_wrapper_dma.sv
// plus aes_dma_engine, an AXI4 master (INIT_*) that moves a whole message between memory and the IP.
// The CPU sets key/IV/CTRL, AAD_BLOCKS, PT_BLOCKS, DMA_SRC, DMA_DST, then writes DMA_CTRL = 1;
// while the engine runs it owns the IP streams, otherwise the window does (CPU or PDMA path).
// Everything runs on ACLK (FIC0 clock, 125 MHz).
`timescale 1ns/1ps
module aes_gcm_soc_wrapper_fdma #(
    parameter int ID_W   = 8,
    parameter int ADDR_W = 38,  // FIC0_INITIATOR address width
    parameter int TIMEOUT = 1 << 20,
    parameter int INIT_ADDR_W = 32,   // DMA_INITIATOR master port
    parameter int INIT_ID_W   = 8,
    parameter logic [31:0] BUF_LO = 32'hC800_0000,  // the engine only touches [BUF_LO, BUF_HI) (udmabuf-ddr-nc0) and its c0 / wcb aliases
    parameter logic [31:0] BUF_HI = 32'hCA00_0000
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
    // AXI4 master to memory (DMA_INITIATOR)
    output logic [INIT_ID_W-1:0]   INIT_AWID,
    output logic [INIT_ADDR_W-1:0] INIT_AWADDR,
    output logic [7:0]      INIT_AWLEN,
    output logic [2:0]      INIT_AWSIZE,
    output logic [1:0]      INIT_AWBURST,
    output logic            INIT_AWLOCK,
    output logic [3:0]      INIT_AWCACHE,
    output logic [2:0]      INIT_AWPROT,
    output logic [3:0]      INIT_AWQOS,
    output logic            INIT_AWVALID,
    input  logic            INIT_AWREADY,
    output logic [63:0]     INIT_WDATA,
    output logic [7:0]      INIT_WSTRB,
    output logic            INIT_WLAST,
    output logic            INIT_WVALID,
    input  logic            INIT_WREADY,
    input  logic [INIT_ID_W-1:0]   INIT_BID,
    input  logic [1:0]      INIT_BRESP,
    input  logic            INIT_BVALID,
    output logic            INIT_BREADY,
    output logic [INIT_ID_W-1:0]   INIT_ARID,
    output logic [INIT_ADDR_W-1:0] INIT_ARADDR,
    output logic [7:0]      INIT_ARLEN,
    output logic [2:0]      INIT_ARSIZE,
    output logic [1:0]      INIT_ARBURST,
    output logic            INIT_ARLOCK,
    output logic [3:0]      INIT_ARCACHE,
    output logic [2:0]      INIT_ARPROT,
    output logic [3:0]      INIT_ARQOS,
    output logic            INIT_ARVALID,
    input  logic            INIT_ARREADY,
    input  logic [INIT_ID_W-1:0]   INIT_RID,
    input  logic [63:0]     INIT_RDATA,
    input  logic [1:0]      INIT_RRESP,
    input  logic            INIT_RLAST,
    input  logic            INIT_RVALID,
    output logic            INIT_RREADY,
    output logic            irq,
    output logic [3:0]      led    // kit LED1..4: heartbeat, data moving, irq pending, last tag check failed
);
    logic        psel, penable, pwrite, pready, pslverr;
    logic [31:0] paddr, pwdata, prdata;
    logic [127:0] s_tdata, m_tdata;
    logic        s_tvalid, s_tready, s_tlast, s_tuser, m_tvalid, m_tready, m_tlast;
    // window side and engine side of the IP streams
    logic [127:0] w_tdata, e_tdata;
    logic        w_tvalid, w_tlast, w_tuser, w_mready, e_tvalid, e_tlast, e_tuser, e_mready, active;
    logic [63:0] dma_src, dma_dst;
    logic        dma_start, dma_abort;
    logic [2:0]  dma_status;
    logic [15:0] dma_attr;
    logic [31:0] aad_blocks, pt_blocks;
    assign {s_tdata, s_tvalid, s_tlast, s_tuser} = active ? {e_tdata, e_tvalid, e_tlast, e_tuser}
                                                          : {w_tdata, w_tvalid, w_tlast, w_tuser};
    assign m_tready = active ? e_mready : w_mready;

    axi4_aes_window_dma #(.ID_W(ID_W), .ADDR_W(ADDR_W), .TIMEOUT(TIMEOUT), .VERSION(32'd3)) u_window (
        .ACLK, .ARESETN, .AWID, .AWADDR, .AWLEN, .AWSIZE, .AWBURST, .AWVALID, .AWREADY,
        .WDATA, .WSTRB, .WLAST, .WVALID, .WREADY,
        .BID, .BRESP, .BVALID, .BREADY, .ARID, .ARADDR, .ARLEN, .ARSIZE, .ARBURST, .ARVALID, .ARREADY,
        .RID, .RDATA, .RRESP, .RLAST, .RVALID, .RREADY,
        .PSEL(psel), .PENABLE(penable), .PWRITE(pwrite), .PADDR(paddr), .PWDATA(pwdata),
        .PRDATA(prdata), .PREADY(pready), .PSLVERR(pslverr),
        .S_TDATA(w_tdata), .S_TVALID(w_tvalid), .S_TLAST(w_tlast), .S_TUSER(w_tuser), .S_TREADY(s_tready && !active),
        .M_TDATA(m_tdata), .M_TVALID(m_tvalid && !active), .M_TREADY(w_mready),
        .dma_src, .dma_dst, .dma_start, .dma_abort, .dma_status, .dma_attr, .aad_blocks_o(aad_blocks), .pt_blocks_o(pt_blocks));

    aes_dma_engine #(.ADDR_W(INIT_ADDR_W), .ID_W(INIT_ID_W), .BUF_LO(BUF_LO), .BUF_HI(BUF_HI)) u_engine (
        .ACLK, .ARESETN, .start(dma_start), .cancel(dma_abort), .src(dma_src), .dst(dma_dst),
        .aad_blocks, .pt_blocks, .attr(dma_attr), .status(dma_status), .active,
        .S_TDATA(e_tdata), .S_TVALID(e_tvalid), .S_TLAST(e_tlast), .S_TUSER(e_tuser), .S_TREADY(s_tready && active),
        .M_TDATA(m_tdata), .M_TVALID(m_tvalid && active), .M_TREADY(e_mready),
        .AWID(INIT_AWID), .AWADDR(INIT_AWADDR), .AWLEN(INIT_AWLEN), .AWSIZE(INIT_AWSIZE), .AWBURST(INIT_AWBURST),
        .AWLOCK(INIT_AWLOCK), .AWCACHE(INIT_AWCACHE), .AWPROT(INIT_AWPROT), .AWQOS(INIT_AWQOS),
        .AWVALID(INIT_AWVALID), .AWREADY(INIT_AWREADY),
        .WDATA(INIT_WDATA), .WSTRB(INIT_WSTRB), .WLAST(INIT_WLAST), .WVALID(INIT_WVALID), .WREADY(INIT_WREADY),
        .BID(INIT_BID), .BRESP(INIT_BRESP), .BVALID(INIT_BVALID), .BREADY(INIT_BREADY),
        .ARID(INIT_ARID), .ARADDR(INIT_ARADDR), .ARLEN(INIT_ARLEN), .ARSIZE(INIT_ARSIZE), .ARBURST(INIT_ARBURST),
        .ARLOCK(INIT_ARLOCK), .ARCACHE(INIT_ARCACHE), .ARPROT(INIT_ARPROT), .ARQOS(INIT_ARQOS),
        .ARVALID(INIT_ARVALID), .ARREADY(INIT_ARREADY),
        .RID(INIT_RID), .RDATA(INIT_RDATA), .RRESP(INIT_RRESP), .RLAST(INIT_RLAST), .RVALID(INIT_RVALID), .RREADY(INIT_RREADY));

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
