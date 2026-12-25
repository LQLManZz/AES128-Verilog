# FPExpress: PROGRAM a fabric job.  FPExpress.exe SCRIPT:flash_job.tcl "SCRIPT_ARGS:<job path> <project folder>"
set job [lindex $::argv 0]; set loc [lindex $::argv 1]
set name [file rootname [file tail $job]]
file delete -force $loc/$name
file mkdir $loc
create_job_project -job_project_location $loc -job_file $job -overwrite 1
set_programming_action -name {MPFS095T} -action PROGRAM
run_selected_actions
save_project
close_project
