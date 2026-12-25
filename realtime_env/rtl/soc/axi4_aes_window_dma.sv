// AXI4 slave (64-bit) in front of the AES-128-GCM IP for DMA, all on ACLK (FIC0, 125 MHz).
// A new window beside axi4_aes_window.sv; the IP itself is unchanged. 1 MB aperture:
//   0x00000-0x007FF  IP registers: each beat becomes one APB access (lane by addr[2])
//   0x00800          AAD_BLOCKS (W/R)   0x00804  PT_BLOCKS (W/R): writing it starts a message
//   0x00808          ERRORS (R): [0] a write beat was dropped, [1] a read timed out, [2] an IP register
//                    access failed (PSLVERR); all cleared by PT_BLOCKS
//   0x00810/0x00814  DMA_SRC lo/hi, 0x00818/0x0081C DMA_DST lo/hi: bus addresses for the fabric DMA engine
//   0x00820          DMA_CTRL: write [0] start (after AAD_BLOCKS/PT_BLOCKS), [1] abort; read [0] busy [1] done [2] error
//   0x00828/0x0082C  last AR / AW outside the window registers: [7:0] LEN [10:8] SIZE [13:12] BURST [31:16] ADDR[19:4]
//   0x00830          [15:0] ARs, [31:16] AWs seen outside the window registers (free-running, for bus debug)
//   0x40000-0x7FFFF  input: AAD then payload bytes, in order, any address, any size, any burst
//   0x80000-0xFFFFF  output: reads wait until the IP has the bytes, any address/size/burst;
//                    reads past the message's PT_BLOCKS blocks return zero at once (PDMA over-read)
// The window counts blocks, so TUSER (AAD/payload) and TLAST come from AAD_BLOCKS and PT_BLOCKS,
// not from addresses: a DMA moves a whole message in one transfer each way.
// The byte at the lowest address is the first GCM byte, as in a C buffer.
// A beat that waits longer than TIMEOUT clocks completes (write dropped, read zero) and sets ERRORS,
// so a wrong transfer cannot hang the SoC. Responses are always OKAY: the Linux sf-pdma driver
// (6.6.75-linux4microchip) panics in its error tasklet on any bus error, so errors go to ERRORS.
// Bursts work in every region; in the IP registers each beat is one APB access to the 32-bit
// lane its address picks, so use 32-bit beats there to write every word.
`timescale 1ns/1ps
module axi4_aes_window_dma #(
    parameter int ID_W    = 8,
    parameter int ADDR_W  = 38,
    parameter int TIMEOUT = 1 << 20,  // ~8 ms at 125 MHz
    parameter logic [31:0] VERSION = 32'd0   // read at 0x83C: 3 = aes_soc_fdma3 (buffer aliases, DMA_ATTR)
)(
    input  logic              ACLK,
    input  logic              ARESETN,
    input  logic [ID_W-1:0]   AWID,
    input  logic [ADDR_W-1:0] AWADDR,
    input  logic [7:0]        AWLEN,
    input  logic [2:0]        AWSIZE,
    input  logic [1:0]        AWBURST,
    input  logic              AWVALID,
    output logic              AWREADY,
    input  logic [63:0]       WDATA,
    input  logic [7:0]        WSTRB,
    input  logic              WLAST,
    input  logic              WVALID,
    output logic              WREADY,
    output logic [ID_W-1:0]   BID,
    output logic [1:0]        BRESP,
    output logic              BVALID,
    input  logic              BREADY,
    input  logic [ID_W-1:0]   ARID,
    input  logic [ADDR_W-1:0] ARADDR,
    input  logic [7:0]        ARLEN,
    input  logic [2:0]        ARSIZE,
    input  logic [1:0]        ARBURST,
    input  logic              ARVALID,
    output logic              ARREADY,
    output logic [ID_W-1:0]   RID,
    output logic [63:0]       RDATA,
    output logic [1:0]        RRESP,
    output logic              RLAST,
    output logic              RVALID,
    input  logic              RREADY,
    // APB master to the IP registers
    output logic              PSEL,
    output logic              PENABLE,
    output logic              PWRITE,
    output logic [31:0]       PADDR,
    output logic [31:0]       PWDATA,
    input  logic [31:0]       PRDATA,
    input  logic              PREADY,
    input  logic              PSLVERR,
    // AXI4-Stream to and from the IP
    output logic [127:0]      S_TDATA,
    output logic              S_TVALID,
    output logic              S_TLAST,
    output logic              S_TUSER,
    input  logic              S_TREADY,
    input  logic [127:0]      M_TDATA,
    input  logic              M_TVALID,
    output logic              M_TREADY,
    // fabric DMA engine (aes_dma_engine.sv); leave dma_status at 0 when there is none
    output logic [63:0]       dma_src,
    output logic [63:0]       dma_dst,
    output logic              dma_start,
    output logic              dma_abort,
    input  logic [2:0]        dma_status,   // [0] busy [1] done [2] bus error
    output logic [15:0]       dma_attr,     // 0x824 DMA_ATTR: AxCACHE/AxPROT of the engine (reset 0x0033)
    output logic [31:0]       aad_blocks_o,
    output logic [31:0]       pt_blocks_o
);
    localparam logic [1:0] OKAY = 2'b00;
    typedef enum logic [1:0] {R_IPREG, R_WINREG, R_IN, R_OUT} region_t;

    function automatic region_t region(input logic [ADDR_W-1:0] a);
        if (a[19])      return R_OUT;
        if (a[18])      return R_IN;
        if (a[11])      return R_WINREG;
        return R_IPREG;
    endfunction

    // ---------------- window registers ----------------
    logic [31:0] aad_blocks, pt_blocks;
    logic [1:0]  errors;
    logic        err_apb;
    assign aad_blocks_o = aad_blocks;
    assign pt_blocks_o  = pt_blocks;
    logic [31:0] ar_info, aw_info;
    logic [15:0] ar_cnt, aw_cnt;
    function automatic logic [31:0] info(input logic [ADDR_W-1:0] a, input logic [7:0] len,
                                         input logic [2:0] size, input logic [1:0] burst);
        info = {a[19:4], 2'b00, burst, 1'b0, size, len};
    endfunction

    // ---------------- APB master, shared by register writes and reads ----------------
    logic apb_go, apb_done;
    logic [31:0] apb_rdata;
    assign apb_done = PSEL && PENABLE && PREADY;
    always_ff @(posedge ACLK or negedge ARESETN) begin
        if (!ARESETN) begin
            PSEL <= 1'b0; PENABLE <= 1'b0; apb_rdata <= '0;
        end else begin
            if (apb_go)           PSEL <= 1'b1;
            if (PSEL && !PENABLE) PENABLE <= 1'b1;
            if (apb_done) begin
                PSEL <= 1'b0; PENABLE <= 1'b0; apb_rdata <= PRDATA;
            end
        end
    end

    // ---------------- write path ----------------
    logic        wr_busy, w_apb;
    region_t     w_region;
    logic [11:0] w_addr;
    logic [2:0]  w_size;
    logic [1:0]  w_burst;
    logic        w_last;
    logic [20:0] w_wait;

    // Input bytes are packed into blocks: up to 15 left over plus 8 new
    logic [7:0]  pack [0:22];
    logic [4:0]  pack_n;
    logic [31:0] blocks_in;                  // blocks sent to the IP since PT_BLOCKS
    logic [3:0]  lo;                         // first strobed lane
    logic [3:0]  n;                          // strobed lanes (assumed contiguous, as AXI narrow/full beats are)
    always_comb begin
        lo = 4'd8; n = 4'd0;
        for (int i = 7; i >= 0; i--) if (WSTRB[i]) lo = 4'(i);
        for (int i = 0; i < 8; i++) n += 4'(WSTRB[i]);
    end

    logic [7:0] b [0:22];                    // pack with this beat's bytes appended
    logic [4:0] total;
    always_comb begin
        for (int i = 0; i < 23; i++) b[i] = pack[i];
        for (int i = 0; i < 8; i++) if (4'(i) < n) b[pack_n + 5'(i)] = WDATA[8*(lo + 4'(i)) +: 8];
        total = pack_n + 5'(n);
    end

    logic in_room;                           // the beat can be taken: no full block is waiting
    assign in_room = !(S_TVALID && !S_TREADY);
    logic w_data_ok, w_timeout;
    assign w_timeout = w_wait == 21'(TIMEOUT);
    assign w_data_ok = (w_region == R_IN) ? (in_room || w_timeout) : 1'b1;
    assign AWREADY = !wr_busy && !BVALID;
    assign WREADY  = wr_busy && (w_region == R_IPREG ? (!w_apb && !PSEL) : w_data_ok);

    always_ff @(posedge ACLK or negedge ARESETN) begin
        if (!ARESETN) begin
            wr_busy <= 1'b0; w_apb <= 1'b0; w_region <= R_IPREG; w_addr <= '0; w_wait <= '0;
            w_size <= 3'd3; w_burst <= 2'b01; w_last <= 1'b0; err_apb <= 1'b0; aw_info <= '0; aw_cnt <= '0;
            BVALID <= 1'b0; BID <= '0; BRESP <= OKAY;
            S_TVALID <= 1'b0; S_TDATA <= '0; S_TLAST <= 1'b0; S_TUSER <= 1'b0;
            pack_n <= '0; blocks_in <= '0; aad_blocks <= '0; pt_blocks <= '0; errors <= '0;
            dma_src <= '0; dma_dst <= '0; dma_start <= 1'b0; dma_abort <= 1'b0; dma_attr <= 16'h0033;
            for (int i = 0; i < 23; i++) pack[i] <= '0;
        end else begin
            if (AWVALID && AWREADY) begin
                wr_busy <= 1'b1; w_region <= region(AWADDR); w_addr <= AWADDR[11:0];
                w_size <= AWSIZE > 3'd3 ? 3'd3 : AWSIZE; w_burst <= AWBURST;
                if (region(AWADDR) != R_WINREG) begin
                    aw_info <= info(AWADDR, AWLEN, AWSIZE, AWBURST); aw_cnt <= aw_cnt + 1'b1;
                end
                BID <= AWID;
            end
            if (S_TVALID && S_TREADY) S_TVALID <= 1'b0;
            dma_start <= 1'b0; dma_abort <= 1'b0;                // one-cycle pulses
            w_wait <= (WVALID && !WREADY && w_region == R_IN) ? w_wait + 1'b1 : '0;

            if (WVALID && WREADY) begin
                w_last <= WLAST;
                if (w_burst != 2'b00) w_addr <= w_addr + (12'd1 << w_size);   // INCR (WRAP treated as INCR)
                case (w_region)
                    R_IPREG: w_apb <= 1'b1;   // waits for the APB access below
                    R_WINREG: begin
                        if (w_addr[5:2] == 4'd0) aad_blocks <= w_addr[2] ? WDATA[63:32] : WDATA[31:0];
                        if (w_addr[5:2] == 4'd1) begin
                            pt_blocks <= WDATA[63:32];
                            pack_n <= '0; blocks_in <= '0; errors <= '0; err_apb <= 1'b0;   // a new message (read side resets on AW)
                        end
                        case (w_addr[5:2])
                            4'd4: dma_src[31:0]  <= WDATA[31:0];
                            4'd5: dma_src[63:32] <= WDATA[63:32];
                            4'd6: dma_dst[31:0]  <= WDATA[31:0];
                            4'd7: dma_dst[63:32] <= WDATA[63:32];
                            4'd8: begin dma_start <= WDATA[0]; dma_abort <= WDATA[1]; end
                            4'd9: dma_attr <= WDATA[47:32];   // 0x824: upper lane of the 64-bit word
                            default: ;
                        endcase
                    end
                    R_IN: if (!in_room) begin
                        errors[0] <= 1'b1;                               // timed out: drop the beat
                    end else begin
                        if (total >= 5'd16) begin
                            for (int i = 0; i < 16; i++) S_TDATA[127 - 8*i -: 8] <= b[i];
                            S_TVALID <= 1'b1;
                            S_TUSER  <= blocks_in >= aad_blocks;
                            S_TLAST  <= blocks_in + 1 == aad_blocks || blocks_in + 1 == aad_blocks + pt_blocks;
                            blocks_in <= blocks_in + 1'b1;
                            for (int i = 0; i < 7; i++) pack[i] <= b[i + 16];
                            pack_n <= total - 5'd16;
                        end else begin
                            for (int i = 0; i < 23; i++) pack[i] <= b[i];
                            pack_n <= total;
                        end
                    end
                    default: ;                                           // writes to the output region are ignored
                endcase
                if (w_region != R_IPREG && WLAST) begin
                    wr_busy <= 1'b0; BVALID <= 1'b1;
                    BRESP <= OKAY;
                end
            end
            if (w_apb && apb_done && PWRITE) begin
                w_apb <= 1'b0;
                if (w_last) begin wr_busy <= 1'b0; BVALID <= 1'b1; BRESP <= OKAY; end
            end
            if (BVALID && BREADY) BVALID <= 1'b0;
            if (apb_done && PSLVERR) err_apb <= 1'b1;           // register reads and writes
        end
    end

    // ---------------- read path ----------------
    logic       rd_busy, r_apb, r_ready;
    region_t    r_region;
    logic [7:0] r_left;
    logic [2:0] r_size;
    logic [1:0] r_burst;
    logic [11:0] r_addr;                     // current beat address (low bits), for lanes and registers
    logic [3:0] r_ptr;                       // next byte of the output block
    logic       errors_rd;                   // a read timed out
    logic [20:0] r_wait;
    logic       r_timeout;
    logic [3:0] r_bytes;
    assign r_bytes   = 4'(1) << r_size;
    assign r_timeout = r_wait == 21'(TIMEOUT);

    logic [63:0] out_data;
    always_comb begin
        out_data = '0;
        // byte r_ptr+i of the block goes to lane addr[2:0]+i, as AXI places narrow data
        for (int i = 0; i < 8; i++)
            if (4'(i) < r_bytes) out_data[8*(r_addr[2:0] + 3'(i)) +: 8] = M_TDATA[127 - 8*(r_ptr + 4'(i)) -: 8];
    end

    // Reads past the message's last output block return zero at once: the MSS PDMA reads in
    // multiples of 64 B, so a message that is not a multiple of 4 blocks is over-read.
    logic [31:0] blocks_out;                 // output blocks read since PT_BLOCKS
    logic out_done, out_take;
    assign out_done = blocks_out == pt_blocks;
    assign out_take = M_TVALID && !out_done;
    logic r_out_ready;
    assign r_out_ready = M_TVALID || r_timeout || out_done;
    assign ARREADY = !rd_busy;
    assign RVALID  = rd_busy && (r_region == R_IPREG ? r_ready : r_region == R_OUT ? r_out_ready : 1'b1);
    assign RLAST   = r_left == 8'd0;
    assign RRESP   = OKAY;
    logic [31:0] win_rd;
    always_comb
        case (r_addr[5:2])
            4'd0:    win_rd = aad_blocks;
            4'd1:    win_rd = pt_blocks;
            4'd2:    win_rd = {29'd0, err_apb, errors_rd, errors[0]};
            4'd4:    win_rd = dma_src[31:0];
            4'd5:    win_rd = dma_src[63:32];
            4'd6:    win_rd = dma_dst[31:0];
            4'd7:    win_rd = dma_dst[63:32];
            4'd8:    win_rd = {29'd0, dma_status};
            4'd9:    win_rd = {16'd0, dma_attr};
            4'd10:   win_rd = ar_info;
            4'd11:   win_rd = aw_info;
            4'd12:   win_rd = {aw_cnt, ar_cnt};
            4'd15:   win_rd = VERSION;   // 0x83C: 0 on bitstreams before aes_soc_fdma3
            default: win_rd = 32'd0;
        endcase
    always_comb
        case (r_region)
            R_IPREG:  RDATA = {apb_rdata, apb_rdata};
            R_WINREG: RDATA = {2{win_rd}};
            R_OUT:    RDATA = out_take ? out_data : 64'd0;
            default:  RDATA = 64'd0;
        endcase
    assign M_TREADY = RVALID && RREADY && r_region == R_OUT && out_take && (r_ptr + r_bytes == 5'd16);

    logic wr_start, rd_go;
    assign wr_start = WVALID && WREADY && w_region == R_IPREG;
    assign rd_go    = r_apb && !PSEL && !w_apb && !wr_start;
    assign apb_go   = wr_start || rd_go;
    always_ff @(posedge ACLK or negedge ARESETN) begin
        if (!ARESETN) begin
            PWRITE <= 1'b0; PADDR <= '0; PWDATA <= '0;
        end else if (wr_start) begin
            PWRITE <= 1'b1; PADDR <= {24'd0, w_addr[7:0]};
            PWDATA <= w_addr[2] ? WDATA[63:32] : WDATA[31:0];
        end else if (rd_go) begin
            PWRITE <= 1'b0; PADDR <= {24'd0, r_addr[7:0]};
        end
    end

    always_ff @(posedge ACLK or negedge ARESETN) begin
        if (!ARESETN) begin
            rd_busy <= 1'b0; r_apb <= 1'b0; r_ready <= 1'b0; r_region <= R_IPREG; r_left <= '0; RID <= '0;
            r_size <= 3'd3; r_burst <= 2'b01; r_addr <= '0; r_ptr <= '0; r_wait <= '0; errors_rd <= 1'b0; blocks_out <= '0;
            ar_info <= '0; ar_cnt <= '0;
        end else begin
            if (AWVALID && AWREADY && region(AWADDR) == R_WINREG && AWADDR[5:2] == 4'd1) begin
                r_ptr <= '0; errors_rd <= 1'b0; blocks_out <= '0;   // new message
            end
            if (ARVALID && ARREADY) begin
                rd_busy <= 1'b1; r_region <= region(ARADDR); r_left <= ARLEN; RID <= ARID;
                r_size <= ARSIZE > 3'd3 ? 3'd3 : ARSIZE; r_burst <= ARBURST; r_addr <= ARADDR[11:0];
                r_apb <= region(ARADDR) == R_IPREG; r_ready <= 1'b0;
                if (region(ARADDR) != R_WINREG) begin
                    ar_info <= info(ARADDR, ARLEN, ARSIZE, ARBURST); ar_cnt <= ar_cnt + 1'b1;
                end
            end
            if (rd_go) r_apb <= 1'b0;
            if (M_TVALID && M_TREADY) blocks_out <= blocks_out + 1'b1;
            if (apb_done && !PWRITE && r_region == R_IPREG && rd_busy) r_ready <= 1'b1;
            r_wait <= (rd_busy && r_region == R_OUT && !M_TVALID && !r_timeout) ? r_wait + 1'b1 : '0;
            if (RVALID && RREADY) begin
                if (r_region == R_OUT && !M_TVALID && !out_done) errors_rd <= 1'b1;
                if (r_region == R_OUT && out_take) r_ptr <= r_ptr + r_bytes;   // wraps to 0 when the block pops
                if (r_burst != 2'b00) r_addr <= r_addr + 12'(r_bytes);         // INCR (WRAP treated as INCR)
                r_wait <= '0;
                if (RLAST) rd_busy <= 1'b0;
                else begin
                    r_left <= r_left - 8'd1;
                    if (r_region == R_IPREG) begin r_ready <= 1'b0; r_apb <= 1'b1; end
                end
            end
        end
    end
endmodule
