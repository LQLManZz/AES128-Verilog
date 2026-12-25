// AXI4 slave (64-bit) in front of the AES-128-GCM IP, all on one clock (FIC0, 125 MHz).
// Offset bits [10:8] of the 4 KB window:
//   000  IP registers: each AXI beat becomes one APB access (32-bit register, lane by addr[2])
//   100  AAD             101  AAD, TLAST on the burst's last block
//   110  payload         111  payload, TLAST on the burst's last block
// Reads outside 000 pop the output FIFO. Bytes are swapped so that the byte at the lowest
// address is the first byte of the GCM block, as in a plain C buffer.
`timescale 1ns/1ps
module axi4_aes_window #(
    parameter int ID_W   = 8,
    parameter int ADDR_W = 38   // FIC0_INITIATOR address width
)(
    input  logic            ACLK,
    input  logic            ARESETN,
    input  logic [ID_W-1:0] AWID,
    input  logic [ADDR_W-1:0] AWADDR,
    input  logic            AWVALID,
    output logic            AWREADY,
    input  logic [63:0]     WDATA,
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
    input  logic            ARVALID,
    output logic            ARREADY,
    output logic [ID_W-1:0] RID,
    output logic [63:0]     RDATA,
    output logic [1:0]      RRESP,
    output logic            RLAST,
    output logic            RVALID,
    input  logic            RREADY,
    // APB master to the IP registers
    output logic            PSEL,
    output logic            PENABLE,
    output logic            PWRITE,
    output logic [31:0]     PADDR,
    output logic [31:0]     PWDATA,
    input  logic [31:0]     PRDATA,
    input  logic            PREADY,
    input  logic            PSLVERR,
    // AXI4-Stream to and from the IP
    output logic [127:0]    S_TDATA,
    output logic            S_TVALID,
    output logic            S_TLAST,
    output logic            S_TUSER,
    input  logic            S_TREADY,
    input  logic [127:0]    M_TDATA,
    input  logic            M_TVALID,
    output logic            M_TREADY
);
    function automatic logic [63:0] bswap(input logic [63:0] d);
        for (int i = 0; i < 8; i++) bswap[8*i +: 8] = d[8*(7-i) +: 8];
    endfunction

    // ---------------- APB master, shared by register writes and reads ----------------
    logic apb_go, apb_done;        // apb_done: one-cycle pulse, PRDATA/PSLVERR valid with it
    logic [31:0] apb_rdata;
    logic        apb_err;
    assign apb_done = PSEL && PENABLE && PREADY;

    always_ff @(posedge ACLK or negedge ARESETN) begin
        if (!ARESETN) begin
            PSEL <= 1'b0; PENABLE <= 1'b0; apb_rdata <= '0; apb_err <= 1'b0;
        end else begin
            if (apb_go)                  PSEL <= 1'b1;
            if (PSEL && !PENABLE)        PENABLE <= 1'b1;
            if (apb_done) begin
                PSEL <= 1'b0; PENABLE <= 1'b0; apb_rdata <= PRDATA; apb_err <= PSLVERR;
            end
        end
    end

    // ---------------- write path ----------------
    // A 16-byte block may arrive as one burst or as two single 64-bit stores (U54 uncached).
    // shortcut: data must be written as 64-bit words and register writes one beat;
    // WSTRB is ignored. Upgrade if software ever writes partial words.
    logic        wr_busy, w_half, w_reg, w_apb;
    logic [2:0]  w_kind;
    logic [63:0] w_first;
    logic [10:0] w_addr;

    assign AWREADY = !wr_busy && !BVALID;
    assign WREADY  = wr_busy && (w_reg ? (!w_apb && !PSEL) : !(w_half && S_TVALID && !S_TREADY));

    always_ff @(posedge ACLK or negedge ARESETN) begin
        if (!ARESETN) begin
            wr_busy <= 1'b0; w_half <= 1'b0; w_reg <= 1'b0; w_apb <= 1'b0; w_kind <= '0; w_first <= '0; w_addr <= '0;
            BVALID <= 1'b0; BID <= '0; BRESP <= 2'b00;
            S_TVALID <= 1'b0; S_TDATA <= '0; S_TLAST <= 1'b0; S_TUSER <= 1'b0;
        end else begin
            if (AWVALID && AWREADY) begin
                wr_busy <= 1'b1; w_kind <= AWADDR[10:8]; w_addr <= AWADDR[10:0];
                w_reg <= (AWADDR[10:8] == 3'b000); BID <= AWID; BRESP <= 2'b00;
                if (AWADDR[10:8] == 3'b000) w_half <= 1'b0;   // a register write realigns the halves
            end
            if (S_TVALID && S_TREADY) S_TVALID <= 1'b0;
            if (WVALID && WREADY) begin
                if (w_reg) w_apb <= 1'b1;            // waits for the APB access below
                else begin
                    w_half <= ~w_half;
                    if (!w_half) w_first <= bswap(WDATA);
                    else begin
                        S_TVALID <= 1'b1;
                        S_TDATA  <= {w_first, bswap(WDATA)};
                        S_TUSER  <= w_kind[1];
                        S_TLAST  <= w_kind[0] & WLAST;
                    end
                    if (WLAST) begin wr_busy <= 1'b0; BVALID <= 1'b1; end
                end
            end
            if (w_apb && apb_done && PWRITE) begin
                w_apb <= 1'b0; wr_busy <= 1'b0; BVALID <= 1'b1;
                BRESP <= PSLVERR ? 2'b10 : 2'b00;
            end
            if (BVALID && BREADY) BVALID <= 1'b0;
        end
    end

    // ---------------- read path ----------------
    // An empty FIFO reads as zeros instead of stalling the bus: software checks
    // fifo_count in REG_STATUS before it reads.
    logic       rd_busy, r_half, r_have, r_reg, r_apb, r_ready;
    logic [7:0] r_left;
    logic       rd_go;

    assign ARREADY  = !rd_busy;
    assign RVALID   = rd_busy && (!r_reg || r_ready);
    assign RLAST    = (r_left == 8'd0);
    assign RRESP    = (r_reg && apb_err) ? 2'b10 : 2'b00;
    assign RDATA    = r_reg ? {apb_rdata, apb_rdata}
                    : !(r_half ? r_have : M_TVALID) ? 64'd0
                    : bswap(r_half ? M_TDATA[63:0] : M_TDATA[127:64]);
    assign M_TREADY = RVALID && RREADY && !r_reg && r_half && r_have;

    // One APB access at a time; a pending register write goes first.
    logic       wr_start;
    logic [10:0] r_addr;
    assign wr_start = WVALID && WREADY && w_reg;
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
            rd_busy <= 1'b0; r_half <= 1'b0; r_have <= 1'b0; r_left <= '0; RID <= '0;
            r_reg <= 1'b0; r_apb <= 1'b0; r_ready <= 1'b0; r_addr <= '0;
        end else begin
            if (ARVALID && ARREADY) begin
                rd_busy <= 1'b1; r_left <= ARLEN; RID <= ARID; r_addr <= ARADDR[10:0];
                r_reg <= (ARADDR[10:8] == 3'b000); r_apb <= (ARADDR[10:8] == 3'b000); r_ready <= 1'b0;
            end
            if (rd_go) r_apb <= 1'b0;
            if (apb_done && !PWRITE && r_reg) r_ready <= 1'b1;
            // Halves persist across transactions: a U54 core reads a block as two single 64-bit loads
            if (AWVALID && AWREADY && AWADDR[10:8] == 3'b000) r_half <= 1'b0;
            if (RVALID && RREADY) begin
                if (!r_reg) r_half <= ~r_half;
                if (!r_half && !r_reg) r_have <= M_TVALID;   // the second half follows the first
                if (RLAST) rd_busy <= 1'b0;
                else begin
                    r_left <= r_left - 8'd1;
                    if (r_reg) begin r_ready <= 1'b0; r_apb <= 1'b1; end   // next register beat
                end
            end
        end
    end
endmodule
