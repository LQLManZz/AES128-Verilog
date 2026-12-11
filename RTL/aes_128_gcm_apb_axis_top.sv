// =============================================================================
// Project     : AES-128-GCM Hardware Accelerator with APB4 and AXI4-Stream
// Cau truc 3 khoi chinh trong aes_128_gcm_apb_axis_top:
//   aes_128_gcm_apb_axis_top (TOP)
//     |-- u_apb_slave        (apb_aes_128_gcm_slave) : Giao tiep APB4 CSR + irq
//     |-- u_aes_gcm_core     (AES_GCM)               : Loi ma hoa / giai ma AES-128-GCM
//     '-- u_output_fwft_fifo (axis_fwft_fifo)        : Bo dem dau ra FWFT + Skid chong tran
// =============================================================================

`timescale 1ns/1ps

// =============================================================================
// KHOI CON: Output FWFT FIFO (First-Word Fall-Through AXI4-Stream Egress Buffer)
// =============================================================================
module axis_fwft_fifo #(
    parameter logic [31:0] DATA_WIDTH = 32'd128,
    parameter logic [31:0] FIFO_DEPTH = 32'd32
)(
    input  wire                   clk,
    input  wire                   rst_n,
    input  wire                   flush,

    // Write Port (from AES_GCM Core)
    input  wire                   wr_valid,
    input  wire  [DATA_WIDTH-1:0] wr_data,
    input  wire                   wr_last,

    // Read Port (AXI4-Stream Master Output - FWFT)
    output logic                  m_axis_tvalid,
    output logic [DATA_WIDTH-1:0] m_axis_tdata,
    output logic                  m_axis_tlast,
    input  wire                   m_axis_tready,

    // FIFO Status Outputs (to Top probe, APB Slave & S_AXIS Backpressure)
    output logic [4:0]            fifo_count_5b,
    output logic                  fifo_empty,
    output logic                  fifo_full,
    output logic                  fifo_almost_full
);
    localparam logic [31:0] FIFO_AW            = $clog2(FIFO_DEPTH);
    localparam logic [31:0] ALMOST_FULL_THRESH = (FIFO_DEPTH > 32'd14) ? (FIFO_DEPTH - 32'd14) : (FIFO_DEPTH / 32'd2);
    localparam logic [FIFO_AW:0] COUNT_SAT     = 31;

    logic [FIFO_AW:0]    fifo_count;
    logic [DATA_WIDTH:0] fifo_mem [0:FIFO_DEPTH-1]; // [DATA_WIDTH]: TLAST, [DATA_WIDTH-1:0]: TDATA
    logic [FIFO_AW:0]    wr_ptr;
    logic [FIFO_AW:0]    rd_ptr;
    logic                fifo_wr_en;
    logic                fifo_rd_en;

    assign fifo_count       = wr_ptr - rd_ptr;
    assign fifo_empty       = (fifo_count == '0);
    assign fifo_full        = (fifo_count == FIFO_DEPTH[FIFO_AW:0]);
    assign fifo_almost_full = (fifo_count >= ALMOST_FULL_THRESH[FIFO_AW:0]);
    assign fifo_count_5b    = (fifo_count > COUNT_SAT) ? 5'd31 : fifo_count[4:0];

    assign fifo_wr_en       = wr_valid & (~fifo_full);
    assign fifo_rd_en       = m_axis_tvalid & m_axis_tready;

    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            wr_ptr <= '0;
            rd_ptr <= '0;
        end else if (flush) begin
            // Flush FIFO only on soft_reset (preserve unread M_AXIS beats on new session)
            wr_ptr <= '0;
            rd_ptr <= '0;
        end else begin
            if (fifo_wr_en) begin
                fifo_mem[wr_ptr[FIFO_AW-1:0]] <= {wr_last, wr_data};
                wr_ptr <= wr_ptr + 1'b1;
            end
            if (fifo_rd_en) begin
                rd_ptr <= rd_ptr + 1'b1;
            end
        end
    end

    // FWFT Output Driving to M_AXIS
    assign m_axis_tvalid = ~fifo_empty;
    assign m_axis_tdata  = fifo_empty ? {DATA_WIDTH{1'b0}} : fifo_mem[rd_ptr[FIFO_AW-1:0]][DATA_WIDTH-1:0];
    assign m_axis_tlast  = fifo_empty ? 1'b0               : fifo_mem[rd_ptr[FIFO_AW-1:0]][DATA_WIDTH];

endmodule

// =============================================================================
// TOP MODULE: aes_128_gcm_apb_axis_top (Modular 3-Block Top Wrapper — chuan rtl_v3)
// =============================================================================
module aes_128_gcm_apb_axis_top #(
    parameter logic [31:0] ADDR_WIDTH  = 32'd32,
    parameter logic [31:0] FIFO_DEPTH  = 32'd32,
    parameter logic [31:0] TUSER_WIDTH = 32'd1
)(
    // -------------------------------------------------------------------------
    // Global Clock and Reset
    // -------------------------------------------------------------------------
    input  wire                     clk,
    input  wire                     rst_n,

    // -------------------------------------------------------------------------
    // AMBA 4 APB Slave Interface (32-bit Data)
    // -------------------------------------------------------------------------
    input  wire                     PSEL,
    input  wire                     PENABLE,
    input  wire                     PWRITE,
    input  wire  [ADDR_WIDTH-1:0]   PADDR,
    input  wire  [31:0]             PWDATA,
    input  wire  [3:0]              PSTRB,
    input  wire  [2:0]              PPROT,
    output logic [31:0]             PRDATA,
    output logic                    PREADY,
    output logic                    PSLVERR,

    // -------------------------------------------------------------------------
    // Interrupt Output
    // -------------------------------------------------------------------------
    output logic                    irq,

    // -------------------------------------------------------------------------
    // AXI4-Stream Slave Interface (128-bit Input: AAD & Payload)
    // -------------------------------------------------------------------------
    input  wire  [127:0]            S_AXIS_TDATA,
    input  wire                     S_AXIS_TVALID,
    output logic                    S_AXIS_TREADY,
    input  wire                     S_AXIS_TLAST,
    input  wire  [TUSER_WIDTH-1:0]  S_AXIS_TUSER, // bit 0: 0 = AAD, 1 = Payload

    // -------------------------------------------------------------------------
    // AXI4-Stream Master Interface (128-bit Output: Ciphertext/Plaintext)
    // -------------------------------------------------------------------------
    output logic [127:0]            M_AXIS_TDATA,
    output logic                    M_AXIS_TVALID,
    input  wire                     M_AXIS_TREADY,
    output logic                    M_AXIS_TLAST
);

    // =========================================================================
    // Internal Interconnect Wires: APB Slave <-> AES Core
    // =========================================================================
    logic         core_load_key;
    logic         core_load_IV;
    logic         core_mode;
    logic         core_load_tag_ref;
    logic         core_no_aad;
    logic         core_verify_checked;
    logic         core_soft_reset;
    logic [127:0] core_cipher_key;
    logic [95:0]  core_IV;
    logic [127:0] core_tag_ref;

    logic         core_tag_valid;
    logic         core_verify_pass;
    logic         core_verify_done;
    logic         core_CTR_counter_overflow;
    logic         core_data_valid;
    logic         core_data_out_last;
    logic         core_finish;
    logic         core_tag_ref_ready;
    logic         core_key_ready;
    logic         core_IV_ready;
    logic         core_AAD_ready;
    logic         core_data_ready;
    logic [127:0] core_tag;
    logic [127:0] core_data_out;

    // Stream-to-Core Wires
    logic         core_load_AAD;
    logic         core_AAD_last;
    logic [127:0] core_AAD;
    logic         core_load_data;
    logic         core_data_in_last;
    logic [127:0] core_data_in;
    logic         is_payload;
    logic         s_axis_handshake;
    logic         auto_no_aad;
    logic         core_no_aad_eff;
    logic         core_rst_n;

    // FIFO Status Wires (Output FWFT FIFO <-> APB Slave & S_AXIS Flow Control)
    logic [4:0]             fifo_count_5b;
    logic                   fifo_empty;
    logic                   fifo_full;
    logic                   fifo_almost_full;

    // =========================================================================
    // [1] Output FWFT FIFO Instantiation (AXI4-Stream Egress Decoupler)
    // =========================================================================
    axis_fwft_fifo #(
        .DATA_WIDTH (128),
        .FIFO_DEPTH (FIFO_DEPTH)
    ) u_output_fwft_fifo (
        .clk              (clk),
        .rst_n            (rst_n),
        .flush            (core_soft_reset),
        .wr_valid         (core_data_valid),
        .wr_data          (core_data_out),
        .wr_last          (core_data_out_last),
        .m_axis_tvalid    (M_AXIS_TVALID),
        .m_axis_tdata     (M_AXIS_TDATA),
        .m_axis_tlast     (M_AXIS_TLAST),
        .m_axis_tready    (M_AXIS_TREADY),
        .fifo_count_5b    (fifo_count_5b),
        .fifo_empty       (fifo_empty),
        .fifo_full        (fifo_full),
        .fifo_almost_full (fifo_almost_full)
    );

    // =========================================================================
    // AXI4-Stream Slave (S_AXIS) Demultiplexing to AES Core
    // =========================================================================
    assign is_payload = S_AXIS_TUSER[0]; // 0: AAD, 1: Payload Data

    // Flow control:
    // AAD accepted when core_AAD_ready is asserted.
    // Payload accepted when core_data_ready is asserted AND output FIFO has safe capacity.
    assign S_AXIS_TREADY = is_payload ? (core_data_ready & (~fifo_almost_full)) : core_AAD_ready;

    assign s_axis_handshake = S_AXIS_TVALID & S_AXIS_TREADY;

    // Auto-advance core FSM when packet has no AAD (master immediately sends payload)
    assign auto_no_aad     = core_AAD_ready & S_AXIS_TVALID & is_payload;
    assign core_no_aad_eff = core_no_aad | auto_no_aad;

    // AAD routing to core
    assign core_load_AAD = s_axis_handshake & (~is_payload);
    assign core_AAD_last = s_axis_handshake & (~is_payload) & S_AXIS_TLAST;
    assign core_AAD      = S_AXIS_TDATA;

    // Payload routing to core
    assign core_load_data    = s_axis_handshake & is_payload;
    assign core_data_in_last = s_axis_handshake & is_payload & S_AXIS_TLAST;
    assign core_data_in      = S_AXIS_TDATA;
    assign core_rst_n        = rst_n & (~core_soft_reset);

    // =========================================================================
    // [2] APB4 Slave Bridge Instantiation
    // =========================================================================
    apb_aes_128_gcm_slave #(
        .ADDR_WIDTH (ADDR_WIDTH)
    ) u_apb_slave (
        .PCLK                 (clk),
        .PRESETn              (rst_n),
        .PSEL                 (PSEL),
        .PENABLE              (PENABLE),
        .PWRITE               (PWRITE),
        .PADDR                (PADDR),
        .PWDATA               (PWDATA),
        .PSTRB                (PSTRB),
        .PPROT                (PPROT),
        .PRDATA               (PRDATA),
        .PREADY               (PREADY),
        .PSLVERR              (PSLVERR),
        .irq                  (irq),

        // Controls to Core
        .load_key             (core_load_key),
        .load_IV              (core_load_IV),
        .mode                 (core_mode),
        .load_tag_ref         (core_load_tag_ref),
        .no_AAD               (core_no_aad),
        .verify_checked       (core_verify_checked),
        .soft_reset           (core_soft_reset),
        .cipher_key           (core_cipher_key),
        .IV                   (core_IV),
        .tag_ref              (core_tag_ref),

        // Status from Core
        .tag_valid            (core_tag_valid),
        .verify_pass          (core_verify_pass),
        .verify_done          (core_verify_done),
        .CTR_counter_overflow (core_CTR_counter_overflow),
        .data_valid           (core_data_valid),
        .data_out_last        (core_data_out_last),
        .finish               (core_finish),
        .tag_ref_ready        (core_tag_ref_ready),
        .key_ready            (core_key_ready),
        .IV_ready             (core_IV_ready),
        .AAD_ready            (core_AAD_ready),
        .data_ready           (core_data_ready),
        .tag                  (core_tag),

        // Status from Output FIFO
        .fifo_count           (fifo_count_5b),
        .fifo_empty           (fifo_empty),
        .fifo_full            (fifo_full)
    );

    // =========================================================================
    // [3] AES-128-GCM Processing Core Instantiation
    // =========================================================================
    AES_GCM u_aes_gcm_core (
        .clk                  (clk),
        .rst_n                (core_rst_n),
        .load_key             (core_load_key),
        .load_IV              (core_load_IV),
        .mode                 (core_mode),
        .load_tag_ref         (core_load_tag_ref),
        .load_AAD             (core_load_AAD),
        .no_AAD               (core_no_aad_eff),
        .AAD_last             (core_AAD_last),
        .load_data            (core_load_data),
        .data_in_last         (core_data_in_last),
        .verify_checked       (core_verify_checked),
        .cipher_key           (core_cipher_key),
        .tag_ref              (core_tag_ref),
        .AAD                  (core_AAD),
        .data_in              (core_data_in),
        .IV                   (core_IV),

        .tag_valid            (core_tag_valid),
        .verify_pass          (core_verify_pass),
        .verify_done          (core_verify_done),
        .CTR_counter_overflow (core_CTR_counter_overflow),
        .data_valid           (core_data_valid),
        .data_out_last        (core_data_out_last),
        .finish               (core_finish),
        .tag_ref_ready        (core_tag_ref_ready),
        .key_ready            (core_key_ready),
        .IV_ready             (core_IV_ready),
        .AAD_ready            (core_AAD_ready),
        .data_ready           (core_data_ready),
        .tag                  (core_tag),
        .data_out             (core_data_out)
    );

endmodule
