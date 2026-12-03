"""Tarayıcı yüklemesi için 10 MB altı HEVC kopya üretir (Claude in Chrome dosya sınırı 10 MB).

Kullanım: python scripts/upload_copy.py <proje>   -> <proje>/upload_9mb.mp4
Kaynak: render/video.mp4 + audio/mix.wav + subs.ass (render_v2 çıktıları). Gren yok (bit oranı tasarrufu).
"""
import json
import sys
from pathlib import Path

from common import duration, get_logger, run

log = get_logger("upload_copy")
TARGET_MB = 9.4


def make(project: Path) -> Path:
    tl = json.loads((project / "timeline.json").read_text(encoding="utf-8"))
    d = tl["duration"]
    vb = int(TARGET_MB * 8 * 1024 * 1024 / d - 100_000)  # ses ~96k + kap payı
    fc = (f"[0:v]eq=contrast=1.05:saturation=1.06,colorbalance=rs=-0.03:bs=0.04:rh=0.04:bh=-0.03,"
          f"vignette=angle=PI/5[g];color=c=0xFFB000:s=1080x12:r=30[bar];"
          f"[g][bar]overlay=x='-w+w*t/{d:.3f}':y=H-12:shortest=1,"
          f"ass=subs.ass:fontsdir=../../../assets/fonts,format=yuv420p[v]")
    common = ["-filter_complex", fc, "-map", "[v]", "-c:v", "libx265", "-preset", "slow", "-b:v", str(vb)]
    run(["ffmpeg", "-y", "-i", "render/video.mp4", *common, "-x265-params", "pass=1:log-level=error",
         "-an", "-f", "null", "NUL"], cwd=project)
    run(["ffmpeg", "-y", "-i", "render/video.mp4", "-i", "audio/mix.wav", *common,
         "-x265-params", "pass=2:log-level=error", "-map", "1:a", "-tag:v", "hvc1",
         "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-c:a", "aac", "-b:a", "96k", "-ar", "48000",
         "-t", f"{d:.3f}", "-movflags", "+faststart", "upload_9mb.mp4"], cwd=project)
    for f in project.glob("x265_2pass.log*"):
        f.unlink()
    out = project / "upload_9mb.mp4"
    mb = out.stat().st_size / 2**20
    if mb >= 9.9:
        raise RuntimeError(f"Yükleme kopyası çok büyük: {mb:.2f} MB")
    log.info("upload_9mb.mp4 %.2f MB, %.1f sn", mb, duration(out))
    return out


if __name__ == "__main__":
    make(Path(sys.argv[1]).resolve())
