"""Seçilen avatar görselinden (D-1) animasyon katmanları üretir: kesilmiş gövde + ağız açık + göz kapağı.

Kullanım: python tools/avatar_layers.py <avatar.png> <cikis_klasoru>
Çıktılar (kişisel veri: git DIŞINDA tutulur, build.py video.json'daki "avatar.dir" yolundan kopyalar):
  base.png      arka planı silinmiş avatar (RGBA), alt kenar kırpılmış
  mouth.png     ağız-açık katmanı (koyu ağız içi + üst diş şeridi), base ile aynı boyut
  lids.png      göz kapakları (ten rengi + kirpik çizgisi), base ile aynı boyut
  layers.json   ağız ve göz merkezleri (base piksel koordinatı) — GSAP transformOrigin için
Koordinatlar 1024x1024 D-1 görseli için ölçüldü (ağız 513,592 · gözler 440/587,451).
"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

MOUTH = (513, 594)
EYES = [(440, 451), (587, 451)]


def main(src: str, out: str) -> None:
    out_dir = Path(out); out_dir.mkdir(parents=True, exist_ok=True)
    im = Image.open(src).convert("RGB").resize((1024, 1024))
    a = np.asarray(im).astype(int)
    bgc = np.median(np.concatenate([a[:20, :20].reshape(-1, 3), a[:20, -20:].reshape(-1, 3)]), axis=0)
    near = (np.abs(a - bgc).sum(-1) < 40).astype(np.uint8) * 255      # arka plana yakın pikseller
    m = Image.fromarray(near).copy()                                     # copy: numpy-paylaşımlı görüntüde floodfill yazamıyor
    for seed in [(0, 0), (1023, 0), (0, 600), (1023, 600)]:            # kenardan taşma doldurma (beyaz tişörtü korur)
        if m.getpixel(seed) == 255:
            ImageDraw.floodfill(m, seed, 128)
    bg = np.asarray(m) == 128
    alpha = Image.fromarray(((~bg) * 255).astype(np.uint8)).filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(1.2))
    rgba = im.copy(); rgba.putalpha(alpha)
    ys = np.where(np.asarray(alpha).max(1) > 10)[0]; xs = np.where(np.asarray(alpha).max(0) > 10)[0]
    box = (int(xs[0]), int(ys[0]), int(xs[-1]) + 1, 1024)
    rgba.crop(box).save(out_dir / "base.png")

    # ağız açık: koyu iç + üst diş şeridi, kenarları yumuşak
    mo = Image.new("RGBA", (1024, 1024), (0, 0, 0, 0)); d = ImageDraw.Draw(mo)
    x, y = MOUTH
    d.ellipse((x - 34, y - 13, x + 34, y + 19), fill=(74, 28, 32, 255))
    d.rounded_rectangle((x - 18, y - 11, x + 18, y - 5), radius=3, fill=(232, 224, 216, 255))
    d.ellipse((x - 16, y + 6, x + 16, y + 18), fill=(178, 92, 96, 255))          # dil
    mo = mo.filter(ImageFilter.GaussianBlur(0.8))
    mo.crop(box).save(out_dir / "mouth.png")

    # göz kapakları: gözün hemen altındaki ten rengi
    li = Image.new("RGBA", (1024, 1024), (0, 0, 0, 0)); d = ImageDraw.Draw(li)
    for ex, ey in EYES:
        skin = tuple(int(c) for c in np.median(a[ey + 32:ey + 40, ex - 10:ex + 10].reshape(-1, 3), axis=0))
        d.ellipse((ex - 36, ey - 24, ex + 36, ey + 20), fill=skin + (255,))
        d.arc((ex - 34, ey - 14, ex + 34, ey + 16), 10, 170, fill=(30, 22, 26, 255), width=5)
    li = li.filter(ImageFilter.GaussianBlur(1.0))
    li.crop(box).save(out_dir / "lids.png")

    bx, by = box[0], box[1]
    meta = {"size": [box[2] - box[0], box[3] - box[1]], "mouth": [x - bx, y - by],
            "eyes": [[ex - bx, ey - by] for ex, ey in EYES], "source": Path(src).name}
    (out_dir / "layers.json").write_text(json.dumps(meta), encoding="utf-8")
    print("ok", meta)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
