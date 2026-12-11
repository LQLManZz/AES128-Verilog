// =============================================================================
// Project     : AES-128-GCM Hardware Accelerator (APB4 + AXI4-Stream)
// Cau truc 4 khoi
//   apb_aes_128_gcm_slave (TOP)
//     |-- [1] u_bus_decoder  (apb_bus_decoder)      : Giai ma pha APB4, dia chi, PREADY & PSLVERR
//     |-- [2] u_reg_bank     (csr_reg_bank)         : Thanh ghi CSR (Busy-Lock + PSTRB) & INTR_STAT W1C + irq
//     |-- [3] u_ctrl_status  (csr_ctrl_status_unit) : Sinh xung trigger 1 chu ky (gated by PSTRB & *_ready) & sticky
//     '-- [4] u_read_mux     (apb_read_mux)         : Ghep STATUS, chon TAG & MUX 19:1 xuat PRDATA (KEY doc ve 0)
// ============================================================================

`timescale 1ns/1ps

// =============================================================================
// KHOI 1: APB4 Bus, Address Decoder, PREADY & PSLVERR Error Logic
// =============================================================================
module apb_bus_decoder #(
    parameter logic [31:0] ADDR_WIDTH = 32'd32
)(
    // APB4 Inputs
    input  wire                   PSEL,
    input  wire                   PENABLE,
    input  wire                   PWRITE,
    input  wire  [ADDR_WIDTH-1:0] PADDR,
    input  wire  [31:0]           PWDATA,
    input  wire  [3:0]            PSTRB,

    // Busy-Lock & Ready Inputs for PSLVERR Check
    input  wire                   key_ready,
    input  wire                   IV_ready,
    input  wire                   tag_ref_ready,
    input  wire                   load_key_pulse,
    input  wire                   load_iv_pulse,
    input  wire                   load_tag_ref_pulse,
    input  wire                   reg_mode,
    input  wire                   reg_no_aad,
    input  wire                   reg_auto_verify_ack,

    // APB4 Handshake Responses (Zero Wait-State)
    output logic                  PREADY,
    output logic                  PSLVERR,

    // Decoded Address & Write/Read Strobes to Sub-blocks
    output logic [7:0]            reg_addr,
    output logic                  wr_ctrl,
    output logic                  wr_intr_en,
    output logic                  wr_intr_stat,
    output logic [3:0]            wr_key,          // [0]=KEY0 .. [3]=KEY3
    output logic [2:0]            wr_iv,           // [0]=IV0  .. [2]=IV2
    output logic [3:0]            wr_tag_ref,      // [0]=REF0 .. [3]=REF3
    output logic                  rd_status_or_tag
);
    // Register Address Offsets (4-byte aligned)
    localparam logic [7:0] ADDR_REG_CTRL      = 8'h00;
    localparam logic [7:0] ADDR_REG_STATUS    = 8'h04;
    localparam logic [7:0] ADDR_REG_INTR_EN   = 8'h08;
    localparam logic [7:0] ADDR_REG_INTR_STAT = 8'h0C;
    localparam logic [7:0] ADDR_REG_KEY0      = 8'h10;
    localparam logic [7:0] ADDR_REG_KEY1      = 8'h14;
    localparam logic [7:0] ADDR_REG_KEY2      = 8'h18;
    localparam logic [7:0] ADDR_REG_KEY3      = 8'h1C;
    localparam logic [7:0] ADDR_REG_IV0       = 8'h20;
    localparam logic [7:0] ADDR_REG_IV1       = 8'h24;
    localparam logic [7:0] ADDR_REG_IV2       = 8'h28;
    localparam logic [7:0] ADDR_REG_TAG_REF0  = 8'h30;
    localparam logic [7:0] ADDR_REG_TAG_REF1  = 8'h34;
    localparam logic [7:0] ADDR_REG_TAG_REF2  = 8'h38;
    localparam logic [7:0] ADDR_REG_TAG_REF3  = 8'h3C;
    localparam logic [7:0] ADDR_REG_TAG_OUT0  = 8'h40;
    localparam logic [7:0] ADDR_REG_TAG_OUT1  = 8'h44;
    localparam logic [7:0] ADDR_REG_TAG_OUT2  = 8'h48;
    localparam logic [7:0] ADDR_REG_TAG_OUT3  = 8'h4C;

    logic is_apb_access;
    logic is_apb_write;
    logic is_apb_read;

    // APB4 Access Phase Detection
    assign is_apb_access = PSEL & PENABLE;
    assign is_apb_write  = is_apb_access & PWRITE;
    assign is_apb_read   = is_apb_access & (~PWRITE);
    assign reg_addr      = PADDR[7:0];

    // Zero Wait-State Slave
    assign PREADY        = 1'b1;

    // Combinational APB4 error response on blocked writes (Busy-Lock, manual trig, RO CSRs)
    always_comb begin : p_com_pslverr
        PSLVERR = 1'b0;
        if (is_apb_write && (|PSTRB)) begin
            case (reg_addr)
                ADDR_REG_CTRL: begin
                    if (PSTRB[0]) begin
                        if ((!PWDATA[2] &&
                             ({PWDATA[4], PWDATA[1], PWDATA[0]} != {reg_auto_verify_ack, reg_no_aad, reg_mode}) &&
                             !(key_ready && !load_key_pulse && !load_iv_pulse)) ||
                            (PWDATA[5] && !key_ready) ||
                            (PWDATA[6] && !IV_ready) ||
                            (PWDATA[7] && !tag_ref_ready)) begin
                            PSLVERR = 1'b1;
                        end
                    end
                end
                ADDR_REG_STATUS,
                ADDR_REG_TAG_OUT0,
                ADDR_REG_TAG_OUT1,
                ADDR_REG_TAG_OUT2,
                ADDR_REG_TAG_OUT3:
                    PSLVERR = 1'b1;
                ADDR_REG_KEY0,
                ADDR_REG_KEY1,
                ADDR_REG_KEY2,
                ADDR_REG_KEY3:
                    if (!(key_ready && !load_key_pulse))
                        PSLVERR = 1'b1;
                ADDR_REG_IV0,
                ADDR_REG_IV1,
                ADDR_REG_IV2:
                    if (!((key_ready || IV_ready) && !load_iv_pulse))
                        PSLVERR = 1'b1;
                ADDR_REG_TAG_REF0,
                ADDR_REG_TAG_REF1,
                ADDR_REG_TAG_REF2,
                ADDR_REG_TAG_REF3:
                    if (!((key_ready || tag_ref_ready) && !load_tag_ref_pulse))
                        PSLVERR = 1'b1;
                default:
                    PSLVERR = 1'b0;
            endcase
        end
    end

    // Write Enable Decode
    assign wr_ctrl       = is_apb_write & (reg_addr == ADDR_REG_CTRL);
    assign wr_intr_en    = is_apb_write & (reg_addr == ADDR_REG_INTR_EN);
    assign wr_intr_stat  = is_apb_write & (reg_addr == ADDR_REG_INTR_STAT);

    assign wr_key[0]     = is_apb_write & (reg_addr == ADDR_REG_KEY0);
    assign wr_key[1]     = is_apb_write & (reg_addr == ADDR_REG_KEY1);
    assign wr_key[2]     = is_apb_write & (reg_addr == ADDR_REG_KEY2);
    assign wr_key[3]     = is_apb_write & (reg_addr == ADDR_REG_KEY3);

    assign wr_iv[0]      = is_apb_write & (reg_addr == ADDR_REG_IV0);
    assign wr_iv[1]      = is_apb_write & (reg_addr == ADDR_REG_IV1);
    assign wr_iv[2]      = is_apb_write & (reg_addr == ADDR_REG_IV2);

    assign wr_tag_ref[0] = is_apb_write & (reg_addr == ADDR_REG_TAG_REF0);
    assign wr_tag_ref[1] = is_apb_write & (reg_addr == ADDR_REG_TAG_REF1);
    assign wr_tag_ref[2] = is_apb_write & (reg_addr == ADDR_REG_TAG_REF2);
    assign wr_tag_ref[3] = is_apb_write & (reg_addr == ADDR_REG_TAG_REF3);

    // Read Event Decode for Auto Verify Acknowledge
    assign rd_status_or_tag = is_apb_read & (
                                (reg_addr == ADDR_REG_STATUS)   |
                                (reg_addr == ADDR_REG_TAG_OUT0) |
                                (reg_addr == ADDR_REG_TAG_OUT1) |
                                (reg_addr == ADDR_REG_TAG_OUT2) |
                                (reg_addr == ADDR_REG_TAG_OUT3)
                              );
endmodule

// =============================================================================
// KHOI 2: CSR Configuration (Busy-Lock + Strict PSTRB), W1C Interrupts & irq
//         Chua: REG_CTRL, REG_INTR_EN, REG_INTR_STAT (W1C), KEY, IV, TAG_REF
// =============================================================================
module csr_reg_bank (
    input  wire          PCLK,
    input  wire          PRESETn,
    input  wire          soft_reset_pulse,

    // Write Interface from Decoder & APB Bus (strict raw PSTRB)
    input  wire  [31:0]  PWDATA,
    input  wire  [3:0]   PSTRB,
    input  wire          wr_ctrl,
    input  wire          wr_intr_en,
    input  wire          wr_intr_stat,
    input  wire  [3:0]   wr_key,
    input  wire  [2:0]   wr_iv,
    input  wire  [3:0]   wr_tag_ref,

    // Busy-Lock Gating Signals
    input  wire          key_ready,
    input  wire          IV_ready,
    input  wire          tag_ref_ready,
    input  wire          load_key_pulse,
    input  wire          load_iv_pulse,
    input  wire          load_tag_ref_pulse,

    // Hardware Event Inputs for W1C REG_INTR_STAT
    input  wire          finish,
    input  wire          verify_done,
    input  wire          verify_pass,
    input  wire          tag_valid,
    input  wire          CTR_counter_overflow,

    // Register & Interrupt Outputs
    output logic         reg_mode,
    output logic         reg_no_aad,
    output logic         reg_auto_verify_ack,
    output logic [31:0]  reg_intr_en,
    output logic [31:0]  reg_intr_stat,
    output logic         irq,
    output logic [127:0] cipher_key,
    output logic [95:0]  IV,
    output logic [127:0] tag_ref
);
    localparam logic [31:0] LPARA_INTR_EN_RST = 32'h0000_0005;

    logic [31:0] reg_key0, reg_key1, reg_key2, reg_key3;
    logic [31:0] reg_iv0,  reg_iv1,  reg_iv2;
    logic [31:0] reg_tag_ref0, reg_tag_ref1, reg_tag_ref2, reg_tag_ref3;

    logic w1c_byte0;
    logic ctrl_wr_allow;
    logic key_wr_allow;
    logic iv_wr_allow;
    logic tag_ref_wr_allow;

    assign w1c_byte0        = wr_intr_stat & PSTRB[0];
    assign ctrl_wr_allow    = key_ready & (~load_key_pulse) & (~load_iv_pulse);
    assign key_wr_allow     = key_ready & (~load_key_pulse);
    assign iv_wr_allow      = (key_ready | IV_ready) & (~load_iv_pulse);
    assign tag_ref_wr_allow = (key_ready | tag_ref_ready) & (~load_tag_ref_pulse);

    // Pack Big-Endian buses to AES-128-GCM Core & Read MUX
    assign cipher_key = {reg_key0, reg_key1, reg_key2, reg_key3};
    assign IV         = {reg_iv0,  reg_iv1,  reg_iv2};
    assign tag_ref    = {reg_tag_ref0, reg_tag_ref1, reg_tag_ref2, reg_tag_ref3};

    // Physical IRQ output
    assign irq        = |(reg_intr_stat[4:0] & reg_intr_en[4:0]);

    // -------------------------------------------------------------------------
    // 2.1 Configuration & Data Registers (Busy-Lock + Strict PSTRB)
    // -------------------------------------------------------------------------
    always_ff @(posedge PCLK or negedge PRESETn) begin
        if (!PRESETn) begin
            reg_mode            <= 1'b0;
            reg_no_aad          <= 1'b0;
            reg_auto_verify_ack <= 1'b1;
            reg_intr_en         <= LPARA_INTR_EN_RST;

            reg_key0            <= 32'h0;
            reg_key1            <= 32'h0;
            reg_key2            <= 32'h0;
            reg_key3            <= 32'h0;

            reg_iv0             <= 32'h0;
            reg_iv1             <= 32'h0;
            reg_iv2             <= 32'h0;

            reg_tag_ref0        <= 32'h0;
            reg_tag_ref1        <= 32'h0;
            reg_tag_ref2        <= 32'h0;
            reg_tag_ref3        <= 32'h0;
        end else begin
            // REG_CTRL (0x00)
            if (wr_ctrl && PSTRB[0] && ctrl_wr_allow) begin
                reg_mode            <= PWDATA[0];
                reg_no_aad          <= PWDATA[1];
                reg_auto_verify_ack <= PWDATA[4];
            end

            // REG_INTR_EN (0x08) - Not busy-locked
            if (wr_intr_en) begin
                if (PSTRB[0]) reg_intr_en[7:0]   <= PWDATA[7:0];
                if (PSTRB[1]) reg_intr_en[15:8]  <= PWDATA[15:8];
                if (PSTRB[2]) reg_intr_en[23:16] <= PWDATA[23:16];
                if (PSTRB[3]) reg_intr_en[31:24] <= PWDATA[31:24];
            end

            // REG_KEY0..3 (0x10..0x1C)
            if (wr_key[0] && key_wr_allow) begin
                if (PSTRB[0]) reg_key0[7:0]   <= PWDATA[7:0];
                if (PSTRB[1]) reg_key0[15:8]  <= PWDATA[15:8];
                if (PSTRB[2]) reg_key0[23:16] <= PWDATA[23:16];
                if (PSTRB[3]) reg_key0[31:24] <= PWDATA[31:24];
            end
            if (wr_key[1] && key_wr_allow) begin
                if (PSTRB[0]) reg_key1[7:0]   <= PWDATA[7:0];
                if (PSTRB[1]) reg_key1[15:8]  <= PWDATA[15:8];
                if (PSTRB[2]) reg_key1[23:16] <= PWDATA[23:16];
                if (PSTRB[3]) reg_key1[31:24] <= PWDATA[31:24];
            end
            if (wr_key[2] && key_wr_allow) begin
                if (PSTRB[0]) reg_key2[7:0]   <= PWDATA[7:0];
                if (PSTRB[1]) reg_key2[15:8]  <= PWDATA[15:8];
                if (PSTRB[2]) reg_key2[23:16] <= PWDATA[23:16];
                if (PSTRB[3]) reg_key2[31:24] <= PWDATA[31:24];
            end
            if (wr_key[3] && key_wr_allow) begin
                if (PSTRB[0]) reg_key3[7:0]   <= PWDATA[7:0];
                if (PSTRB[1]) reg_key3[15:8]  <= PWDATA[15:8];
                if (PSTRB[2]) reg_key3[23:16] <= PWDATA[23:16];
                if (PSTRB[3]) reg_key3[31:24] <= PWDATA[31:24];
            end

            // REG_IV0..2 (0x20..0x28)
            if (wr_iv[0] && iv_wr_allow) begin
                if (PSTRB[0]) reg_iv0[7:0]   <= PWDATA[7:0];
                if (PSTRB[1]) reg_iv0[15:8]  <= PWDATA[15:8];
                if (PSTRB[2]) reg_iv0[23:16] <= PWDATA[23:16];
                if (PSTRB[3]) reg_iv0[31:24] <= PWDATA[31:24];
            end
            if (wr_iv[1] && iv_wr_allow) begin
                if (PSTRB[0]) reg_iv1[7:0]   <= PWDATA[7:0];
                if (PSTRB[1]) reg_iv1[15:8]  <= PWDATA[15:8];
                if (PSTRB[2]) reg_iv1[23:16] <= PWDATA[23:16];
                if (PSTRB[3]) reg_iv1[31:24] <= PWDATA[31:24];
            end
            if (wr_iv[2] && iv_wr_allow) begin
                if (PSTRB[0]) reg_iv2[7:0]   <= PWDATA[7:0];
                if (PSTRB[1]) reg_iv2[15:8]  <= PWDATA[15:8];
                if (PSTRB[2]) reg_iv2[23:16] <= PWDATA[23:16];
                if (PSTRB[3]) reg_iv2[31:24] <= PWDATA[31:24];
            end

            // REG_TAG_REF0..3 (0x30..0x3C)
            if (wr_tag_ref[0] && tag_ref_wr_allow) begin
                if (PSTRB[0]) reg_tag_ref0[7:0]   <= PWDATA[7:0];
                if (PSTRB[1]) reg_tag_ref0[15:8]  <= PWDATA[15:8];
                if (PSTRB[2]) reg_tag_ref0[23:16] <= PWDATA[23:16];
                if (PSTRB[3]) reg_tag_ref0[31:24] <= PWDATA[31:24];
            end
            if (wr_tag_ref[1] && tag_ref_wr_allow) begin
                if (PSTRB[0]) reg_tag_ref1[7:0]   <= PWDATA[7:0];
                if (PSTRB[1]) reg_tag_ref1[15:8]  <= PWDATA[15:8];
                if (PSTRB[2]) reg_tag_ref1[23:16] <= PWDATA[23:16];
                if (PSTRB[3]) reg_tag_ref1[31:24] <= PWDATA[31:24];
            end
            if (wr_tag_ref[2] && tag_ref_wr_allow) begin
                if (PSTRB[0]) reg_tag_ref2[7:0]   <= PWDATA[7:0];
                if (PSTRB[1]) reg_tag_ref2[15:8]  <= PWDATA[15:8];
                if (PSTRB[2]) reg_tag_ref2[23:16] <= PWDATA[23:16];
                if (PSTRB[3]) reg_tag_ref2[31:24] <= PWDATA[31:24];
            end
            if (wr_tag_ref[3] && tag_ref_wr_allow) begin
                if (PSTRB[0]) reg_tag_ref3[7:0]   <= PWDATA[7:0];
                if (PSTRB[1]) reg_tag_ref3[15:8]  <= PWDATA[15:8];
                if (PSTRB[2]) reg_tag_ref3[23:16] <= PWDATA[23:16];
                if (PSTRB[3]) reg_tag_ref3[31:24] <= PWDATA[31:24];
            end
        end
    end

    // -------------------------------------------------------------------------
    // 2.2 REG_INTR_STAT (0x0C) — 5-bit W1C with Hardware Set Priority
    // -------------------------------------------------------------------------
    always_ff @(posedge PCLK or negedge PRESETn) begin
        if (!PRESETn) begin
            reg_intr_stat <= 32'h0;
        end else if (soft_reset_pulse) begin
            reg_intr_stat <= 32'h0;
        end else begin
            // Bit 0: finish
            if (finish)                         reg_intr_stat[0] <= 1'b1;
            else if (w1c_byte0 && PWDATA[0])    reg_intr_stat[0] <= 1'b0;

            // Bit 1: verify_done
            if (verify_done)                    reg_intr_stat[1] <= 1'b1;
            else if (w1c_byte0 && PWDATA[1])    reg_intr_stat[1] <= 1'b0;

            // Bit 2: verify_fail
            if (verify_done && !verify_pass)    reg_intr_stat[2] <= 1'b1;
            else if (w1c_byte0 && PWDATA[2])    reg_intr_stat[2] <= 1'b0;

            // Bit 3: tag_valid
            if (tag_valid)                      reg_intr_stat[3] <= 1'b1;
            else if (w1c_byte0 && PWDATA[3])    reg_intr_stat[3] <= 1'b0;

            // Bit 4: CTR_counter_overflow
            if (CTR_counter_overflow)           reg_intr_stat[4] <= 1'b1;
            else if (w1c_byte0 && PWDATA[4])    reg_intr_stat[4] <= 1'b0;

            reg_intr_stat[31:5] <= 27'h0;
        end
    end
endmodule

// =============================================================================
// KHOI 3: Control Pulse Trigger Generator & Sticky Status / Tag Latch Unit
// =============================================================================
module csr_ctrl_status_unit (
    input  wire          PCLK,
    input  wire          PRESETn,

    // Trigger Inputs from APB Decoder & Bus
    input  wire          wr_ctrl,
    input  wire          wr_key3,
    input  wire          wr_iv2,
    input  wire          wr_tag_ref3,
    input  wire          rd_status_or_tag,
    input  wire  [3:0]   PSTRB,
    input  wire  [7:0]   pwdata_byte0,

    // Core Ready Gating Inputs
    input  wire          key_ready,
    input  wire          IV_ready,
    input  wire          tag_ref_ready,

    // Control Mode from Register Bank
    input  wire          reg_mode,
    input  wire          reg_auto_verify_ack,

    // Core Status & Tag Inputs
    input  wire          finish,
    input  wire          tag_valid,
    input  wire          verify_done,
    input  wire          verify_pass,
    input  wire  [127:0] tag,

    // 1-Cycle Control Pulses to AES-128-GCM Core & Internal Blocks
    output logic         load_key_pulse,
    output logic         load_iv_pulse,
    output logic         load_tag_ref_pulse,
    output logic         verify_checked_pulse,
    output logic         soft_reset_pulse,

    // Latched Sticky Flags & Tag Output to Read MUX
    output logic         finish_sticky,
    output logic         tag_valid_sticky,
    output logic         verify_done_sticky,
    output logic         verify_pass_latched,
    output logic [127:0] tag_out_reg
);
    logic clr_session;
    assign clr_session = soft_reset_pulse | load_key_pulse | load_iv_pulse;

    // -------------------------------------------------------------------------
    // 3.1 Single-Cycle Pulse Generator (Gated by PSTRB and core ready flags)
    // -------------------------------------------------------------------------
    always_ff @(posedge PCLK or negedge PRESETn) begin
        if (!PRESETn) begin
            load_key_pulse       <= 1'b0;
            load_iv_pulse        <= 1'b0;
            load_tag_ref_pulse   <= 1'b0;
            verify_checked_pulse <= 1'b0;
            soft_reset_pulse     <= 1'b0;
        end else begin
            // Default auto-clear after 1 cycle
            load_key_pulse       <= 1'b0;
            load_iv_pulse        <= 1'b0;
            load_tag_ref_pulse   <= 1'b0;
            verify_checked_pulse <= 1'b0;
            soft_reset_pulse     <= 1'b0;

            if (wr_ctrl && PSTRB[0]) begin
                soft_reset_pulse     <= pwdata_byte0[2];
                verify_checked_pulse <= pwdata_byte0[3];
                load_key_pulse       <= pwdata_byte0[5] & key_ready;
                load_iv_pulse        <= pwdata_byte0[6] & IV_ready;
                load_tag_ref_pulse   <= pwdata_byte0[7] & tag_ref_ready;
            end else if (wr_key3) begin
                load_key_pulse       <= (|PSTRB) & key_ready;
            end else if (wr_iv2) begin
                load_iv_pulse        <= (|PSTRB) & IV_ready;
            end else if (wr_tag_ref3) begin
                load_tag_ref_pulse   <= (|PSTRB) & tag_ref_ready;
            end else if (rd_status_or_tag) begin
                if (reg_auto_verify_ack && verify_done && reg_mode) begin
                    verify_checked_pulse <= 1'b1;
                end
            end
        end
    end

    // -------------------------------------------------------------------------
    // 3.2 Sticky Polling Status & Tag Latch
    // -------------------------------------------------------------------------
    always_ff @(posedge PCLK or negedge PRESETn) begin
        if (!PRESETn) begin
            tag_out_reg         <= 128'h0;
            finish_sticky       <= 1'b0;
            tag_valid_sticky    <= 1'b0;
            verify_done_sticky  <= 1'b0;
            verify_pass_latched <= 1'b0;
        end else if (clr_session) begin
            tag_out_reg         <= 128'h0;
            finish_sticky       <= 1'b0;
            tag_valid_sticky    <= 1'b0;
            verify_done_sticky  <= 1'b0;
            verify_pass_latched <= 1'b0;
        end else begin
            if (finish)
                finish_sticky <= 1'b1;

            if (tag_valid || (verify_done && reg_mode))
                tag_out_reg <= tag;

            if (tag_valid)
                tag_valid_sticky <= 1'b1;

            if (verify_done) begin
                verify_done_sticky  <= 1'b1;
                verify_pass_latched <= verify_pass;
            end
        end
    end
endmodule

// =============================================================================
// KHOI 4: Status Word Builder, Tag Selector & 19:1 APB Read Multiplexer
//         (REG_KEY0..3 Write-Only Protection -> Read Returns 32'h0)
// =============================================================================
module apb_read_mux (
    input  wire  [7:0]   reg_addr,

    // From Register Bank
    input  wire          reg_mode,
    input  wire          reg_no_aad,
    input  wire          reg_auto_verify_ack,
    input  wire  [31:0]  reg_intr_en,
    input  wire  [31:0]  reg_intr_stat,
    input  wire  [95:0]  IV,
    input  wire  [127:0] tag_ref,

    // Live Core & FIFO Status + Sticky Latches
    input  wire  [127:0] tag,
    input  wire  [127:0] tag_out_reg,
    input  wire          finish,
    input  wire          finish_sticky,
    input  wire          tag_valid,
    input  wire          tag_valid_sticky,
    input  wire          verify_done,
    input  wire          verify_done_sticky,
    input  wire          verify_pass,
    input  wire          verify_pass_latched,
    input  wire          CTR_counter_overflow,
    input  wire          data_valid,
    input  wire          data_out_last,
    input  wire          key_ready,
    input  wire          IV_ready,
    input  wire          tag_ref_ready,
    input  wire          AAD_ready,
    input  wire          data_ready,
    input  wire  [4:0]   fifo_count,
    input  wire          fifo_empty,
    input  wire          fifo_full,

    // APB4 Read Data Output
    output logic [31:0]  PRDATA
);
    localparam logic [7:0] ADDR_REG_CTRL      = 8'h00;
    localparam logic [7:0] ADDR_REG_STATUS    = 8'h04;
    localparam logic [7:0] ADDR_REG_INTR_EN   = 8'h08;
    localparam logic [7:0] ADDR_REG_INTR_STAT = 8'h0C;
    localparam logic [7:0] ADDR_REG_KEY0      = 8'h10;
    localparam logic [7:0] ADDR_REG_KEY1      = 8'h14;
    localparam logic [7:0] ADDR_REG_KEY2      = 8'h18;
    localparam logic [7:0] ADDR_REG_KEY3      = 8'h1C;
    localparam logic [7:0] ADDR_REG_IV0       = 8'h20;
    localparam logic [7:0] ADDR_REG_IV1       = 8'h24;
    localparam logic [7:0] ADDR_REG_IV2       = 8'h28;
    localparam logic [7:0] ADDR_REG_TAG_REF0  = 8'h30;
    localparam logic [7:0] ADDR_REG_TAG_REF1  = 8'h34;
    localparam logic [7:0] ADDR_REG_TAG_REF2  = 8'h38;
    localparam logic [7:0] ADDR_REG_TAG_REF3  = 8'h3C;
    localparam logic [7:0] ADDR_REG_TAG_OUT0  = 8'h40;
    localparam logic [7:0] ADDR_REG_TAG_OUT1  = 8'h44;
    localparam logic [7:0] ADDR_REG_TAG_OUT2  = 8'h48;
    localparam logic [7:0] ADDR_REG_TAG_OUT3  = 8'h4C;

    logic [31:0]  status_word;
    logic [127:0] active_tag_out;

    // Assemble REG_STATUS (0x04) with zero-cycle bypass for live verify_pass
    assign status_word = {
        9'b0,                                                 // [31:23] Reserved
        fifo_full,                                            // [22] Output FIFO Full
        fifo_empty,                                           // [21] Output FIFO Empty
        fifo_count,                                           // [20:16] Output FIFO Word Count
        2'b0,                                                 // [15:14] Reserved
        data_out_last,                                        // [13] Core data_out_last
        data_valid,                                           // [12] Core data_valid
        CTR_counter_overflow,                                 // [11] Counter overflow
        (verify_done ? verify_pass : verify_pass_latched),    // [10] Verify pass (live + latched)
        (verify_done | verify_done_sticky),                   // [9]  Verify done
        (tag_valid   | tag_valid_sticky),                     // [8]  Tag valid
        (finish      | finish_sticky),                        // [7]  Finish
        data_ready,                                           // [6]  Core data_ready
        AAD_ready,                                            // [5]  Core AAD_ready
        tag_ref_ready,                                        // [4]  Core tag_ref_ready
        IV_ready,                                             // [3]  Core IV_ready
        key_ready,                                            // [2]  Core key_ready
        reg_no_aad,                                           // [1]  No AAD configured
        reg_mode                                              // [0]  Mode: 0=Enc, 1=Dec
    };

    // Select live Tag when valid, otherwise use latched tag_out_reg
    assign active_tag_out = (tag_valid | (verify_done & reg_mode)) ? tag : tag_out_reg;

    // 19:1 Read Data Multiplexer (Write-Only key protection on KEY0..3)
    always_comb begin
        PRDATA = 32'h0;
        case (reg_addr)
            ADDR_REG_CTRL:      PRDATA = {27'd0, reg_auto_verify_ack, 2'b00, reg_no_aad, reg_mode};
            ADDR_REG_STATUS:    PRDATA = status_word;
            ADDR_REG_INTR_EN:   PRDATA = reg_intr_en;
            ADDR_REG_INTR_STAT: PRDATA = reg_intr_stat;
            ADDR_REG_KEY0,
            ADDR_REG_KEY1,
            ADDR_REG_KEY2,
            ADDR_REG_KEY3:      PRDATA = 32'h0; // Write-Only key protection (rtl_v3)
            ADDR_REG_IV0:       PRDATA = IV[95:64];
            ADDR_REG_IV1:       PRDATA = IV[63:32];
            ADDR_REG_IV2:       PRDATA = IV[31:0];
            ADDR_REG_TAG_REF0:  PRDATA = tag_ref[127:96];
            ADDR_REG_TAG_REF1:  PRDATA = tag_ref[95:64];
            ADDR_REG_TAG_REF2:  PRDATA = tag_ref[63:32];
            ADDR_REG_TAG_REF3:  PRDATA = tag_ref[31:0];
            ADDR_REG_TAG_OUT0:  PRDATA = active_tag_out[127:96];
            ADDR_REG_TAG_OUT1:  PRDATA = active_tag_out[95:64];
            ADDR_REG_TAG_OUT2:  PRDATA = active_tag_out[63:32];
            ADDR_REG_TAG_OUT3:  PRDATA = active_tag_out[31:0];
            default:            PRDATA = 32'h0;
        endcase
    end
endmodule

// =============================================================================
// TOP MODULE: apb_aes_128_gcm_slave (4-Block Structural Wrapper — chuan rtl_v3)
// =============================================================================
module apb_aes_128_gcm_slave #(
    parameter logic [31:0] ADDR_WIDTH = 32'd32
)(
    // AMBA 4 APB Slave Interface
    input  wire                   PCLK,
    input  wire                   PRESETn,
    input  wire                   PSEL,
    input  wire                   PENABLE,
    input  wire                   PWRITE,
    input  wire  [ADDR_WIDTH-1:0] PADDR,
    input  wire  [31:0]           PWDATA,
    input  wire  [3:0]            PSTRB,
    input  wire  [2:0]            PPROT,
    output logic [31:0]           PRDATA,
    output logic                  PREADY,
    output logic                  PSLVERR,

    // Interrupt Output
    output logic                  irq,

    // Control Outputs to AES-128-GCM Core
    output logic                  load_key,
    output logic                  load_IV,
    output logic                  mode,
    output logic                  load_tag_ref,
    output logic                  no_AAD,
    output logic                  verify_checked,
    output logic                  soft_reset,
    output logic [127:0]          cipher_key,
    output logic [95:0]           IV,
    output logic [127:0]          tag_ref,

    // Status Inputs from AES-128-GCM Core
    input  wire                   tag_valid,
    input  wire                   verify_pass,
    input  wire                   verify_done,
    input  wire                   CTR_counter_overflow,
    input  wire                   data_valid,
    input  wire                   data_out_last,
    input  wire                   finish,
    input  wire                   tag_ref_ready,
    input  wire                   key_ready,
    input  wire                   IV_ready,
    input  wire                   AAD_ready,
    input  wire                   data_ready,
    input  wire  [127:0]          tag,

    // Status Inputs from Output FIFO
    input  wire  [4:0]            fifo_count,
    input  wire                   fifo_empty,
    input  wire                   fifo_full
);
    // Interconnect wires between the 4 clean blocks
    logic [7:0]   reg_addr;
    logic         wr_ctrl;
    logic         wr_intr_en;
    logic         wr_intr_stat;
    logic [3:0]   wr_key;
    logic [2:0]   wr_iv;
    logic [3:0]   wr_tag_ref;
    logic         rd_status_or_tag;

    logic         reg_auto_verify_ack;
    logic [31:0]  reg_intr_en;
    logic [31:0]  reg_intr_stat;

    logic         finish_sticky;
    logic         tag_valid_sticky;
    logic         verify_done_sticky;
    logic         verify_pass_latched;
    logic [127:0] tag_out_reg;

    // -------------------------------------------------------------------------
    // [1] APB4 Bus, Address Decoder, PREADY & PSLVERR
    // -------------------------------------------------------------------------
    apb_bus_decoder #(
        .ADDR_WIDTH(ADDR_WIDTH)
    ) u_bus_decoder (
        .PSEL                (PSEL),
        .PENABLE             (PENABLE),
        .PWRITE              (PWRITE),
        .PADDR               (PADDR),
        .PWDATA              (PWDATA),
        .PSTRB               (PSTRB),
        .key_ready           (key_ready),
        .IV_ready            (IV_ready),
        .tag_ref_ready       (tag_ref_ready),
        .load_key_pulse      (load_key),
        .load_iv_pulse       (load_IV),
        .load_tag_ref_pulse  (load_tag_ref),
        .reg_mode            (mode),
        .reg_no_aad          (no_AAD),
        .reg_auto_verify_ack (reg_auto_verify_ack),
        .PREADY              (PREADY),
        .PSLVERR             (PSLVERR),
        .reg_addr            (reg_addr),
        .wr_ctrl             (wr_ctrl),
        .wr_intr_en          (wr_intr_en),
        .wr_intr_stat        (wr_intr_stat),
        .wr_key              (wr_key),
        .wr_iv               (wr_iv),
        .wr_tag_ref          (wr_tag_ref),
        .rd_status_or_tag    (rd_status_or_tag)
    );

    // -------------------------------------------------------------------------
    // [2] CSR Configuration (Busy-Lock + PSTRB) & W1C Interrupts + irq
    // -------------------------------------------------------------------------
    csr_reg_bank u_reg_bank (
        .PCLK                 (PCLK),
        .PRESETn              (PRESETn),
        .soft_reset_pulse     (soft_reset),
        .PWDATA               (PWDATA),
        .PSTRB                (PSTRB),
        .wr_ctrl              (wr_ctrl),
        .wr_intr_en           (wr_intr_en),
        .wr_intr_stat         (wr_intr_stat),
        .wr_key               (wr_key),
        .wr_iv                (wr_iv),
        .wr_tag_ref           (wr_tag_ref),
        .key_ready            (key_ready),
        .IV_ready             (IV_ready),
        .tag_ref_ready        (tag_ref_ready),
        .load_key_pulse       (load_key),
        .load_iv_pulse        (load_IV),
        .load_tag_ref_pulse   (load_tag_ref),
        .finish               (finish),
        .verify_done          (verify_done),
        .verify_pass          (verify_pass),
        .tag_valid            (tag_valid),
        .CTR_counter_overflow (CTR_counter_overflow),
        .reg_mode             (mode),
        .reg_no_aad           (no_AAD),
        .reg_auto_verify_ack  (reg_auto_verify_ack),
        .reg_intr_en          (reg_intr_en),
        .reg_intr_stat        (reg_intr_stat),
        .irq                  (irq),
        .cipher_key           (cipher_key),
        .IV                   (IV),
        .tag_ref              (tag_ref)
    );

    // -------------------------------------------------------------------------
    // [3] Control Pulse Trigger Generator & Sticky Status Latch Unit
    // -------------------------------------------------------------------------
    csr_ctrl_status_unit u_ctrl_status (
        .PCLK                 (PCLK),
        .PRESETn              (PRESETn),
        .wr_ctrl              (wr_ctrl),
        .wr_key3              (wr_key[3]),
        .wr_iv2               (wr_iv[2]),
        .wr_tag_ref3          (wr_tag_ref[3]),
        .rd_status_or_tag     (rd_status_or_tag),
        .PSTRB                (PSTRB),
        .pwdata_byte0         (PWDATA[7:0]),
        .key_ready            (key_ready),
        .IV_ready             (IV_ready),
        .tag_ref_ready        (tag_ref_ready),
        .reg_mode             (mode),
        .reg_auto_verify_ack  (reg_auto_verify_ack),
        .finish               (finish),
        .tag_valid            (tag_valid),
        .verify_done          (verify_done),
        .verify_pass          (verify_pass),
        .tag                  (tag),
        .load_key_pulse       (load_key),
        .load_iv_pulse        (load_IV),
        .load_tag_ref_pulse   (load_tag_ref),
        .verify_checked_pulse (verify_checked),
        .soft_reset_pulse     (soft_reset),
        .finish_sticky        (finish_sticky),
        .tag_valid_sticky     (tag_valid_sticky),
        .verify_done_sticky   (verify_done_sticky),
        .verify_pass_latched  (verify_pass_latched),
        .tag_out_reg          (tag_out_reg)
    );

    // -------------------------------------------------------------------------
    // [4] Status Word Builder, Tag Selector & 19:1 APB Read Multiplexer
    // -------------------------------------------------------------------------
    apb_read_mux u_read_mux (
        .reg_addr             (reg_addr),
        .reg_mode             (mode),
        .reg_no_aad           (no_AAD),
        .reg_auto_verify_ack  (reg_auto_verify_ack),
        .reg_intr_en          (reg_intr_en),
        .reg_intr_stat        (reg_intr_stat),
        .IV                   (IV),
        .tag_ref              (tag_ref),
        .tag                  (tag),
        .tag_out_reg          (tag_out_reg),
        .finish               (finish),
        .finish_sticky        (finish_sticky),
        .tag_valid            (tag_valid),
        .tag_valid_sticky     (tag_valid_sticky),
        .verify_done          (verify_done),
        .verify_done_sticky   (verify_done_sticky),
        .verify_pass          (verify_pass),
        .verify_pass_latched  (verify_pass_latched),
        .CTR_counter_overflow (CTR_counter_overflow),
        .data_valid           (data_valid),
        .data_out_last        (data_out_last),
        .key_ready            (key_ready),
        .IV_ready             (IV_ready),
        .tag_ref_ready        (tag_ref_ready),
        .AAD_ready            (AAD_ready),
        .data_ready           (data_ready),
        .fifo_count           (fifo_count),
        .fifo_empty           (fifo_empty),
        .fifo_full            (fifo_full),
        .PRDATA               (PRDATA)
    );

endmodule
