# Timing constraints for aes{128,256}_ft245_async_top: FT245 asynchronous FIFO, all on clk.
# The FT232H has no clock in this mode. ft245_async_link times RD#, WR# and the data in whole clk
# periods (40 ns strobes, 20 ns data setup and hold), synchronizes RXF# and TXE#, and samples the
# read data after it has been stable for most of the strobe, so no pin has a clock edge to meet.

create_clock -name {clk} -period 20.000 [get_ports {clk}]

set_false_path -from [get_ports {rst_n ft_clkout ft_data[*] ft_rxf_n ft_txe_n}]
set_false_path -to   [get_ports {ft_data[*] ft_rd_n ft_wr_n ft_oe_n ft_siwu_n led_busy led_done led_unused[*]}]
