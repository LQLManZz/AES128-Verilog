# Timing constraints for aes{128,256}_ft245_top: FT245 synchronous FIFO, link and engine on CLKOUT.
# FT232H numbers: DS_FT2232H (FT_000061 v2.21) Table 4.1, the same synchronous FIFO as the FT232H.
# CLKOUT is defined at the FPGA pin, so the tool counts the global buffer delay itself. The wire
# between the boards (about 0.5 ns each way for 10 cm) is an assumption: check at bring-up.

create_clock -name {ft_clk} -period 16.667 [get_ports {ft_clkout}]
create_clock -name {clk}    -period 20.000 [get_ports {clk}]

# Only the CLKOUT watchdog crosses, through a synchronizer
set_clock_groups -asynchronous -group [get_clocks {ft_clk}] -group [get_clocks {clk}]

# Inputs: data and flags change 1..7.15 ns after CLKOUT rises at the FT232H
set_input_delay -clock {ft_clk} -max 8.2 [get_ports {ft_data[*] ft_rxf_n ft_txe_n}]
set_input_delay -clock {ft_clk} -min 1.0 [get_ports {ft_data[*] ft_rxf_n ft_txe_n}]

# Outputs: 8 ns setup and 0 ns hold at the FT232H, plus the wire there and CLKOUT's wire back
set_output_delay -clock {ft_clk} -max 9.0 [get_ports {ft_data[*] ft_rd_n ft_wr_n ft_oe_n}]
set_output_delay -clock {ft_clk} -min 0.0 [get_ports {ft_data[*] ft_rd_n ft_wr_n ft_oe_n}]

# ft245_sync_link changes the data and its enable only on an edge that leaves WR# high, so the
# FT232H samples them two edges later (tb_ft245_stream checks it). One cycle is too short: CLKOUT
# reaches the fabric about 2.9 ns after its pin. Hold stays on the launch edge.
set_multicycle_path 2 -setup -to [get_ports {ft_data[*]}]
set_multicycle_path 1 -hold  -to [get_ports {ft_data[*]}]

# SIWU# is a strobe several CLKOUT long; rst_n is synchronized; the LEDs have no timing partner
set_false_path -from [get_ports {rst_n}]
set_false_path -to   [get_ports {ft_siwu_n led_busy led_done led_unused[*]}]
