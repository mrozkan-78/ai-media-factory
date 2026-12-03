"""Özgün müzik ve ses efektleri (sentez — telif riski yok, model çağrısı yok).

  python scripts/sound_design.py sfx              -> assets/sfx/*.wav kütüphanesi
  python scripts/sound_design.py music <sn> <out> -> sinematik gerilim ambiyansı
Fonksiyonlar render_v2 tarafından da kullanılır.
"""
import sys
import wave
from pathlib import Path

import numpy as np

from common import ROOT

SR = 48000
RNG = np.random.default_rng(7)


def save(path: Path, x: np.ndarray) -> None:
    x = np.asarray(x, dtype=np.float32)
    if x.ndim == 1:
        x = np.stack([x, x], 1)
    peak = np.max(np.abs(x)) or 1
    x = x / max(peak, 1.0)
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((x * 32000).astype("<i2").tobytes())


def load(path: Path) -> np.ndarray:
    with wave.open(str(path)) as w:
        a = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32768
        return a.reshape(-1, w.getnchannels())


def t_(d):
    return np.arange(int(d * SR)) / SR


def lowpass(x, fc):
    """Tek kutuplu alçak geçiren (zamanla değişen fc destekli)."""
    fc = np.broadcast_to(np.asarray(fc, dtype=np.float64), x.shape)
    a = np.exp(-2 * np.pi * fc / SR)
    y = np.empty_like(x)
    acc = 0.0
    for i in range(len(x)):
        acc = (1 - a[i]) * x[i] + a[i] * acc
        y[i] = acc
    return y


def lp_fast(x, fc):
    """Sabit fc için FFT tabanlı yumuşak alçak geçiren."""
    X = np.fft.rfft(x, axis=0)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    h = 1 / np.sqrt(1 + (f / fc) ** 4)
    return np.fft.irfft(X * (h[:, None] if X.ndim == 2 else h), n=len(x), axis=0)


def bandpass(x, lo, hi):
    return lp_fast(x, hi) - lp_fast(x, lo)


def env(n, a, r, curve=3.0):
    t = np.arange(n) / SR
    e = np.minimum(1, t / max(a, 1e-4)) * np.exp(-curve * np.maximum(0, t - a) / max(r, 1e-4))
    return e


def reverb(x, sec=2.2, mix=0.3):
    n = int(sec * SR)
    ir = RNG.standard_normal((n, 2)) * np.exp(-6 * np.arange(n) / n)[:, None]
    ir = lp_fast(ir, 5000)
    if x.ndim == 1:
        x = np.stack([x, x], 1)
    L = len(x) + n
    nfft = 1 << (L - 1).bit_length()
    y = np.fft.irfft(np.fft.rfft(x, nfft, axis=0) * np.fft.rfft(ir, nfft, axis=0), nfft, axis=0)[:L]
    y /= np.max(np.abs(y)) + 1e-9
    out = np.zeros((L, 2))
    out[: len(x)] += x * (1 - mix)
    out += y * mix * np.max(np.abs(x))
    return out


# ---------------- efektler ----------------
def click(strength=1.0):
    n = int(0.06 * SR)
    noise = RNG.standard_normal(n) * env(n, 0.0005, 0.004, 4)
    t = np.arange(n) / SR
    ring = np.sin(2 * np.pi * 2300 * t) * np.exp(-t / 0.012) + 0.6 * np.sin(2 * np.pi * 3700 * t) * np.exp(-t / 0.008)
    body = np.sin(2 * np.pi * 420 * t) * np.exp(-t / 0.02)
    return strength * (0.5 * noise + 0.6 * ring + 0.5 * body)


def morse(pattern="-.-. .- .-. .-. .. -. --. - --- -.", unit=0.075):
    """Telgraf alıcısı (sounder): her işaret = basma tıkı + bırakma tıkı."""
    out = np.zeros(int(SR * (len(pattern) * unit * 3 + 0.5)))
    pos = 0.05
    for ch in pattern:
        if ch in ".-":
            d = unit if ch == "." else unit * 3
            for tt, s in ((pos, 1.0), (pos + d, 0.6)):
                c = click(s)
                i = int(tt * SR)
                out[i:i + len(c)] += c
            pos += d + unit
        else:
            pos += unit * 2
    return reverb(out[: int((pos + 0.3) * SR)], 0.6, 0.15)


