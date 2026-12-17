create_clock -name {clk} -period 20.000 [get_ports {clk}]
set_false_path -from [get_ports {uart_rx mdio}]
set_false_path -to   [get_ports {uart_tx mdc mdio vsc_resetn vsc_txdis_sresetn}]
