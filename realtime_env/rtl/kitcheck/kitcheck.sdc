# Timing constraints for kitcheck_top. clk: 50 MHz oscillator on R18. Switches, DIPs and LEDs are static.
create_clock -name {clk} -period 20.000 [get_ports {clk}]
set_false_path -from [get_ports {switch1 switch2 dip[*]}]
set_false_path -to   [get_ports {led[*] mdc mdio vsc_resetn vsc_txdis_sresetn uart_tx}]
set_false_path -from [get_ports {mdio}]
