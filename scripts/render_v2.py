"""v2 montaj: sahne bazlı klipler + geçişler + marka katmanları + müzik/efekt miksajı.

Kullanım: python scripts/render_v2.py <proje>   (önce generate_voice, fetch_images, generate_images)
Çıktı: <proje>/<id>.mp4, subs.ass, shots.json, audio/mix.wav
"""
import json
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageEnhance, ImageFilter

import graphics
import motion
import sound_design as sd
import style_manager
from common import ROOT, get_logger, load_script, load_settings, run

S = load_settings()
W, H, FPS = 1080, 1920, 30
T_FR = 8  # geçiş süresi (kare)
FORCE_GFX = "--gfx" in sys.argv  # grafik kodu değiştiyse grafik kliplerini yeniden üret
log = get_logger("render_v2")
AMBER_ASS = "&H0000B0FF&"
STYLE = style_manager.default_style()
GRADES = {
    "warm": "eq=contrast=1.05:saturation=1.06,colorbalance=rs=-0.03:bs=0.04:rh=0.04:bh=-0.03,vignette=angle=PI/5,noise=alls=3:allf=t",
    "cool": "eq=contrast=1.06:saturation=1.0,colorbalance=rs=-0.04:bs=0.06:rm=-0.02:bm=0.03,vignette=angle=PI/5,noise=alls=3:allf=t",
    "archive": "eq=contrast=1.08:saturation=0.6:gamma=0.97,colorbalance=rs=0.06:gs=0.02:bs=-0.06:rm=0.04:bm=-0.04,"
               "vignette=angle=PI/4,noise=alls=7:allf=t",
    "punch": "eq=contrast=1.12:saturation=1.12,vignette=angle=PI/4.5,noise=alls=2:allf=t",
    "neutral": "eq=contrast=1.04:saturation=1.03,vignette=angle=PI/6",
}


def ass_col(hexrgb, alpha=0):
    """#RRGGBB -> ASS &HAABBGGRR&"""
    h = hexrgb.lstrip("#")
    return f"&H{alpha:02X}{h[4:6]}{h[2:4]}{h[0:2]}&".upper().replace("&H", "&H", 1)


def ass_font(fname):
    """Font dosyası -> (ASS aile adı, kalın bayrağı). libass fontsdir içinden aile adıyla eşleştirir."""
    from fontTools.ttLib import TTFont
    t = TTFont(str(ROOT / "assets" / "fonts" / fname))
    fam, sub = t["name"].getDebugName(1), (t["name"].getDebugName(2) or "")
    return fam, -1 if "Bold" in sub else 0


STYLE_HASH = "0"


def apply_style(style):
    global STYLE, T_FR, AMBER_ASS, STYLE_HASH
    import hashlib
    STYLE = style
    STYLE_HASH = hashlib.md5(json.dumps({k: style.get(k) for k in ("palette", "fonts")}, sort_keys=True).encode()).hexdigest()[:6]
    T_FR = int(style.get("transitions", {}).get("frames", 8))
    AMBER_ASS = ass_col(style["palette"]["accent"])
    graphics.apply_style(style)
SFX_GAIN = {"morse": 0.55, "crackle": 0.35, "whoosh": 0.35, "boom": 0.55, "impact": 0.5, "ping": 0.3, "tick": 0.45,
            "power_down": 0.5, "hum": 0.22, "wind": 0.25, "riser": 0.35, "note": 0.35, "pencil": 0.3,
            "typewriter": 0.4, "glitch": 0.3, "heartbeat": 0.6, "paper": 0.4, "reveal": 0.3, "sub_drop": 0.55}


# ---------------- zamanlama ----------------
def plan_shots(script, tl):
    shots = []
    for seg, ts in zip(script["segments"], tl["segments"]):
        ws = [sh.get("w", 1.0) for sh in seg["shots"]]
        tot = sum(ws)
        t = ts["start"]
        for sh, w in zip(seg["shots"], ws):
            d = (ts["end"] - ts["start"]) * w / tot
            shots.append({**sh, "start": t, "end": t + d, "chapter": seg["chapter"]})
            t += d
    # kare sınırları (toplam = ses süresi)
    for sh in shots:
        sh["f0"], sh["f1"] = round(sh["start"] * FPS), round(sh["end"] * FPS)
        sh["frames"] = sh["f1"] - sh["f0"]
    return shots