def crackle(d=1.2, density=60):
    n = int(d * SR)
    x = np.zeros(n)
    for _ in range(int(density * d)):
        i = RNG.integers(0, n - 600)
        L = RNG.integers(40, 500)
        x[i:i + L] += RNG.standard_normal(L) * RNG.uniform(0.3, 1) * np.exp(-np.arange(L) / (L / 4))
    hum = 0.15 * np.sign(np.sin(2 * np.pi * 100 * np.arange(n) / SR))
    x = bandpass(x, 900, 9000) + lp_fast(hum, 600)
    return x * env(n, 0.02, d * 0.6, 2)


def whoosh(d=0.6):
    n = int(d * SR)
    t = np.arange(n) / SR
    e = np.sin(np.pi * t / d) ** 2
    noise = RNG.standard_normal(n)
    fc = 400 + 5000 * e
    x = lowpass(noise, fc) - lowpass(noise, fc * 0.25)
    return reverb(x * e, 0.8, 0.2)


def boom(d=2.5, f0=55):
    n = int(d * SR)
    t = np.arange(n) / SR
    f = f0 * np.exp(-t / 1.2) + 28
    s = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.9)
    thump = lp_fast(RNG.standard_normal(n), 300) * np.exp(-t / 0.08)
    return reverb(s + 0.8 * thump, 2.5, 0.35)


def impact(d=1.5):
    n = int(d * SR)
    t = np.arange(n) / SR
    s = boom(d, 70)[:n, 0]
    crack = bandpass(RNG.standard_normal(n), 800, 7000) * np.exp(-t / 0.05)
    return reverb(s + 0.7 * crack, 1.5, 0.3)


def ping(f=1318.5, d=2.0):
    n = int(d * SR)
    t = np.arange(n) / SR
    x = sum(a * np.sin(2 * np.pi * f * k * t) * np.exp(-t / (0.9 / k)) for k, a in ((1, 1), (2, .35), (3, .15), (4.2, .08)))
    return reverb(x * env(n, 0.003, d, 1), 2.5, 0.45)


def tick(d=2.5, start_bpm=90, end_bpm=260):
    n = int(d * SR)
    out = np.zeros(n)
    tt = 0.0
    while tt < d - 0.1:
        c = click(0.6)
        i = int(tt * SR)
        out[i:i + len(c)] += c[: n - i]
        bpm = start_bpm + (end_bpm - start_bpm) * (tt / d) ** 1.5
        tt += 60 / bpm
    return out


def power_down(d=1.8):
    n = int(d * SR)
    t = np.arange(n) / SR
    f = 120 * np.exp(-t * 1.6) + 20
    ph = 2 * np.pi * np.cumsum(f) / SR
    x = (np.sin(ph) + 0.5 * np.sin(2 * ph) + 0.3 * np.sign(np.sin(3 * ph))) * np.exp(-t / 0.8)
    return reverb(lp_fast(x, 2500), 1.5, 0.3)


def hum(d=2.0):
    n = int(d * SR)
    t = np.arange(n) / SR
    x = sum(np.sin(2 * np.pi * 100 * k * t) / k for k in range(1, 12))
    x *= 1 + 0.3 * np.sin(2 * np.pi * 7 * t)
    return lp_fast(x, 1800) * env(n, 0.3, d * 0.6, 1.5)


def wind(d=3.0):
    n = int(d * SR)
    t = np.arange(n) / SR
    x = lowpass(RNG.standard_normal(n), 300 + 250 * np.sin(2 * np.pi * 0.4 * t) ** 2)
    return x * env(n, 0.8, d, 1)


def riser(d=2.5):
    n = int(d * SR)
    t = np.arange(n) / SR
    f = 80 * 2 ** (3 * t / d)
    s = np.sin(2 * np.pi * np.cumsum(f) / SR)
    noise = lowpass(RNG.standard_normal(n), 300 + 6000 * (t / d) ** 2)
    e = (t / d) ** 2
    return reverb((0.6 * s + noise) * e, 1.2, 0.25)


def note(f=220.0, d=3.0):
    n = int(d * SR)
    t = np.arange(n) / SR
    x = sum(a * np.sin(2 * np.pi * f * k * t) * np.exp(-t * k * 0.9) for k, a in ((1, 1), (2, .5), (3, .25), (5, .1)))
    return reverb(x * env(n, 0.01, d, 1.2), 3.0, 0.5)


