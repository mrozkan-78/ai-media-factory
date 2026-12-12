"""Kullanıcının sesiyle Türkçe seslendirme (Chatterbox Multilingual V3, MIT, yerel GPU).

Ayrı venv'de çalışır (C:/Users/Bayram/kanal_ses/venv): torch 2.11+cu128, chatterbox-tts --no-deps.
Kullanım:
  python voice_clone.py --ref ref.wav --out-dir DIR --text "Cümle bir. Cümle iki." [--seed 7] [--exag 0.5] [--cfg 0.5]
  python voice_clone.py --ref ref.wav --out-dir DIR --lines lines.json      # ["cümle", ...]

Çıktı: DIR/NN.wav (cümle başına, baş/son sessizlik kırpılmış), DIR/voice.json:
  {"lines": [{"text", "file", "dur", "words": [{"text", "t", "d"}]}], "similarity": [...]}
Kelime zamanları TAHMİNDİR: cümle süresi kelimelere Türkçe hece (ünlü) sayısıyla dağıtılır.
Chatterbox her çıktıya duyulmaz PerTh filigranı gömer (YZ üretimi işareti).
Referans ses ve çıktılar kişisel veridir: git'e/OneDrive'a konmaz.
"""
from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path

os.environ.setdefault("HF_HOME", "C:/Users/Bayram/kanal_ses/hf")
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
os.environ.setdefault("HF_HUB_OFFLINE", "1")   # model indirildikten sonra ağ yok

import numpy as np
import torch
import soundfile as sf

VOWELS = set("aeıioöuüAEIİOÖUÜâîûÂÎÛ")


def syllables(word: str) -> int:
    n = sum(ch in VOWELS for ch in word)
    if n == 0:  # kısaltma/sayı: harf sayısına göre kaba tahmin
        n = max(1, len(re.sub(r"\W", "", word)) // 2)
    return n


def split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?…])\s+", text.strip())
    return [p for p in parts if p]


def trim(wav: np.ndarray, sr: int, thr_db: float = -42.0, pad: float = 0.04) -> np.ndarray:
    frame = int(sr * 0.01)
    if len(wav) < frame * 3:
        return wav
    e = np.array([np.sqrt(np.mean(wav[i:i + frame] ** 2) + 1e-12) for i in range(0, len(wav) - frame, frame)])
    db = 20 * np.log10(e / (np.max(e) + 1e-12))
    on = np.where(db > thr_db)[0]
    if len(on) == 0:
        return wav
    a = max(0, on[0] * frame - int(pad * sr))
    b = min(len(wav), (on[-1] + 1) * frame + int(pad * sr))
    return wav[a:b]


def word_times(text: str, dur: float) -> list[dict]:
    words = text.split()
    w = [syllables(x) + (0.6 if re.search(r"[,;:]$", x) else 0) for x in words]
    total = sum(w)
    t, out = 0.0, []
    for word, k in zip(words, w):
        d = dur * k / total
        out.append({"text": word, "t": round(t, 3), "d": round(d, 3)})
        t += d
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--text")
    ap.add_argument("--lines")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--exag", type=float, default=0.5)
    ap.add_argument("--cfg", type=float, default=0.5)
    ap.add_argument("--temp", type=float, default=0.8)
    a = ap.parse_args()

    lines = json.loads(Path(a.lines).read_text(encoding="utf-8")) if a.lines else split_sentences(a.text)
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)

    from chatterbox.mtl_tts import ChatterboxMultilingualTTS

    dev = "cuda" if torch.cuda.is_available() else "cpu"
    model = ChatterboxMultilingualTTS.from_pretrained(device=dev, t3_model="v3")
    sr = model.sr
    model.prepare_conditionals(a.ref, exaggeration=a.exag)

    res = []
    for i, line in enumerate(lines):
        torch.manual_seed(a.seed + i)
        wav = model.generate(line, language_id="tr", exaggeration=a.exag, cfg_weight=a.cfg, temperature=a.temp)
        x = trim(wav.squeeze(0).cpu().numpy(), sr)
        f = out / f"{i:02d}.wav"
        sf.write(str(f), x, sr, subtype="PCM_16")
        dur = len(x) / sr
        res.append({"text": line, "file": f.name, "dur": round(dur, 3), "words": word_times(line, dur)})
        print(f"{i:02d} {dur:5.2f}s {line[:60]}")

    # konuşmacı benzerliği (Chatterbox'un kendi ses kodlayıcısı; 1.0 = aynı)
    sim = []
    try:
        import librosa
        from chatterbox.models.voice_encoder import VoiceEncoder

        ve = model.ve
        ref16 = librosa.load(a.ref, sr=16000)[0]
        r = ve.embeds_from_wavs([ref16], sample_rate=16000)
        r = r / np.linalg.norm(r, axis=-1, keepdims=True)
        for item in res:
            y = librosa.load(str(out / item["file"]), sr=16000)[0]
            e = ve.embeds_from_wavs([y], sample_rate=16000)
            e = e / np.linalg.norm(e, axis=-1, keepdims=True)
            sim.append(round(float((r * e).sum()), 3))
    except Exception as ex:  # ölçüm başarısızsa gizleme
        sim = [f"olcum_hatasi: {ex}"]
    json.dump({"ref": Path(a.ref).name, "seed": a.seed, "exag": a.exag, "cfg": a.cfg, "lines": res, "similarity": sim},
              open(out / "voice.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("benzerlik:", sim)


if __name__ == "__main__":
    main()
