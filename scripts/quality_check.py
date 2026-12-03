"""Deterministik kalite kontrol (model çağrısı yok). Çıkış kodu 0 = geçti, 1 = kaldı.

Kullanım: python scripts/quality_check.py <proje_klasörü>
Rapor: <proje>/qc_report.json
"""
import json
import re
import subprocess
import sys
from pathlib import Path

import yaml

from common import ROOT, get_logger, load_script, load_settings, probe, save_json

S = load_settings()
V = S["video"]
log = get_logger("qc")


def _ff(args: list) -> str:
    return subprocess.run(["ffmpeg", "-hide_banner", *args, "-f", "null", "-"], capture_output=True,
                          text=True, encoding="utf-8", errors="replace").stderr


def norm(s: str) -> str:
    return re.sub(r"[^\wçğıöşüâîû]", "", s.lower())


def main(project: Path) -> bool:
    script = load_script(project)
    mp4 = project / f"{script['id']}.mp4"
    checks = {}
    def check(name, ok, info=""):
        checks[name] = {"ok": bool(ok), "info": info}

    check("mp4_var", mp4.exists(), str(mp4.name))
    if not mp4.exists():
        save_json(project / "qc_report.json", checks)
        return False
    p = probe(mp4)
    vs = next((s for s in p["streams"] if s["codec_type"] == "video"), {})
    aus = next((s for s in p["streams"] if s["codec_type"] == "audio"), None)
    dur = float(p["format"]["duration"])
    fps = eval(vs.get("r_frame_rate", "0/1"))  # "30/1"
    check("cozunurluk_1080x1920", (vs.get("width"), vs.get("height")) == (V["width"], V["height"]),
          f"{vs.get('width')}x{vs.get('height')}")
    check("fps_30", abs(fps - V["fps"]) < 0.01, f"{fps:.2f}")
    check("codec_h264_yuv420p", vs.get("codec_name") == "h264" and vs.get("pix_fmt") == "yuv420p",
          f"{vs.get('codec_name')}/{vs.get('pix_fmt')}")
    check("ses_akisi_var", aus is not None, aus and f"{aus['codec_name']} {aus.get('sample_rate')}Hz")
    if script.get("version") == 2:
        rules = yaml.safe_load((ROOT / "config" / "content_rules.yaml").read_text(encoding="utf-8"))["duration"]
        lo, hi = rules["min"], rules["max"]  # kullanıcı kuralı: en az 45 sn
    else:
        lo, hi = V["min_seconds"], V["max_seconds"]
    check("sure_aralikta", lo <= dur <= hi, f"{dur:.2f}s (hedef {lo}-{hi})")
    vd = float(vs.get("duration", dur))
    ad = float(aus.get("duration", 0)) if aus else 0
    check("ses_goruntu_esit_uzunluk", abs(vd - ad) < 0.25, f"video {vd:.2f}s / ses {ad:.2f}s")

    # ses seviyesi ve sessizlik
    vol = _ff(["-i", str(mp4), "-af", "volumedetect", "-vn"])
    mean = float(re.search(r"mean_volume: (-?[\d.]+)", vol).group(1))
    peak = float(re.search(r"max_volume: (-?[\d.]+)", vol).group(1))
    check("ses_seviyesi", -24 <= mean <= -10 and peak <= -0.5, f"ortalama {mean} dB, tepe {peak} dB")
    sil = _ff(["-i", str(mp4), "-af", "silencedetect=n=-45dB:d=1.2", "-vn"])
    n_sil = len(re.findall(r"silence_start", sil))
    check("uzun_sessizlik_yok", n_sil == 0, f"{n_sil} adet >1.2s sessizlik")

    # siyah / donmuş görüntü
    blk = _ff(["-i", str(mp4), "-vf", "blackdetect=d=0.5:pix_th=0.08", "-an"])
    check("siyah_ekran_yok", "black_start" not in blk)
    frz = _ff(["-i", str(mp4), "-vf", "freezedetect=n=0.0005:d=2.5", "-an"])
    check("donmus_goruntu_yok", "freeze_start" not in frz)

    # altyazı = senaryo metni mi? (TTS kelime sınırları senaryoyla birebir eşleşmeli)
    tl = json.loads((project / "timeline.json").read_text(encoding="utf-8"))
    said = norm("".join(w["w"] for s in tl["segments"] for w in s["words"]))
    text = norm("".join(s["text"] for s in script["segments"]))
    check("altyazi_senaryo_eslesmesi", said == text, "" if said == text else f"fark: {len(said)} vs {len(text)} karakter")
    ass = project / "subs.ass"
    check("altyazi_dosyasi", ass.exists() and ass.read_text(encoding="utf-8").count("Dialogue:") > 5)
    # zaman sırası ve okunabilirlik (parça en az 0.25 sn)
    words = [w for s in tl["segments"] for w in s["words"]]
    mono = all(words[i]["s"] <= words[i + 1]["s"] for i in range(len(words) - 1))
    check("kelime_zamanlari_sirali", mono)
    check("altyazi_sesin_icinde", words[-1]["e"] <= dur + 0.05, f"son kelime {words[-1]['e']:.2f}s")

    credits = json.loads((project / "credits.json").read_text(encoding="utf-8"))
    bad = [c["title"] for c in credits if not c["license"]]
    if script.get("version") == 2:
        shots = json.loads((project / "shots.json").read_text(encoding="utf-8"))
        # durağan görseller (YZ/arşiv) en fazla max_shot_seconds; animasyonlu grafikler en fazla 7 sn
        too_long = [f"{s.get('id') or s.get('graphic') or s['kind']}={(s['end'] - s['start']):.1f}s" for s in shots
                    if (s["end"] - s["start"]) > (7.0 if s["kind"] == "graphic" else V["max_shot_seconds"] + 0.3)]
        check("sahne_sureleri", not too_long, ", ".join(too_long) or f"{len(shots)} sahne")
        check("yer_tutucu_yok", not (project / "PLACEHOLDERS_USED").exists(), "YZ görselleri eksik" if (project / "PLACEHOLDERS_USED").exists() else "")
        man = project / "ai" / "manifest.json"
        ai_ids = {s["id"] for s in shots if s["kind"] == "ai"}
        have = {v["id"] for v in json.loads(man.read_text(encoding="utf-8")).values()} if man.exists() else set()
        check("yz_kayitlari", ai_ids <= have, f"eksik: {sorted(ai_ids - have)}" if ai_ids - have else f"{len(ai_ids)} YZ sahnesi")
        srcs = [s.get("title") or s.get("spec", {}).get("title", "") for s in shots]
        srcs = [t for t in srcs if t.startswith("File:")]
        repeated = {t for t in srcs if srcs.count(t) > 1} | {i for i in [s.get("id") for s in shots if s.get("id")] if
                                                               [s.get("id") for s in shots].count(i) > 1}
        check("gorsel_tekrari_yok", not repeated, ", ".join(repeated))
        check("lisanslar_kayitli", not bad and set(srcs) <= {c["title"] for c in credits}, f"{len(credits)} arşiv görseli")
        check("muzik_efekt_miksi", (project / "audio" / "mix.wav").exists())
    else:
        # görsel planı: hiçbir görsel max_shot_seconds'tan uzun kalmamalı
        longest = max((s["end"] - s["start"]) / len(s["images"]) for s in tl["segments"])
        check("gorsel_suresi", longest <= V["max_shot_seconds"] + 0.3, f"en uzun plan {longest:.2f}s")
        check("lisanslar_kayitli", not bad and len(credits) == sum(len(s["images"]) for s in script["segments"]),
              f"{len(credits)} görsel")
    check("kaynak_dosyasi", (ROOT / script["sources_file"]).exists(), script["sources_file"])
    check("dosya_boyutu_<_256MB", mp4.stat().st_size < 256 * 2**20, f"{mp4.stat().st_size / 2**20:.1f} MB")

    ok = all(c["ok"] for c in checks.values())
    save_json(project / "qc_report.json", {"passed": ok, "checks": checks})
    for k, c in checks.items():
        if not c["ok"]:
            log.warning("KALDI %s %s", k, c["info"])
    log.info("QC %s (%d/%d)", "GEÇTİ" if ok else "KALDI", sum(c["ok"] for c in checks.values()), len(checks))
    return ok


if __name__ == "__main__":
    sys.exit(0 if main(Path(sys.argv[1]).resolve()) else 1)