def pencil(d=1.2):
    n = int(d * SR)
    t = np.arange(n) / SR
    strokes = (np.sin(2 * np.pi * 3.5 * t) > 0.2).astype(float)
    return bandpass(RNG.standard_normal(n), 2500, 9000) * lp_fast(strokes, 30) * 0.6


# ---- yeni efektler (3.12.2026: ses çeşitliliği) ----
def typewriter(d=1.6, cps=11.0):
    """Daktilo: düzensiz tuş vuruşları + ara ara satır zili (quote_card ile)."""
    n = int(d * SR)
    out = np.zeros(n)
    tt = 0.03
    while tt < d - 0.08:
        c = click(RNG.uniform(0.5, 1.0))
        c = c * (1 + 0.6 * np.sin(2 * np.pi * RNG.uniform(900, 1600) * np.arange(len(c)) / SR))
        i = int(tt * SR)
        out[i:i + len(c)] += c[: n - i] * 0.7
        tt += RNG.uniform(0.6, 1.5) / cps
    return reverb(bandpass(out, 300, 9000), 0.4, 0.12)


def glitch(d=0.7):
    """Dijital bozulma: kesik kesik kare dalga + gürültü kırıntıları."""
    n = int(d * SR)
    t = np.arange(n) / SR
    x = np.zeros(n)
    pos = 0
    while pos < n:
        L = int(RNG.uniform(0.015, 0.07) * SR)
        f = RNG.choice([220, 330, 440, 880, 1760]) * RNG.uniform(0.9, 1.1)
        seg_ = np.sign(np.sin(2 * np.pi * f * t[:L])) if RNG.random() < 0.6 else RNG.standard_normal(L)
        x[pos:pos + L] = seg_[: n - pos] * (RNG.random() < 0.8)
        pos += L
    x = np.round(x * 6) / 6  # bit ezme
    return lp_fast(x, 7000) * env(n, 0.002, d * 0.7, 1.5) * 0.6


def heartbeat(d=2.4, bpm=68):
    """Kalp atışı (lub-dub): alçak sinüs darbeleri."""
    n = int(d * SR)
    out = np.zeros(n)
    beat = 60 / bpm
    for k in range(int(d / beat) + 1):
        for off, a in ((0.0, 1.0), (0.22, 0.7)):
            i = int((k * beat + off) * SR)
            if i >= n:
                continue
            L = int(0.25 * SR)
            tt = np.arange(L) / SR
            p = np.sin(2 * np.pi * (48 + 30 * np.exp(-tt / 0.03)) * tt) * np.exp(-tt / 0.07) * a
            out[i:i + L] += p[: n - i]
    return lp_fast(out, 180) * 1.4


def paper(d=0.8):
    """Kâğıt hışırtısı / sayfa çevirme."""
    n = int(d * SR)
    t = np.arange(n) / SR
    e = np.exp(-((t - d * 0.4) / (d * 0.18)) ** 2)
    x = bandpass(RNG.standard_normal(n), 1500, 11000) * e
    crinkle = (RNG.random(n) < 0.004) * RNG.standard_normal(n) * 3
    return (x + bandpass(crinkle, 2000, 9000) * e) * 0.6


def reveal(d=2.0, f=880.0):
    """Parıltılı açılış: yükselen arpej + ışıltı (ipucu/sonuç anı)."""
    n = int(d * SR)
    out = np.zeros(n)
    for k, m in enumerate((0, 4, 7, 12, 16)):
        i = int(k * 0.07 * SR)
        L = n - i
        tt = np.arange(L) / SR
        ff = f * 2 ** (m / 12) / 2
        out[i:] += np.sin(2 * np.pi * ff * tt) * np.exp(-tt / 0.6) * (0.5 + 0.1 * k)
    return reverb(out * env(n, 0.005, d, 1.2), 2.2, 0.5)


def sub_drop(d=2.0):
    """Bas düşüşü: aşağı süzülen derin sinüs (sahne değişimi / ağır bilgi)."""
    n = int(d * SR)
    t = np.arange(n) / SR
    f = 30 + 90 * np.exp(-t / 0.35)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.8) * 1.2


SFX = {"morse": morse, "crackle": crackle, "whoosh": whoosh, "boom": boom, "impact": impact, "ping": ping,
       "tick": tick, "power_down": power_down, "hum": hum, "wind": wind, "riser": riser, "note": note,
       "pencil": pencil, "typewriter": typewriter, "glitch": glitch, "heartbeat": heartbeat, "paper": paper,
       "reveal": reveal, "sub_drop": sub_drop}

