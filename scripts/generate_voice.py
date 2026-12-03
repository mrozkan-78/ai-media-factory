"""Senaryodaki her bölüm için Türkçe seslendirme + kelime zamanlaması üretir.

Çıktı: <proje>/audio/voice.wav ve <proje>/timeline.json
Motor: settings.voice.engine = edge (Microsoft nöral ses, internet gerekir) | piper (tamamen yerel)
"""
import asyncio
import re
import subprocess
import sys
import wave
from pathlib import Path

from common import ROOT, duration, get_logger, load_script, load_settings, run, save_json

S = load_settings()
log = get_logger("voice")
SR = 44100


VOICE = None  # stil paketinin sesi (main içinde atanır): {voice, rate, pitch}


async def _edge(text: str, out: Path) -> list:
    import edge_tts
    v = VOICE or {"voice": S["voice"]["edge_voice"], "rate": S["voice"]["edge_rate"], "pitch": "+0Hz"}
    com = edge_tts.Communicate(text, v["voice"], rate=v["rate"], pitch=v.get("pitch", "+0Hz"), boundary="WordBoundary")
    words = []
    with open(out, "wb") as f:
        async for ch in com.stream():
            if ch["type"] == "audio":
                f.write(ch["data"])
            elif ch["type"] == "WordBoundary":
                words.append({"w": ch["text"], "s": ch["offset"] / 1e7, "e": (ch["offset"] + ch["duration"]) / 1e7})
    return words


def _piper(text: str, out: Path) -> list:
    v = S["voice"]
    subprocess.run([sys.executable, "-m", "piper", "-m", str(ROOT / v["piper_model"]), "-f", str(out),
                    "--length-scale", str(v["piper_length_scale"])], input=text, text=True,
                   encoding="utf-8", check=True, capture_output=True)
    # Piper kelime zamanı vermez: harf sayısına göre orantılı dağıt
    toks = text.split()
    total, d, t = sum(len(w) + 1 for w in toks), duration(out), 0.0
    words = []
    for w in toks:
        dw = d * (len(w) + 1) / total
        words.append({"w": w, "s": t, "e": t + dw})
        t += dw
    return words


def _norm(s: str) -> str:
    return re.sub(r"[^\w]", "", s.lower())


def align(sentence: str, words: list) -> list:
    """TTS kelime zamanlarını senaryodaki orijinal kelimelere (noktalama dahil) aktarır.
    Metinler birebir eşleşmezse TTS kelimelerini olduğu gibi döndürür."""
    toks = sentence.split()
    if _norm("".join(toks)) != _norm("".join(w["w"] for w in words)):
        log.warning("hizalama yapılamadı: %s", sentence[:40])
        return words
    spans, pos = [], 0  # her TTS kelimesinin normalize metindeki [başlangıç, bitiş) aralığı
    for w in words:
        n = len(_norm(w["w"]))
        spans.append((pos, pos + n))
        pos += n
    out, pos = [], 0
    for t in toks:
        a, b = pos, pos + len(_norm(t))
        pos = b
        if a == b:  # yalnızca noktalama ("—", "...") -> önceki kelimeye ekle
            if out:
                out[-1]["w"] += " " + t
            continue
        hit = [w for w, (x, y) in zip(words, spans) if x < b and y > a]
        out.append({"w": t, "s": hit[0]["s"], "e": hit[-1]["e"]})
    return out


def main(project: Path) -> None:
    global VOICE
    import style_manager
    script = load_script(project)
    adir = project / "audio"
    adir.mkdir(exist_ok=True)
    gap = S["video"]["segment_gap"]
    engine = S["voice"]["engine"]
    VOICE = style_manager.load_project_style(project).get("voice")
    if VOICE and engine != "edge":
        engine = "edge"  # stil paketleri yalnızca doğal nöral sesleri kullanır (robotik Piper değil)
    log.info("ses: %s", VOICE)
    timeline, t = [], 0.0
    parts = []
    for i, seg in enumerate(script["segments"]):
        seg_start, seg_words = t, []
        # Her cümle ayrı sentezlenir: TTS'nin cümle arası uzun duraklamaları yerine kontrollü boşluk
        sentences = [x for x in re.split(r"(?<=[.!?…])\s+", seg["text"].strip()) if x]
        for k, sent in enumerate(sentences):
            raw = adir / f"seg{i:02d}_{k}.{'mp3' if engine == 'edge' else 'wav'}"
            words = align(sent, asyncio.run(_edge(sent, raw)) if engine == "edge" else _piper(sent, raw))
            wav = adir / f"seg{i:02d}_{k}_n.wav"
            pause = 0.45 if sent.endswith("...") or sent.endswith("…") else gap
            # mono 44.1k; kelime zamanlarına göre baş/son sessizliği kırp, sonuna kısa boşluk ekle
            a = max(0.0, words[0]["s"] - 0.04) if words else 0.0
            b = words[-1]["e"] + 0.12 if words else duration(raw)
            run(["ffmpeg", "-y", "-i", str(raw), "-ss", f"{a:.3f}", "-to", f"{b:.3f}", "-ac", "1", "-ar", str(SR),
                 "-af", f"afade=t=out:st={max(0, b - a - 0.05):.3f}:d=0.05,apad=pad_dur={pause}", str(wav)])
            d = duration(wav)
            for w in words:
                w["s"] = round(w["s"] - a + t, 3)
                w["e"] = round(w["e"] - a + t, 3)
            seg_words += words
            parts.append(wav)
            t += d
        timeline.append({"i": i, "start": round(seg_start, 3), "end": round(t, 3), "words": seg_words,
                         "images": seg.get("images", [])})
        log.info("seg%02d %.2fs %d kelime", i, t - seg_start, len(seg_words))
    lst = adir / "concat.txt"
    lst.write_text("".join(f"file '{p.name}'\n" for p in parts), encoding="utf-8")
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", lst.name, "-c", "copy", "voice.wav"], cwd=adir)
    save_json(project / "timeline.json", {"engine": engine, "duration": round(t, 3), "segments": timeline})
    log.info("toplam ses: %.2fs (%s)", t, engine)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
