"""video.json -> seslendirme + kelime zamanları -> HyperFrames index.html (+ timeline.json).

Kullanım:  python tools/build.py projects/<id>        (sonra: tools/render.ps1 / npx hyperframes render)

- Ses: edge-tts (geçici anlatıcı) WordBoundary ile kelime zamanları; önbellekli (audio/<hash>.mp3).
- Altyazı: "caption" alanı verilirse ekranda o yazılır; "207|3" = bu ekran kelimesi 3 konuşma kelimesini kapsar.
- Sahne kartları: templates/scene.css + aşağıdaki HTML üreticileri. Tüm zamanlama GSAP zaman çizelgesinde
  (deterministik; Math.random/Date yok).
"""
from __future__ import annotations

import asyncio
import hashlib
import html
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]          # kanal/
W, H = 1080, 1920
GAP = 0.35        # vuruşlar arası sessizlik (sn) — anlaşılırlık için nefes payı
LEAD = 0.05       # ilk ses başlangıcı
TAIL = 0.9        # son kelimeden sonra kalan süre
MAX_GROUP = 4     # altyazı grubundaki en fazla kelime


# ---------------------------------------------------------------- ses
async def _tts(text: str, voice: str, rate: str, out: Path) -> list[dict]:
    import edge_tts

    com = edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary")
    words: list[dict] = []
    with out.open("wb") as f:
        async for ch in com.stream():
            if ch["type"] == "audio":
                f.write(ch["data"])
            elif ch["type"] == "WordBoundary":
                words.append({"t": ch["offset"] / 1e7, "d": ch["duration"] / 1e7, "text": ch["text"]})
    return words


def tts_cached(text: str, voice: dict, audio_dir: Path) -> tuple[Path, list[dict]]:
    key = hashlib.sha1(f"{voice['name']}|{voice['rate']}|{text}".encode()).hexdigest()[:12]
    mp3, js = audio_dir / f"{key}.mp3", audio_dir / f"{key}.json"
    if not (mp3.exists() and js.exists()):
        words = asyncio.run(_tts(text, voice["name"], voice["rate"], mp3))
        js.write_text(json.dumps(words, ensure_ascii=False), encoding="utf-8")
    return mp3, json.loads(js.read_text(encoding="utf-8"))


def duration(p: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                         capture_output=True, text=True, check=True).stdout
    return float(out.strip())


# ---------------------------------------------------------------- klon ses (kullanıcının sesi)
CLONE_PY = Path("C:/Users/Bayram/kanal_ses/venv/Scripts/python.exe")
SENT_GAP = 0.25   # vuruş içi cümleler arası


def split_sentences(text: str) -> list[str]:
    return [p for p in re.split(r"(?<=[.!?…])\s+", text.strip()) if p]


def clone_prepare(beats: list[dict], voice: dict, audio_dir: Path) -> dict[str, tuple[Path, dict]]:
    """Tüm cümleleri tek seferde (model bir kez yüklenir) klon sesle üretir; cümle hash'iyle önbelleklenir."""
    ref = Path(voice["ref"])
    if not ref.exists():
        sys.exit(f"klon referans sesi yok: {ref}")
    lex_sig = hashlib.sha1((ROOT / "config" / "telaffuz.yaml").read_bytes()).hexdigest()[:8]
    sig = json.dumps({k: voice.get(k) for k in ("exag", "cfg", "seed", "liven", "max_pause", "rate")}, sort_keys=True)
    sig += f"|{ref.stat().st_size}|{lex_sig}"
    todo, names, result = [], [], {}
    for b in beats:
        for sent in split_sentences(b["say"]):
            key = hashlib.sha1(f"{sig}|{sent}".encode()).hexdigest()[:12]
            wav, js = audio_dir / f"k_{key}.wav", audio_dir / f"k_{key}.json"
            if wav.exists() and js.exists():
                result[sent] = (wav, json.loads(js.read_text(encoding="utf-8")))
            elif sent not in todo:
                todo.append(sent)
                names.append(wav.name)
    if todo:
        (audio_dir / "_lines.json").write_text(json.dumps(todo, ensure_ascii=False), encoding="utf-8")
        (audio_dir / "_names.json").write_text(json.dumps(names), encoding="utf-8")
        cmd = [str(CLONE_PY), str(ROOT / "tools" / "voice_clone.py"), "--ref", str(ref), "--clean-ref",
               "--out-dir", str(audio_dir), "--lines", str(audio_dir / "_lines.json"), "--names", str(audio_dir / "_names.json"),
               "--exag", str(voice.get("exag", 0.5)), "--cfg", str(voice.get("cfg", 0.5)), "--seed", str(voice.get("seed", 7)),
               "--max-pause", str(voice.get("max_pause", 0.2))]
        if voice.get("liven"):
            cmd += ["--liven", voice["liven"]]
        if voice.get("rate"):
            cmd += ["--rate", str(voice["rate"])]
        print(f"  klon ses: {len(todo)} cümle üretiliyor…")
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode != 0:
            sys.exit("klon ses hatası:\n" + r.stderr[-2000:])
        meta = json.loads((audio_dir / "voice.json").read_text(encoding="utf-8"))
        for item in meta["lines"]:
            wav = audio_dir / item["file"]
            wav.with_suffix(".json").write_text(json.dumps(item, ensure_ascii=False), encoding="utf-8")
            result[item["text"]] = (wav, item)
        (audio_dir / "voice_last_similarity.json").write_text(json.dumps(meta["similarity"]), encoding="utf-8")
    return result


