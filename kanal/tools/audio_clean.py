"""Seslendirmeden nefes/boşluk temizliği (yalnızca numpy).

Kural: tepe seviyesine göre -20 dB altında kalan, en az MIN_GAP sn süren bölge "konuşma dışı"dır
(nefes, ağız sesi, sessizlik). Baştaki/sondaki bölge atılır; aradaki bölge sessizliğe çevrilip
en fazla max_pause sn'ye kısaltılır. Kısa sessiz ünsüzler (s, ş, f) MIN_GAP'ten kısa olduğu için korunur.
Geçişlerde 8 ms yumuşatma uygulanır (tık sesi olmasın).
"""
from __future__ import annotations

import numpy as np

FRAME = 0.01      # 10 ms
REL_DB = -20.0    # tepeye göre eşik
MIN_GAP = 0.15    # bu süreden kısa düşük enerji = ünsüz/geçiş, dokunulmaz
FADE = 0.008


def _frames_db(y: np.ndarray, sr: int) -> tuple[np.ndarray, int]:
    hop = int(sr * FRAME)
    n = max(1, len(y) // hop)
    rms = np.array([np.sqrt(np.mean(y[i * hop:(i + 1) * hop] ** 2) + 1e-12) for i in range(n)])
    # tepe: en yüksek %2'lik dilim (tek patlama eşiği bozmasın)
    peak = np.percentile(rms, 98) + 1e-12
    return 20 * np.log10(rms / peak), hop


def gaps(y: np.ndarray, sr: int) -> list[tuple[int, int]]:
    """Konuşma dışı bölgeler (örnek indeksleri)."""
    db, hop = _frames_db(y, sr)
    low = db < REL_DB
    out, i = [], 0
    min_f = int(MIN_GAP / FRAME)
    while i < len(low):
        if low[i]:
            j = i
            while j < len(low) and low[j]:
                j += 1
            if j - i >= min_f or i == 0 or j == len(low):
                out.append((i * hop, min(len(y), j * hop)))
            i = j
        else:
            i += 1
    return out


def _fade(seg: np.ndarray, sr: int) -> np.ndarray:
    k = min(len(seg) // 2, int(sr * FADE))
    if k > 0:
        seg = seg.copy()
        seg[:k] *= np.linspace(0, 1, k)
        seg[-k:] *= np.linspace(1, 0, k)
    return seg


def remove_breaths(y: np.ndarray, sr: int, max_pause: float = 0.2, edge_pad: float = 0.03) -> tuple[np.ndarray, dict]:
    g = gaps(y, sr)
    if not g:
        return y, {"removed_s": 0.0, "gaps": 0}
    pieces, cur, removed = [], 0, 0.0
    for a, b in g:
        speech = y[cur:a]
        if len(speech):
            pieces.append(_fade(speech, sr))
        is_edge = a == 0 or b >= len(y)
        keep = int(sr * (edge_pad if is_edge else min(max_pause, (b - a) / sr)))
        pieces.append(np.zeros(keep, dtype=y.dtype))
        removed += (b - a - keep) / sr
        cur = b
    if cur < len(y):
        pieces.append(_fade(y[cur:], sr))
    out = np.concatenate(pieces) if pieces else y
    return out, {"removed_s": round(removed, 3), "gaps": len(g)}


def breath_report(y: np.ndarray, sr: int, min_len: float = 0.2) -> list[tuple[float, float]]:
    """QC: kalan nefes adayları (≥min_len sn, -20..-45 dB arası, sessiz olmayan bölgeler)."""
    db, hop = _frames_db(y, sr)
    out = []
    for a, b in gaps(y, sr):
        fa, fb = a // hop, b // hop
        seg = db[fa:fb]
        noisy = int(np.sum((seg > -45) & (seg < REL_DB)))   # gerçek sessizlik (-45 altı) nefes sayılmaz
        if noisy * FRAME >= min_len:
            out.append((round(a / sr, 2), round(b / sr, 2)))
    return out


if __name__ == "__main__":
    import sys

    import soundfile as sf

    y, sr = sf.read(sys.argv[1], dtype="float32")
    if y.ndim > 1:
        y = y.mean(axis=1)
    z, rep = remove_breaths(y, sr, max_pause=float(sys.argv[3]) if len(sys.argv) > 3 else 0.2)
    sf.write(sys.argv[2], z, sr, subtype="PCM_16")
    print(rep, "kalan nefes adayi:", breath_report(z, sr))
