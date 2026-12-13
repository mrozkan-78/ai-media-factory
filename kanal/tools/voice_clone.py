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

import sys

import numpy as np
import soundfile as sf
import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audio_clean  # noqa: E402
import lexicon  # noqa: E402

VOWELS = set("aeıioöuüAEIİOÖUÜâîûÂÎÛ")


def syllables(word: str) -> int:
    n = sum(ch in VOWELS for ch in word)
    if n == 0:  # kısaltma/sayı: harf sayısına göre kaba tahmin
        n = max(1, len(re.sub(r"\W", "", word)) // 2)
    return n


def slow_to_rate(x: np.ndarray, sr: int, spoken: str, rate: float) -> np.ndarray:
    """Cümle hece/sn hedeften hızlıysa FFmpeg rubberband (perde+formant korunur) ile yavaşlatır. Hızlandırmaz."""
    import subprocess
    import tempfile

    cur = sum(syllables(w) for w in spoken.split()) / (len(x) / sr)
    tempo = rate / cur
    if tempo >= 0.98:
        return x
    tempo = max(tempo, 0.75)
    with tempfile.TemporaryDirectory() as d:
        i, o = Path(d) / "i.wav", Path(d) / "o.wav"
        sf.write(str(i), x, sr, subtype="FLOAT")
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(i), "-af",
                        f"rubberband=tempo={tempo:.4f}:pitchq=quality:formant=preserved:transients=smooth",
                        str(o)], check=True)
        y, _ = sf.read(str(o), dtype="float32")
    return y


def split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?…])\s+", text.strip())
    return [p for p in parts if p]


def word_times(text: str, dur: float, spoken: str | None = None) -> list[dict]:
    """Ekran kelimeleri (text) + süre dağıtımı seslendirilen yazımdan (spoken; aynı kelime sayısı)."""
    words = text.split()
    sp = (spoken or text).split()
    if len(sp) != len(words):
        sp = words
    w = [syllables(x) + (0.6 if re.search(r"[,;:]$", x) else 0) for x in sp]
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
    ap.add_argument("--lexicon", default=None, help="telaffuz sözlüğü (varsayılan config/telaffuz.yaml)")
    ap.add_argument("--max-pause", type=float, default=0.2, help="cümle içi en uzun duraklama (nefes temizliği)")
    ap.add_argument("--clean-ref", action="store_true", help="referanstaki nefesleri önce temizle")
    ap.add_argument("--liven", default=None, help="neşeli tonlama: 'expand,shift,tempo' ör. 1.35,0.6,1.05 (prosody.py)")
    ap.add_argument("--rate", type=float, default=None,
                    help="hedef konuşma hızı (hece/sn, ör. 4.3); daha hızlı cümleler Rubber Band ile perde korunarak yavaşlatılır")
    ap.add_argument("--names", default=None, help="çıktı dosya adları JSON listesi (lines ile aynı uzunlukta)")
    a = ap.parse_args()

    lines = json.loads(Path(a.lines).read_text(encoding="utf-8")) if a.lines else split_sentences(a.text)
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)

    from chatterbox.mtl_tts import ChatterboxMultilingualTTS

    dev = "cuda" if torch.cuda.is_available() else "cpu"
    model = ChatterboxMultilingualTTS.from_pretrained(device=dev, t3_model="v3")
    sr = model.sr
    lex = lexicon.load(a.lexicon)
    names = json.loads(Path(a.names).read_text(encoding="utf-8")) if a.names else None
    ref = a.ref
    if a.clean_ref:
        y, rsr = sf.read(ref, dtype="float32")
        y = y.mean(axis=1) if y.ndim > 1 else y
        y, _ = audio_clean.remove_breaths(y, rsr, max_pause=0.25)
        ref = str(out / "_ref_temiz.wav")
        sf.write(ref, y, rsr, subtype="PCM_16")
    model.prepare_conditionals(ref, exaggeration=a.exag)

    res = []
    for i, line in enumerate(lines):
        torch.manual_seed(a.seed + i)
        spoken = lexicon.apply(line, lex)
        wav = model.generate(spoken, language_id="tr", exaggeration=a.exag, cfg_weight=a.cfg, temperature=a.temp)
        x, crep = audio_clean.remove_breaths(wav.squeeze(0).cpu().numpy(), sr, max_pause=a.max_pause)
        if a.liven:
            import prosody
            ex, sh, tp = (float(v) for v in a.liven.split(","))
            x = prosody.liven(x, sr, ex, sh, tp)
        if a.rate:
            x = slow_to_rate(x, sr, spoken, a.rate)
        left = audio_clean.breath_report(x, sr)
        f = out / (names[i] if names else f"{i:02d}.wav")
        sf.write(str(f), x, sr, subtype="PCM_16")
        dur = len(x) / sr
        res.append({"text": line, "spoken": spoken, "file": f.name, "dur": round(dur, 3),
                    "breath_removed_s": crep["removed_s"], "breath_left": left,
                    "words": word_times(line, dur, spoken)})
        print(f"{i:02d} {dur:5.2f}s nefes-{crep['removed_s']}s kalan={left} {spoken[:60]}")

    # konuşmacı benzerliği (Chatterbox'un kendi ses kodlayıcısı; 1.0 = aynı)
    sim = []
    try:
        import librosa
        from chatterbox.models.voice_encoder import VoiceEncoder

        ve = model.ve
        ref16 = librosa.load(a.ref, sr=16000)[0]   # benzerlik her zaman ORİJİNAL referansa göre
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
