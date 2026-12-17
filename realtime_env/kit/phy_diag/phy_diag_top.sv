// Scratch MDIO read/write + VSC8221 control-pin diagnostic tool over UART D (115200 8N1).
// 5-byte binary command -> 2-byte binary reply:
//   'R' (0x52), phy, reg, 0, 0      -> MDIO read, replies [data_hi, data_lo]
//   'W' (0x57), phy, reg, dhi, dlo  -> MDIO write, replies "OK" (0x4F, 0x4B)
//   'P' (0x50), mask, 0, 0, 0       -> vsc_resetn=mask[0], vsc_txdis_sresetn=mask[1], replies ['P', state]
module phy_diag_top #(
    parameter int MDC_HALF     = 32,   // 50 MHz / 64 = 0.78 MHz MDC
    parameter int CLKS_PER_BIT = 434   // 50 MHz / 115200
) (
    input  logic clk,
    input  logic uart_rx,
    output logic uart_tx,
    output logic mdc,
    inout  wire  mdio,
    output logic vsc_resetn,
    output logic vsc_txdis_sresetn
);
    // Default out of reset; both pins controllable live via 'P' command
    logic pin_resetn = 1'b1;
    logic pin_txdis  = 1'b1;
    assign vsc_resetn        = pin_resetn;
    assign vsc_txdis_sresetn = pin_txdis;

    // 2-FF UART RX synchronizer
    logic rx_s1 = 1'b1, rx_s2 = 1'b1;
    always_ff @(posedge clk) begin
        rx_s1 <= uart_rx;
        rx_s2 <= rx_s1;
    end

    // UART RX byte receiver
    logic [1:0] rx_st = 2'd0;
    logic [8:0] rx_cnt = 9'd0;
    logic [2:0] rx_bit = 3'd0;
    logic [7:0] rx_sh = 8'd0;
    logic       rx_valid = 1'b0;
    logic [7:0] rx_byte = 8'd0;

    always_ff @(posedge clk) begin
        rx_valid <= 1'b0;
        case (rx_st)
            2'd0: if (!rx_s2) begin
                rx_st  <= 2'd1;
                rx_cnt <= 9'd0;
            end
            2'd1: if (rx_cnt == (CLKS_PER_BIT / 2) - 1) begin
                if (!rx_s2) begin
                    rx_st  <= 2'd2;
                    rx_cnt <= 9'd0;
                    rx_bit <= 3'd0;
                end else begin
                    rx_st  <= 2'd0;
                end
            end else rx_cnt <= rx_cnt + 1'b1;
            2'd2: if (rx_cnt == CLKS_PER_BIT - 1) begin
                rx_cnt <= 9'd0;
                rx_sh  <= {rx_s2, rx_sh[7:1]};
                if (rx_bit == 3'd7) rx_st <= 2'd3;
                else rx_bit <= rx_bit + 1'b1;
            end else rx_cnt <= rx_cnt + 1'b1;
            2'd3: if (rx_cnt == CLKS_PER_BIT - 1) begin
                rx_st    <= 2'd0;
                rx_byte  <= rx_sh;
                rx_valid <= 1'b1;
            end else rx_cnt <= rx_cnt + 1'b1;
        endcase
    end

    // Main FSM: collect 5 cmd bytes -> execute MDIO or pin update -> send 2 reply bytes
    typedef enum logic [1:0] {CMD, MDIO, TX} state_t;
    state_t state = CMD;

    logic [7:0] cmd_buf [0:4];
    logic [2:0] cmd_idx = 3'd0;
    logic       is_write = 1'b0;
    logic [4:0] phy_addr = 5'd0, reg_addr = 5'd0;
    logic [15:0] wdata = 16'd0, rdata = 16'd0, reply = 16'd0;
    logic [5:0] tick = 6'd0, bit_n = 6'd0;

    logic [63:0] frame;
    assign frame = {32'hFFFF_FFFF, 2'b01, (is_write ? 2'b01 : 2'b10), phy_addr, reg_addr, 2'b10, wdata};
    logic drive;
    assign drive = (state == MDIO) && (is_write || (bit_n < 6'd46));
    assign mdio  = drive ? frame[6'd63 - bit_n] : 1'bz;
    assign mdc   = (state == MDIO) && (tick >= MDC_HALF);

    // UART TX (sends reply[15:8] then reply[7:0])
    logic [9:0] tx_sh = 10'h3FF;
    logic [3:0] tx_bits = 4'd0;
    logic [8:0] tx_cnt = 9'd0;
    logic       tx_second = 1'b0;
    assign uart_tx = (tx_bits == 4'd0) ? 1'b1 : tx_sh[0];

    // Idle timeout resets partial command after ~0.1s of silence so framing never desyncs
    logic [22:0] idle_cnt = 23'd0;

    always_ff @(posedge clk) begin
        case (state)
            CMD: begin
                if (rx_valid) begin
                    idle_cnt <= 23'd0;
                    cmd_buf[cmd_idx] <= rx_byte;
                    if (cmd_idx == 3'd4) begin
                        cmd_idx <= 3'd0;
                        if (cmd_buf[0] == 8'h50) begin // 'P'
                            pin_resetn <= cmd_buf[1][0];
                            pin_txdis  <= cmd_buf[1][1];
                            reply      <= {8'h50, 6'b0, cmd_buf[1][1], cmd_buf[1][0]};
                            tx_sh      <= {1'b1, 8'h50, 1'b0};
                            tx_bits    <= 4'd10;
                            tx_cnt     <= 9'd0;
                            tx_second  <= 1'b0;
                            state      <= TX;
                        end else if (cmd_buf[0] == 8'h52 || cmd_buf[0] == 8'h57) begin // 'R' or 'W'
                            is_write <= (cmd_buf[0] == 8'h57);
                            phy_addr <= cmd_buf[1][4:0];
                            reg_addr <= cmd_buf[2][4:0];
                            wdata    <= {cmd_buf[3], rx_byte};
                            tick     <= 6'd0;
                            bit_n    <= 6'd0;
                            rdata    <= 16'd0;
                            state    <= MDIO;
                        end
                    end else begin
                        cmd_idx <= cmd_idx + 1'b1;
                    end
                end else if (cmd_idx != 3'd0) begin
                    if (idle_cnt == 23'd5_000_000) begin
                        cmd_idx  <= 3'd0;
                        idle_cnt <= 23'd0;
                    end else idle_cnt <= idle_cnt + 1'b1;
                end
            end

            MDIO: begin
                tick <= (tick == (2 * MDC_HALF - 1)) ? 6'd0 : tick + 1'b1;
                if (!is_write && tick == (MDC_HALF - 1) && bit_n >= 6'd48)
                    rdata <= {rdata[14:0], mdio};
                if (tick == (2 * MDC_HALF - 1)) begin
                    if (bit_n == 6'd63) begin
                        reply     <= is_write ? 16'h4F4B : rdata;
                        tx_sh     <= {1'b1, (is_write ? 8'h4F : rdata[15:8]), 1'b0};
                        tx_bits   <= 4'd10;
                        tx_cnt    <= 9'd0;
                        tx_second <= 1'b0;
                        state     <= TX;
                    end else begin
                        bit_n <= bit_n + 1'b1;
                    end
                end
            end

            TX: begin
                if (tx_cnt == CLKS_PER_BIT - 1) begin
                    tx_cnt <= 9'd0;
                    tx_sh  <= {1'b1, tx_sh[9:1]};
                    if (tx_bits == 4'd1) begin
                        if (!tx_second) begin
                            tx_sh     <= {1'b1, reply[7:0], 1'b0};
                            tx_bits   <= 4'd10;
                            tx_second <= 1'b1;
                        end else begin
                            tx_bits <= 4'd0;
                            state   <= CMD;
                        end
                    end else begin
                        tx_bits <= tx_bits - 1'b1;
                    end
                end else begin
                    tx_cnt <= tx_cnt + 1'b1;
                end
            end

            default: state <= CMD;
        endcase
    end
endmodule
