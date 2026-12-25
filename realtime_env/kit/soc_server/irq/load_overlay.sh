#!/bin/sh
# Gives the AES-GCM IP irq to user space as /dev/uioN named aes-gcm-irq (FDMA_WAIT=irq in aes_ip_fdma.c).
# The overlay lives in configfs: run again after every reboot. Needs dtc (on the kit image).
set -e
cd "$(dirname "$0")"
o=/sys/kernel/config/device-tree/overlays/aes_irq
[ -d $o ] && { cat $o/status; exit 0; }
dtc -@ -q -I dts -O dtb -o aes_irq.dtbo aes_irq.dts
mkdir $o && cat aes_irq.dtbo > $o/dtbo && cat $o/status
