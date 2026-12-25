// Board smoke test for the PolarFire SoC Discovery Kit: fabric only, no MSS, no reset.
// Every register free-runs, so any power-up state settles within one step.
//   DIP8 one way : LED1..LED6 walk one step every 0.5 s, LED7 blinks at 1 Hz (50 MHz clock check)
//   DIP8 other way: LED1..LED7 follow DIP1..DIP7
//   SWITCH1 held : all LEDs on.  SWITCH2 held: all LEDs off.
// Ethernet PHY: held out of reset, its ID and status read over MDIO and printed on UART D, see phy_probe.
// Pins from Microchip's MPFS_DISCOVERY_KIT_BOARD_MISC.pdc, see kitcheck.pdc.
module kitcheck_top #(
    parameter int HALF_SECOND = 25_000_000  // cycles of the 50 MHz oscillator
) (
    input  logic       clk,
    input  logic       switch1,  // active low, like rst_n on T19 in the AES bitstreams
    input  logic       switch2,
    input  logic [8:1] dip,
    output logic [7:1] led,
    output logic       mdc,
    inout  wire        mdio,
    output logic       vsc_resetn,
    output logic       vsc_txdis_sresetn,
    output logic       uart_tx
);
    // Tied high like Microchip's reference design
    assign vsc_resetn        = 1'b1;
    assign vsc_txdis_sresetn = 1'b1;
    phy_probe u_phy (.clk, .mdc, .mdio, .uart_tx);

    logic [$clog2(HALF_SECOND)-1:0] div;
    logic       beat;
    logic [2:0] step;

    always_ff @(posedge clk) begin
        if (div >= HALF_SECOND - 1) begin
            div  <= '0;
            beat <= ~beat;
            step <= (step >= 3'd5) ? 3'd0 : step + 3'd1;
        end else begin
            div <= div + 1'b1;
        end
    end

    logic [7:1] normal;
    assign normal = dip[8] ? dip[7:1] : {beat, 6'b1 << step};
    assign led    = !switch1 ? '1 : !switch2 ? '0 : normal;
endmodule
