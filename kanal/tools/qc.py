"""Kalite kontrol (QC): out/<id>/video.mp4'ü ölçer, out/<id>/qc.json yazar. Ölçemediğini GEÇTİ saymaz.

  python tools/qc.py projects/<id> [--final]
Maddeler (eşikler config/kanal.yaml → qc, script):
  süre aralığı · çözünürlük 1080x1920 · ses akışı var · tümleşik ses -14±1 LUFS · gerçek tepe ≤ -1 dBTP
  · en uzun sessizlik · dosya boyutu · siyah kare yok · HyperFrames lint 0 hata · altyazı/ses kelime eşleşmesi
  · YZ etiketi ve "bağlantısı yoktur" ibaresi sayfada · [--final] taslak etiketi yok, kanal adı yer tutucu değil
  · kapak (cover/cover.png) var · metadata.json denetimi (tools/meta_lint.py) geçti
Çıkış kodu: HATA varsa 1.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def ff(args) -> str:
    return subprocess.run(["ffmpeg", "-hide_banner", "-nostats"] + args + ["-f", "null", "-"],
                          capture_output=True, text=True, encoding="utf-8", errors="replace").stderr


def probe(video: Path) -> dict:
    o = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height,r_frame_rate:format=duration,size",
                        "-of", "json", str(video)], capture_output=True, text=True).stdout
    return json.loads(o or "{}")


def main() -> int:
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    proj = Path(a[0]).resolve()
    final = "--final" in sys.argv
    K = yaml.safe_load((ROOT / "config" / "kanal.yaml").read_text(encoding="utf-8"))
    Q, S = K["qc"], K["script"]
    out = ROOT / "out" / proj.name
    video = out / "video.mp4"
    items = []

    def add(name, ok, detail, level="HATA"):
        items.append({"check": name, "status": "GEÇTİ" if ok else level, "detail": detail})

    if not video.exists():
        add("video dosyası", False, f"yok: {video}")
    else:
        p = probe(video)
        streams = p.get("streams", [])
        v = next((s for s in streams if s.get("codec_type") == "video"), {})
        dur = float(p.get("format", {}).get("duration", 0))
        size_mb = int(p.get("format", {}).get("size", 0)) / 1e6
        add("süre", S["min_seconds"] <= dur <= S["max_seconds"], f"{dur:.1f} sn (kural {S['min_seconds']}–{S['max_seconds']})")
        if S["min_seconds"] <= dur <= S["max_seconds"] and not S["target_seconds"][0] <= dur <= S["target_seconds"][1]:
            add("hedef süre", False, f"{dur:.1f} sn hedef {S['target_seconds']} dışında", "UYARI")
        add("çözünürlük", (v.get("width"), v.get("height")) == (Q["width"], Q["height"]), f"{v.get('width')}x{v.get('height')}")
        add("ses akışı", any(s.get("codec_type") == "audio" for s in streams), "ses var" if streams else "okunamadı")
        add("dosya boyutu", 0 < size_mb <= Q["max_size_mb"], f"{size_mb:.1f} MB")
        e = ff(["-i", str(video), "-af", "ebur128=peak=true"]).split("Summary:")[-1]   # yalnız özet bölümü
        mi = re.search(r"I:\s+(-?[\d.]+) LUFS", e)
        mp = re.search(r"Peak:\s+(-?[\d.]+) dBFS", e.split("True peak:")[-1]) if "True peak:" in e else None
        if mi:
            lufs = float(mi.group(1))
            add("ses yüksekliği", abs(lufs - Q["lufs"]) <= Q["lufs_tol"], f"{lufs} LUFS (hedef {Q['lufs']}±{Q['lufs_tol']})")
        else:
            add("ses yüksekliği", False, "ölçülemedi")
        if mp:
            add("gerçek tepe", float(mp.group(1)) <= Q["true_peak_max"], f"{mp.group(1)} dBTP (≤ {Q['true_peak_max']})")
        else:
            add("gerçek tepe", False, "ölçülemedi", "UYARI")
        e = ff(["-i", str(video), "-af", "silencedetect=n=-40dB:d=0.4"])
        sil = [float(x) for x in re.findall(r"silence_duration: ([\d.]+)", e)]
        mx = max(sil) if sil else 0.0
        add("uzun sessizlik", mx <= Q["max_silence"], f"en uzun {mx:.2f} sn (≤ {Q['max_silence']})")
        e = ff(["-i", str(video), "-vf", "blackdetect=d=0.3:pix_th=0.10"])
        bl = re.findall(r"black_start:([\d.]+)", e)
        add("siyah kare", not bl, "yok" if not bl else f"siyah bölüm: {bl[:3]}")
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(video), "-vf",
                        "fps=1/5,scale=216:-1,tile=6x2", "-frames:v", "1", str(out / "kontak.jpg")])
    lint = (out / "render_lint.txt").read_text(encoding="utf-8") if (out / "render_lint.txt").exists() else ""
    add("HyperFrames lint", "0 error" in lint, lint.strip() or "lint çıktısı yok")
    bw = json.loads((out / "build_warnings.json").read_text(encoding="utf-8")) if (out / "build_warnings.json").exists() else []
    add("altyazı/ses eşleşmesi", not bw, "uyarı yok" if not bw else "; ".join(bw)[:300], "UYARI")
    page = (proj / "index.html").read_text(encoding="utf-8") if (proj / "index.html").exists() else ""
    add("YZ etiketi", K["channel"]["ai_label"] in page, K["channel"]["ai_label"])
    add("bağımsızlık ibaresi", "bağlantısı yoktur" in page, K["channel"]["disclaimer"])
    if final:
        add("taslak etiketi yok", "TASLAK" not in page, "final sürüm")
        add("kanal adı", "[kanal adı]" not in page, "yer tutucu kaldırılmış olmalı")
    add("kapak", (proj / "cover" / "cover.png").exists(), "cover/cover.png", "HATA" if final else "UYARI")
    if (proj / "metadata.json").exists():
        r = subprocess.run([sys.executable, str(ROOT / "tools" / "meta_lint.py"), str(proj)], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        add("metadata", r.returncode == 0, (r.stdout.strip().splitlines() or ["?"])[-1])
    else:
        add("metadata", False, "metadata.json yok (yt-seo)", "HATA" if final else "UYARI")
    errs = [i for i in items if i["status"] == "HATA"]
    res = {"project": proj.name, "final": final, "passed": not errs, "items": items}
    (out / "qc.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    for i in items:
        print(f"  {i['status']:6s} {i['check']}: {i['detail']}")
    print(f"QC: {'GEÇTİ' if not errs else 'KALDI'} ({len(errs)} hata) → {out / 'qc.json'}")
    return 0 if not errs else 1


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    sys.exit(main())