# Video/kullanım başına parametre aralıkları: aynı efekt her seferinde farklı süre/perde/doku ile sentezlenir
_SCALE = [196.0, 220.0, 246.9, 261.6, 293.7, 329.6, 392.0]  # doğal minör/pentatonik perdeler
VARIANTS = {
    "whoosh": lambda r: {"d": r.uniform(0.4, 0.9)},
    "boom": lambda r: {"d": r.uniform(1.8, 3.0), "f0": r.uniform(42, 72)},
    "impact": lambda r: {"d": r.uniform(1.1, 1.9)},
    "ping": lambda r: {"f": float(r.choice(_SCALE)) * 4, "d": r.uniform(1.5, 2.6)},
    "tick": lambda r: {"d": r.uniform(1.8, 3.0), "start_bpm": r.uniform(70, 110), "end_bpm": r.uniform(180, 300)},
    "power_down": lambda r: {"d": r.uniform(1.3, 2.2)},
    "hum": lambda r: {"d": r.uniform(1.5, 2.6)},
    "wind": lambda r: {"d": r.uniform(2.2, 3.6)},
    "riser": lambda r: {"d": r.uniform(1.6, 3.0)},
    "note": lambda r: {"f": float(r.choice(_SCALE)), "d": r.uniform(2.2, 3.4)},
    "pencil": lambda r: {"d": r.uniform(0.8, 1.5)},
    "crackle": lambda r: {"d": r.uniform(0.8, 1.6), "density": r.uniform(35, 90)},
    "typewriter": lambda r: {"d": r.uniform(1.2, 2.2), "cps": r.uniform(8, 14)},
    "glitch": lambda r: {"d": r.uniform(0.4, 0.9)},
    "heartbeat": lambda r: {"d": r.uniform(1.8, 3.0), "bpm": r.uniform(58, 84)},
    "paper": lambda r: {"d": r.uniform(0.5, 1.0)},
    "reveal": lambda r: {"d": r.uniform(1.6, 2.4), "f": float(r.choice(_SCALE)) * 4},
    "sub_drop": lambda r: {"d": r.uniform(1.4, 2.4)},
}


def sfx_variant(name: str, seed: int, cache_dir: Path) -> np.ndarray:
    """Efektin bu videoya özgü varyantı (deterministik: aynı seed → aynı ses, yeniden render tutarlı).
    Parametreler VARIANTS aralığından; ek olarak hafif perde/hız kayması (±%7). Kütüphane dosyası değişmez."""
    global RNG
    f = cache_dir / f"{name}_{seed}.wav"
    if f.exists():
        return load(f)
    old = RNG
    RNG = np.random.default_rng(seed)
    try:
        kw = VARIANTS.get(name, lambda r: {})(RNG)
        x = SFX[name](**kw)
        x = np.asarray(x, dtype=np.float64)
        if x.ndim == 1:
            x = np.stack([x, x], 1)
        rate = RNG.uniform(0.93, 1.07)
        idx = np.arange(0, len(x) - 1, rate)
        x = np.stack([np.interp(idx, np.arange(len(x)), x[:, c]) for c in range(2)], 1)
    finally:
        RNG = old
    save(f, x)
    return load(f)


def build_sfx_library():
    """Kütüphanede eksik efektleri yazar (var olan dosyalara dokunmaz — eski videolar aynı kalır)."""
    d = ROOT / "assets" / "sfx"
    for name, fn in SFX.items():
        if not (d / f"{name}.wav").exists():
            save(d / f"{name}.wav", fn())
    (d / "LICENSE.txt").write_text("Tüm efektler scripts/sound_design.py ile sentezlendi. Özgün, telifsiz.\n", encoding="utf-8")


