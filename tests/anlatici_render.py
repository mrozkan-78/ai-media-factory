"""Uçtan uca: aynı gerçek senaryo (yayınlanmış bir projenin KOPYASI) üç anlatıcıyla seslendirilir → render_v2 → QC.
YAYIN YOK, analitik DB'ye ve gerçek durum dosyalarına yazılmaz. Çıktı: tests/anlatici_tmp/render_<profil>/
    .venv/Scripts/python.exe tests/anlatici_render.py [kaynak_proje]
"""
import json, re, shutil, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))
import db_guard  # noqa: E402  6.12.2026: üretim DB'sine erişim → ProdDBAccess
db_guard.install()
import narrator, generate_voice as gv, render_v2, quality_check, run_pipeline  # noqa: E402
from common import duration  # noqa: E402

T = ROOT / "tests" / "anlatici_tmp"
T.mkdir(parents=True, exist_ok=True)
narrator.STATE_PATH = T / "narrator_state_render.json"
SRC = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT.parent / "output" / "published" / "2026-12-03_tunguska"


def ass_times(p):
    out = []
    for line in (p / "subs.ass").read_text(encoding="utf-8").splitlines():
        m = re.match(r"Dialogue: \d+,(\d+):(\d+):([\d.]+),(\d+):(\d+):([\d.]+),Sub,", line)
        if m:
            h, mi, s, h2, mi2, s2 = m.groups()
            out.append((int(h) * 3600 + int(mi) * 60 + float(s), int(h2) * 3600 + int(mi2) * 60 + float(s2)))
    return out


res = {}
for prof in ("ahmet", "piper", "emel"):
    p = T / f"render_{prof}"
    if p.exists():
        shutil.rmtree(p)
    shutil.copytree(SRC, p, ignore=shutil.ignore_patterns("*.mp4", "render", "audio", "timeline.json", "subs.ass",
                                                          "qc_report.json", "narrator.json", "rapor.md"))
    s = json.loads((p / "script.json").read_text(encoding="utf-8"))
    s["narrator"] = prof
    (p / "script.json").write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")
    r = {"profil": prof}
    t0 = time.time()
    try:
        gv.main(p); r["ses_sn"] = round(time.time() - t0, 1)
        t1 = time.time(); render_v2.main(p); r["render_sn"] = round(time.time() - t1, 1)
        run_pipeline.write_metadata(p)
        r["qc"] = bool(quality_check.main(p))
        qc = json.loads((p / "qc_report.json").read_text(encoding="utf-8"))
        r["qc_kalan"] = {k: v.get("info") for k, v in qc.get("checks", {}).items() if not v.get("ok")}
        r["qc_madde"] = len(qc.get("checks", {}))
        mp4 = p / f"{s['id']}.mp4"
        tl = json.loads((p / "timeline.json").read_text(encoding="utf-8"))
        r["video_sn"] = round(duration(mp4), 2)
        r["ses_suresi"] = tl["duration"]
        words = [w for sg in tl["segments"] for w in sg["words"]]
        subs = ass_times(p)
        # altyazı olayları kelime zamanlarının içinde mi (±50 ms) ve videonun içinde mi
        r["altyazi_olay"] = len(subs)
        r["altyazi_video_icinde"] = all(e <= r["video_sn"] + 0.05 for _, e in subs)
        r["altyazi_kelimeyle_baslar"] = sum(any(abs(a - w["s"]) < 0.06 for w in words) for a, _ in subs)
        nj = json.loads((p / "narrator.json").read_text(encoding="utf-8"))
        r["narrator_json"] = {k: nj[k] for k in ("profile", "selected", "rule", "fallback_used")}
        r["timeline_narrator"] = tl.get("narrator", {}).get("profile")
    except BaseException as e:
        r["hata"] = f"{type(e).__name__}: {e}"[:500]
    res[prof] = r
    print(json.dumps(r, ensure_ascii=False), flush=True)

(T / "render_sonuc.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
print("BİTTİ")
