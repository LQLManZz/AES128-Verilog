# Timing constraints for aes256_fx2_top / aes128_fx2_top.
# clk: 50 MHz oscillator on R18. fx2_ifclk is a register output at clk / 2 (25 MHz) that clocks the
# FX2LP; the link runs on clk only. FX2LP numbers: CY7C68013A datasheet, synchronous slave FIFO with
# an external IFCLK. The board and wire delays (about 1 ns) are assumptions: check at bring-up.

create_clock -name {clk} -period 20.000 [get_ports {clk}]

# Outputs: launched on the clk edge where IFCLK falls, sampled by the FX2LP on the next IFCLK rise,
# one clk later. That rise leaves the FPGA through its own output register, at least ~3 ns late, so
# the worst FX2LP setup (SLRD, 12.7 ns) leaves 20 + 3 - 12.7 - 1 ns for the FPGA.
set_output_delay -clock {clk} -max 10.7 [get_ports {fx2_fd[*] fx2_slrd_n fx2_slwr_n fx2_sloe_n fx2_pktend_n fx2_fifoadr[*]}]
set_output_delay -clock {clk} -min 0.0  [get_ports {fx2_fd[*] fx2_slrd_n fx2_slwr_n fx2_sloe_n fx2_pktend_n fx2_fifoadr[*]}]

# Inputs: the FX2LP drives FD and the flags at most 15 ns after its IFCLK rise (IFCLK itself up to
# ~8 ns behind clk), and the link samples them only on the next rise edge, two clk later.
set_input_delay -clock {clk} -max 24.0 [get_ports {fx2_fd[*] fx2_flaga fx2_flagb}]
set_input_delay -clock {clk} -min 3.0  [get_ports {fx2_fd[*] fx2_flaga fx2_flagb}]
set_multicycle_path -setup 2 -from [get_ports {fx2_fd[*] fx2_flaga fx2_flagb}]
set_multicycle_path -hold 1  -from [get_ports {fx2_fd[*] fx2_flaga fx2_flagb}]

# fx2_ready (PA7) and rst_n are synchronized before use; IFCLK and the LEDs have no timing partner
set_false_path -from [get_ports {rst_n fx2_ready}]
set_false_path -to   [get_ports {fx2_ifclk led_busy led_done led_unused[*]}]