# ---------------------------------------------------------------- ElevenLabs (13.12.2026 kararı: anlatıcı)
ENV_FILE = Path("C:/Users/Bayram/OneDrive/Desktop/AI-Media-Factory/.env")   # anahtar çalışma anında okunur, yazdırılmaz


def _eleven_key() -> str:
    import os
    from dotenv import load_dotenv
    load_dotenv(ENV_FILE, override=False)
    k = os.environ.get("ELEVENLABS_API_KEY")
    if not k:
        sys.exit("ELEVENLABS_API_KEY tanımlı değil (.env)")
    return k


def eleven_cached(text: str, voice: dict, audio_dir: Path, _cache: dict = {}) -> tuple[Path, list[dict], float]:
    """Vuruş metnini tek istekte üretir (bağlam korunur), karakter zamanlarından kelime zamanı çıkarır.
    Sesin KENDİ ayarları (hız dahil) kullanılır; 'speed' yalnız video.json'da açıkça verilirse değişir. Çıktı sıkıştırmasız PCM -> WAV. Önbellek: e_<hash>."""
    import base64, wave, requests
    vid, model, speed = voice["voice_id"], voice.get("model", "eleven_v4"), voice.get("speed")   # speed yoksa sesin kendi hızı
    key = hashlib.sha1(f"{vid}|{model}|{speed}|{text}".encode()).hexdigest()[:12]
    wav, js = audio_dir / f"e_{key}.wav", audio_dir / f"e_{key}.json"
    if not (wav.exists() and js.exists()):
        H = {"xi-api-key": _eleven_key()}
        if vid not in _cache:
            r = requests.get(f"https://api.elevenlabs.io/v1/voices/{vid}/settings", headers=H, timeout=30)
            r.raise_for_status()
            _cache[vid] = r.json()
        vs = dict(_cache[vid])
        body = {"text": text, "model_id": model, "language_code": "tr"}
        if speed is not None:                      # yalnız açıkça istenirse; aksi halde voice_settings hiç gönderilmez
            vs["speed"] = float(speed); body["voice_settings"] = vs
        fmt = voice.get("format", "pcm_24000")
        r = requests.post(f"https://api.elevenlabs.io/v1/text-to-speech/{vid}/with-timestamps",
                          params={"output_format": fmt}, headers=H, json=body, timeout=300)
        if r.status_code != 200:
            sys.exit(f"ElevenLabs hatası {r.status_code}: {r.text[:300]}")
        j = r.json()
        sr = int(fmt.split("_")[1])
        with wave.open(str(wav), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(base64.b64decode(j["audio_base64"]))
        al = j.get("alignment") or j.get("normalized_alignment")
        chars, st, en = al["characters"], al["character_start_times_seconds"], al["character_end_times_seconds"]
        words, cur = [], None
        for c, a, b in zip(chars, st, en):
            if c.isspace():
                if cur: words.append(cur); cur = None
                continue
            if cur is None: cur = {"t": a, "d": b - a, "text": c}
            else: cur["text"] += c; cur["d"] = b - cur["t"]
        if cur: words.append(cur)
        js.write_text(json.dumps({"words": words, "settings": vs, "model": model, "sr": sr}, ensure_ascii=False), encoding="utf-8")
        print(f"  eleven: {len(text)} karakter üretildi -> {wav.name}")
    meta = json.loads(js.read_text(encoding="utf-8"))
    words = meta["words"]
    if len(words) != len(text.split()):
        print(f"  ! eleven kelime sayısı {len(words)} != metin {len(text.split())}", file=sys.stderr)
    return wav, words, duration(wav)


# ---------------------------------------------------------------- altyazı eşleme
def caption_words(beat: dict, spoken: list[dict]) -> list[dict]:
    """Konuşma kelimelerini ekran kelimelerine eşler. Sayı tutmazsa konuşma metnine düşer (uyarı ile)."""
    toks = (beat.get("caption") or beat["say"]).split()
    spans = []
    for t in toks:
        m = re.fullmatch(r"(.+)\|(\d+)", t)
        spans.append((m.group(1), int(m.group(2))) if m else (t, 1))
    if sum(n for _, n in spans) != len(spoken):
        print(f"  ! '{beat['id']}': altyazı {sum(n for _, n in spans)} kelime, ses {len(spoken)} kelime -> ses metni kullanılıyor",
              file=sys.stderr)
        spans = [(w["text"], 1) for w in spoken]
    out, i = [], 0
    for text, n in spans:
        first, last = spoken[i], spoken[i + n - 1]
        out.append({"text": text, "t": first["t"], "end": last["t"] + last["d"]})
        i += n
    return out


def norm(s: str) -> str:
    return re.sub(r"[^\wçğıöşüÇĞİÖŞÜ.]+", "", s).lower()


def is_keyword(word: str, beat: dict) -> bool:
    return norm(word) in {norm(k) for k in beat.get("keywords", [])}


def groups(words: list[dict]) -> list[list[dict]]:
    """Kelimeleri en fazla MAX_GROUP'luk, noktalama sonunda kırılan gruplara böler."""
    gs, cur = [], []
    for w in words:
        cur.append(w)
        if len(cur) >= MAX_GROUP or (re.search(r"[.:;!?]$", w["text"]) and len(cur) >= 2) or (re.search(r",$", w["text"]) and len(cur) >= 3):
            gs.append(cur)
            cur = []
    if cur:
        if gs and len(cur) == 1 and len(gs[-1]) < MAX_GROUP + 1:
            gs[-1] += cur
        else:
            gs.append(cur)
    return gs


# ---------------------------------------------------------------- kartlar
def esc(s: str) -> str:
    return html.escape(s, quote=True)


def cue_time(beat: dict, cue: str | None, frac: float) -> float:
    if cue:
        for w in beat["_words"]:
            if norm(cue) in norm(w["text"]):
                return w["t"]
    return beat["_start"] + frac * beat["_dur"]


def card_html(beat: dict, idx: int, proj: Path) -> tuple[str, list[str]]:
    """(html, gsap_satirlari) döndürür. Kart kimliği: #c{idx}."""
    c, cid, s = beat["card"], f"c{idx}", beat["_start"]
    js = [f'tl.fromTo("#{cid} .card", {{x: 140, opacity: 0, rotation: 1.5}}, '
          f'{{x: 0, opacity: 1, rotation: 0, duration: 0.42, ease: "back.out(1.4)"}}, {s:.3f});']
    t = c["type"]
    if t == "hook":
        tags = "".join(f'<span class="tag t{i}">{esc(x)}</span>' for i, x in enumerate(c.get("tags", [])))
        body = (f'<div class="card hook"><div class="kicker">{esc(c["kicker"])}</div>'
                f'<h1>{c["headline"]}</h1><div class="tags">{tags}</div></div>')
        js[0] = f'tl.fromTo("#{cid} .card", {{scale: 0.92, opacity: 0}}, {{scale: 1, opacity: 1, duration: 0.3, ease: "power3.out"}}, 0);'
        js.append(f'tl.fromTo("#{cid} h1 em", {{backgroundSize: "0% 38%"}}, {{backgroundSize: "100% 38%", duration: 0.5, ease: "power2.out"}}, 0.35);')
        for i, _ in enumerate(c.get("tags", [])):
            js.append(f'tl.fromTo("#{cid} .t{i}", {{y: 30, opacity: 0}}, {{y: 0, opacity: 1, duration: 0.25, ease: "back.out(2)"}}, {0.5 + 0.22 * i:.2f});')
    elif t == "github":
        img = crop_image(proj, c["image"], c.get("crop"), f"card{idx}.png")
        badges = "".join(f'<span class="badge b{i}">{esc(b)}</span>' for i, b in enumerate(c.get("badges", [])))
        body = (f'<div class="card github"><div class="bar"><i></i><i></i><i></i><span>{esc(c["url"])}</span></div>'
                f'<div class="shot"><img src="{img}"></div><div class="badges">{badges}</div>'
                f'<div class="proof">Gerçek ekran görüntüsü · {esc(c.get("date", "12.12.2026"))}</div></div>')
        js.append(f'tl.fromTo("#{cid} .shot img", {{scale: 1.0, y: 0}}, {{scale: 1.06, y: -20, duration: {beat["_dur"]:.2f}, ease: "none"}}, {s:.3f});')
        for i, _ in enumerate(c.get("badges", [])):
            js.append(f'tl.fromTo("#{cid} .b{i}", {{scale: 0, opacity: 0}}, {{scale: 1, opacity: 1, duration: 0.3, ease: "back.out(2.2)"}}, {s + 0.9 + 0.35 * i:.3f});')
    elif t == "list":
        items = "".join(f'<li class="it i{i}"><code>{esc(x["name"])}</code><span>{esc(x["desc"])}</span></li>'
                        for i, x in enumerate(c["items"]))
        body = (f'<div class="card list"><div class="num"><b>{esc(c["number"])}</b><span>{esc(c["label"])}</span></div>'
                f'<ul>{items}</ul></div>')
        js.append(f'tl.fromTo("#{cid} .num b", {{scale: 0.4, opacity: 0}}, {{scale: 1, opacity: 1, duration: 0.4, ease: "back.out(2.5)"}}, {s + 0.15:.3f});')
        for i, x in enumerate(c["items"]):
            ti = cue_time(beat, x.get("cue"), 0.25 + 0.15 * i)
            js.append(f'tl.fromTo("#{cid} .i{i}", {{opacity: 0.28, scale: 0.97}}, {{opacity: 1, scale: 1, duration: 0.25, ease: "back.out(2)"}}, {ti:.3f});')
            js.append(f'tl.to("#{cid} .i{i}", {{backgroundColor: "#E8ECFF", duration: 0.2}}, {ti:.3f});')
            if i:
                js.append(f'tl.to("#{cid} .i{i-1}", {{backgroundColor: "#FFFFFF", duration: 0.2}}, {ti:.3f});')
    elif t == "tree":
        rows = "".join(f'<li class="tr r{i}"><code>{esc(x["name"])}</code><span>{esc(x["desc"])}</span></li>'
                       for i, x in enumerate(c["lines"]))
        body = (f'<div class="card tree"><div class="bar"><i></i><i></i><i></i><span>{esc(c["title"])}</span></div>'
                f'<ul>{rows}</ul><div class="proof">{esc(c.get("foot", ""))}</div></div>')
        for i, x in enumerate(c["lines"]):
            ti = cue_time(beat, x.get("cue"), 0.3 + 0.12 * i) + (0.25 * i if x.get("cue") == c["lines"][i - 1].get("cue") and i else 0)
            js.append(f'tl.fromTo("#{cid} .r{i}", {{opacity: 0.25, x: 30}}, {{opacity: 1, x: 0, duration: 0.3, ease: "power3.out"}}, {ti:.3f});')
    elif t == "stat":
        body = (f'<div class="card stat"><div class="big">{esc(c["big"])}</div><div class="lbl">{esc(c["label"])}</div>'
                f'<div class="chip mono">{esc(c["chip"])}</div><div class="foot">{esc(c["foot"])}</div></div>')
        js.append(f'tl.fromTo("#{cid} .big", {{scale: 0.5, opacity: 0}}, {{scale: 1, opacity: 1, duration: 0.45, ease: "back.out(2)"}}, {s + 0.1:.3f});')
        js.append(f'tl.fromTo("#{cid} .chip", {{y: 30, opacity: 0}}, {{y: 0, opacity: 1, duration: 0.3}}, {cue_time(beat, "Apache", 0.5):.3f});')
        js.append(f'tl.fromTo("#{cid} .foot", {{opacity: 0}}, {{opacity: 1, duration: 0.3}}, {s + beat["_dur"] * 0.7:.3f});')
    elif t == "terminal":
        lines = ""
        for i, ln in enumerate(c["lines"]):
            n = len(ln["text"])
            chars = "".join(f'<span class="cr">{esc(ch)}</span>' for ch in ln["text"])
            lines += (f'<div class="ln l{i}"><span class="pr">&gt;</span><span class="ty">{chars}'
                      f'<span class="caret k{i}"></span></span></div>')
        body = (f'<div class="card terminal"><div class="bar dark"><i></i><i></i><i></i><span>{esc(c["title"])}</span></div>'
                f'<div class="term">{lines}</div><div class="proof">Kaynak: README + resmi Claude Code dokümanı</div></div>')
        for i, ln in enumerate(c["lines"]):
            n = len(ln["text"])
            ti = cue_time(beat, ln.get("cue"), 0.2 + 0.4 * i)
            typ = min(1.6, 0.035 * n)
            js.append(f'tl.fromTo("#{cid} .l{i}", {{opacity: 0}}, {{opacity: 1, duration: 0.01}}, {ti:.3f});')
            js.append(f'tl.to("#{cid} .l{i} .cr", {{opacity: 1, duration: 0.01, stagger: {typ / n:.4f}}}, {ti:.3f});')
            if i:
                js.append(f'tl.set("#{cid} .k{i-1}", {{opacity: 0}}, {ti:.3f});')
    elif t == "chat":
        body = (f'<div class="card chat"><div class="lbl">{esc(c["label"])}</div>'
                f'<div class="bubble">{esc(c["message"])}</div><div class="input"><span>Mesaj yaz…</span><b>↑</b></div></div>')
        js.append(f'tl.fromTo("#{cid} .bubble", {{y: 80, opacity: 0, scale: 0.9}}, {{y: 0, opacity: 1, scale: 1, duration: 0.4, ease: "back.out(1.8)"}}, {s + 0.5:.3f});')
    elif t == "note":
        body = (f'<div class="card note"><div class="ic">!</div><div class="ttl">{esc(c["title"])}</div>'
                f'<p>{esc(c["text"])}</p><div class="proof">Kaynak: github.com/anthropics/skills · Disclaimer</div></div>')
        js.append(f'tl.fromTo("#{cid} .ic", {{rotation: -25, scale: 0.4}}, {{rotation: 0, scale: 1, duration: 0.5, ease: "elastic.out(1, 0.5)"}}, {s + 0.1:.3f});')
    elif t == "cta":
        kw = c["keyword"]
        n = len(kw)
        body = (f'<div class="card cta"><div class="pin"><svg viewBox="0 0 24 24"><path d="M14 2l8 8-3 1-4 4 1 5-2 2-5-5-5 5-1-1 5-5-5-5 2-2 5 1 4-4z"/></svg>'
                f'<span>{esc(c["pinned"])}</span></div>'
                f'<div class="comment"><div class="who"></div><div class="field"><span class="ty mono" style="--n:{n}">{esc(kw)}</span>'
                f'<span class="caret"></span></div></div><div class="dm">{esc(c["dm"])}</div></div>')
        tk = cue_time(beat, kw, 0.5)
        js.append(f'tl.fromTo("#{cid} .pin", {{y: -40, opacity: 0}}, {{y: 0, opacity: 1, duration: 0.35, ease: "back.out(2)"}}, {s + 0.2:.3f});')
        js.append(f'tl.fromTo("#{cid} .comment", {{opacity: 0, y: 40}}, {{opacity: 1, y: 0, duration: 0.3}}, {tk - 0.8:.3f});')
        js.append(f'tl.fromTo("#{cid} .field .ty", {{width: "0ch"}}, {{width: "{n}ch", duration: 0.5, ease: "steps({n})"}}, {tk:.3f});')
        js.append(f'tl.fromTo("#{cid} .dm", {{opacity: 0}}, {{opacity: 1, duration: 0.3}}, {tk + 0.6:.3f});')
    else:
        raise ValueError(f"bilinmeyen kart tipi: {t}")
    return body, js


def crop_image(proj: Path, rel: str, box, name: str) -> str:
    from PIL import Image

    out = proj / "build" / name
    out.parent.mkdir(exist_ok=True)
    im = Image.open(proj / rel)
    if box:
        im = im.crop(tuple(box))
    im.save(out)
    return f"build/{name}"


# ---------------------------------------------------------------- avatar (GEÇİCİ SVG — avatar klasörü verilmezse)
AVATAR_SVG = """
<svg id="avatar" viewBox="0 0 400 460" xmlns="http://www.w3.org/2000/svg">
  <ellipse cx="200" cy="448" rx="150" ry="12" fill="#12151C" opacity=".12"/>
  <path d="M60 460 C60 340 120 300 200 300 C280 300 340 340 340 460 Z" fill="#2B4BFF"/>
  <path d="M170 300 L200 350 L230 300 Z" fill="#F5F2EA"/>
  <g id="arm"><path d="M300 360 C330 330 345 300 352 262" stroke="#2B4BFF" stroke-width="44" stroke-linecap="round" fill="none"/>
    <circle cx="354" cy="250" r="24" fill="#E9B98F"/></g>
  <rect x="178" y="250" width="44" height="60" rx="18" fill="#E2AE84"/>
  <g id="head">
    <circle cx="200" cy="185" r="98" fill="#EFC39B"/>
    <path d="M104 170 C104 92 160 70 205 70 C262 70 300 104 298 160 C270 130 220 118 170 128 C140 134 118 150 104 170 Z" fill="#12151C"/>
    <g id="eyes"><ellipse cx="164" cy="190" rx="9" ry="12" fill="#12151C"/><ellipse cx="236" cy="190" rx="9" ry="12" fill="#12151C"/></g>
    <path d="M150 165 Q164 158 178 165" stroke="#12151C" stroke-width="6" fill="none" stroke-linecap="round"/>
    <path d="M222 165 Q236 158 250 165" stroke="#12151C" stroke-width="6" fill="none" stroke-linecap="round"/>
    <path id="mouthC" d="M178 236 Q200 250 222 236" stroke="#7A3B2E" stroke-width="7" fill="none" stroke-linecap="round"/>
    <ellipse id="mouthO" cx="200" cy="240" rx="18" ry="13" fill="#7A3B2E" opacity="0"/>
  </g>
</svg>"""


def avatar_js(beats: list[dict]) -> list[str]:
    js = ['tl.set("#arm", {rotation: 70, transformOrigin: "300px 360px"}, 0);']
    for b in beats:
        for w in b["_words"]:
            d = max(0.08, min(0.22, (w["end"] - w["t"]) * 0.6))
            js.append(f'tl.set("#mouthO", {{opacity: 1}}, {w["t"]:.3f}); tl.set("#mouthC", {{opacity: 0}}, {w["t"]:.3f});')
            js.append(f'tl.set("#mouthO", {{opacity: 0}}, {w["t"] + d:.3f}); tl.set("#mouthC", {{opacity: 1}}, {w["t"] + d:.3f});')
        if b.get("point"):
            js.append(f'tl.to("#arm", {{rotation: -10, transformOrigin: "300px 360px", duration: 0.3, ease: "back.out(2)"}}, {b["_start"] + 0.1:.3f});')
            js.append(f'tl.to("#arm", {{rotation: 70, transformOrigin: "300px 360px", duration: 0.3}}, {b["_start"] + b["_dur"] - 0.3:.3f});')
    # kafa sallanması + göz kırpma (sabit, deterministik aralıklarla)
    total = beats[-1]["_start"] + beats[-1]["_dur"] + TAIL
    t, k = 0.4, 0
    while t < total:
        js.append(f'tl.to("#head", {{rotation: {(-2.5 if k % 2 else 2.5)}, transformOrigin: "200px 280px", duration: 0.9, ease: "sine.inOut"}}, {t:.2f});')
        if k % 3 == 1:
            js.append(f'tl.to("#eyes", {{scaleY: 0.1, transformOrigin: "200px 190px", duration: 0.06, yoyo: true, repeat: 1}}, {t + 0.3:.2f});')
        t += 1.0
        k += 1
    return js


# ---------------------------------------------------------------- avatar (D-1, kullanıcı seçimi 13.12.2026)
TR_VOWELS = set("aeıioöuüAEIİOÖUÜ")


def avatar_layers(proj: Path, spec: dict) -> dict | None:
    """video.json "avatar": {"dir": ...} varsa katmanları (tools/avatar_layers.py çıktısı) build/avatar'a kopyalar."""
    import shutil
    cfg = spec.get("avatar")
    if not cfg:
        return None
    src = Path(cfg["dir"])
    if not (src / "layers.json").exists():
        sys.exit(f"avatar katmanları yok: {src} (önce tools/avatar_layers.py)")
    dst = proj / "build" / "avatar"; dst.mkdir(parents=True, exist_ok=True)
    for n in ("base.png", "mouth.png", "lids.png"):
        shutil.copy2(src / n, dst / n)
    meta = json.loads((src / "layers.json").read_text(encoding="utf-8"))
    w, h = meta["size"]
    meta["origin_mouth"] = f'{100 * meta["mouth"][0] / w:.2f}% {100 * meta["mouth"][1] / h:.2f}%'
    meta["html"] = ('<div id="av" style="aspect-ratio:%d/%d">' % (w, h) +
                    '<img src="build/avatar/base.png" alt=""><img id="avMouth" src="build/avatar/mouth.png" alt="">'
                    '<img id="avLids" src="build/avatar/lids.png" alt=""></div>')
    return meta


def avatar_img_js(beats: list[dict], meta: dict) -> list[str]:
    """Hece başına ağız aç/kapa (kelime zamanlarından), deterministik göz kırpma ve hafif baş/gövde hareketi."""
    om = meta["origin_mouth"]
    js = ['tl.set("#avMouth", {opacity: 0}, 0); tl.set("#avLids", {opacity: 0}, 0);']
    for b in beats:
        for wi, w in enumerate(b["_words"]):
            n = max(1, sum(c in TR_VOWELS for c in w["text"]))
            seg = max(0.07, (w["end"] - w["t"]) / n)
            for k in range(n):
                t0 = w["t"] + k * seg
                sy = (0.55, 0.85, 1.0)[(wi + k) % 3]
                js.append(f'tl.set("#avMouth", {{opacity: 1, scaleY: {sy}, transformOrigin: "{om}"}}, {t0:.3f});')
                js.append(f'tl.set("#avMouth", {{opacity: 0}}, {t0 + seg * 0.6:.3f});')
        if b.get("point"):   # kart vurgusu: hafif öne eğilip başla onay
            js.append(f'tl.to("#av", {{y: -10, rotation: 1.5, duration: 0.25, ease: "power2.out", yoyo: true, repeat: 1}}, {b["_start"] + 0.15:.3f});')
    total = beats[-1]["_start"] + beats[-1]["_dur"] + TAIL
    t, k = 0.6, 0
    while t < total:
        js.append(f'tl.to("#av", {{rotation: {(-1.0 if k % 2 else 1.0)}, transformOrigin: "50% 100%", duration: 1.4, ease: "sine.inOut"}}, {t:.2f});')
        if k % 2 == 0:
            js.append(f'tl.set("#avLids", {{opacity: 1}}, {t + 0.5:.2f}); tl.set("#avLids", {{opacity: 0}}, {t + 0.6:.2f});')
        t += 1.5
        k += 1
    return js


# ---------------------------------------------------------------- ana
def load_spec(proj: Path, final: bool = False) -> dict:
    """video.json + config/kanal.yaml varsayılanları (voice/channel/avatar video.json'da yoksa kanal ayarı kullanılır)."""
    import yaml
    spec = json.loads((proj / "video.json").read_text(encoding="utf-8"))
    K = yaml.safe_load((ROOT / "config" / "kanal.yaml").read_text(encoding="utf-8"))
    spec.setdefault("voice", K["voice"])
    spec.setdefault("avatar", K.get("avatar"))
    ch = dict(K["channel"]); ch.update(spec.get("channel", {})); spec["channel"] = ch
    spec["final"] = final
    if final:
        if "[" in ch["name"] or not ch["name"].strip():
            sys.exit("--final reddedildi: kanal adı yer tutucu (config/kanal.yaml channel.name)")
        if "PROTOTIP" in str(spec.get("status", "")).upper():
            sys.exit("--final reddedildi: proje PROTOTİP olarak işaretli")
    return spec


def build(proj: Path, final: bool = False) -> dict:
    spec = load_spec(proj, final)
    import shutil
    (proj / "build" / "fonts").mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / "vendor" / "gsap.min.js", proj / "build" / "gsap.min.js")
    for f in (ROOT / "vendor" / "fonts").glob("*.ttf"):
        shutil.copy2(f, proj / "build" / "fonts" / f.name)
    audio_dir = proj / "audio"
    audio_dir.mkdir(exist_ok=True)
    beats = spec["beats"]
    t = LEAD
    audio_tags = []
    clone = clone_prepare(beats, spec["voice"], audio_dir) if spec["voice"]["engine"] == "clone" else None
    for i, b in enumerate(beats):
        if clone is not None:
            b_start = t
            spoken = []
            for j, sent in enumerate(split_sentences(b["say"])):
                wav, item = clone[sent]
                for w in item["words"]:
                    spoken.append({"t": t + w["t"], "d": w["d"], "text": w["text"]})
                audio_tags.append(f'<audio id="a{i}_{j}" src="audio/{wav.name}" data-start="{t:.3f}" data-duration="{item["dur"]:.3f}" data-volume="1"></audio>')
                t += item["dur"] + SENT_GAP
            t -= SENT_GAP
            d = t - b_start
            b["_start"], b["_dur"] = (0.0 if i == 0 else b_start), d + (LEAD if i == 0 else 0)
            b["_words"] = caption_words(b, spoken)
            t += GAP
            b["_dur"] += GAP
            continue
        if spec["voice"]["engine"] == "eleven":
            mp3, spoken, full = eleven_cached(b["say"], spec["voice"], audio_dir)
        else:
            mp3, spoken = tts_cached(b["say"], spec["voice"], audio_dir)
            full = duration(mp3)
        # çıktının sonundaki sessizliği at: son kelime bitişi + 0.2 sn
        last = spoken[-1]["t"] + spoken[-1]["d"] if spoken else full
        d = min(full, last + 0.2)
        for w in spoken:
            w["t"] += t
        b["_start"], b["_dur"] = (0.0 if i == 0 else t), d + (LEAD if i == 0 else 0)
        b["_words"] = caption_words(b, spoken)
        audio_tags.append(f'<audio id="a{i}" src="audio/{mp3.name}" data-start="{t:.3f}" data-duration="{d:.3f}" data-volume="1"></audio>')
        t += d + GAP
        b["_dur"] += GAP
    total = round(t - GAP + TAIL, 2)
    beats[-1]["_dur"] = total - beats[-1]["_start"]

    cards, js = [], []
    for i, b in enumerate(beats):
        body, cjs = card_html(b, i, proj)
        cards.append(f'<div id="c{i}" class="scene clip" data-start="{b["_start"]:.3f}" data-duration="{b["_dur"]:.3f}">{body}</div>')
        js += cjs

    caps = []
    gi = 0
    for b in beats:
        gs = groups(b["_words"])
        for j, g in enumerate(gs):
            start = g[0]["t"] - 0.02
            end = gs[j + 1][0]["t"] - 0.02 if j + 1 < len(gs) else b["_start"] + b["_dur"]
            spans = ""
            for k, w in enumerate(g):
                cls = "w kw" if is_keyword(w["text"], b) else "w"
                spans += f'<span class="{cls}" id="g{gi}w{k}">{esc(w["text"])}</span> '
                # anlaşılırlık: grubun tamamı baştan görünür (hafif kademeli), okunan kelime renkle vurgulanır
                js.append(f'tl.fromTo("#g{gi}w{k}", {{opacity: 0, y: 14}}, {{opacity: 1, y: 0, duration: 0.15, ease: "power2.out"}}, {start + 0.04 * k:.3f});')
                js.append(f'tl.to("#g{gi}w{k}", {{color: "#2B4BFF", duration: 0.05}}, {w["t"]:.3f});')
                js.append(f'tl.to("#g{gi}w{k}", {{color: "#12151C", duration: 0.1}}, {w["end"]:.3f});')
            caps.append(f'<div class="cap clip" data-start="{start:.3f}" data-duration="{end - start:.3f}">{spans}</div>')
            gi += 1
    av = avatar_layers(proj, spec)
    js += avatar_img_js(beats, av) if av else avatar_js(beats)

    ch = spec["channel"]
    progress = f'tl.fromTo("#progress i", {{scaleX: 0}}, {{scaleX: 1, duration: {total}, ease: "none"}}, 0);'
    css = (ROOT / "templates" / "scene.css").read_text(encoding="utf-8")
    doc = f"""<!doctype html>
<html lang="tr" data-resolution="portrait">
<head>
<meta charset="UTF-8"><meta name="viewport" content="width={W}, height={H}">
<script src="build/gsap.min.js"></script>
<style>
{css}
</style>
</head>
<body>
<div id="root" data-composition-id="main" data-start="0" data-duration="{total}" data-width="{W}" data-height="{H}">
  <div class="paper"></div>
  <header><div class="mark">&lt;/&gt;</div><div class="ch"><b>{esc(ch["name"])}</b><span>{esc(ch["disclaimer"])}</span></div>
    {'' if spec["final"] else '<div class="draft">TASLAK · YAYINLANMAZ</div>'}</header>
  <div id="progress"><i></i></div>
  <div class="caps">{''.join(caps)}</div>
  <div class="stage">{''.join(cards)}</div>
  <div class="avatar-wrap">{av["html"] if av else AVATAR_SVG + '<div class="tmp">geçici avatar</div>'}</div>
  <div class="ai">{esc(ch["ai_label"])}</div>
  {''.join(audio_tags)}
</div>
<script>
const tl = gsap.timeline({{ paused: true }});
{progress}
{chr(10).join(js)}
window.__timelines = window.__timelines || {{}};
window.__timelines["main"] = tl;
tl.seek(0);
</script>
</body>
</html>
"""
    (proj / "index.html").write_text(doc, encoding="utf-8")
    timeline = {"id": spec["id"], "total": total, "beats": [
        {"id": b["id"], "start": round(b["_start"], 3), "dur": round(b["_dur"], 3), "card": b["card"]["type"],
         "sources": b.get("sources", []), "words": [[w["text"], round(w["t"], 3)] for w in b["_words"]]} for b in beats]}
    # tools/retention.py uyumu: duration + segments[].words[{w,s,e}] ve shots.json
    timeline["duration"] = total
    timeline["segments"] = [{"id": b["id"], "words": [{"w": w["text"], "s": round(w["t"], 3), "e": round(w["end"], 3)}
                                                      for w in b["_words"]]} for b in beats]
    (proj / "timeline.json").write_text(json.dumps(timeline, ensure_ascii=False, indent=1), encoding="utf-8")
    shots = [{"start": round(b["_start"], 3), "end": round(b["_start"] + b["_dur"], 3), "kind": b["card"]["type"], "id": b["id"]}
             for b in beats]
    (proj / "shots.json").write_text(json.dumps(shots, ensure_ascii=False, indent=1), encoding="utf-8")
    hf = proj / "hyperframes.json"
    if not hf.exists():
        hf.write_text(json.dumps({"paths": {"assets": "assets"}, "media": {"autoProxy": True}}, indent=2), encoding="utf-8")
    print(f"ok: {proj.name} toplam {total} sn, {len(beats)} vuruş, {gi} altyazı grubu")
    return timeline


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--final"]
    if len(args) != 1:
        sys.exit("kullanım: python tools/build.py projects/<id> [--final]")
    build(Path(args[0]).resolve(), final="--final" in sys.argv)
