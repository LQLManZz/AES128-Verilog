#!/bin/sh
# (Re)start soc_server (camera) with the buffer views of the kit (aes_soc_fdma3: output half read through the cached alias)
cd /root/soc_server
for p in $(pgrep -f "soc_server[.]py"); do kill $p; done
sleep 1
FDMA_OUT_BUF=udmabuf-ddr-c0 nohup python3 -u soc_server.py --window fdma > soc_server.log 2>&1 &
sleep 6
tail -2 soc_server.log
