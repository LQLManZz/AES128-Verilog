# Merges both FX2LP bitstreams into the open AES-GCM-Libero project and builds each one
# through Verify Timing. No PF_CCC: IFCLK is the 50 MHz oscillator divided by 2.
#   set REPO C:/path/to/AES_Verilog; source $REPO/realtime_env/rtl/common/build_fx2.tcl

set rtl $REPO/realtime_env/rtl
set common $rtl/common

source $common/link_core.tcl

foreach key_bits {256 128} {
    link_hdl $rtl/aes$key_bits/aes${key_bits}_fx2_top.sv
}

foreach name {protocol_pkg packet_parser packet_builder byte_fifo fx2_fifo_link aes_gcm_engine aes_fx2_wrapper} {
    link_hdl $common/$name.sv
}
link_constraints $common/aes_fx2.sdc $common/aes_fx2.pdc
build_design_hierarchy

foreach key_bits {256 128} {
    build_root aes${key_bits}_fx2_top::work $common/aes_fx2.sdc $common/aes_fx2.pdc
}
