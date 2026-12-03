# Programs one job from AES-GCM-Libero/bitstreams onto the kit. Only the job name changes between runs.
#   FPExpress.exe SCRIPT:realtime_env/rtl/common/flash.tcl "SCRIPT_ARGS:aes256_spi_wrapper" console_mode:show
# A second argument picks another action: READ_IDCODE, VERIFY_DIGEST, ERASE. The default is PROGRAM.
# VERIFY_DIGEST only checks that what the device holds is intact, not that it is this job.

set bitstreams [file normalize [file dirname [info script]]/../../../AES-GCM-Libero/bitstreams]
set top [lindex $argv 0]
set action [expr {$argc > 1 ? [lindex $argv 1] : "PROGRAM"}]

# A job project left by an earlier FPExpress can fail to load ("Couldn't Generate Python file"):
# the action then programs nothing in 0 s and still reports PASSED. Start from a new one every run.
set project $bitstreams/fpexpress/$top
file delete -force $project
file mkdir $bitstreams/fpexpress
create_job_project -job_project_location $bitstreams/fpexpress \
    -job_file $bitstreams/$top.job -overwrite 1
set_programming_action -name {MPFS095T} -action $action
set started [clock seconds]
run_selected_actions
set seconds [expr {[clock seconds] - $started}]
save_project
close_project
# Programming the fabric takes about 45 s
if {$action eq "PROGRAM" && $seconds < 10} {
    error "PROGRAM of $top took $seconds s: nothing was programmed, see the FPExpress log"
}
