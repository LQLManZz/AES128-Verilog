# Merges the four FT232H bitstreams into the open AES-GCM-Libero project and builds each one
# through Verify Timing: FT245 synchronous FIFO (engine on CLKOUT) and asynchronous FIFO
# (engine on the 50 MHz oscillator), for AES-256 and AES-128. No PF_CCC.
#   set REPO C:/path/to/AES_Verilog; source $REPO/realtime_env/rtl/common/build_ft245.tcl

set rtl $REPO/realtime_env/rtl
set common $rtl/common

source $common/link_core.tcl

foreach key_bits {256 128} {
    link_hdl $rtl/aes$key_bits/aes${key_bits}_ft245_top.sv
}

foreach name {protocol_pkg packet_parser packet_builder byte_fifo ft245_sync_link ft245_async_link aes_gcm_engine
              aes_ft245_wrapper} {
    link_hdl $common/$name.sv
}
link_constraints $common/aes_ft245.sdc $common/aes_ft245.pdc
link_constraints $common/aes_ft245_async.sdc $common/aes_ft245_async.pdc
build_design_hierarchy

foreach key_bits {256 128} {
    build_root aes${key_bits}_ft245_async_top::work $common/aes_ft245_async.sdc $common/aes_ft245_async.pdc
}

# Sync inputs change as early as 1 ns after CLKOUT, which reaches the fabric about 2.85 ns after its
# pin: without hold repair the data inputs miss hold by up to 0.26 ns. Libero keeps tool settings
# per Design Root, so the setting goes on after set_root and touches no other root.
foreach key_bits {256 128} {
    set_root -module aes${key_bits}_ft245_top::work
    configure_tool -name {PLACEROUTE} -params {REPAIR_MIN_DELAY:true}
    build_root aes${key_bits}_ft245_top::work $common/aes_ft245.sdc $common/aes_ft245.pdc
}
