set base [file normalize [file dirname [info script]]]
set hexfile "$base/hss-envm-wrapper.mpfs-disco-kit.hex"
set cfgfile "$base/ENVM.cfg"

set fd [open $cfgfile w]
puts $fd "set_plain_text_client \\"
puts $fd "-client_name {BOOT_MODE_1_ENVM_CLIENT} \\"
puts $fd "-number_of_bytes 117248 \\"
puts $fd "-content_type {MEMORY_FILE} \\"
puts $fd "-content_file_format {Intel-Hex} \\"
puts $fd "-content_file {$hexfile} \\"
puts $fd "-mem_file_base_address {0x20220000} \\"
puts $fd "-start_page 0 \\"
puts $fd "-use_for_simulation 0 \\"
puts $fd "-reprogram 1 \\"
puts $fd "-use_as_rom 0 \\"
puts $fd "-fabric_access_read 1 \\"
puts $fd "-fabric_access_write 0 \\"
puts $fd "-mss_access_read 1 \\"
puts $fd "-mss_access_write 0"
close $fd

open_project -file {C:/Users/long5/.gemini/antigravity/brain/556835f1-3d7a-4103-8d6c-f704d86937b7/scratch/phy_diag/proj/phy_diag.prjx}
configure_envm -cfg_file $cfgfile
run_tool -name {GENERATEPROGRAMMINGDATA}
export_prog_job \
    -job_file_name {hss_1bit_envm} \
    -export_dir $base \
    -bitstream_file_type {TRUSTED_FACILITY} \
    -bitstream_file_components {ENVM} \
    -zeroization_likenew_action 0 \
    -zeroization_unrecoverable_action 0 \
    -program_design 1 \
    -program_spi_flash 0 \
    -include_plaintext_passkey 0 \
    -design_bitstream_format {PPD} \
    -prog_optional_procedures {} \
    -skip_recommended_procedures {} \
    -sanitize_snvm 0 \
    -sanitize_envm 0
save_project
close_project
