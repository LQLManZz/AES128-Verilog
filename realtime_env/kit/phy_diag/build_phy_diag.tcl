set base [file normalize [file dirname [info script]]]
set proj $base/proj
file delete -force $proj

new_project -location $proj -name phy_diag -project_description {} -block_mode 0 \
    -standalone_peripheral_initialization 0 -instantiate_in_smartdesign 1 \
    -ondemand_build_dh 1 -use_relative_path 0 -linked_files_root_dir_env {} \
    -hdl {VERILOG} -family {PolarFireSoC} -die {MPFS095T} -package {FCSG325} \
    -speed {-1} -die_voltage {1.0} -part_range {EXT} -adv_options {IO_DEFT_STD:LVCMOS 1.8V} \
    -adv_options {RESTRICTPROBEPINS:1} -adv_options {RESTRICTSPIPINS:0} \
    -adv_options {SYSTEM_CONTROLLER_SUSPEND_MODE:0} -adv_options {TEMPR:EXT} \
    -adv_options {VCCI_1.2_VOLTR:EXT} -adv_options {VCCI_1.5_VOLTR:EXT} \
    -adv_options {VCCI_1.8_VOLTR:EXT} -adv_options {VCCI_2.5_VOLTR:EXT} \
    -adv_options {VCCI_3.3_VOLTR:EXT} -adv_options {VOLTR:EXT}

project_settings -verilog_mode {SYSTEM_VERILOG}

create_links -hdl_source $base/phy_diag_top.sv
create_links -sdc $base/phy_diag.sdc
create_links -io_pdc $base/phy_diag.pdc
build_design_hierarchy
set_root -module {phy_diag_top::work}

foreach tool {SYNTHESIZE VERIFYTIMING} {
    organize_tool_files -tool $tool -file $base/phy_diag.sdc -module {phy_diag_top::work} -input_type {constraint}
}
organize_tool_files -tool {PLACEROUTE} -file $base/phy_diag.sdc -file $base/phy_diag.pdc -module {phy_diag_top::work} -input_type {constraint}

run_tool -name {SYNTHESIZE}
run_tool -name {PLACEROUTE}
run_tool -name {VERIFYTIMING}
run_tool -name {GENERATEPROGRAMMINGFILE}
export_prog_job -job_file_name {phy_diag_top} -export_dir $base \
    -bitstream_file_type {TRUSTED_FACILITY} -bitstream_file_components {FABRIC SNVM} \
    -design_bitstream_format {PPD}
save_project
close_project
