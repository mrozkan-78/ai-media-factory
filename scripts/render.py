"""timeline.json + görseller + ses -> 1080x1920 / 30fps MP4 (Ken Burns + ASS altyazı).

Kullanım: python scripts/render.py <proje_klasörü>
Çıktı: <proje>/<id>.mp4, <proje>/subs.ass
"""
import json
import re
import sys
from pathlib import Path

from PIL import Image, ImageEnhance, ImageFilter

from common import get_logger, load_script, load_settings, run

S = load_settings()
V = S["video"]
W, H, FPS = V["width"], V["height"], V["fps"]
log = get_logger("render")
SCALE = 2  # zoompan titremesini önlemek için 2x çözünürlükte hazırla


def tr_upper(s: str) -> str:
    return s.replace("i", "İ").replace("ı", "I").upper()


def compose(src: Path, dst: Path) -> None:
    """Görseli 9:16 kareye yerleştir: dikeyse tam doldur, yataysa bulanık arka plan + ortada görsel."""
    cw, ch = W * SCALE, H * SCALE
    im = Image.open(src).convert("RGB")
    ar = im.width / im.height
    def cover(img, w, h):
        r = max(w / img.width, h / img.height)
        img = img.resize((round(img.width * r), round(img.height * r)), Image.LANCZOS)
        x, y = (img.width - w) // 2, (img.height - h) // 2
        return img.crop((x, y, x + w, y + h))
    if ar < 0.8:
        canvas = cover(im, cw, ch)
    else:
        bg = cover(im, cw // 4, ch // 4).filter(ImageFilter.GaussianBlur(12)).resize((cw, ch), Image.LANCZOS)
        canvas = ImageEnhance.Brightness(bg).enhance(0.45)
        fw = cw
        fh = round(fw / ar)
        if fh > ch * 0.62:  # çok uzun olmasın; daha büyük göster ve yanlardan kırp
            fh = round(ch * 0.62)
        fg = cover(im, fw, fh) if fh < fw / ar else im.resize((fw, fh), Image.LANCZOS)
        canvas.paste(fg, (0, (ch - fh) // 2 - round(ch * 0.04)))
    canvas.save(dst, quality=92)


def shots_from_timeline(tl: dict) -> list:
    shots = []
    segs = tl["segments"]
    for k, seg in enumerate(segs):
        start, end = seg["start"], seg["end"]
        imgs = seg["images"]
        step = (end - start) / len(imgs)
        for j, img in enumerate(imgs):
            a, b = start + j * step, start + (j + 1) * step
            # mutlak kare sınırları: toplam süre sesle birebir aynı kalır (kayma olmaz)
            shots.append({"img": img, "frames": round(b * FPS) - round(a * FPS)})
    return shots


def ass_time(t: float) -> str:
    cs = round(t * 100)
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def build_ass(tl: dict, title: str, out: Path) -> int:
    st = S["subtitles"]
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Sub,{st['font']},{st['size']},&H00FFFFFF,&H0000E5FF,&H00000000,&H64000000,0,0,0,0,100,100,1,0,1,7,3,2,70,70,{st['margin_v']},1
Style: Title,{st['font']},64,&H0000D7FF,&H00FFFFFF,&H00000000,&H96000000,0,0,0,0,100,100,2,0,3,18,0,8,60,60,190,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [f"Dialogue: 1,{ass_time(0.15)},{ass_time(3.2)},Title,,0,0,0,,{{\\fad(200,250)}}{title}"]
    chunks = []
    for seg in tl["segments"]:  # parçalar bölüm sınırını asla geçmez
        cur = []
        for w in seg["words"]:
            cur.append(w)
            if len(cur) >= st["max_words"] or re.search(r"[.,!?:;…]$", w["w"]):
                chunks.append(cur)
                cur = []
        if cur:
            chunks.append(cur)
    for n, c in enumerate(chunks):
        s = c[0]["s"]
        e = chunks[n + 1][0]["s"] if n + 1 < len(chunks) and chunks[n + 1][0]["s"] - c[-1]["e"] < 0.35 else c[-1]["e"] + 0.15
        # konuşulan kelime sarı vurgulanır (karaoke \k etiketleri, santisaniye)
        parts = []
        for i, w in enumerate(c):
            nxt = c[i + 1]["s"] if i + 1 < len(c) else e
            parts.append(f"{{\\k{max(1, round((nxt - w['s']) * 100))}}}{tr_upper(w['w'])}")
        lines.append(f"Dialogue: 0,{ass_time(s)},{ass_time(e)},Sub,,0,0,0,,{{\\fad(60,0)}}" + " ".join(parts))
    out.write_text(head + "\n".join(lines) + "\n", encoding="utf-8")
    return len(chunks)


def main(project: Path) -> Path:
    script = load_script(project)
    tl = json.loads((project / "timeline.json").read_text(encoding="utf-8"))
    credits = {c["title"]: c["file"] for c in json.loads((project / "credits.json").read_text(encoding="utf-8"))}
    work = project / "render"
    work.mkdir(exist_ok=True)
    clips = []
    for n, sh in enumerate(shots_from_timeline(tl)):
        frame = work / f"frame{n:02d}.jpg"
        compose(project / "images" / credits[sh["img"]], frame)
        frames = max(1, sh["frames"])
        # değişken hareket: yakınlaş / uzaklaş, hafif kaydırma
        zin = n % 2 == 0
        z = "1.0+0.10*on/{f}".format(f=frames) if zin else "1.10-0.10*on/{f}".format(f=frames)
        xdrift = ["iw/2-(iw/zoom/2)", "iw/2-(iw/zoom/2)+on*0.4", "iw/2-(iw/zoom/2)-on*0.4"][n % 3]
        vf = (f"zoompan=z='{z}':x='{xdrift}':y='ih/2-(ih/zoom/2)':d={frames}:s={W}x{H}:fps={FPS},"
              f"scale=out_range=tv,format=yuv420p")
        clip = work / f"clip{n:02d}.mp4"
        run(["ffmpeg", "-y", "-i", str(frame), "-vf", vf, "-frames:v", str(frames),
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", str(clip)])
        clips.append(clip)
    (work / "clips.txt").write_text("".join(f"file '{c.name}'\n" for c in clips), encoding="utf-8")
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "clips.txt", "-c", "copy", "video.mp4"], cwd=work)
    n_chunks = build_ass(tl, script.get("title_overlay", ""), project / "subs.ass")
    out = project / f"{script['id']}.mp4"
    a = S["audio"]
    run(["ffmpeg", "-y", "-i", "render/video.mp4", "-i", "audio/voice.wav",
         "-vf", "scale=out_range=tv,format=yuv420p,ass=subs.ass", "-color_range", "tv", "-af", f"loudnorm=I={a['target_lufs']}:TP=-1.5:LRA=11",
         "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "medium", "-crf", str(V["crf"]),
         "-pix_fmt", "yuv420p", "-r", str(FPS), "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
         "-shortest", "-movflags", "+faststart", out.name], cwd=project)
    log.info("render tamam: %s (%d altyazı parçası, %d plan)", out.name, n_chunks, len(clips))
    return out


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
