"""Tonlamayı canlandırma (neşeli anlatım): perde (F0) salınımını genişlet, hafif tizleştir, tempo artır.

pyworld (MIT) + WORLD vokoder (M. Morise, BSD türü lisans). Deterministik DSP; model yok.
  expand : F0'ın medyandan sapmasını çarpar (1.0 = değişmez; 1.3 = %30 daha hareketli tonlama)
  shift  : yarım ton cinsinden genel perde kayması (+0.5 = biraz daha parlak)
  tempo  : 1.05 = %5 daha hızlı (perdeyi değiştirmeden, WORLD zaman ekseni yeniden örnekleme)
"""
from __future__ import annotations

import numpy as np


def liven(y: np.ndarray, sr: int, expand: float = 1.3, shift: float = 0.5, tempo: float = 1.0) -> np.ndarray:
    import pyworld as pw

    x = y.astype(np.float64)
    period = 5.0
    f0, t = pw.dio(x, sr, f0_floor=60, f0_ceil=450, frame_period=period)
    f0 = pw.stonemask(x, f0, t, sr)
    sp = pw.cheaptrick(x, f0, t, sr)
    ap = pw.d4c(x, f0, t, sr)
    voiced = f0 > 0
    if voiced.sum() > 10:
        lf = np.log2(f0[voiced])
        med = np.median(lf)
        lf = med + (lf - med) * expand + shift / 12.0
        f0 = f0.copy()
        f0[voiced] = 2 ** lf
    if tempo != 1.0:
        n = len(f0)
        m = max(2, int(round(n / tempo)))
        idx = np.linspace(0, n - 1, m)
        i0 = np.floor(idx).astype(int)
        i1 = np.minimum(i0 + 1, n - 1)
        w = (idx - i0)[:, None]
        sp = sp[i0] * (1 - w) + sp[i1] * w
        ap = ap[i0] * (1 - w) + ap[i1] * w
        f0n = np.where((f0[i0] > 0) & (f0[i1] > 0), f0[i0] * (1 - w[:, 0]) + f0[i1] * w[:, 0], 0.0)
        f0 = f0n
    out = pw.synthesize(np.ascontiguousarray(f0), np.ascontiguousarray(sp), np.ascontiguousarray(ap), sr, period)
    peak = np.max(np.abs(out)) + 1e-9
    if peak > 0.99:
        out = out / peak * 0.99
    return out.astype(np.float32)


if __name__ == "__main__":
    import sys

    import soundfile as sf

    y, sr = sf.read(sys.argv[1], dtype="float32")
    z = liven(y, sr, *(float(v) for v in sys.argv[3:6]))
    sf.write(sys.argv[2], z, sr, subtype="PCM_16")
