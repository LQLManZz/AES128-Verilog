#!/bin/sh
# aes_soc_fdma3: which views of the 32 MiB buffer give right results through the engine (fdma_test and a
# 60 s fdma_soak against OpenSSL each), and how fast. Run with no other IP user (soc_server, race_server)
# alive: the views alias the same DDR, so a process on another view can corrupt them and be corrupted.
# Build first in this folder: fdma_test and fdma_soak with aes_ip_fdma.c (see their headers).
cd "$(dirname "$0")"
echo "VERSION $(devmem2 0x6010083C w | tail -1)"
for cfg in "FDMA_BUF=udmabuf-ddr-nc0" \
           "FDMA_BUF=udmabuf-ddr-c0" \
           "FDMA_BUF=udmabuf-ddr-nc0 FDMA_OUT_BUF=udmabuf-ddr-c0" \
           "FDMA_BUF=udmabuf-ddr-nc-wcb0 FDMA_OUT_BUF=udmabuf-ddr-c0" \
           "FDMA_BUF=udmabuf-ddr-c0 FDMA_ATTR=FF" \
           "FDMA_BUF=udmabuf-ddr-nc0 FDMA_OUT_BUF=udmabuf-ddr-c0 FDMA_ATTR=FF"; do
    echo "== $cfg"
    env $cfg timeout 120 ./fdma_test | tail -3
    env $cfg timeout 120 ./fdma_soak ${SOAK:-60} | tail -1
done
