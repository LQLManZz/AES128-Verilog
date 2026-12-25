// Reads the Ethernet PHY (VSC8221) over MDIO without the MSS or a cable: for each PHY address 0..31
// it reads registers 2, 3 (PHY ID) and 1 (BMSR) and prints one line on UART D, then starts again.
//   "03 0007 05A2 7949\r\n" = address, ID1, ID2, BMSR in hex. Nobody at an address reads FFFF.
// MDC = clk / (2 * MDC_HALF); 50 MHz / 64 = 0.78 MHz, under the 2.5 MHz of IEEE 802.3 clause 22.
module phy_probe #(
    parameter int MDC_HALF     = 32,
    parameter int CLKS_PER_BIT = 434  // 50 MHz / 115200
) (
    input  logic clk,
    output logic mdc,
    inout  wire  mdio,
    output logic uart_tx
);
    localparam int LINE = 19;

    typedef enum logic [1:0] {READ, SEND} state_t;
    state_t state;

    logic [4:0]  addr;
    logic [1:0]  reg_sel;         // 0: reg 2, 1: reg 3, 2: reg 1
    logic [15:0] id1, id2, bmsr, data;
    logic [$clog2(2 * MDC_HALF)-1:0] tick;
    logic [5:0]  bit_n;           // MDIO frame bit, 0..63
    logic [4:0]  char_n;
    logic [9:0]  shifter;         // UART stop, data LSB first, start
    logic [$clog2(CLKS_PER_BIT)-1:0] baud;
    logic [3:0]  bits_left;

    // Clause 22 read: 32 preamble ones, ST 01, OP 10, PHYAD, REGAD; then turnaround and 16 data bits
    logic [4:0]  reg_addr;
    logic [45:0] frame;
    assign reg_addr = reg_sel == 2'd0 ? 5'd2 : reg_sel == 2'd1 ? 5'd3 : 5'd1;
    assign frame    = {32'hFFFF_FFFF, 2'b01, 2'b10, addr, reg_addr};

    logic drive;
    assign drive = state == READ && bit_n < 6'd46;
    assign mdio  = drive ? frame[6'd45 - bit_n] : 1'bz;
    assign mdc   = state == READ && tick >= MDC_HALF;

    function automatic logic [7:0] hex(input logic [3:0] n);
        return n < 4'd10 ? 8'h30 + n : 8'h37 + n;
    endfunction

    logic [7:0] char;
    always_comb begin
        case (char_n)
            5'd0:  char = hex({3'b0, addr[4]});
            5'd1:  char = hex(addr[3:0]);
            5'd3:  char = hex(id1[15:12]);
            5'd4:  char = hex(id1[11:8]);
            5'd5:  char = hex(id1[7:4]);
            5'd6:  char = hex(id1[3:0]);
            5'd8:  char = hex(id2[15:12]);
            5'd9:  char = hex(id2[11:8]);
            5'd10: char = hex(id2[7:4]);
            5'd11: char = hex(id2[3:0]);
            5'd13: char = hex(bmsr[15:12]);
            5'd14: char = hex(bmsr[11:8]);
            5'd15: char = hex(bmsr[7:4]);
            5'd16: char = hex(bmsr[3:0]);
            5'd17: char = 8'h0D;
            5'd18: char = 8'h0A;
            default: char = 8'h20;
        endcase
    end
    assign uart_tx = shifter[0] | (bits_left == 0);

    always_ff @(posedge clk) begin
        case (state)
            READ: begin
                tick <= tick == 2 * MDC_HALF - 1 ? '0 : tick + 1'b1;
                // Last clock before the rising MDC edge: the PHY changed data after the previous one
                if (tick == MDC_HALF - 1 && bit_n >= 6'd48)
                    data <= {data[14:0], mdio};
                if (tick == 2 * MDC_HALF - 1) begin
                    bit_n <= bit_n + 1'b1;
                    if (bit_n == 6'd63) begin
                        case (reg_sel)
                            2'd0:    id1  <= data;
                            2'd1:    id2  <= data;
                            default: bmsr <= data;
                        endcase
                        reg_sel <= reg_sel >= 2'd2 ? 2'd0 : reg_sel + 1'b1;
                        if (reg_sel >= 2'd2) begin
                            state     <= SEND;
                            char_n    <= '0;
                            bits_left <= '0;
                        end
                    end
                end
            end
            SEND: begin
                if (bits_left == 0) begin
                    if (char_n == LINE) begin
                        state <= READ;
                        addr  <= addr + 1'b1;
                        tick  <= '0;
                        bit_n <= '0;
                    end else begin
                        shifter   <= {1'b1, char, 1'b0};
                        bits_left <= 4'd10;
                        baud      <= '0;
                        char_n    <= char_n + 1'b1;
                    end
                end else if (baud == CLKS_PER_BIT - 1) begin
                    baud      <= '0;
                    shifter   <= {1'b1, shifter[9:1]};
                    bits_left <= bits_left - 1'b1;
                end else begin
                    baud <= baud + 1'b1;
                end
            end
            default: state <= READ;
        endcase
    end
endmodule