# ---------------- müzik ----------------
# Müzik ruh hâlleri (stil paketleri seçer): akor dizisi (MIDI), tempo, katman seviyeleri, pad parlaklığı
MOODS = {
    "gerilim": {"chords": [[38, 45, 50, 53, 57], [34, 41, 46, 50, 53], [41, 48, 53, 57, 60], [36, 43, 48, 52, 55]],
                "bpm": 64, "pulse": 0.35, "shimmer": 0.05, "lp": 900},
    # La minör, i–iv–VI–V: daha yavaş, karanlık, seyrek nabız
    "gizem": {"chords": [[45, 52, 57, 60, 64], [38, 45, 50, 53, 57], [41, 48, 53, 57, 60], [40, 47, 52, 56, 59]],
              "bpm": 54, "pulse": 0.22, "shimmer": 0.08, "lp": 700},
    # Do minör, i–VII–VI–VII: daha hızlı, güçlü nabız, parlak pad
    "epik": {"chords": [[36, 43, 48, 51, 55], [34, 41, 46, 50, 53], [32, 39, 44, 48, 51], [34, 41, 46, 50, 53]],
             "bpm": 76, "pulse": 0.5, "shimmer": 0.04, "lp": 1400},
    # Mi minör, i–III–VII–iv: yumuşak, belgesel/arşiv havası, nabız çok hafif
    "arsiv": {"chords": [[40, 47, 52, 55, 59], [43, 50, 55, 59, 62], [38, 45, 50, 54, 57], [45, 52, 57, 60, 64]],
              "bpm": 58, "pulse": 0.12, "shimmer": 0.07, "lp": 1100},
}


def music(duration: float, out: Path, bpm=None, seed=3, mood="gerilim"):
    """Akor dizisi + yumuşak pad + nabız gibi alt bas + üst parıltı. mood: MOODS anahtarı."""
    M = MOODS.get(mood, MOODS["gerilim"])
    bpm = bpm or M["bpm"]
    rng = np.random.default_rng(seed)
    n = int(duration * SR)
    t = np.arange(n) / SR
    chords = M["chords"]
    if seed != 3:  # video başına varyasyon (3 = eski sabit tohum, geriye uyum): akor sırası döner, tempo ±%8
        r = int(rng.integers(0, 4))
        chords = chords[r:] + chords[:r]
        bpm = bpm * float(rng.uniform(0.92, 1.08))
    bar = 4 * 60 / bpm * 2  # akor başı 2 ölçü
    pad = np.zeros((n, 2))
    for ci in range(int(duration / bar) + 2):
        notes = chords[ci % 4]
        s0 = int(ci * bar * SR)
        L = int((bar + 2.5) * SR)
        if s0 >= n:
            break
        seg = np.zeros((L, 2))
        tt = np.arange(L) / SR
        for m in notes:
            f = 440 * 2 ** ((m - 69) / 12)
            for det, ch in ((-0.12, 0), (0.12, 1)):
                ff = f * 2 ** (det / 12)
                ph = 2 * np.pi * ff * tt + rng.uniform(0, 6.28)
                saw = sum(np.sin(k * ph) / k for k in range(1, 7))
                seg[:, ch] += saw
        e = np.minimum(1, tt / 2.0) * np.minimum(1, np.maximum(0, (bar + 2.5 - tt) / 2.5))
        seg *= e[:, None]
        e_ = min(L, n - s0)
        pad[s0:s0 + e_] += seg[:e_]
    pad = lp_fast(pad, M["lp"]) * 0.12
    # alt bas nabzı (kalp atışı)
    pulse = np.zeros(n)
    beat = 60 / bpm
    for k in range(int(duration / beat)):
        i = int(k * beat * SR)
        L = int(0.5 * SR)
        tt = np.arange(L) / SR
        root = 440 * 2 ** ((chords[int(k * beat / bar) % 4][0] - 12 - 69) / 12)
        p = np.sin(2 * np.pi * root * tt) * np.exp(-tt / 0.18) * (1.0 if k % 2 == 0 else 0.55)
        pulse[i:i + L] += p[: n - i]
    # üst parıltı
    sh = np.zeros(n)
    for k in range(int(duration / (beat * 2))):
        i = int(k * beat * 2 * SR + rng.uniform(0, beat) * SR)
        if i >= n:
            break
        m = rng.choice(chords[int(k * beat * 2 / bar) % 4]) + 24
        f = 440 * 2 ** ((m - 69) / 12)
        L = int(1.6 * SR)
        tt = np.arange(L) / SR
        sh[i:i + L] += (np.sin(2 * np.pi * f * tt) * np.exp(-tt / 0.5) * M["shimmer"])[: n - i]
    mix = pad + M["pulse"] * np.stack([pulse, pulse], 1) + reverb(sh, 3.0, 0.6)[:n]
    fade = np.minimum(1, t / 1.5) * np.minimum(1, (duration - t) / 2.0)
    save(out, mix * fade[:, None])


if __name__ == "__main__":
    if sys.argv[1] == "sfx":
        build_sfx_library()
        print("sfx ok")
    else:
        music(float(sys.argv[2]), Path(sys.argv[3]))
        print("music ok")