# ---------------- görsel hazırlama ----------------
def compose(src: Path, dst: Path, grade=True):
    """9:16 tuval (2x): dikey görsel tam doldurur; yatay görsel bulanık arka plan üstünde."""
    cw, ch = W * 2, H * 2
    im = Image.open(src).convert("RGB")

    def cover(img, w, h):
        r = max(w / img.width, h / img.height)
        img = img.resize((round(img.width * r), round(img.height * r)), Image.LANCZOS)
        x, y = (img.width - w) // 2, (img.height - h) // 2
        return img.crop((x, y, x + w, y + h))

    if im.width / im.height < 0.8:
        canvas = cover(im, cw, ch)
    else:
        bg = cover(im, cw // 4, ch // 4).filter(ImageFilter.GaussianBlur(14)).resize((cw, ch), Image.LANCZOS)
        canvas = ImageEnhance.Brightness(bg).enhance(0.4)
        fh = min(round(cw * im.height / im.width), int(ch * 0.6))
        fg = cover(im, cw, fh)
        canvas.paste(fg, (0, (ch - fh) // 2 - int(ch * 0.05)))
    canvas = ImageEnhance.Sharpness(canvas).enhance(1.15)
    canvas.save(dst, quality=93)


def motion_vf(kind, n):
    N = max(n, 1)
    u = f"(on/{N})"
    cx, cy = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    m = {
        "zoom_in": (f"1+0.12*{u}", cx, cy),
        "zoom_out": (f"1.14-0.12*{u}", cx, cy),
        "push_fast": (f"1+0.22*(1-pow(1-{u},2))", cx, cy),
        "pan_right": ("1.18", f"(iw-iw/zoom)*{u}", cy),
        "pan_left": ("1.18", f"(iw-iw/zoom)*(1-{u})", cy),
        "rise": ("1.18", cx, f"(ih-ih/zoom)*(1-{u})"),
        "shake": (f"1.10+0.05*{u}", f"{cx}+24*sin(on*1.9)*exp(-on/14)", f"{cy}+18*cos(on*2.3)*exp(-on/14)"),
    }
    z, x, y = m.get(kind, m["zoom_in"])
    return f"zoompan=z='{z}':x='{x}':y='{y}':d={N}:s={W}x{H}:fps={FPS}"


def encode_frames(frames_iter, n, out: Path):
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                          "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "16",
                          "-pix_fmt", "yuv420p", str(out)], stdin=subprocess.PIPE)
    for im in frames_iter:
        p.stdin.write(im.tobytes())
    p.stdin.close()
    if p.wait() != 0:
        raise RuntimeError(f"grafik kodlama hatası: {out.name}")


def make_clip(sh, k, project, work, credits, extra):
    n = sh["frames"] + extra
    key = sh.get("id") or sh.get("graphic") or sh["kind"]
    ph = sh["kind"] == "ai" and not (project / "ai" / f"{sh['id']}_{sh.get('pick', 0)}.png").exists()
    # önbellek: aynı sahne + aynı kare sayısı + aynı kaynak ise yeniden üretme
    sty = f"_{STYLE['id']}_{STYLE_HASH}" if sh["kind"] == "graphic" else f"_{sh.get('motion', 'zoom_in')}"
    out = work / f"clip{k:02d}_{key}_{sh.get('pick', 0)}_{n}{sty}{'_ph' if ph else ''}.mp4"
    if out.exists() and sh["kind"] != "graphic" or (out.exists() and not FORCE_GFX):
        return out
    if sh["kind"] == "graphic":
        spec = dict(sh.get("spec", {}))
        if spec.get("title", "").startswith("File:"):
            spec["path"] = str(project / "images" / credits[spec["title"]])
        fn = graphics.GRAPHICS[sh["graphic"]]
        main = max(sh["frames"] - 1, 1)
        encode_frames((fn(min(i / main, 1.0), spec) for i in range(n)), n, out)
        return out
    if sh["kind"] == "ai":
        src = project / "ai" / f"{sh['id']}_{sh.get('pick', 0)}.png"
        if not src.exists():  # yer tutucu: QC bunu yakalar, yayınlanamaz
            log.warning("YZ görseli yok, yer tutucu: %s", sh["id"])
            src = work / f"placeholder_{sh['id']}.png"
            im = graphics.GRAPHICS["end_card"](1.0, {"title": "YZ GÖRSELİ\nBEKLENİYOR", "subtitle": sh["id"]})
            im.save(src)
            (project / "PLACEHOLDERS_USED").write_text("yer tutucu kullanıldı\n", encoding="utf-8")
    else:
        src = project / "images" / credits[sh["title"]]
    frame = work / f"frame{k:02d}.jpg"
    compose(src, frame)
    mv = sh.get("motion", "zoom_in")
    if motion.is_parallax(mv) and not ph:
        try:  # 2.5D paralaks: yerel derinlik modeli + GPU
            im = Image.open(frame)
            dep = motion.depth_map(im, work / f"depth_{key}_{sh.get('pick', 0)}.npy")
            encode_frames(motion.parallax_frames(im, dep, mv, n, W, H), n, out)
            return out
        except Exception as e:  # model/GPU sorunu: klasik harekete düş, videoyu durdurma
            log.warning("paralaks başarısız (%s: %s) → zoompan", sh.get("id") or key, e)
            out.unlink(missing_ok=True)
            mv = "push_fast" if mv == "parallax_in" else "zoom_in"
    run(["ffmpeg", "-y", "-i", str(frame), "-vf", motion_vf(mv, n) +
         ",scale=out_range=tv,format=yuv420p", "-frames:v", str(n), "-c:v", "libx264", "-preset", "veryfast",
         "-crf", "16", str(out)])
    return out


def join_clips(shots, clips, work):
    """xfade zinciri: bölüm değişiminde kayarak, diğerlerinde yumuşak geçiş."""
    T = T_FR / FPS
    inputs, parts, last = [], [], "[0:v]"
    for c in clips:
        inputs += ["-i", str(c.name)]
    off = 0
    for k in range(1, len(clips)):
        off += shots[k - 1]["frames"] / FPS
        tr = STYLE.get("transitions", {})
        trans = tr.get("chapter", "smoothleft") if shots[k]["chapter"] != shots[k - 1]["chapter"] else tr.get("normal", "fade")
        lab = f"[v{k}]"
        parts.append(f"{last}[{k}:v]xfade=transition={trans}:duration={T:.4f}:offset={off:.4f}{lab}")
        last = lab
    (work / "xfade.txt").write_text(";".join(parts), encoding="utf-8")
    run(["ffmpeg", "-y", *inputs, "-/filter_complex", "xfade.txt", "-map", last, "-c:v", "libx264",
         "-preset", "veryfast", "-crf", "15", "-pix_fmt", "yuv420p", "video.mp4"], cwd=work)


# ---------------- altyazı ve marka katmanları ----------------
def ass_time(t):
    cs = max(0, round(t * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def tr_upper(s):
    return s.replace("i", "İ").replace("ı", "I").upper()


def build_ass(script, tl, shots, out: Path, total):
    pal, fo, su = STYLE["palette"], STYLE["fonts"], STYLE["subs"]
    sf, sb = ass_font(fo["sub"])
    bf, bb = ass_font(fo["bold"])
    tf, tb = ass_font(fo["semi"])
    white, acc, bg = ass_col(pal["text"]), AMBER_ASS, ass_col(pal["bg"])
    size, mv = int(fo.get("sub_size", 74)), int(su.get("margin_v", 420))
    mode = su.get("mode", "outline")
    if mode == "box":  # yarı saydam koyu kutu üstünde metin
        sub = f"Style: Sub,{sf},{size - 6},{white},{white},{ass_col(pal['bg'], 0x30)},{ass_col(pal['bg'], 0x30)},{sb},0,0,0,100,100,0,0,3,16,0,2,90,90,{mv},1"
    elif mode == "karaoke":  # konuşulan kelime vurgu rengine döner (\\k): Primary=söylenen, Secondary=bekleyen
        sub = f"Style: Sub,{sf},{size},{acc},{white},&H00000000&,&H90000000&,{sb},0,0,0,100,100,0,0,1,6,3,2,80,80,{mv},1"
    else:
        sub = f"Style: Sub,{sf},{size},{white},{white},&H00000000&,&H90000000&,{sb},0,0,0,100,100,0,0,1,6,3,2,80,80,{mv},1"
    ch_align, ch_ml = (8, 48) if STYLE.get("chapter_pos") == "topcenter" else (7, 48)
    ch_mv = 120 if STYLE.get("bar") == "top" else 92
    sub_styles = "\n".join([
        sub,
        f"Style: Chapter,{bf},36,{acc},{white},{ass_col(pal['bg'], 0x40)},{ass_col(pal['bg'], 0x40)},{bb},0,0,0,100,100,2,0,3,14,0,{ch_align},{ch_ml},48,{ch_mv},1",
        f"Style: AiTag,{tf},22,&H40FFFFFF&,&H00FFFFFF&,&H70000000&,&H70000000&,{tb},0,0,0,100,100,1,0,3,8,0,9,40,40,{ch_mv + 8},1",
    ])
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
{sub_styles}

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ev = []
    # bölüm etiketleri (ardışık aynı bölümler birleşir)
    cur, c0 = None, 0.0
    for sh in shots + [{"chapter": None, "start": total}]:
        if sh["chapter"] != cur:
            if cur:
                ev.append(f"Dialogue: 2,{ass_time(c0 + 0.15)},{ass_time(sh['start'])},Chapter,,0,0,0,,{{\\fad(180,120)}}{cur}")
            cur, c0 = sh["chapter"], sh["start"]
    # YZ etiketi
    for sh in shots:
        if sh["kind"] == "ai":
            ev.append(f"Dialogue: 2,{ass_time(sh['start'] + 0.2)},{ass_time(sh['end'])},AiTag,,0,0,0,,{{\\fad(150,100)}}TEMSİLÎ GÖRSEL · YZ")
    # altyazılar: 2-3 kelime, vurgu amber, hafif büyüme ile giriş
    n_chunks = 0
    nmax = int(su.get("words", 3))
    upper = su.get("case", "upper") == "upper"
    anim = {"pop": "{\\fscx86\\fscy86\\t(0,110,\\fscx100\\fscy100)\\fad(40,0)}",
            "fade": "{\\fad(90,40)}", "slide": "{\\fad(60,0)\\frx18\\t(0,140,\\frx0)}",
            "none": ""}.get(su.get("anim", "pop"), "")
    for seg, ts in zip(script["segments"], tl["segments"]):
        emph = set(seg.get("emph", []))
        chunks, c = [], []
        for w in ts["words"]:
            c.append(w)
            if len(c) >= nmax or re.search(r"[.,!?:;…]$", w["w"]) or (len(c) == 2 and len(c[0]["w"]) + len(c[1]["w"]) > 18):
                chunks.append(c)
                c = []
        if c:
            chunks.append(c)
        for i, ch in enumerate(chunks):
            s = ch[0]["s"]
            e = chunks[i + 1][0]["s"] if i + 1 < len(chunks) else ch[-1]["e"] + 0.2
            words = []
            for j, w in enumerate(ch):
                t = tr_upper(w["w"]) if upper else w["w"]
                if mode == "karaoke":  # kelime süresi = bir sonraki kelimenin başlangıcına kadar (duraklar dahil)
                    nxt = ch[j + 1]["s"] if j + 1 < len(ch) else w["e"]
                    t = f"{{\\k{max(1, round((nxt - w['s']) * 100))}}}{t}"
                elif w["w"] in emph or re.search(r"\d", w["w"]):
                    t = f"{{\\c{AMBER_ASS}}}{t}{{\\c{white}}}"
                words.append(t)
            if mode == "karaoke" and ch[0]["s"] > s:
                words[0] = f"{{\\k{round((ch[0]['s'] - s) * 100)}}}" + words[0]
            ev.append(f"Dialogue: 1,{ass_time(s)},{ass_time(e)},Sub,,0,0,0,,{anim}" + " ".join(words))
            n_chunks += 1
    out.write_text(head + "\n".join(ev) + "\n", encoding="utf-8")
    return n_chunks


# ---------------- ses miksajı ----------------
def to48(path: Path, out: Path):
    run(["ffmpeg", "-y", "-i", str(path), "-ac", "2", "-ar", "48000", str(out)])
    return sd.load(out)


def build_mix(project, shots, total):
    adir = project / "audio"
    voice = to48(adir / "voice.wav", adir / "voice48.wav")
    n = int(total * sd.SR) + sd.SR
    voice = np.pad(voice, ((0, max(0, n - len(voice))), (0, 0)))[:n]
    voice = voice / (np.max(np.abs(voice)) + 1e-9) * 0.7
    import zlib  # müzik tohumu video id'sinden: her video farklı akor sırası/tempo, yeniden render'da aynı
    seed = zlib.crc32(project.name.encode()) % 100000 + 10
    sd.music(total + 1, adir / "music.wav", mood=STYLE.get("music", "gerilim"), seed=seed)
    music = sd.load(adir / "music.wav")
    music = np.pad(music, ((0, max(0, n - len(music))), (0, 0)))[:n]
    # ducking: konuşma zarfına göre müziği kıs
    env = np.abs(voice[:, 0])
    k = int(0.25 * sd.SR)
    c = np.concatenate([[0], np.cumsum(env)])  # kayan ortalama, O(n)
    env = np.interp(np.arange(len(env)), np.arange(len(env) - k + 1) + k // 2, (c[k:] - c[:-k]) / k)
    env = np.clip(env / (np.percentile(env, 95) + 1e-9), 0, 1)
    music_gain = 0.20 - 0.12 * env
    mix = voice + music * music_gain[:, None]
    lib = ROOT / "assets" / "sfx"
    vdir = adir / "sfx"  # bu videoya özgü efekt varyantları (her kullanımda farklı)
    vdir.mkdir(exist_ok=True)
    used = {}
    for sh in shots:
        name = sh.get("sfx")
        if not name:
            continue
        used[name] = used.get(name, 0) + 1
        if name in sd.SFX:
            fx = sd.sfx_variant(name, (seed * 31 + zlib.crc32(name.encode()) + used[name] * 977) % 2**31, vdir)
        else:
            fx = sd.load(lib / f"{name}.wav")
        i = int(max(0, sh["start"] - (0.15 if name == "whoosh" else 0)) * sd.SR)
        fx = fx[: n - i] * SFX_GAIN.get(name, 0.3)
        # efekt sahne bitiminde sönsün
        L = len(fx)
        lim = int((sh["end"] - sh["start"] + 0.4) * sd.SR)
        if L > lim:
            fade = np.ones(L)
            fade[lim:] = 0
            fade[max(0, lim - int(0.3 * sd.SR)):lim] = np.linspace(1, 0, lim - max(0, lim - int(0.3 * sd.SR)))
            fx = fx * fade[:, None]
        mix[i:i + len(fx)] += fx
    sd.save(adir / "mix.wav", mix[: int(total * sd.SR)])


# ---------------- ana akış ----------------
def main(project: Path):
    script = load_script(project)
    tl = json.loads((project / "timeline.json").read_text(encoding="utf-8"))
    credits = {c["title"]: c["file"] for c in json.loads((project / "credits.json").read_text(encoding="utf-8"))}
    total = tl["duration"]
    apply_style(style_manager.load_project_style(project))
    log.info("stil: %s", STYLE["id"])
    (project / "PLACEHOLDERS_USED").unlink(missing_ok=True)
    shots = plan_shots(script, tl)
    (project / "shots.json").write_text(json.dumps(shots, ensure_ascii=False, indent=1), encoding="utf-8")
    work = project / "render"
    work.mkdir(exist_ok=True)
    clips = []
    for k, sh in enumerate(shots):
        extra = T_FR if k < len(shots) - 1 else 0
        clips.append(make_clip(sh, k, project, work, credits, extra))
        log.info("klip %02d %s %.2fs", k, sh.get("id") or sh.get("graphic") or sh["kind"], sh["frames"] / FPS)
    join_clips(shots, clips, work)
    n_sub = build_ass(script, tl, shots, project / "subs.ass", total)
    build_mix(project, shots, total)
    out = f"{script['id']}.mp4"
    grade = GRADES.get(STYLE.get("grade", "warm"), GRADES["warm"])
    acc = STYLE["palette"]["accent"].lstrip("#")
    bar = STYLE.get("bar", "bottom")
    # ilerleme çubuğu: vurgu renginde şerit soldan kayarak dolar (overlay x her karede hesaplanır)
    if bar == "none":
        fc = f"[0:v]{grade},ass=subs.ass:fontsdir=../../../assets/fonts[v]"
    else:
        y = "0" if bar == "top" else "H-12"
        fc = (f"[0:v]{grade}[g];color=c=0x{acc}:s={W}x12:r={FPS}[bar];"
              f"[g][bar]overlay=x='-w+w*t/{total:.3f}':y={y}:shortest=1,"
              f"ass=subs.ass:fontsdir=../../../assets/fonts[v]")
    run(["ffmpeg", "-y", "-i", "render/video.mp4", "-i", "audio/mix.wav",
         "-filter_complex", fc, "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
         "-map", "[v]", "-map", "1:a", "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-maxrate", "10M", "-bufsize", "20M", "-pix_fmt", "yuv420p",
         "-color_range", "tv", "-r", str(FPS), "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-t", f"{total:.3f}",
         "-movflags", "+faststart", out], cwd=project)
    log.info("render tamam: %s (%d sahne, %d altyazı)", out, len(shots), n_sub)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
