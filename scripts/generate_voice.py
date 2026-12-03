"""Senaryodaki her bölüm için Türkçe seslendirme + kelime zamanlaması üretir.

Çıktı: <proje>/audio/voice.wav, <proje>/timeline.json, <proje>/narrator.json
Anlatıcı profilleri (4.12.2026): config/narrators.yaml — ahmet (Edge, birincil), piper (yerel, ikincil),
emel (Edge, yedek). Seçim + gerekçe: scripts/narrator.py. Bir profil başarısız olursa video BAŞTAN sıradaki
profille seslendirilir (tek videoda ses karışmaz); hepsi başarısızsa hata verir (yarım ses yok).
narrators.yaml yoksa / enabled: false ise eski davranış (settings.voice + stil paketi sesi).
"""
import asyncio
import re
import subprocess
import sys
import time
import wave
from pathlib import Path

from common import ROOT, duration, get_logger, load_script, load_settings, run, save_json

S = load_settings()
log = get_logger("voice")
SR = 44100


VOICE = None  # eski davranış: stil paketinin sesi (main içinde atanır): {voice, rate, pitch}


class VoiceError(RuntimeError):
    """Bir cümle bu profille güvenilir biçimde seslendirilemedi."""


async def _edge(text: str, out: Path, v: dict = None) -> list:
    import edge_tts
    v = v or VOICE or {"voice": S["voice"]["edge_voice"], "rate": S["voice"]["edge_rate"], "pitch": "+0Hz"}
    com = edge_tts.Communicate(text, v["voice"], rate=v["rate"], pitch=v.get("pitch", "+0Hz"), boundary="WordBoundary")
    words = []
    with open(out, "wb") as f:
        async for ch in com.stream():
            if ch["type"] == "audio":
                f.write(ch["data"])
            elif ch["type"] == "WordBoundary":
                words.append({"w": ch["text"], "s": ch["offset"] / 1e7, "e": (ch["offset"] + ch["duration"]) / 1e7})
    return words


