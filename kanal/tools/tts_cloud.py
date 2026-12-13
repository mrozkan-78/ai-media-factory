"""Bulut TTS dinleme denemesi: Google Chirp 3 HD ve ElevenLabs (yalnızca TEST, yayın için değil).

API anahtarları ana depodaki .env'den çalışma anında okunur; değerleri asla yazdırılmaz:
    GOOGLE_TTS_API_KEY=...      (Google Cloud > APIs & Services > Credentials > API key; Text-to-Speech API ile sınırlı)
    ELEVENLABS_API_KEY=...      (elevenlabs.io > Developers > API Keys)

Kullanım (proje: kanal/projects/<id>):
    python tools/tts_cloud.py check
    python tools/tts_cloud.py voices eleven              # hesaptaki ElevenLabs seslerini listeler
    python tools/tts_cloud.py sample projects/p001_anthropic_skills            # varsayılan ses seti
    python tools/tts_cloud.py sample projects/p001_anthropic_skills --only google --voices Charon,Orus
Çıktı: out/ses_test/<motor>_<ses>.mp3 (+ tüm metin tek parça) ve out/ses_test/dinle.html
Maliyet notu: p001 ~700 karakter. Google Chirp 3 HD ayda 1 M karakter ücretsiz; ElevenLabs ücretsiz plan 10.000 kredi/ay
(ticari kullanım YOK — yalnızca deneme). Varsayılan set ~4 ses x 700 = ~2.800 karakter.
"""
import argparse, base64, html, json, os, sys, time
from pathlib import Path
import requests
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]                      # kanal/
MAIN_ENV = Path("C:/Users/Bayram/OneDrive/Desktop/AI-Media-Factory/.env")
load_dotenv(MAIN_ENV, override=False)                           # değerler yazdırılmaz
GKEY, EKEY = os.environ.get("GOOGLE_TTS_API_KEY"), os.environ.get("ELEVENLABS_API_KEY")

GOOGLE_VOICES = ["Charon", "Orus", "Puck", "Fenrir"]            # erkek Chirp 3 HD sesleri (tr-TR-Chirp3-HD-<ad>)
ELEVEN_MODEL = "eleven_multilingual_v2"


def project_text(proj):
    v = json.loads((Path(proj) / "video.json").read_text(encoding="utf-8"))
    parts = []
    for b in v["beats"]:
        s = b.get("say", [])
        parts += [s] if isinstance(s, str) else list(s)
    return " ".join(p.strip() for p in parts if p.strip())


def google_tts(text, voice, rate=1.0):
    r = requests.post("https://texttospeech.googleapis.com/v1/text:synthesize",
                      params={"key": GKEY}, timeout=120,
                      json={"input": {"text": text},
                            "voice": {"languageCode": "tr-TR", "name": f"tr-TR-Chirp3-HD-{voice}"},
                            "audioConfig": {"audioEncoding": "MP3", "speakingRate": rate}})
    if r.status_code != 200:
        raise RuntimeError(f"Google {r.status_code}: {r.text[:300]}")
    return base64.b64decode(r.json()["audioContent"])


def eleven_voices():
    r = requests.get("https://api.elevenlabs.io/v1/voices", headers={"xi-api-key": EKEY}, timeout=60)
    if r.status_code != 200:
        raise RuntimeError(f"ElevenLabs {r.status_code}: {r.text[:300]}")
    return [(v["voice_id"], v["name"], v.get("category", ""), (v.get("labels") or {}).get("gender", ""))
            for v in r.json()["voices"]]


def eleven_tts(text, voice_id, model=ELEVEN_MODEL):
    r = requests.post(f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}",
                      params={"output_format": "mp3_44100_128"}, headers={"xi-api-key": EKEY}, timeout=180,
                      json={"text": text, "model_id": model, "language_code": "tr",
                            "voice_settings": {"stability": 0.45, "similarity_boost": 0.8, "style": 0.3}})
    if r.status_code != 200:
        raise RuntimeError(f"ElevenLabs {r.status_code}: {r.text[:300]}")
    return r.content


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("check")
    pv = sp.add_parser("voices"); pv.add_argument("engine", choices=["eleven"])
    ps = sp.add_parser("sample"); ps.add_argument("proj")
    ps.add_argument("--only", choices=["google", "eleven"], default="eleven")  # karar 13.12: yalnız ElevenLabs
    ps.add_argument("--voices", default="")
    ps.add_argument("--eleven-count", type=int, default=2, help="hazır erkek seslerden kaç tane")
    ps.add_argument("--model", default=ELEVEN_MODEL)
    a = ap.parse_args()

    if a.cmd == "check":
        print("env dosyasi:", "var" if MAIN_ENV.exists() else "YOK")
        print("GOOGLE_TTS_API_KEY:", "tanimli" if GKEY else "YOK")
        print("ELEVENLABS_API_KEY:", "tanimli" if EKEY else "YOK")
        if EKEY:
            try: print("ElevenLabs baglanti: OK,", len(eleven_voices()), "ses")
            except Exception as e: print("ElevenLabs baglanti: HATA", e)
        if GKEY:
            try: google_tts("Merhaba.", GOOGLE_VOICES[0]); print("Google baglanti: OK")
            except Exception as e: print("Google baglanti: HATA", e)
        return
    if a.cmd == "voices":
        if not EKEY: sys.exit("ELEVENLABS_API_KEY yok")
        for vid, name, cat, g in eleven_voices(): print(f"{vid}  {name:24s} {cat:12s} {g}")
        return

    text = project_text(a.proj); out = ROOT / "out" / "ses_test"; out.mkdir(parents=True, exist_ok=True)
    print(f"metin: {len(text)} karakter")
    want = [v for v in a.voices.split(",") if v]
    made = []
    if a.only == "google":
        if not GKEY: print("Google atlandi: GOOGLE_TTS_API_KEY yok")
        else:
            for v in (want or GOOGLE_VOICES[:2]):
                f = out / f"google_{v}.mp3"; f.write_bytes(google_tts(text, v)); made.append((f"Google Chirp 3 HD · {v}", f.name)); print("ok", f.name)
    if a.only == "eleven":
        if not EKEY: print("ElevenLabs atlandi: ELEVENLABS_API_KEY yok")
        else:
            vs = eleven_voices()
            pick = [x for x in vs if x[0] in want or x[1] in want] if want else \
                   ([x for x in vs if x[2] == "cloned"] + [x for x in vs if x[3] == "male" and x[2] == "premade"])[:a.eleven_count]
            for vid, name, cat, _ in pick:
                f = out / f"eleven_{name.split()[0]}.mp3"; f.write_bytes(eleven_tts(text, vid, a.model))
                made.append((f"ElevenLabs · {name} ({cat})", f.name)); print("ok", f.name); time.sleep(1)
    rows = "\n".join(f"<h3>{html.escape(t)}</h3><audio controls src='{n}'></audio>" for t, n in made)
    (out / "dinle.html").write_text(f"<!doctype html><meta charset=utf-8><title>Ses denemesi</title>"
                                    f"<body style='font-family:Segoe UI;max-width:700px;margin:30px auto'>"
                                    f"<h2>Ses denemesi (yalnızca test)</h2><p>{html.escape(text)}</p>{rows}</body>",
                                    encoding="utf-8")
    print("dinle:", out / "dinle.html")


if __name__ == "__main__":
    main()
