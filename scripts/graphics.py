"""Marka kimliğine uygun animasyonlu grafikler (harita, şema, sayaç, kart). Model çağrısı yok.

Her grafik: fn(p, spec) -> PIL.Image (1080x1920), p = 0..1 ilerleme.
render_v2 kareleri ffmpeg'e borulayarak klip üretir.
"""
import json
import math
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

from common import ROOT

W, H = 1080, 1920
SS = 2  # süper örnekleme (kenar yumuşatma)
NAVY = (11, 18, 32)
NAVY2 = (22, 34, 58)
LAND = (30, 46, 74)
LAND_EDGE = (58, 82, 120)
AMBER = (255, 176, 0)
WHITE = (240, 244, 250)
GREY = (140, 155, 180)
RED = (235, 70, 60)
FONT_DIR = ROOT / "assets" / "fonts"
FONT_FILES = {"ExtraBold": "Montserrat-ExtraBold.ttf", "Bold": "Montserrat-Bold.ttf", "SemiBold": "Montserrat-SemiBold.ttf"}
FONT_SCALE = 1.0  # dar/geniş fontlar için boyut düzeltmesi (stil paketinden)


def _rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def apply_style(style: dict) -> None:
    """Stil paketindeki renk ve fontları bu modülün globallerine uygular (render_v2 çağırır)."""
    global NAVY, NAVY2, LAND, LAND_EDGE, AMBER, WHITE, GREY, FONT_SCALE
    p = style.get("palette", {})
    NAVY = _rgb(p.get("bg", "#0B1220"))
    NAVY2 = _rgb(p.get("bg2", "#16223A"))
    LAND = _rgb(p.get("land", "#1E2E4A"))
    LAND_EDGE = _rgb(p.get("land_edge", "#3A5278"))
    AMBER = _rgb(p.get("accent", "#FFB000"))
    WHITE = _rgb(p.get("text", "#F0F4FA"))
    GREY = _rgb(p.get("grey", "#8C9BB4"))
    f = style.get("fonts", {})
    FONT_FILES.update({"ExtraBold": f.get("display", FONT_FILES["ExtraBold"]),
                       "Bold": f.get("bold", FONT_FILES["Bold"]), "SemiBold": f.get("semi", FONT_FILES["SemiBold"])})
    FONT_SCALE = float(f.get("gfx_scale", 1.0))
    font.cache_clear()


@lru_cache(maxsize=64)
def font(size, weight="ExtraBold"):
    return ImageFont.truetype(str(FONT_DIR / FONT_FILES[weight]), max(8, round(size * SS * FONT_SCALE)))


def ease(p):
    p = max(0.0, min(1.0, p))
    return p * p * (3 - 2 * p)


def ease_out(p):
    p = max(0.0, min(1.0, p))
    return 1 - (1 - p) ** 3


def seg(p, a, b):
    """p'nin [a,b] aralığındaki yerel ilerlemesi."""
    return max(0.0, min(1.0, (p - a) / max(b - a, 1e-6)))


def canvas():
    im = Image.new("RGB", (W * SS, H * SS), NAVY)
    d = ImageDraw.Draw(im)
    # hafif dikey degrade
    for y in range(0, H * SS, 8):
        k = y / (H * SS)
        c = tuple(int(NAVY[i] + (NAVY2[i] - NAVY[i]) * (1 - abs(k - 0.45) * 1.6)) for i in range(3))
        d.rectangle([0, y, W * SS, y + 8], fill=c)
    return im, d


def finish(im, glow=None):
    """2x -> 1x küçült; ışıma katmanını bulanıklaştırıp ekle."""
    out = im.reduce(SS)
    if glow is not None:
        out = ImageChops.add(out, glow.reduce(SS).filter(ImageFilter.GaussianBlur(14)))
    return out


def S(v):
    return int(v * SS)


def text(d, xy, s, size, fill=None, weight="ExtraBold", anchor="mm", alpha=1.0, spacing=0):
    if alpha <= 0:
        return
    fill = WHITE if fill is None else fill
    f = font(size, weight)
    col = fill if alpha >= 1 else tuple(int(NAVY[i] + (fill[i] - NAVY[i]) * alpha) for i in range(3))
    align = "center" if anchor[0] == "m" else ("right" if anchor[0] == "r" else "left")
    d.text((S(xy[0]), S(xy[1])), s, font=f, fill=col, anchor=anchor, spacing=S(spacing), align=align)


def tag(d, x, y, s, size=34, alpha=1.0):
    """Amber zemin üzerinde lacivert etiket (marka 'konum kartı' öğesi)."""
    f = font(size)
    l, t, r, b = d.textbbox((S(x), S(y)), s, font=f, anchor="lm")
    pad = S(18)
    if alpha > 0:
        bg = tuple(int(NAVY[i] + (AMBER[i] - NAVY[i]) * alpha) for i in range(3))
        d.rounded_rectangle([l - pad, t - pad * 0.8, r + pad, b + pad * 0.8], radius=S(10), fill=bg)
        d.text((S(x), S(y)), s, font=f, fill=NAVY, anchor="lm")


# ---------------- harita ----------------
@lru_cache(maxsize=2)
def geo(name):
    return json.loads((ROOT / "assets" / "maps" / name).read_text(encoding="utf-8"))


