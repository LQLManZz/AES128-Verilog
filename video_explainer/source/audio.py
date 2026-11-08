"""Synthesised ambient music + restrained UI sounds, timed from the scene layout."""
import numpy as np
import soundfile as sf

import framework as fw
import scenes_a, scenes_b, scenes_c  # noqa: F401

SR = 44100
TOTAL = fw.layout()
N = int((TOTAL + 0.2) * SR)
rng = np.random.default_rng(7)


def midi(n):
    return 440.0 * 2 ** ((n - 69) / 12)


def lowpass(x, cutoff):
    a = np.exp(-2 * np.pi * cutoff / SR)
    y = np.empty_like(x)
    acc = 0.0
    # vectorised one-pole via scipy-free cumulative trick is awkward; do it in blocks
    for i in range(len(x)):
        acc = (1 - a) * x[i] + a * acc
        y[i] = acc
    return y


def lp_fast(x, cutoff):
    """One-pole low-pass using lfilter if scipy exists, else FFT brickwall-ish smoothing."""
    try:
        from scipy.signal import lfilter
        a = np.exp(-2 * np.pi * cutoff / SR)
        return lfilter([1 - a], [1, -a], x)
    except ImportError:
        X = np.fft.rfft(x)
        f = np.fft.rfftfreq(len(x), 1 / SR)
        X *= 1 / np.sqrt(1 + (f / cutoff) ** 2)
        return np.fft.irfft(X, len(x))


# ------------------------------------------------------------------ music
BPM = 84
beat = 60 / BPM
bar = 4 * beat
chord_len = 2 * bar
# Am9 - Fmaj7 - C(add9) - G6   (MIDI notes)
CHORDS = [[45, 57, 60, 64, 67, 71], [41, 57, 60, 64, 65, 69], [48, 55, 60, 62, 64, 67], [43, 55, 59, 62, 64, 67]]

t = np.arange(N) / SR
pad = np.zeros(N)
bass = np.zeros(N)
nchords = int(TOTAL / chord_len) + 2
for k in range(nchords):
    ch = CHORDS[k % 4]
    s0 = k * chord_len
    i0, i1 = int(max(0, s0 - 1.0) * SR), min(N, int((s0 + chord_len + 1.5) * SR))
    if i0 >= N:
        break
    tt = t[i0:i1] - s0
    env = np.clip((tt + 1.0) / 2.0, 0, 1) * np.clip((chord_len + 1.5 - tt) / 2.0, 0, 1)
    env = env ** 1.5
    for n in ch[1:]:
        f = midi(n)
        for det in (-0.12, 0.12):
            ph = rng.uniform(0, 2 * np.pi)
            pad[i0:i1] += env * 0.5 * np.sin(2 * np.pi * f * (1 + det / 100) * tt + ph)
            pad[i0:i1] += env * 0.12 * np.sin(2 * np.pi * 2 * f * (1 + det / 100) * tt + ph)
    fb = midi(ch[0] - 12 + 12)
    bass[i0:i1] += env * 0.9 * np.sin(2 * np.pi * fb * tt)
pad = lp_fast(pad, 1400)
# slow tremolo for movement
pad *= 0.85 + 0.15 * np.sin(2 * np.pi * t / (bar * 2))

# arpeggio plucks on 8th notes, sparse
arp = np.zeros(N)
step = beat / 2
pattern = [2, 4, 3, 5, 2, 4, 5, 3]
nsteps = int(TOTAL / step)
plen = int(0.9 * SR)
pt = np.arange(plen) / SR
for s in range(nsteps):
    if rng.random() < 0.18:
        continue
    k = int(s * step / chord_len)
    ch = CHORDS[k % 4]
    n = ch[pattern[s % 8] % len(ch)] + 12
    f = midi(n)
    i0 = int(s * step * SR)
    if i0 + plen >= N:
        break
    vel = 0.55 + 0.45 * rng.random()
    tone = (np.sin(2 * np.pi * f * pt) + 0.25 * np.sin(2 * np.pi * 2 * f * pt)) * np.exp(-pt * 5.5) * vel
    arp[i0:i0 + plen] += tone
arp = lp_fast(arp, 2600)

music = 0.55 * pad / (np.abs(pad).max() + 1e-9) + 0.30 * bass / (np.abs(bass).max() + 1e-9) \
    + 0.22 * arp / (np.abs(arp).max() + 1e-9)
# fade in/out
fade = np.clip(t / 3.0, 0, 1) * np.clip((TOTAL - t) / 4.0, 0, 1)
music *= fade
music *= 10 ** (-23 / 20) / (np.sqrt(np.mean(music ** 2)) + 1e-9)  # ~ -23 dBFS RMS

# ------------------------------------------------------------------ sfx
sfx_l = np.zeros(N)
sfx_r = np.zeros(N)


def add(sig, at, gain, pan=0.0):
    i0 = int(at * SR)
    if i0 < 0 or i0 >= N:
        return
    sig = sig[:N - i0] * gain
    sfx_l[i0:i0 + len(sig)] += sig * (1 - pan) / 2 * 2 ** 0.5
    sfx_r[i0:i0 + len(sig)] += sig * (1 + pan) / 2 * 2 ** 0.5


def tick():
    d = 0.06
    tt = np.arange(int(d * SR)) / SR
    f = 1900 - 700 * tt / d
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-tt * 70)


def whoosh():
    d = 0.7
    n = int(d * SR)
    tt = np.arange(n) / SR
    noise = rng.standard_normal(n)
    # sweep a band by mixing two low-passes
    out = np.zeros(n)
    blocks = 14
    for b in range(blocks):
        a, z = b * n // blocks, (b + 1) * n // blocks
        fc = 300 + 2600 * np.sin(np.pi * (b + 0.5) / blocks)
        seg = lp_fast(noise[a:z], fc) - lp_fast(noise[a:z], fc * 0.35)
        out[a:z] = seg
    env = np.sin(np.pi * tt / d) ** 2
    return out * env


def chime():
    d = 2.5
    tt = np.arange(int(d * SR)) / SR
    s = sum(np.sin(2 * np.pi * midi(n) * tt) * a for n, a in ((81, 1.0), (88, 0.5), (93, 0.3)))
    return s * np.exp(-tt * 2.2)


W = whoosh()
W /= np.abs(W).max()
T = tick()
for i, sc in enumerate(fw.SCENES):
    if i:
        add(W, sc.start - 0.25, 10 ** (-24 / 20), pan=0.0)
    for k, b in enumerate(sc.B[:-1]):
        add(T, sc.start + b + 0.08, 10 ** (-30 / 20), pan=(-0.2 if k % 2 else 0.2))
C = chime()
C /= np.abs(C).max()
add(C, 0.5, 10 ** (-20 / 20))
add(C, fw.SCENES[-1].start + 1.0, 10 ** (-22 / 20))

L = music + sfx_l
R = music + sfx_r
peak = max(np.abs(L).max(), np.abs(R).max())
if peak > 0.89:
    L, R = L * 0.89 / peak, R * 0.89 / peak
sf.write("/home/claude/video/out/audio.wav", np.stack([L, R], 1).astype(np.float32), SR)
print("audio", round(TOTAL, 2), "s  peak", round(20 * np.log10(peak), 1), "dBFS")
