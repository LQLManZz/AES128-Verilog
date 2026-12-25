// Fabric DMA engine for the AES-128-GCM IP: an AXI4 master (64-bit) that reads one message
// (AAD_BLOCKS + PT_BLOCKS blocks) from memory at DMA_SRC, streams it into the IP, and writes the
// PT_BLOCKS result blocks to memory at DMA_DST. The CPU only sets key/IV/CTRL and the window
// registers, writes DMA_CTRL = 1 and waits for done (or the IP irq).
// The byte at the lowest address is the first GCM byte, as in a C buffer (same as the window).
// Rules: DMA_SRC and DMA_DST 16-byte aligned, PT_BLOCKS >= 1, each whole message inside [BUF_LO, BUF_HI) or the
// same 32 MiB seen through another u-dma-buf alias (ALIAS1_LO cached, ALIAS2_LO write-combine; src and dst may use
// different ones); otherwise done + error at once, nothing is read or written. So a software bug cannot reach kernel memory.
// attr sets AxCACHE/AxPROT (DMA_ATTR, 0x824): [3:0] ARCACHE [7:4] AWCACHE [10:8] ARPROT [14:12] AWPROT.
// cancel (DMA_CTRL bit 1, "abort") stops new bursts, lets the bursts already on the bus finish (AXI needs that), then ends with done + error;
// the IP is left mid-message: software soft-resets it (CTRL bit 2).
// Bursts are up to 16 beats (128 B) and never cross a 4 KB boundary.
// The engine never holds the bus waiting: a read burst is issued only when its blocks fit in the
// input FIFO, a write burst only when all its blocks are in the output FIFO. So RREADY and WVALID
// never stall mid-burst, even through a shared-access (non-crossbar) interconnect.
// shortcut: one read burst and one write burst in flight; add outstanding bursts if DDR latency limits throughput.
`timescale 1ns/1ps
module aes_dma_engine #(
    parameter int ADDR_W = 32,   // DMA_INITIATOR is 32-bit
    parameter int ID_W   = 4,
    parameter logic [31:0] BUF_LO = 32'hC800_0000,
    parameter logic [31:0] BUF_HI = 32'hCA00_0000,
    parameter logic [31:0] ALIAS1_LO = 32'h8800_0000,   // udmabuf-ddr-c0: the same memory, cached (through L2)
    parameter logic [31:0] ALIAS2_LO = 32'hD800_0000    // udmabuf-ddr-nc-wcb0: the same memory, write-combining
)(
    input  logic              ACLK,
    input  logic              ARESETN,
    input  logic              start,
    input  logic              cancel,
    input  logic [63:0]       src,
    input  logic [63:0]       dst,
    input  logic [31:0]       aad_blocks,
    input  logic [31:0]       pt_blocks,
    input  logic [15:0]       attr,
    output logic [2:0]        status,       // [0] busy [1] done [2] error
    output logic              active,       // the engine owns the IP streams
    // AXI4-Stream to and from the IP
    output logic [127:0]      S_TDATA,
    output logic              S_TVALID,
    output logic              S_TLAST,
    output logic              S_TUSER,
    input  logic              S_TREADY,
    input  logic [127:0]      M_TDATA,
    input  logic              M_TVALID,
    output logic              M_TREADY,
    // AXI4 master to memory
    output logic [ID_W-1:0]   AWID,
    output logic [ADDR_W-1:0] AWADDR,
    output logic [7:0]        AWLEN,
    output logic [2:0]        AWSIZE,
    output logic [1:0]        AWBURST,
    output logic              AWLOCK,
    output logic [3:0]        AWCACHE,
    output logic [2:0]        AWPROT,
    output logic [3:0]        AWQOS,
    output logic              AWVALID,
    input  logic              AWREADY,
    output logic [63:0]       WDATA,
    output logic [7:0]        WSTRB,
    output logic              WLAST,
    output logic              WVALID,
    input  logic              WREADY,
    input  logic [ID_W-1:0]   BID,
    input  logic [1:0]        BRESP,
    input  logic              BVALID,
    output logic              BREADY,
    output logic [ID_W-1:0]   ARID,
    output logic [ADDR_W-1:0] ARADDR,
    output logic [7:0]        ARLEN,
    output logic [2:0]        ARSIZE,
    output logic [1:0]        ARBURST,
    output logic              ARLOCK,
    output logic [3:0]        ARCACHE,
    output logic [2:0]        ARPROT,
    output logic [3:0]        ARQOS,
    output logic              ARVALID,
    input  logic              ARREADY,
    input  logic [ID_W-1:0]   RID,
    input  logic [63:0]       RDATA,
    input  logic [1:0]        RRESP,
    input  logic              RLAST,
    input  logic              RVALID,
    output logic              RREADY
);
    assign AWID = '0;
    assign ARID = '0;
    assign AWSIZE = 3'd3;
    assign ARSIZE = 3'd3;         // 8 bytes a beat
    assign AWBURST = 2'b01;
    assign ARBURST = 2'b01;     // INCR
    assign AWLOCK = 1'b0;
    assign ARLOCK = 1'b0;
    assign ARCACHE = attr[3:0];    // reset value 0x0033: normal, bufferable (as CoreAXI4DMA)
    assign AWCACHE = attr[7:4];
    assign ARPROT  = attr[10:8];
    assign AWPROT  = attr[14:12];
    assign AWQOS = 4'd0;
    assign ARQOS = 4'd0;
    assign WSTRB = 8'hFF;
    assign BREADY = 1'b1;

    logic busy, done, err, aborting;
    assign status = {err, done, busy};
    assign active = busy;

    localparam int FB = 16;                       // FIFO depth in blocks: two 8-block bursts

    // beats of 8 bytes: 2 per block
    logic [32:0] rd_req_left, rd_recv_left, wr_req_left, wr_sent_left;
    logic [31:0] blk_in, n_aad, n_all;
    logic [ADDR_W-1:0] rd_addr, wr_addr;
    logic ar_out, w_active;
    logic [7:0] w_left;
    logic [3:0] b_pending;

    // longest burst from addr: 16 beats, the beats left, and the 4 KB boundary (always even: 16 B aligned)
    function automatic logic [7:0] burst(input logic [ADDR_W-1:0] a, input logic [32:0] left);
        logic [9:0] to_4k;
        to_4k = 10'((13'd4096 - {1'b0, a[11:0]}) >> 3);
        burst = 8'(left < 33'(16) ? left : 33'(16));
        if (to_4k < 10'(burst)) burst = 8'(to_4k);
    endfunction

    // ---------------- input FIFO: memory -> IP, {TUSER, TLAST, data} ----------------
    logic [129:0] inq [FB];
    logic [3:0]   in_wp, in_rp;
    logic [4:0]   in_cnt;
    logic         in_push, in_pop;
    logic         half;          // first beat of the block is in lo
    logic [63:0]  lo;
    // memory byte k of a beat is RDATA[8k+:8]; block byte 0 is TDATA[127:120]
    function automatic logic [63:0] swap64(input logic [63:0] x);
        for (int k = 0; k < 8; k++) swap64[8*k +: 8] = x[63 - 8*k -: 8];
    endfunction
    logic [129:0] in_blk;
    assign in_blk = {blk_in >= n_aad, blk_in + 1 == n_aad || blk_in + 1 == n_all, swap64(lo), swap64(RDATA)};
    logic [7:0] ar_beats;
    assign ar_beats = burst(rd_addr, rd_req_left);
    assign ARVALID  = busy && !aborting && !ar_out && rd_req_left != 0 && 5'(FB) - in_cnt >= 5'(ar_beats >> 1);
    assign ARADDR   = rd_addr;
    assign ARLEN    = ar_beats - 8'd1;
    assign RREADY   = busy;                       // room was checked before the burst
    assign in_push  = RVALID && RREADY && half;
    assign S_TVALID = in_cnt != 0 && !aborting;
    assign {S_TUSER, S_TLAST, S_TDATA} = inq[in_rp];
    assign in_pop   = S_TVALID && S_TREADY;

    // ---------------- output FIFO: IP -> memory ----------------
    logic [127:0] outq [FB];
    logic [3:0]   out_wp, out_rp;
    logic [4:0]   out_cnt;
    logic         out_pop;
    logic         w_half;        // the next W beat is the second half of the head block
    logic [7:0]   aw_beats;
    assign aw_beats = burst(wr_addr, wr_req_left);
    assign M_TREADY = busy && !aborting && out_cnt != 5'(FB);
    assign AWVALID  = busy && !aborting && b_pending != 4'hF && !w_active && wr_req_left != 0 && out_cnt >= 5'(aw_beats >> 1);
    assign AWADDR   = wr_addr;
    assign AWLEN    = aw_beats - 8'd1;
    assign WVALID   = w_active;                   // the burst's blocks were in the FIFO before AW
    assign WLAST    = w_left == 8'd1;
    assign WDATA = swap64(w_half ? outq[out_rp][63:0] : outq[out_rp][127:64]);
    assign out_pop = WVALID && WREADY && w_half;

    // the whole source and destination must sit inside the buffer or one of its aliases (64-bit math: hi words 0 too)
    localparam logic [64:0] BUF_SIZE = 65'(BUF_HI) - 65'(BUF_LO);
    function automatic logic in_one(input logic [63:0] a, input logic [64:0] e, input logic [31:0] base);
        return a >= 64'(base) && e <= 65'(base) + BUF_SIZE;
    endfunction
    function automatic logic in_buf(input logic [63:0] a, input logic [64:0] e);
        return in_one(a, e, BUF_LO) || in_one(a, e, ALIAS1_LO) || in_one(a, e, ALIAS2_LO);
    endfunction
    logic [64:0] src_end, dst_end;
    logic        bad_args;
    assign src_end  = {1'b0, src} + ({33'd0, aad_blocks} + {33'd0, pt_blocks} << 4);
    assign dst_end  = {1'b0, dst} + ({33'd0, pt_blocks} << 4);
    assign bad_args = src[3:0] != 0 || dst[3:0] != 0 || pt_blocks == 0 || !in_buf(src, src_end) || !in_buf(dst, dst_end);

    always_ff @(posedge ACLK) begin
        if (in_push) inq[in_wp] <= in_blk;
        if (M_TVALID && M_TREADY) outq[out_wp] <= M_TDATA;
    end

    always_ff @(posedge ACLK or negedge ARESETN) begin
        if (!ARESETN) begin
            busy <= 1'b0; done <= 1'b0; err <= 1'b0; aborting <= 1'b0;
            rd_req_left <= '0; rd_recv_left <= '0; wr_req_left <= '0; wr_sent_left <= '0;
            blk_in <= '0; n_aad <= '0; n_all <= '0; rd_addr <= '0; wr_addr <= '0;
            ar_out <= 1'b0; w_active <= 1'b0; w_left <= '0; b_pending <= '0;
            half <= 1'b0; lo <= '0; w_half <= 1'b0;
            in_wp <= '0; in_rp <= '0; in_cnt <= '0; out_wp <= '0; out_rp <= '0; out_cnt <= '0;
        end else begin
            if (start && !busy) begin
                done <= 1'b0; err <= 1'b0; aborting <= 1'b0;
                if (bad_args) begin
                    done <= 1'b1; err <= 1'b1;
                end else begin
                    busy <= 1'b1;
                    rd_addr <= ADDR_W'(src); wr_addr <= ADDR_W'(dst);
                    rd_req_left  <= {aad_blocks + pt_blocks, 1'b0};
                    rd_recv_left <= {aad_blocks + pt_blocks, 1'b0};
                    wr_req_left  <= {pt_blocks, 1'b0};
                    wr_sent_left <= {pt_blocks, 1'b0};
                    n_aad <= aad_blocks; n_all <= aad_blocks + pt_blocks; blk_in <= '0;
                    half <= 1'b0; w_half <= 1'b0;
                end
            end

            // read: address, then beats; two beats make a block
            if (ARVALID && ARREADY) begin
                ar_out <= 1'b1;
                rd_addr <= rd_addr + ADDR_W'({ar_beats, 3'b000});
                rd_req_left <= rd_req_left - 33'(ar_beats);
            end
            if (RVALID && RREADY) begin
                if (RRESP[1]) err <= 1'b1;
                if (RLAST) ar_out <= 1'b0;
                rd_recv_left <= rd_recv_left - 33'd1;
                half <= !half;
                if (!half) lo <= RDATA;
            end
            if (in_push) begin in_wp <= in_wp + 1'b1; blk_in <= blk_in + 1'b1; end
            if (in_pop)  in_rp <= in_rp + 1'b1;
            in_cnt <= in_cnt + 5'(in_push) - 5'(in_pop);

            // write: address once the burst's blocks are here, then beats
            if (M_TVALID && M_TREADY) out_wp <= out_wp + 1'b1;
            if (AWVALID && AWREADY) begin
                w_active <= 1'b1; w_left <= aw_beats;
                wr_addr <= wr_addr + ADDR_W'({aw_beats, 3'b000});
                wr_req_left <= wr_req_left - 33'(aw_beats);
            end
            if (WVALID && WREADY) begin
                w_half <= !w_half;
                w_left <= w_left - 8'd1;
                wr_sent_left <= wr_sent_left - 33'd1;
                if (WLAST) w_active <= 1'b0;
            end
            if (out_pop) out_rp <= out_rp + 1'b1;
            out_cnt <= out_cnt + 5'(M_TVALID && M_TREADY) - 5'(out_pop);
            b_pending <= b_pending + 4'(AWVALID && AWREADY) - 4'(BVALID);
            if (BVALID && BRESP[1]) err <= 1'b1;

            if (busy && rd_recv_left == 0 && in_cnt == 0 && wr_sent_left == 0 && !w_active
                && b_pending == 0 && !(AWVALID && AWREADY) && !BVALID) begin
                busy <= 1'b0; done <= 1'b1;
            end
            if (cancel && busy) aborting <= 1'b1;
            // cancel: wait for the bursts already on the bus, then drop what is left in both FIFOs
            if (aborting && !ar_out && !w_active && b_pending == 0 && !BVALID) begin
                busy <= 1'b0; done <= 1'b1; err <= 1'b1; aborting <= 1'b0;
                in_wp <= '0; in_rp <= '0; in_cnt <= '0; out_wp <= '0; out_rp <= '0; out_cnt <= '0;
            end
        end
    end
endmodule
