set base [file normalize [file dirname [info script]]]
file delete -force $base/fpexpress/phy_diag_top
file mkdir $base/fpexpress
create_job_project -job_project_location $base/fpexpress \
    -job_file $base/phy_diag_top.job -overwrite 1
set_programming_action -name {MPFS095T} -action PROGRAM
run_selected_actions
save_project
close_project