def _speech_span(path: Path, thr_db: float = -40.0):
    """WAV'da konuşmanın başladığı/bittiği an (sn): 10 ms pencerelerde tepe -thr_db dBFS üstü."""
    import numpy as np
    with wave.open(str(path), "rb") as w:
        sr, n, ch, sw = w.getframerate(), w.getnframes(), w.getnchannels(), w.getsampwidth()
        raw = w.readframes(n)
    a = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0 if sw == 2 else np.zeros(1, np.float32)
    if ch > 1:
        a = a.reshape(-1, ch).mean(1)
    hop = max(1, sr // 100)
    m = len(a) // hop
    if m == 0:
        return 0.0, 0.0
    env = np.abs(a[: m * hop]).reshape(m, hop).max(1)
    on = np.where(env > 10 ** (thr_db / 20))[0]
    if len(on) == 0:
        return 0.0, 0.0
    return on[0] * hop / sr, (on[-1] + 1) * hop / sr


def _piper(text: str, out: Path, prof: dict = None) -> list:
    v = S["voice"]
    model = ROOT / (prof or {}).get("model", v["piper_model"])
    ls = (prof or {}).get("length_scale", v["piper_length_scale"])
    subprocess.run([sys.executable, "-m", "piper", "-m", str(model), "-f", str(out),
                    "--length-scale", str(ls)], input=text, text=True,
                   encoding="utf-8", check=True, capture_output=True)
    # Piper kelime zamanı vermez: harf sayısına göre orantılı dağıt — yalnızca KONUŞULAN aralığa
    # (baş/son sessizlik hariç; altyazı kelimeleri sesle daha iyi örtüşür)
    s0, s1 = _speech_span(out)
    if s1 <= s0:
        s0, s1 = 0.0, duration(out)
    toks = text.split()
    total, t = sum(len(w) + 1 for w in toks), s0
    words = []
    for w in toks:
        dw = (s1 - s0) * (len(w) + 1) / total
        words.append({"w": w, "s": t, "e": t + dw})
        t += dw
    return words


_VOWELS = set("aeıioöuüAEIİOÖUÜâîû")


def _check(sentence: str, words: list, raw: Path) -> None:
    """Sentez çıktısının makul olduğunu doğrular; değilse VoiceError (yeniden deneme / fallback)."""
    if not raw.exists() or raw.stat().st_size < 1000:
        raise VoiceError("ses dosyası boş")
    if not words:
        raise VoiceError("kelime zamanı yok (altyazı senkronu kurulamaz)")
    d = duration(raw)
    sp = max(1e-3, words[-1]["e"] - words[0]["s"])
    hece = sum(1 for c in re.sub(r"\d+", "", sentence) if c in _VOWELS) + 2 * len(re.findall(r"\d+", sentence))
    rate = hece / sp
    if d < 0.3 or (hece >= 6 and not 2.0 <= rate <= 16.0):
        raise VoiceError(f"anormal süre/hız (süre {d:.2f} sn, {rate:.1f} hece/sn)")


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


def _synthesize(project: Path, script: dict, engine: str, prof: dict = None) -> tuple:
    """Bütün senaryoyu tek profille seslendirir. (timeline, toplam_sn) döndürür; hata → VoiceError."""
    adir = project / "audio"
    adir.mkdir(exist_ok=True)
    gap = S["video"]["segment_gap"]
    retries = int((prof or {}).get("_retries", 0))
    timeline, t = [], 0.0
    parts = []
    for i, seg in enumerate(script["segments"]):
        seg_start, seg_words = t, []
        # Her cümle ayrı sentezlenir: TTS'nin cümle arası uzun duraklamaları yerine kontrollü boşluk
        sentences = [x for x in re.split(r"(?<=[.!?…])\s+", seg["text"].strip()) if x]
        for k, sent in enumerate(sentences):
            raw = adir / f"seg{i:02d}_{k}.{'mp3' if engine == 'edge' else 'wav'}"
            last = None
            for attempt in range(retries + 1):
                try:
                    if engine == "edge":
                        tw = asyncio.run(_edge(sent, raw, {k2: prof[k2] for k2 in ("voice", "rate", "pitch")} if prof else None))
                    else:
                        tw = _piper(sent, raw, prof)
                    _check(sent, tw, raw)
                    break
                except Exception as e:  # ağ hatası, piper çökmesi, boş ses, anormal hız
                    last = e
                    log.warning("seg%02d_%d deneme %d/%d başarısız: %s", i, k, attempt + 1, retries + 1, e)
                    if attempt < retries:
                        time.sleep(2 * (attempt + 1))
            else:
                raise VoiceError(f"seg{i:02d}_{k}: {type(last).__name__}: {last}")
            words = align(sent, tw)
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
    return timeline, t


def main(project: Path) -> None:
    global VOICE
    import narrator
    import style_manager
    script = load_script(project)
    if not narrator.enabled():  # ---- eski davranış (geri dönüş yolu)
        engine = S["voice"]["engine"]
        VOICE = style_manager.load_project_style(project).get("voice")
        if VOICE and engine != "edge":
            engine = "edge"
        log.info("ses: %s", VOICE)
        timeline, t = _synthesize(project, script, engine)
        save_json(project / "timeline.json", {"engine": engine, "duration": round(t, 3), "segments": timeline})
        log.info("toplam ses: %.2fs (%s)", t, engine)
        return

    # ---- anlatıcı profilleri
    c = narrator.cfg()
    dec = narrator.select(project)  # dondurulmuşsa önceki profil (yeniden render'da ses değişmez)
    first = dec["profile"]
    dec.setdefault("selected", first)
    failures = []
    for name in narrator.chain(first, c):
        prof = dict(c["profiles"][name], _retries=c.get("retries", 2))
        log.info("anlatıcı: %s (%s, %s) — %s", name, prof["role"], prof["engine"], dec["reason"])
        try:
            timeline, t = _synthesize(project, script, prof["engine"], prof)
        except VoiceError as e:
            failures.append({"profile": name, "error": str(e)[:300]})
            log.error("anlatıcı %s BAŞARISIZ → sıradaki profil: %s", name, e)
            continue
        rec = narrator.record(project, dec, name, failures)
        save_json(project / "timeline.json", {"engine": prof["engine"], "duration": round(t, 3), "segments": timeline,
                                               "narrator": {k: rec[k] for k in ("profile", "selected", "rule", "reason",
                                                                                 "fallback_used")}})
        log.info("toplam ses: %.2fs (%s/%s)%s", t, name, prof["engine"], " [FALLBACK]" if rec["fallback_used"] else "")
        return
    raise SystemExit(f"SESLENDİRME BAŞARISIZ — tüm anlatıcı profilleri denendi: {failures}")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
