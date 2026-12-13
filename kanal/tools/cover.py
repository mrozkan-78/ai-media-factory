"""yt-package kapağı: package.json'daki cover_text (≤4 kelime) + avatar + konu çipi → cover/cover.png (1080x1920)
ve küçük önizleme cover/cover_kucuk.jpg (Shorts akışında görüneceği boyutta okunurluk kontrolü için).

  python tools/cover.py projects/<id>
package.json: {"title": "...", "cover_text": "4 kelime", "cover_accent": "vurgulanan kelime", "cover_chip": "anthropics/skills"}
Kanalın kendi stili (kâğıt zemin, kobalt vurgu, Montserrat); başka bir hesabın kapak dili kopyalanmaz.
"""
from __future__ import annotations

import html
import json
import shutil
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def main(proj: Path) -> int:
    pk = json.loads((proj / "package.json").read_text(encoding="utf-8"))
    K = yaml.safe_load((ROOT / "config" / "kanal.yaml").read_text(encoding="utf-8"))
    text, acc, chip = pk["cover_text"].strip(), pk.get("cover_accent", ""), pk.get("cover_chip", "")
    if len(text.split()) > 4:
        sys.exit(f"cover_text {len(text.split())} kelime (≤4)")
    out = proj / "cover"
    (out / "fonts").mkdir(parents=True, exist_ok=True)
    for f in (ROOT / "vendor" / "fonts").glob("*.ttf"):
        shutil.copy2(f, out / "fonts" / f.name)
    av = Path(K["avatar"]["dir"]) / "base.png"
    if av.exists():
        shutil.copy2(av, out / "avatar.png")
    words = []
    for w in text.split():
        e = html.escape(w)
        words.append(f"<em>{e}</em>" if acc and w.lower().strip(".,!?") == acc.lower() else e)
    doc = f"""<!doctype html><html><head><meta charset="utf-8"><style>
@font-face {{ font-family: M; src: url(fonts/Montserrat-ExtraBold.ttf); font-weight: 800; }}
@font-face {{ font-family: J; src: url(fonts/JetBrainsMono-Bold.ttf); font-weight: 700; }}
html,body {{ margin:0; width:1080px; height:1920px; overflow:hidden; }}
body {{ background:#F5F2EA; background-image: linear-gradient(#e6e1d4 2px, transparent 2px), linear-gradient(90deg, #e6e1d4 2px, transparent 2px);
        background-size: 60px 60px; font-family: M; color:#12151C; position:relative; }}
.t {{ position:absolute; left:70px; right:70px; top:330px; font-size:150px; line-height:1.02; font-weight:800; letter-spacing:-3px; }}
.t em {{ font-style:normal; color:#fff; background:#2B4BFF; padding:0 18px; border-radius:18px; box-shadow: 10px 10px 0 #12151C; }}
.chip {{ position:absolute; left:70px; top:200px; font-family:J; font-size:46px; padding:12px 26px; border:5px solid #12151C;
         border-radius:16px; background:#fff; }}
.av {{ position:absolute; left:50%; bottom:0; width:860px; transform:translateX(-50%); }}
.lbl {{ position:absolute; right:40px; top:40px; font-size:24px; color:#5b6070; font-weight:800; }}
</style></head><body>
{f'<div class="chip">{html.escape(chip)}</div>' if chip else ''}
<div class="t">{' '.join(words)}</div>
{'<img class="av" src="avatar.png">' if av.exists() else ''}
<div class="lbl">{html.escape(K['channel']['ai_label'])}</div>
</body></html>"""
    (out / "cover.html").write_text(doc, encoding="utf-8")
    png = out / "cover.png"
    r = subprocess.run(["node", str(ROOT / "tools" / "shot.mjs"), (out / "cover.html").resolve().as_uri(), str(png),
                        "--w", "1080", "--h", "1920"], capture_output=True, text=True, cwd=ROOT)
    if not png.exists():
        sys.exit("kapak çekilemedi: " + r.stderr[-300:])
    from PIL import Image
    im = Image.open(png).convert("RGB").resize((1080, 1920), Image.LANCZOS)   # shot.mjs 2x çeker
    im.save(png)
    im.resize((180, 320), Image.LANCZOS).save(out / "cover_kucuk.jpg", quality=90)
    print("ok:", png)
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]).resolve()))
