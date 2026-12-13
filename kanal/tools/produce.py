"""yt-produce: video.json → MP4 + kalite kontrol (QC). Tek komut, deterministik.

  python tools/produce.py projects/<id> [--final] [--skip-render]
Adımlar:
  1. script_lint  (HATA → dur)
  2. build.py     (ElevenLabs ses önbellekli: metin değişmezse kredi harcanmaz) [--final: taslak etiketi yok,
                   kanal adı yer tutucuysa REDDEDİLİR]
  3. hyperframes render (lint hatası → dur) → loudnorm -14 LUFS (tek sefer, yalnızca burada)
  4. qc.py → out/<id>/qc.json; QC HATASI olan video yayınlanamaz (yt-publish kontrol eder)
Çıktı: out/<id>/video.mp4, out/<id>/qc.json, out/<id>/kontak.jpg
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable


def run(cmd, cwd=ROOT, env=None) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        print(__doc__)
        return 2
    proj = Path(args[0]).resolve()
    final, skip_render = "--final" in sys.argv, "--skip-render" in sys.argv
    pid = proj.name
    out = ROOT / "out" / pid
    out.mkdir(parents=True, exist_ok=True)
    r = run([PY, "tools/script_lint.py", str(proj)])
    print(r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr[-300:])
    if r.returncode:
        print(r.stdout)
        return 1
    r = run([PY, "tools/build.py", str(proj)] + (["--final"] if final else []))
    if r.returncode:
        print("build hatası:\n" + (r.stderr or r.stdout)[-1500:])
        return 1
    warn = [ln for ln in r.stderr.splitlines() if ln.strip().startswith("!")]
    (out / "build_warnings.json").write_text(json.dumps(warn, ensure_ascii=False), encoding="utf-8")
    print(r.stdout.strip().splitlines()[-1])
    video = out / "video.mp4"
    if not skip_render:
        env = dict(os.environ, HYPERFRAMES_NO_TELEMETRY="1", DO_NOT_TRACK="1")
        raw = out / "_ham.mp4"
        npx = "npx.cmd" if os.name == "nt" else "npx"
        r = run([npx, "--prefix", str(ROOT), "hyperframes", "render", ".", "-o", str(raw), "-q", "looks"], cwd=proj, env=env)
        lint = next((ln for ln in r.stdout.splitlines() if "Lint:" in ln), "")
        (out / "render_lint.txt").write_text(lint, encoding="utf-8")
        if not raw.exists() or "0 error" not in lint:
            print("render hatası:", lint, (r.stderr or r.stdout)[-800:])
            return 1
        r = run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(raw), "-c:v", "copy",
                 "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-ar", "48000", "-c:a", "aac", "-b:a", "192k", str(video)])
        raw.unlink(missing_ok=True)
        if r.returncode:
            print("ses normalizasyonu hatası:", r.stderr[-500:])
            return 1
    r = run([PY, "tools/qc.py", str(proj)] + (["--final"] if final else []))
    print(r.stdout.strip())
    return r.returncode


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    sys.exit(main())