class Proj:
    def __init__(self, lon0, lon1, lat0, lat1, box):
        self.lon0, self.lon1, self.lat0, self.lat1 = lon0, lon1, lat0, lat1
        self.box = box  # (x, y, w, h) piksel
        self.k = math.cos(math.radians((lat0 + lat1) / 2))

    def __call__(self, lon, lat):
        x, y, w, h = self.box
        return (S(x + (lon - self.lon0) / (self.lon1 - self.lon0) * w),
                S(y + (self.lat1 - lat) / (self.lat1 - self.lat0) * h))

    @staticmethod
    def fit(lon0, lon1, lat0, lat1, x, y, w):
        k = math.cos(math.radians((lat0 + lat1) / 2))
        h = w * (lat1 - lat0) / ((lon1 - lon0) * k)
        return Proj(lon0, lon1, lat0, lat1, (x, y, w, h))


def draw_land(d, pr, name="ne_50m_admin_0_countries.geojson", borders=True):
    for f in geo(name)["features"]:
        g = f["geometry"]
        polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
        for poly in polys:
            ring = poly[0]
            lons = [c[0] for c in ring]
            lats = [c[1] for c in ring]
            if max(lons) < pr.lon0 - 5 or min(lons) > pr.lon1 + 5 or max(lats) < pr.lat0 - 5 or min(lats) > pr.lat1 + 5:
                continue
            pts = [pr(lo, la) for lo, la in ring]
            d.polygon(pts, fill=LAND, outline=LAND_EDGE if borders else LAND, width=S(1.2))


def clip_map(im, box):
    """Harita kutusunun dışını zemine döndür (yumuşak kenarlı)."""
    x, y, w, h = box
    mask = Image.new("L", im.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([S(x), S(y), S(x + w), S(y + h)], radius=S(28), fill=255)
    bg, _ = canvas()
    return Image.composite(im, bg, mask)


def partial_line(d, pts, p, fill, width):
    """Çoklu çizgiyi p oranında çiz (animasyonlu çizim)."""
    L = [math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1)]
    tot, acc = sum(L), 0
    target = tot * p
    for i, l in enumerate(L):
        if acc >= target:
            break
        a, b = pts[i], pts[i + 1]
        f = min(1, (target - acc) / l) if l else 1
        d.line([a, (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f)], fill=fill, width=width)
        acc += l


def dot(d, xy, r, fill, ring=0.0):
    x, y = xy
    d.ellipse([x - S(r), y - S(r), x + S(r), y + S(r)], fill=fill)
    if ring > 0:
        R = S(r + 40 * ring)
        a = int(255 * (1 - ring))
        d.ellipse([x - R, y - R, x + R, y + R], outline=fill + (a,) if len(fill) == 3 else fill, width=S(3))


