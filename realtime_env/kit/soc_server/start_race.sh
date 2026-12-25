#!/bin/sh
# (Re)start race_server on :5005 with the buffer views of the kit (aes_soc_fdma3: output half read through the cached alias)
cd /root/soc_server
for p in $(pidof race_server); do kill $p; done
sleep 1
FDMA_OUT_BUF=udmabuf-ddr-c0 nohup ./race_server --spread > race_server.log 2>&1 &
sleep 1
cat race_server.log
