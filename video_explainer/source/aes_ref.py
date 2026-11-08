"""Tiny AES helpers so the on-screen state values are real, not invented."""


def _xt(a):
    a <<= 1
    return (a ^ 0x1B) & 0xFF if a & 0x100 else a


def _mul(a, b):
    r = 0
    while b:
        if b & 1:
            r ^= a
        a = _xt(a)
        b >>= 1
    return r


def _inv(a):
    if a == 0:
        return 0
    for b in range(1, 256):
        if _mul(a, b) == 1:
            return b


def _affine(b):
    r = 0x63
    for i in range(8):
        bit = ((b >> i) ^ (b >> ((i + 4) % 8)) ^ (b >> ((i + 5) % 8)) ^ (b >> ((i + 6) % 8)) ^ (b >> ((i + 7) % 8))) & 1
        r ^= bit << i
    return r


SBOX = [_affine(_inv(x)) for x in range(256)]
assert SBOX[0x00] == 0x63 and SBOX[0x53] == 0xED


def state_from(hexstr):
    b = bytes.fromhex(hexstr)
    return [[b[c * 4 + r] for c in range(4)] for r in range(4)]  # [row][col], column-major input


def sub_bytes(s):
    return [[SBOX[v] for v in row] for row in s]


def shift_rows(s):
    return [s[r][r:] + s[r][:r] for r in range(4)]


def mix_columns(s):
    out = [[0] * 4 for _ in range(4)]
    for c in range(4):
        a = [s[r][c] for r in range(4)]
        out[0][c] = _mul(a[0], 2) ^ _mul(a[1], 3) ^ a[2] ^ a[3]
        out[1][c] = a[0] ^ _mul(a[1], 2) ^ _mul(a[2], 3) ^ a[3]
        out[2][c] = a[0] ^ a[1] ^ _mul(a[2], 2) ^ _mul(a[3], 3)
        out[3][c] = _mul(a[0], 3) ^ a[1] ^ a[2] ^ _mul(a[3], 2)
    return out


def add_key(s, k):
    return [[s[r][c] ^ k[r][c] for c in range(4)] for r in range(4)]
