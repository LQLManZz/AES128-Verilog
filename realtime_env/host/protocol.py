#!/usr/bin/env python3
"""
===============================================================================
 AES-GCM Hardware Accelerator - UART Packet Protocol
===============================================================================
 Single source of the packet protocol for everything under host/.
 Keep it free of third-party imports.
 Specification: realtime_env/docs/protocol.md
===============================================================================
"""

import struct
from typing import List, Tuple

# =============================================================================
# Protocol Command & Response Opcodes
# =============================================================================
CMD_LOAD_KEY       = 0x01  # Length: 16 (AES-128) or 32 (AES-256)
CMD_LOAD_IV        = 0x02  # Length: 12 (96 bits)
CMD_LOAD_AAD       = 0x03  # Length: Multiples of 16 (16..240 bytes)
CMD_LOAD_PLAINTEXT = 0x04  # Length: Multiples of 16 (16..240 bytes)
CMD_START_ENCRYPT  = 0x05  # Length: 0 (Encryption mode)
CMD_LOAD_TAG_REF   = 0x06  # Length: 16 (expected tag, required before START_DECRYPT)
CMD_START_DECRYPT  = 0x07  # Length: 0 (Decryption mode)

RESP_ACK_KEY       = 0x81
RESP_ACK_IV        = 0x82
RESP_ACK_AAD       = 0x83
RESP_ACK_PLAINTEXT = 0x84
RESP_ACK_TAG_REF   = 0x85
RESP_CIPHERTEXT    = 0x90
RESP_AUTH_TAG      = 0x91
RESP_VERIFY_RESULT = 0x92  # Length: 1, see VERIFY_PASS / VERIFY_FAIL
RESP_ERR_UNKNOWN   = 0xE0
RESP_ERR_LEN       = 0xE1
RESP_ERR_TIMEOUT   = 0xE2  # Length: 1, the packet's opcode: it stopped arriving halfway

VERIFY_PASS = b"\x01"
VERIFY_FAIL = b"\x00"  # The IP withholds the plaintext, so no RESP_CIPHERTEXT comes first

CMD_NAMES = {
    CMD_LOAD_KEY:       "LOAD_KEY",
    CMD_LOAD_IV:        "LOAD_IV",
    CMD_LOAD_AAD:       "LOAD_AAD",
    CMD_LOAD_PLAINTEXT: "LOAD_PLAINTEXT",
    CMD_START_ENCRYPT:  "START_ENCRYPT",
    CMD_LOAD_TAG_REF:   "LOAD_TAG_REF",
    CMD_START_DECRYPT:  "START_DECRYPT"
}

RESP_NAMES = {
    RESP_ACK_KEY:       "ACK_KEY",
    RESP_ACK_IV:        "ACK_IV",
    RESP_ACK_AAD:       "ACK_AAD",
    RESP_ACK_PLAINTEXT: "ACK_PLAINTEXT",
    RESP_ACK_TAG_REF:   "ACK_TAG_REF",
    RESP_CIPHERTEXT:    "CIPHERTEXT",
    RESP_AUTH_TAG:      "AUTH_TAG",
    RESP_VERIFY_RESULT: "VERIFY_RESULT",
    RESP_ERR_UNKNOWN:   "ERR_UNKNOWN_CMD",
    RESP_ERR_LEN:       "ERR_LEN_MISMATCH",
    RESP_ERR_TIMEOUT:   "ERR_TIMEOUT"
}

CMD_ACKS = {
    CMD_LOAD_KEY:       RESP_ACK_KEY,
    CMD_LOAD_IV:        RESP_ACK_IV,
    CMD_LOAD_AAD:       RESP_ACK_AAD,
    CMD_LOAD_PLAINTEXT: RESP_ACK_PLAINTEXT,
    CMD_LOAD_TAG_REF:   RESP_ACK_TAG_REF
}

# =============================================================================
# Protocol Limits
# =============================================================================
BLOCK_BYTES     = 16
MAX_DATA_BLOCKS = 15   # LENGTH is 8-bit and cnt_pt_blocks is 4-bit, so 16 blocks wrap to 0
MAX_DATA_BYTES  = MAX_DATA_BLOCKS * BLOCK_BYTES
# soc, socsw only (kit/soc_server, no FPGA parser): one GCM message may span several LOAD_PLAINTEXT
# packets of at most MAX_DATA_BYTES, joined in order, and is answered by as many CIPHERTEXT packets
MAX_LAN_BLOCKS  = 4096  # 64 KB, the most soc_server takes in one message

DEFAULT_BAUD_RATE = 12_000_000  # uart12m: 10 clocks per bit of the 120 MHz UART clock
BURST_MESSAGES    = 32         # Messages in flight: keeps both FIFOs of aes_gcm_engine from filling

# =============================================================================
# SoC Bulk Binary Framing (soc, socsw on TCP ports 5000/5001)
# Non-colliding magic 0xB0 coexists with legacy 0x01..0x07 packets on the same port:
#   Req : <BBBBHI (magic, flags[0=enc,1=dec], key_len[0/16/32], iv_len[12], aad_len, data_len)
#         + key + iv + (tag_ref[16] if dec) + aad + data
#   Resp: <BI (status[0=OK,1=VERIFY_FAIL,2=ERR_LEN], out_len)
#         + (tag[16] if status in (0,1)) + (out[out_len] if status == 0)
# =============================================================================
BULK_MAGIC       = 0xB0
BULK_OK          = 0
BULK_VERIFY_FAIL = 1
BULK_ERR_LEN     = 2
BULK_REQ_STRUCT  = struct.Struct("<BBBBHI")
BULK_RESP_STRUCT = struct.Struct("<BI")


# =============================================================================
# Packet Framing: [CMD] [LENGTH] [PAYLOAD ...]
# =============================================================================
def build_packet(cmd: int, payload: bytes = b"") -> bytes:
    length = len(payload)
    if length > 255:
        raise ValueError(f"Payload length ({length} B) exceeds maximum of 255 bytes")
    return bytes([cmd, length]) + payload


def parse_packets(stream: bytes) -> List[Tuple[int, bytes]]:
    """Splits a raw byte stream into (cmd, payload) pairs."""
    packets = []
    pos = 0
    while pos < len(stream):
        if pos + 2 > len(stream):
            raise ValueError(f"Truncated packet header at byte {pos}")
        cmd, length = stream[pos], stream[pos + 1]
        payload = stream[pos + 2:pos + 2 + length]
        if len(payload) < length:
            raise ValueError(f"Truncated payload at byte {pos}: expected {length} bytes, got {len(payload)}")
        packets.append((cmd, payload))
        pos += 2 + length
    return packets