# ---------------- grafikler ----------------
def g_telegraph_network(p, spec):
    im, d = canvas()
    glow = Image.new("RGB", im.size, (0, 0, 0))
    gd = ImageDraw.Draw(glow)
    text(d, (540, 250), "1859'UN İNTERNETİ", 64, AMBER, alpha=ease(seg(p, 0, .15)))
    text(d, (540, 330), "Telgraf ağı", 40, GREY, "SemiBold", alpha=ease(seg(p, .05, .2)))
    panels = [
        ("KUZEY AMERİKA", Proj.fit(-92, -66, 35, 47.5, 70, 430, 940),
         {"Boston": (-71.06, 42.36), "New York": (-74.0, 40.71), "Philadelphia": (-75.16, 39.95),
          "Washington": (-77.04, 38.9), "Portland": (-70.26, 43.66), "Chicago": (-87.63, 41.88),
          "Pittsburgh": (-79.99, 40.44), "Buffalo": (-78.88, 42.89), "Montreal": (-73.57, 45.5)},
         [("Portland", "Boston"), ("Boston", "New York"), ("New York", "Philadelphia"), ("Philadelphia", "Washington"),
          ("New York", "Buffalo"), ("Buffalo", "Chicago"), ("Philadelphia", "Pittsburgh"), ("Pittsburgh", "Chicago"),
          ("Boston", "Montreal"), ("Montreal", "Buffalo")]),
        ("AVRUPA", Proj.fit(-8, 22, 41, 56, 70, 1180, 940),
         {"Londra": (-0.13, 51.5), "Paris": (2.35, 48.86), "Brüksel": (4.35, 50.85), "Berlin": (13.4, 52.52),
          "Viyana": (16.37, 48.21), "Hamburg": (9.99, 53.55), "Lyon": (4.83, 45.76), "Milano": (9.19, 45.46),
          "Amsterdam": (4.9, 52.37), "Münih": (11.58, 48.14)},
         [("Londra", "Paris"), ("Londra", "Amsterdam"), ("Paris", "Brüksel"), ("Brüksel", "Berlin"),
          ("Amsterdam", "Hamburg"), ("Hamburg", "Berlin"), ("Berlin", "Viyana"), ("Paris", "Lyon"), ("Lyon", "Milano"),
          ("Milano", "Münih"), ("Münih", "Viyana")]),
    ]
    for pi, (label, pr, cities, links) in enumerate(panels):
        x, y, w, h = pr.box
        layer, ld = canvas()
        draw_land(ld, pr)
        mask = Image.new("L", im.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle([S(x), S(y), S(x + w), S(y + h)], radius=S(28), fill=255)
        im.paste(layer, (0, 0), mask)
        d.rounded_rectangle([S(x), S(y), S(x + w), S(y + h)], radius=S(28), outline=LAND_EDGE, width=S(2))
        tag(d, x + 30, y + 50, label, 30)
        base = .15 + pi * .3
        for li, (a, b) in enumerate(links):
            lp = ease(seg(p, base + li * 0.035, base + li * 0.035 + 0.12))
            if lp > 0:
                partial_line(d, [pr(*cities[a]), pr(*cities[b])], lp, AMBER, S(4))
                partial_line(gd, [pr(*cities[a]), pr(*cities[b])], lp, (150, 95, 0), S(10))
        for ci, (n, ll) in enumerate(cities.items()):
            a = ease(seg(p, base + ci * 0.02, base + ci * 0.02 + 0.08))
            if a > 0:
                xy = pr(*ll)
                dot(d, xy, 7 * a, WHITE)
                if n in ("Boston", "Portland", "New York", "Londra", "Paris", "Berlin", "Chicago", "Viyana"):
                    text(d, (xy[0] / SS + 14, xy[1] / SS - 18), n, 24, WHITE, "Bold", "lm", a)
    return finish(im, glow)


def g_location_card(p, spec):
    im, d = canvas()
    b = spec.get("bounds", [-8, 3, 49.5, 56])  # lon0, lon1, lat0, lat1
    pr = Proj.fit(b[0], b[1], b[2], b[3], 190, 260, 700)
    draw_land(d, pr)
    x, y, w, h = pr.box
    lon, lat = spec.get("pin", (-0.17, 51.24))
    a = ease_out(seg(p, .1, .35))
    xy = pr(lon, lat)
    ring = (p * 2.2) % 1
    dot(d, xy, 12 * a, AMBER, ring if a >= 1 else 0)
    if a > 0:
        text(d, (xy[0] / SS + 24, xy[1] / SS), spec.get("pin_label", "Redhill"), 34, WHITE, "Bold", "lm", a)
    slide = ease_out(seg(p, 0, .3))
    cy = 1110 + (1 - slide) * 120
    text(d, (540, cy), spec["title"], 92, AMBER, alpha=slide)
    text(d, (540, cy + 100), spec["subtitle"], 44, WHITE, "SemiBold", alpha=ease(seg(p, .15, .4)))
    return finish(im)


def g_sun_earth(p, spec):
    im, d = canvas()
    glow = Image.new("RGB", im.size, (0, 0, 0))
    gd = ImageDraw.Draw(glow)
    sx, sy, ex, ey = 300, 380, 300, 1130
    gd.ellipse([S(sx - 170), S(sy - 170), S(sx + 170), S(sy + 170)], fill=(200, 110, 0))
    d.ellipse([S(sx - 120), S(sy - 120), S(sx + 120), S(sy + 120)], fill=(255, 190, 60))
    text(d, (sx, sy + 175), "GÜNEŞ", 36, AMBER)
    d.ellipse([S(ex - 70), S(ey - 70), S(ex + 70), S(ey + 70)], fill=(40, 110, 200))
    d.ellipse([S(ex - 40), S(ey - 50), S(ex + 20), S(ey + 10)], fill=(60, 150, 90))
    text(d, (ex, ey + 115), "DÜNYA", 36, WHITE)
    # yol
    for yy in range(sy + 220, ey - 90, 36):
        d.line([S(sx), S(yy), S(sx), S(yy + 16)], fill=GREY, width=S(3))
    text(d, (sx + 40, 760), "150 milyon km", 38, WHITE, "SemiBold", "lm")
    # bulut ilerler
    cp = ease(seg(p, .1, .8))
    cy = sy + 150 + (ey - 230 - sy) * cp
    for r, c in ((90, (120, 60, 10)), (60, (200, 110, 20))):
        gd.ellipse([S(sx - r * 1.4), S(cy - r), S(sx + r * 1.4), S(cy + r)], fill=c)
    # metinler
    a1 = ease(seg(p, .05, .25))
    text(d, (720, 560), "Normalde: 2–4 gün", 42, GREY, "Bold", alpha=a1)
    if p > .45:
        k = ease(seg(p, .45, .55))
        w = d.textlength("Normalde: 2–4 gün", font=font(46, "Bold"))
        d.line([S(720) - w / 2, S(560), S(720) - w / 2 + w * k, S(560)], fill=RED, width=S(6))
    hrs = int(round(17 * ease(seg(p, .1, .8))))
    a2 = ease(seg(p, .5, .65))
    text(d, (720, 680), f"≈ {hrs} SAAT", 80, AMBER, alpha=a2)
    return finish(im, glow)


def g_aurora_map(p, spec):
    im, d = canvas()
    glow = Image.new("RGB", im.size, (0, 0, 0))
    gd = ImageDraw.Draw(glow)
    pr = Proj.fit(-165, -45, -12, 62, 40, 520, 1000)
    draw_land(d, pr, borders=False)
    text(d, (540, 300), "KUTUP IŞIKLARI", 66, AMBER, alpha=ease(seg(p, 0, .15)))
    text(d, (540, 385), "1–2 Eylül 1859'da görüldüğü yerler", 36, GREY, "SemiBold", alpha=ease(seg(p, .05, .2)))
    # ekvator
    a = ease(seg(p, .55, .7))
    if a > 0:
        y = pr(-165, 0)[1]
        for xx in range(S(40), S(40 + 1000 * a), S(30)):
            d.line([xx, y, xx + S(16), y], fill=AMBER, width=S(3))
        text(d, (60, y / SS + 30), "EKVATOR", 28, AMBER, "Bold", "lm", a)
    # aurora bandı (kuzey)
    band = ease(seg(p, .0, .2))
    for lat, c in ((58, (40, 200, 120)), (52, (30, 150, 90))):
        pts = [pr(lo, lat + 2 * math.sin(lo / 9 + p * 6)) for lo in range(-165, -44, 3)]
        gd.line(pts, fill=tuple(int(v * band) for v in c), width=S(26))
    places = spec.get("places", [("Hawaii", -157.8, 21.3), ("Küba", -79.5, 22.0), ("Kolombiya", -74.1, 4.7)])
    for i, (n, lo, la) in enumerate(places):
        q = seg(p, .2 + i * .15, .35 + i * .15)
        if q > 0:
            xy = pr(lo, la)
            gd.ellipse([xy[0] - S(40), xy[1] - S(40), xy[0] + S(40), xy[1] + S(40)], fill=(20, 160, 90))
            dot(d, xy, 11, (80, 255, 160), (p * 2 + i * .3) % 1)
            text(d, (xy[0] / SS + 22, xy[1] / SS), n.upper(), 34, WHITE, "ExtraBold", "lm", ease(q))
    return finish(im, glow)


def box(d, cx, cy, w, h, s, a, hl=False):
    if a <= 0:
        return
    fill = tuple(int(NAVY[i] + ((AMBER if hl else LAND)[i] - NAVY[i]) * a) for i in range(3))
    d.rounded_rectangle([S(cx - w / 2), S(cy - h / 2), S(cx + w / 2), S(cy + h / 2)], radius=S(22), fill=fill,
                        outline=LAND_EDGE if not hl else None, width=S(2))
    text(d, (cx, cy), s, 40, NAVY if hl else WHITE, "ExtraBold", alpha=a, spacing=8)


def arrow(d, x, y0, y1, p, col=None):
    col = AMBER if col is None else col
    if p <= 0:
        return
    y = y0 + (y1 - y0) * p
    d.line([S(x), S(y0), S(x), S(y)], fill=col, width=S(6))
    if p > .9:
        d.polygon([(S(x - 18), S(y - 22)), (S(x + 18), S(y - 22)), (S(x), S(y + 4))], fill=col)


def g_cause_chain(p, spec):
    im, d = canvas()
    text(d, (540, 250), spec.get("title", "NEDEN KIVILCIM ÇIKTI?"), 58, AMBER, alpha=ease(seg(p, 0, .12)))
    steps = spec.get("steps", ["Güneş'ten gelen\nplazma bulutu", "Dünya'nın manyetik\nalanı sarsılır",
                               "Değişen alan, uzun\ntellerde akım oluşturur", "Kıvılcım, çöken hatlar,\nelektrik çarpması"])
    ys = [430, 690, 950, 1210]
    for i, (s, y) in enumerate(zip(steps, ys)):
        a = ease_out(seg(p, .08 + i * .2, .2 + i * .2))
        box(d, 540, y, 860, 190, s, a, hl=(i == len(steps) - 1))
        if i < len(steps) - 1:
            arrow(d, 540, y + 100, ys[i + 1] - 104, ease(seg(p, .17 + i * .2, .28 + i * .2)))
    return finish(im)


def g_boston_portland(p, spec):
    im, d = canvas()
    glow = Image.new("RGB", im.size, (0, 0, 0))
    gd = ImageDraw.Draw(glow)
    pr = Proj.fit(-74.5, -67.5, 40.8, 45.6, 60, 520, 960)
    draw_land(d, pr)
    b, pt = pr(-71.06, 42.36), pr(-70.26, 43.66)
    lp = ease(seg(p, .1, .5))
    partial_line(gd, [b, pt], lp, (170, 110, 0), S(16))
    partial_line(d, [b, pt], lp, AMBER, S(6))
    for n, xy in (("BOSTON", b), ("PORTLAND", pt)):
        dot(d, xy, 12, WHITE)
        text(d, (xy[0] / SS - 24, xy[1] / SS), n, 36, WHITE, "ExtraBold", "rm")
    # akım darbeleri
    if lp >= 1:
        for k in range(3):
            q = (p * 3 + k / 3) % 1
            xy = (b[0] + (pt[0] - b[0]) * q, b[1] + (pt[1] - b[1]) * q)
            gd.ellipse([xy[0] - S(18), xy[1] - S(18), xy[0] + S(18), xy[1] + S(18)], fill=(255, 220, 120))
    a = ease(seg(p, .45, .6))
    y0 = 230
    tag(d, 90, y0, "PİL: YOK", 40, a)
    tag(d, 90, y0 + 95, "GÜÇ: GÜNEŞ FIRTINASI", 40, ease(seg(p, .55, .7)))
    tag(d, 90, y0 + 190, "SÜRE: ~2 SAAT", 40, ease(seg(p, .65, .8)))
    return finish(im, glow)


def g_title_card(p, spec):
    im, d = canvas()
    glow = Image.new("RGB", im.size, (0, 0, 0))
    gd = ImageDraw.Draw(glow)
    k = ease_out(seg(p, 0, .25))
    size = int(110 * (0.85 + 0.15 * k))
    gd.ellipse([S(300 - 40), S(640 - 40), S(420 + 40), S(760 + 40)], fill=(int(140 * k), int(80 * k), 0))
    # simge: güneş -> dalgalar -> dünya
    d.ellipse([S(300), S(640), S(420), S(760)], fill=(255, 190, 60))
    for i in range(3):
        a = ease(seg(p, .15 + i * .08, .3 + i * .08))
        if a > 0:
            d.arc([S(420 + i * 50), S(620), S(520 + i * 50), S(780)], -60, 60, fill=AMBER, width=S(6))
    d.ellipse([S(660), S(660), S(740), S(740)], fill=(40, 110, 200))
    text(d, (540, 1000), spec["title"], size, AMBER, alpha=k)
    text(d, (540, 1130), spec["subtitle"], 44, WHITE, "SemiBold", alpha=ease(seg(p, .2, .45)), spacing=10)
    return finish(im, glow)


def g_timeline(p, spec):
    im, d = canvas()
    x0, x1, y = 160, 920, 700
    years = [(1859, "Carrington"), (1989, "Quebec"), (2012, "Kıl payı")]
    lp = ease(seg(p, 0, .5))
    d.line([S(x0), S(y), S(x0 + (x1 - x0) * lp), S(y)], fill=GREY, width=S(6))
    text(d, ((x0 + 540) / 2, y + 40), "130 yıl", 26, GREY, "SemiBold", alpha=ease(seg(p, .2, .35)))
    for i, (yr, lab) in enumerate(years):
        x = x0 + (x1 - x0) * i / 2  # eşit aralık (ölçeksiz)
        a = ease(seg(p, i * .22, i * .22 + .12))
        hl = yr == spec.get("highlight", 1989)
        dot(d, (S(x), S(y)), 18 if hl else 12, AMBER if hl else WHITE)
        text(d, (x, y - 70), str(yr), 46 if hl else 38, AMBER if hl else WHITE, alpha=a)
        text(d, (x, y + 60), lab, 30, GREY, "SemiBold", alpha=a)
    k = ease_out(seg(p, .5, .75))
    text(d, (540, 1020 + (1 - k) * 80), spec["title"], 80, AMBER, alpha=k)
    text(d, (540, 1120 + (1 - k) * 80), spec["subtitle"], 46, WHITE, "SemiBold", alpha=k)
    return finish(im)


def g_counter(p, spec):
    im, d = canvas()
    glow = Image.new("RGB", im.size, (0, 0, 0))
    gd = ImageDraw.Draw(glow)
    a1 = ease(seg(p, 0, .1))
    v1 = int(round(90 * ease_out(seg(p, 0, .4))))
    text(d, (540, 470), f"{v1}", 200, AMBER, alpha=a1)
    text(d, (540, 620), "SANİYEDE ŞEBEKE ÇÖKTÜ", 46, WHITE, alpha=a1)
    a2 = ease(seg(p, .45, .55))
    v2 = 6 * ease_out(seg(p, .45, .85))
    text(d, (540, 860), f"{v2:.1f}".replace(".", ",").replace(",0", "") + " MİLYON", 120, AMBER, alpha=a2)
    text(d, (540, 990), "KİŞİ ELEKTRİKSİZ KALDI", 46, WHITE, alpha=a2)
    # söndükçe kararan ızgara ışıkları
    for i in range(24):
        x, y = 140 + (i % 8) * 115, 1080 + (i // 8) * 70
        on = (i * 0.618) % 1 > ease(seg(p, .4, .9))
        d.rectangle([S(x), S(y), S(x + 60), S(y + 40)], fill=(255, 210, 120) if on else (40, 48, 64))
    return finish(im, glow)


def g_orbit(p, spec):
    im, d = canvas()
    glow = Image.new("RGB", im.size, (0, 0, 0))
    gd = ImageDraw.Draw(glow)
    cx, cy = 540, 900
    a3 = ease(seg(p, .8, .95))
    text(d, (540, 260), "23 TEMMUZ 2012", 66, AMBER, alpha=ease(seg(p, 0, .12)))
    text(d, (540, 345), "Güneş kendi ekseninde döner (≈27 gün)", 34, GREY, "SemiBold", alpha=ease(seg(p, .05, .2)) * (1 - a3))
    gd.ellipse([S(cx - 150), S(cy - 150), S(cx + 150), S(cy + 150)], fill=(190, 100, 0))
    d.ellipse([S(cx - 100), S(cy - 100), S(cx + 100), S(cy + 100)], fill=(255, 190, 60))
    R = 300
    d.ellipse([S(cx - R), S(cy - R), S(cx + R), S(cy + R)], outline=LAND_EDGE, width=S(3))
    ea = math.radians(90)  # Dünya altta
    ex, ey = cx + R * math.cos(ea), cy + R * math.sin(ea)
    d.ellipse([S(ex - 34), S(ey - 34), S(ex + 34), S(ey + 34)], fill=(40, 110, 200))
    text(d, (ex, ey + 70), "DÜNYA", 34, WHITE)
    # patlama bölgesi: 1 hafta önce Dünya'ya bakıyordu, sonra döndü
    rot = ease(seg(p, .15, .45))
    ang = ea - math.radians(90) * rot  # ~1 haftalık dönüş (≈90°)
    rx, ry = cx + 100 * math.cos(ang), cy + 100 * math.sin(ang)
    dot(d, (S(rx), S(ry)), 14, RED)
    if rot > .02:
        d.arc([S(cx - 140), S(cy - 140), S(cx + 140), S(cy + 140)], math.degrees(ang), math.degrees(ea), fill=GREY, width=S(4))
    # 1 hafta önce: hayalet yön
    a0 = ease(seg(p, .1, .25)) * (1 - ease(seg(p, .45, .55)) * .6)
    if a0 > 0:
        for rr in range(130, R - 40, 30):
            x0, y0 = cx + rr * math.cos(ea), cy + rr * math.sin(ea)
            d.ellipse([S(x0 - 4), S(y0 - 4), S(x0 + 4), S(y0 + 4)], fill=tuple(int(v * a0) for v in (255, 120, 100)))
        text(d, (cx + 40, cy + 210), "1 hafta önce", 32, (255, 140, 120), "Bold", "lm", a0)
    # gerçek patlama: Dünya'yı ıskalar
    bp = ease(seg(p, .55, .9))
    if bp > 0:
        L = 100 + (R + 200) * bp
        for wdt, c in ((90, (150, 60, 10)), (50, (230, 120, 20))):
            x2, y2 = cx + L * math.cos(ang), cy + L * math.sin(ang)
            gd.line([S(rx), S(ry), S(x2), S(y2)], fill=c, width=S(wdt))
        text(d, (cx + 260 * math.cos(ang) + 40, cy + 260 * math.sin(ang) - 80), "PATLAMA", 38, AMBER, "ExtraBold", "mm", bp)
    text(d, (540, 440), "Dünya'yı ıskaladı", 60, WHITE, alpha=a3)
    return finish(im, glow)


def g_end_card(p, spec):
    im, d = canvas()
    k = ease_out(seg(p, 0, .3))
    text(d, (540, 820 + (1 - k) * 60), spec["title"], 76, WHITE, alpha=k, spacing=16)
    d.line([S(540 - 200 * k), S(1110), S(540 + 200 * k), S(1110)], fill=AMBER, width=S(6))
    text(d, (540, 1190), spec.get("subtitle", "Düşünceni yorumlara yaz"), 42, AMBER, "Bold", alpha=ease(seg(p, .3, .5)))
    return finish(im)


@lru_cache(maxsize=8)
def _img(path):
    return Image.open(path).convert("RGB")


def _place(im, src, cx, cy, w, zoom=1.0, focus=(0.5, 0.5), max_h=1100):
    """src'yi w genişliğinde, focus noktasına doğru zoom ile yerleştir; kutu dikdörtgenini döndür."""
    h = min(round(w * src.height / src.width), max_h)
    # kaynakta görünür pencere
    vw, vh = src.width / zoom, min(src.height, src.width * h / w) / zoom
    fx, fy = focus[0] * src.width, focus[1] * src.height
    x0 = min(max(fx - vw / 2, 0), src.width - vw)
    y0 = min(max(fy - vh / 2, 0), src.height - vh)
    crop = src.crop((int(x0), int(y0), int(x0 + vw), int(y0 + vh))).resize((S(w), S(h)), Image.BILINEAR)
    X, Y = S(cx - w / 2), S(cy - h / 2)
    im.paste(crop, (X, Y))
    return (X, Y, S(w), S(h)), (x0, y0, vw, vh)


def g_image_marks(p, spec):
    im, d = canvas()
    src = _img(spec["path"])
    mx = sum(m[0] for m in spec["marks"]) / len(spec["marks"])
    my = sum(m[1] for m in spec["marks"]) / len(spec["marks"])
    z = 1 + 1.2 * ease(seg(p, 0.05, 0.6))
    (X, Y, w, h), (x0, y0, vw, vh) = _place(im, src, 540, 900, 1000, z, (mx, my), max_h=1000)
    d.rectangle([X, Y, X + w, Y + h], outline=AMBER, width=S(3))
    for i, ((u, v), lab) in enumerate(zip(spec["marks"], spec.get("labels", []))):
        q = ease(seg(p, 0.45 + i * 0.12, 0.65 + i * 0.12))
        if q <= 0:
            continue
        px = X + (u * src.width - x0) / vw * w
        py = Y + (v * src.height - y0) / vh * h
        r = S(70)
        d.arc([px - r, py - r, px + r, py + r], -90, -90 + 360 * q, fill=AMBER, width=S(7))
        text(d, (px / SS + 90, py / SS - 60), lab, 54, AMBER, alpha=q)
    tag(d, 70, 260, spec.get("caption", ""), 36, ease(seg(p, 0.1, 0.3)))
    text(d, (70, 340), "Arşiv · Kamu malı", 28, GREY, "SemiBold", "lm", ease(seg(p, 0.15, 0.35)))
    return finish(im)


def g_framed_image(p, spec):
    im, d = canvas()
    src = _img(spec["path"])
    z = 1 + 0.12 * ease(p)
    a = ease_out(seg(p, 0, 0.25))
    (X, Y, w, h), _ = _place(im, src, 540, 860 + (1 - a) * 60, 900, z)
    d.rectangle([X - S(10), Y - S(10), X + w + S(10), Y + h + S(10)], outline=WHITE, width=S(4))
    tag(d, 90, 260, spec.get("caption", ""), 36, ease(seg(p, 0.15, 0.35)))
    text(d, (90, 340), spec.get("note", ""), 30, GREY, "SemiBold", "lm", ease(seg(p, 0.2, 0.4)))
    return finish(im)


# ---------------- genel amaçlı grafikler (her konuda kullanılabilir) ----------------
def g_stat_cards(p, spec):
    """spec: title, items=[[büyük değer, açıklama], ...] (en fazla 4), tag (ops.)"""
    im, d = canvas()
    if spec.get("title"):
        text(d, (540, 260), spec["title"], 56, AMBER, alpha=ease(seg(p, 0, .12)))
    items = spec["items"][:4]
    y0 = 420
    for i, (val, lab) in enumerate(items):
        a = ease_out(seg(p, .08 + i * .16, .22 + i * .16))
        if a <= 0:
            continue
        y = y0 + i * 215 + (1 - a) * 40
        d.rounded_rectangle([S(110), S(y), S(970), S(y + 180)], radius=S(24), fill=LAND, outline=LAND_EDGE, width=S(2))
        text(d, (540, y + 72), val, 72, AMBER, alpha=a)
        text(d, (540, y + 140), lab, 34, WHITE, "SemiBold", alpha=a)
    if spec.get("tag"):
        tag(d, 110, 1290 - 60, spec["tag"], 34, ease(seg(p, .7, .85)))
    return finish(im)


def g_timeline2(p, spec):
    """spec: title, events=[[yıl, açıklama], ...] dikey zaman çizelgesi; highlight=indeks"""
    im, d = canvas()
    if spec.get("title"):
        text(d, (540, 230), spec["title"], 56, AMBER, alpha=ease(seg(p, 0, .1)))
    ev = spec["events"]
    hl = spec.get("highlight", -1)
    x, y0, y1 = 340, 360, 1260
    step = (y1 - y0) / max(len(ev) - 1, 1)
    lp = ease(seg(p, .05, .6))
    d.line([S(x), S(y0), S(x), S(y0 + (y1 - y0) * lp)], fill=GREY, width=S(5))
    for i, (yr, lab) in enumerate(ev):
        y = y0 + i * step
        a = ease(seg(p, .05 + i * .55 / len(ev), .15 + i * .55 / len(ev)))
        if a <= 0:
            continue
        on = i == hl
        dot(d, (S(x), S(y)), 20 if on else 12, AMBER if on else WHITE)
        text(d, (x - 40, y), str(yr), 44 if on else 36, AMBER if on else WHITE, "ExtraBold", "rm", a)
        text(d, (x + 45, y), lab, 36 if on else 32, WHITE if on else GREY, "Bold" if on else "SemiBold", "lm", a)
    return finish(im)


def g_verdict(p, spec):
    """spec: title, subtitle, verdict (ör. 'ÇÜRÜDÜ'), crossed=True → başlık kırmızı çizgiyle üstü çizilir"""
    im, d = canvas()
    k = ease_out(seg(p, 0, .25))
    text(d, (540, 560), spec.get("kicker", "TEORİ"), 38, GREY, "Bold", alpha=k)
    text(d, (540, 680), spec["title"], 80, WHITE, alpha=k, spacing=10)
    if spec.get("crossed", True):
        c = ease(seg(p, .35, .55))
        if c > 0:
            w = d.textlength(spec["title"].split("\n")[0], font=font(80))
            d.line([S(540) - w / 2 - S(20), S(680), S(540) - w / 2 - S(20) + (w + S(40)) * c, S(680)], fill=RED, width=S(10))
    v = ease_out(seg(p, .5, .7))
    if v > 0:
        tag(d, 540 - 160, 880, spec.get("verdict", "ÇÜRÜDÜ"), 56, v)
    text(d, (540, 1080), spec.get("subtitle", ""), 40, WHITE, "SemiBold", alpha=ease(seg(p, .55, .75)), spacing=10)
    return finish(im)


def g_versus(p, spec):
    """spec: title, left=[başlık, madde...], right=[başlık, madde...]"""
    im, d = canvas()
    text(d, (540, 250), spec.get("title", ""), 56, AMBER, alpha=ease(seg(p, 0, .12)))
    for side, (cx, items, col) in enumerate(((290, spec["left"], (60, 160, 110)), (790, spec["right"], RED))):
        a = ease_out(seg(p, .1 + side * .3, .3 + side * .3))
        if a <= 0:
            continue
        top = 380 + (1 - a) * 40
        d.rounded_rectangle([S(cx - 230), S(top), S(cx + 230), S(top + 880)], radius=S(26), fill=LAND,
                            outline=col, width=S(4))
        text(d, (cx, top + 80), items[0], 44, col if side else (120, 230, 160), alpha=a, spacing=6)
        for j, it in enumerate(items[1:]):
            b = ease(seg(p, .25 + side * .3 + j * .06, .4 + side * .3 + j * .06))
            text(d, (cx, top + 250 + j * 210), it, 32, WHITE, "SemiBold", alpha=b, spacing=8)
    vs = ease_out(seg(p, .35, .5))
    if vs > 0:
        d.ellipse([S(540 - 60 * vs), S(820 - 60 * vs), S(540 + 60 * vs), S(820 + 60 * vs)], fill=AMBER)
        text(d, (540, 820), "VS", 44, NAVY, alpha=vs)
    return finish(im)


# ---------------- format grafikleri (3.12.2026: anlatı formatları için) ----------------
def wrap(s, size, weight, maxw):
    """Metni piksel genişliğine göre satırlara böl (elle \\n de korunur)."""
    f = font(size, weight)
    out = []
    for para in s.split("\n"):
        line = ""
        for w in para.split():
            t = (line + " " + w).strip()
            if f.getlength(t) <= S(maxw) or not line:
                line = t
            else:
                out.append(line)
                line = w
        out.append(line)
    return "\n".join(out)


def g_clue_card(p, spec):
    """spec: n (3/2/1), label ('İPUCU'), text, note (ops.) — büyük sayı + ipucu metni (üç ipucu formatı)"""
    im, d = canvas()
    glow = Image.new("RGB", im.size, (0, 0, 0))
    gd = ImageDraw.Draw(glow)
    k = ease_out(seg(p, 0, .22))
    size = int(380 * (1.25 - .25 * k))
    gd.ellipse([S(540 - 210 * k), S(640 - 210 * k), S(540 + 210 * k), S(640 + 210 * k)],
               fill=tuple(int(c * .35 * k) for c in AMBER))
    text(d, (540, 640), str(spec.get("n", 1)), size, AMBER, alpha=k)
    text(d, (540, 330), spec.get("label", "İPUCU"), 52, WHITE, "Bold", alpha=ease(seg(p, .05, .2)), spacing=8)
    ln = ease(seg(p, .2, .4))
    d.line([S(540 - 260 * ln), S(900), S(540 + 260 * ln), S(900)], fill=AMBER, width=S(5))
    body = wrap(spec.get("text", ""), 50, "Bold", 860)
    a = ease_out(seg(p, .3, .5))
    text(d, (540, 1060 + (1 - a) * 40), body, 50, WHITE, "Bold", alpha=a, spacing=14)
    if spec.get("note"):
        text(d, (540, 1330), spec["note"], 32, GREY, "SemiBold", alpha=ease(seg(p, .5, .65)))
    return finish(im, glow)


def g_year_stamp(p, spec):
    """spec: year ('1908'), place, note (ops.) — tam ekran tarih geçişi; rakamlar dönerek yerine oturur"""
    im, d = canvas()
    year = str(spec.get("year", ""))
    k = ease_out(seg(p, 0, .35))
    shown = ""
    for i, ch in enumerate(year):
        lock = seg(p, .05 + i * .07, .12 + i * .07)
        if ch.isdigit() and lock < 1:
            shown += str((int(ch) + int((1 - lock) * 23 + p * 50)) % 10)
        else:
            shown += ch
    text(d, (540, 820), shown, 230 if len(year) <= 4 else 150, AMBER, alpha=ease(seg(p, 0, .08)))
    w = ease(seg(p, .3, .5))
    d.line([S(540 - 300 * w), S(980), S(540 + 300 * w), S(980)], fill=WHITE, width=S(4))
    text(d, (540, 1070 + (1 - k) * 30), spec.get("place", ""), 58, WHITE, alpha=ease(seg(p, .35, .55)), spacing=8)
    if spec.get("note"):
        text(d, (540, 1180), wrap(spec["note"], 36, "SemiBold", 860), 36, GREY, "SemiBold",
             alpha=ease(seg(p, .45, .65)), spacing=10)
    return finish(im)


def g_question_card(p, spec):
    """spec: question, a, b, hint (ops., 'Yorumlara A ya da B yaz') — iki şıklı izleyici sorusu (final)"""
    im, d = canvas()
    q = wrap(spec["question"], 62, "ExtraBold", 900)
    k = ease_out(seg(p, 0, .2))
    text(d, (540, 470 + (1 - k) * 40), q, 62, WHITE, alpha=k, spacing=14)
    for i, (lab, body) in enumerate((("A", spec["a"]), ("B", spec["b"]))):
        a = ease_out(seg(p, .2 + i * .15, .38 + i * .15))
        if a <= 0:
            continue
        y = 780 + i * 300 + (1 - a) * 40
        d.rounded_rectangle([S(110), S(y), S(970), S(y + 240)], radius=S(26), fill=LAND,
                            outline=AMBER if i == 0 else LAND_EDGE, width=S(4))
        d.ellipse([S(150), S(y + 70), S(250), S(y + 170)], fill=AMBER)
        text(d, (200, y + 120), lab, 54, NAVY, alpha=a)
        text(d, (290, y + 120), wrap(body, 46, "Bold", 640), 46, WHITE, "Bold", "lm", a, spacing=8)
    # 6.12.2026: ipucu kartların ÜSTÜNDE (y=1460'ta altyazı bandının arkasında kalıyordu — A/B final testi kontak sayfası)
    text(d, (540, 690), spec.get("hint", "Yorumlara A ya da B yaz"), 40, AMBER, "Bold", alpha=ease(seg(p, .55, .7)))
    return finish(im)


def g_quote_card(p, spec):
    """spec: quote, source, tag (ops., 'BELGE') — belgeden alıntı, daktilo gibi yazılır"""
    im, d = canvas()
    a = ease_out(seg(p, 0, .15))
    top = 520 + (1 - a) * 40
    paper = tuple(int(LAND[i] * .6 + WHITE[i] * .08) for i in range(3))
    d.rounded_rectangle([S(90), S(top), S(990), S(top + 680)], radius=S(18), fill=paper, outline=LAND_EDGE, width=S(3))
    if spec.get("tag", "BELGE"):
        tag(d, 130, top - 10, spec.get("tag", "BELGE"), 34, a)
    text(d, (150, top + 120), "“", 150, AMBER, alpha=a, anchor="lm")
    q = wrap(spec["quote"], 58, "Bold", 780)
    n = int(len(q) * ease(seg(p, .12, .7)))
    text(d, (150, top + 200), q[:n], 58, WHITE, "Bold", "la", 1.0, spacing=18)
    text(d, (950, top + 610), "— " + spec.get("source", ""), 32, GREY, "Bold", "rm", ease(seg(p, .7, .85)))
    return finish(im)


GRAPHICS = {k[2:]: v for k, v in globals().items() if k.startswith("g_")}


def render_still(kind, spec, p, out):
    GRAPHICS[kind](p, spec).save(out)
