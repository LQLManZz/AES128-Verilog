// iverilog -g2012 -o tb rtl/kitcheck/phy_probe.sv rtl/kitcheck/tb_phy_probe.sv && vvp tb
module tb_phy_probe;
    localparam int BIT = 8;  // clocks per UART bit
    logic clk = 0, mdc, uart_tx;
    wire mdio;
    pullup (mdio);
    always #1 clk = ~clk;

    phy_probe #(.MDC_HALF(2), .CLKS_PER_BIT(BIT)) dut (.clk, .mdc, .mdio, .uart_tx);

    // PHY at address 3: answers registers 1, 2, 3
    logic [13:0] seen = '0;
    int k = 0;
    logic [15:0] value;
    logic phy_drive = 0, phy_bit;
    assign mdio = phy_drive ? phy_bit : 1'bz;
    always @(posedge mdc) begin
        if (k == 0) begin
            seen = {seen[12:0], mdio};
            if (seen[13:5] == {4'b0110, 5'd3}) begin
                value = seen[4:0] == 5'd2 ? 16'h0007 : seen[4:0] == 5'd3 ? 16'h05A2 :
                        seen[4:0] == 5'd1 ? 16'h7949 : 16'h0000;
                k = 1;
            end
        end else begin
            #1;  // PHY output delay after the rising edge
            phy_drive = k <= 17;
            phy_bit   = k == 1 ? 1'b0 : value[17 - k];
            k = k == 18 ? 0 : k + 1;
            if (k == 0) begin seen = '0; phy_drive = 0; end
        end
    end

    // UART receiver
    string line = "";
    string lines[$];
    always begin
        byte c;
        @(negedge uart_tx);
        repeat (BIT / 2) @(posedge clk);
        for (int i = 0; i < 8; i++) begin
            repeat (BIT) @(posedge clk);
            c[i] = uart_tx;
        end
        repeat (BIT) @(posedge clk);
        if (c == 8'h0A) begin lines.push_back(line); line = ""; end
        else if (c != 8'h0D) line = {line, string'(c)};
    end

    initial begin
        // Arbitrary power-up state on the device; start from address 0 here
        dut.state = dut.READ; dut.addr = 0; dut.reg_sel = 0; dut.tick = 0; dut.bit_n = 0;
        while (lines.size() < 5) @(posedge clk);
        foreach (lines[i]) $display("  %s", lines[i]);
        if (lines[0] == "00 FFFF FFFF FFFF" && lines[3] == "03 0007 05A2 7949" && lines[4] == "04 FFFF FFFF FFFF")
            $display("PASS phy_probe");
        else
            $display("FAIL phy_probe");
        $finish;
    end
    initial begin #2000000 $display("FAIL phy_probe: timeout"); $finish; end
endmodule
