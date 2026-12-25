#!/bin/sh
# Soak of the multi-core drivers, ~95 min: fdma-mc 30 min idle + 30 min with 3 cores busy, dma-mc 30 x 60 s.
# On the kit: mkdir -p /root/soak_mc && cd /root/soak_mc && nohup sh /root/soc_server/soak_mc.sh > soak.log 2>&1 &
cd /root/soak_mc || exit 1
gcc -O2 -o fdma_soak_mc /root/soc_server/fdma_soak.c /root/soc_server/aes_ip_fdma_mc.c -lcrypto -lpthread -lm || exit 1
echo "double aes_ip_copy_s, aes_ip_engine_s;" > stub.c
gcc -O2 -o dma_soak_mc /root/soc_server/fdma_soak.c /root/soc_server/aes_ip_dma_mc.c stub.c -lcrypto -lpthread -lm || exit 1
echo "== fdma-mc idle $(date)"; ./fdma_soak_mc 1800 | tail -2
echo "== fdma-mc, 3 cores busy $(date)"
# one size: without -bytes openssl runs 6 sizes x 1800 s
openssl speed -seconds 1800 -bytes 16384 -multi 3 -evp aes-128-gcm >/dev/null 2>&1 &
./fdma_soak_mc 1800 | tail -2
wait
echo "== dma-mc 30 x 60 s $(date)"
# aes_ip_dma_mc.c has no lock of its own: hold the shared one per slice, then drop the key owner so soc_server reloads its key
for i in $(seq 30); do flock /run/aes_ip.lock sh -c "./dma_soak_mc 60 | tail -1; : > /run/aes_ip.lock"; done
echo "== done $(date)"; dmesg | grep -i -E "error|panic|edac|bus" | tail -5
