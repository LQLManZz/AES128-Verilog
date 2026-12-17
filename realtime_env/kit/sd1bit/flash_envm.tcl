set base [file normalize [file dirname [info script]]]
file delete -force $base/fpexpress/hss_1bit_envm
file mkdir $base/fpexpress
create_job_project -job_project_location $base/fpexpress \
    -job_file $base/hss_1bit_envm.job -overwrite 1
set_programming_action -name {MPFS095T} -action PROGRAM
run_selected_actions
save_project
close_project
