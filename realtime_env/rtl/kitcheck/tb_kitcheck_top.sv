// iverilog -g2012 -o tb rtl/kitcheck/phy_probe.sv rtl/kitcheck/kitcheck_top.sv rtl/kitcheck/tb_kitcheck_top.sv && vvp tb
module tb_kitcheck_top;
    logic clk = 0, switch1 = 1, switch2 = 1;
    logic [8:1] dip = '0;
    logic [7:1] led;
    logic mdc, vsc_resetn, vsc_txdis_sresetn, uart_tx;
    wire mdio;
    pullup (mdio);
    int errors = 0;

    kitcheck_top #(.HALF_SECOND(4)) dut (.*);
    always #1 clk = ~clk;

    task automatic expect_led(input logic [7:1] want, input string what);
        if (led !== want) begin
            $display("FAIL %s: led=%b want=%b", what, led, want);
            errors++;
        end
    endtask

    initial begin
        // Power-up state is arbitrary on the device; force one so the simulation is defined
        dut.div = 0; dut.beat = 0; dut.step = 3'd7;
        repeat (8) @(posedge clk);  // two steps: 7 -> 0 -> 1
        #0.5 expect_led(7'b0000010, "walk, LED2 after wrap");
        for (int i = 0; i < 12; i++) begin
            if ($countones(led[6:1]) != 1) begin $display("FAIL walk: led=%b", led); errors++; end
            repeat (4) @(posedge clk);
        end
        dip = 8'b1010_1010;  #0.1 expect_led(7'b0101010, "DIP mirror");
        dip = 8'b1101_0101;  #0.1 expect_led(7'b1010101, "DIP mirror");
        switch1 = 0;         #0.1 expect_led(7'b1111111, "SWITCH1 lamp test");
        switch1 = 1; switch2 = 0; #0.1 expect_led(7'b0000000, "SWITCH2 all off");
        if (errors == 0) $display("PASS kitcheck_top");
        $finish;
    end
endmodule
