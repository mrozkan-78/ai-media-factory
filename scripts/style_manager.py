"""Stil rotasyonu ve kendini revize eden format sistemi (kullanıcı kararı, 3.12.2026).

Format (ses, font, renk, altyazı, geçiş, renk tonu, müzik) her videoda değil, `rotate_every` videoda bir değişir.
Hangi pakete geçileceği izleyici verisiyle seçilir; zayıf paketler emekliye ayrılır, iyi gidenden yeni varyant türetilir.

Kullanım:
  python scripts/style_manager.py assign <proje> [--style <id>]   # projeye stil ata (style.json + script.json "style")
  python scripts/style_manager.py review                          # skorla, emekliye ayır, gerekirse yeni varyant türet
  python scripts/style_manager.py report                          # stil bazında performans tablosu (markdown)
  python scripts/style_manager.py next <id>                       # bir sonraki bloğu bu stille başlat (elle)
Durum: config/style_state.json (geçmiş, durumlar, türetilen paketler, karar günlüğü).
"""
import copy
import json
import random
import sqlite3
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import yaml

from common import ROOT, load_script, save_json

CFG_PATH = ROOT / "config" / "styles.yaml"
STATE_PATH = ROOT / "config" / "style_state.json"
DB = ROOT / "analytics" / "performance.db"
DIMS = ["voice", "fonts", "palette", "subs", "transitions", "grade", "music", "bar", "chapter_pos"]
DIM_TR = {"voice": "ses", "fonts": "font", "palette": "renk", "subs": "altyazı", "transitions": "geçiş",
          "grade": "renk tonu", "music": "müzik", "bar": "ilerleme çubuğu", "chapter_pos": "bölüm etiketi"}


def cfg():
    return yaml.safe_load(CFG_PATH.read_text(encoding="utf-8"))


def load_state():
    if STATE_PATH.exists():
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    return {"history": [], "status": {}, "generated": [], "next_override": None, "log": []}


def save_state(st):
    save_json(STATE_PATH, st)


def all_styles(c=None, st=None):
    c, st = c or cfg(), st or load_state()
    out = {s["id"]: s for s in c["styles"]}
    out.update({s["id"]: s for s in st["generated"]})
    return out


def active_ids(c, st):
    return [i for i in all_styles(c, st) if st["status"].get(i, "active") == "active"]


def default_style():
    return cfg()["styles"][0]


def load_project_style(project: Path) -> dict:
    """render_v2 / generate_voice için: projenin dondurulmuş stili; yoksa varsayılan (klasik)."""
    p = project / "style.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default_style()


# ---------------- performans ----------------
def video_scores():
    """Her yayınlanmış video için 0..1 arası birleşik skor (en az ~20 saatlik videolar).
    izlenme % (%50) + izlemeye devam (1-kaydırma) (%30) + izlenme / medyan (%20, en fazla 2x)."""
    if not DB.exists():
        return {}
    c = sqlite3.connect(DB)
    q = """SELECT s.video_id, s.views, s.retention, s.swipe_away_pct, p.published_at FROM stats s
           JOIN (SELECT video_id, MAX(captured_at) m FROM stats WHERE platform='youtube' GROUP BY video_id) t
             ON t.video_id=s.video_id AND t.m=s.captured_at AND s.platform='youtube'
           JOIN posts p ON p.video_id=s.video_id AND p.platform='youtube'"""
    rows = [r for r in c.execute(q) if r[4] and datetime.fromisoformat(r[4]) < datetime.now() - timedelta(hours=20)]
    views = sorted(r[1] for r in rows if r[1])
    med = views[len(views) // 2] if views else 1
    out = {}
    for vid, v, pct, swipe, _ in rows:
        if pct is None and swipe is None:
            continue
        parts, w = [], []
        if pct is not None:
            parts.append(min(pct, 120) / 120); w.append(0.5)
        if swipe is not None:
            parts.append(1 - swipe / 100); w.append(0.3)
        if v:
            parts.append(min(v / med, 2) / 2); w.append(0.2)
        out[vid] = sum(p * x for p, x in zip(parts, w)) / sum(w)
    return out


def style_scores(st):
    vs = video_scores()
    by = {}
    for h in st["history"]:
        if h["video_id"] in vs:
            by.setdefault(h["style"], []).append(vs[h["video_id"]])
    return {k: (sum(v) / len(v), len(v)) for k, v in by.items()}, vs


# ---------------- seçim ----------------
def current_block(st):
    if not st["history"]:
        return None, 0
    cur = st["history"][-1]["style"]
    n = 0
    for h in reversed(st["history"]):
        if h["style"] != cur:
            break
        n += 1
    return cur, n


def choose_next(c, st, exclude):
    act = [i for i in active_ids(c, st) if i != exclude] or active_ids(c, st)
    scores, _ = style_scores(st)
    used = {h["style"] for h in st["history"]}
    untried = [i for i in act if i not in used]
    if untried:  # önce hiç denenmemiş paketler (keşif)
        return untried[0], "henüz denenmemiş paket (keşif)"
    judged = [i for i in act if i in scores]
    if judged and random.random() >= c.get("explore_rate", 0.3):
        best = max(judged, key=lambda i: scores[i][0])
        return best, f"en yüksek izleyici skoru ({scores[best][0]:.2f}, {scores[best][1]} video)"
    pick = min(act, key=lambda i: scores.get(i, (0, 0))[1])
    return pick, "en az veriye sahip paket (keşif)"


def assign(project: Path, forced=None):
    c, st = cfg(), load_state()
    styles = all_styles(c, st)
    sj = project / "style.json"
    script = load_script(project)
    vid = script["id"]
    if sj.exists() and not forced:
        s = json.loads(sj.read_text(encoding="utf-8"))
        print(f"STİL (zaten atanmış): {s['id']} — {s['name']}")
        return s
    cur, n = current_block(st)
    if forced:
        sid, why = forced, "elle seçildi"
    elif st.get("next_override"):
        sid, why = st["next_override"], "kullanıcı/sistem tarafından sıradaki blok için ayarlandı"
        st["next_override"] = None
    elif cur and n < c["rotate_every"] and st["status"].get(cur, "active") == "active":
        sid, why = cur, f"blok devam ediyor ({n + 1}/{c['rotate_every']})"
    else:
        sid, why = choose_next(c, st, exclude=cur)
    if sid not in styles:
        raise SystemExit(f"Bilinmeyen stil: {sid}")
    if lint(styles[sid]):
        print(f"UYARI: {sid} denetimden geçmedi ({'; '.join(lint(styles[sid]))}) → klasik kullanılıyor")
        sid, why = "klasik", f"{sid} denetimden geçmedi"
    s = copy.deepcopy(styles[sid])
    save_json(sj, s)
    script["style"] = sid
    save_json(project / "script.json", script)
    st["history"] = [h for h in st["history"] if h["video_id"] != vid] + [
        {"video_id": vid, "style": sid, "at": datetime.now().isoformat(timespec="seconds")}]
    st["log"].append(f"{date.today()} {vid}: {sid} — {why}")
    save_state(st)
    print(f"STİL: {sid} — {s['name']} | neden: {why}")
    return s


# ---------------- kendini revize etme ----------------
def _lum(h):
    h = h.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    f = lambda x: x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def lint(style) -> list:
    """Yayına uygunluk denetimi: QC 'siyah ekran' tuzağı, altyazı/vurgu okunabilirliği, font ve ses kuralları."""
    p, problems = style["palette"], []
    y = lambda h: 0.2126 * int(h[1:3], 16) + 0.7152 * int(h[3:5], 16) + 0.0722 * int(h[5:7], 16)
    if y(p["bg2"]) < 44:
        problems.append(f"bg2 çok koyu (Y={y(p['bg2']):.0f} < 44): QC siyah ekran sayabilir")
    for k in ("accent", "text"):
        cr = (_lum(p[k]) + 0.05) / (_lum(p["bg"]) + 0.05)
        if cr < 4.5:
            problems.append(f"{k} / arka plan kontrastı düşük ({cr:.1f} < 4.5)")
    for k, f in style["fonts"].items():
        if isinstance(f, str) and f.endswith(".ttf") and not (ROOT / "assets" / "fonts" / f).exists():
            problems.append(f"font yok: {f}")
    if style["voice"]["voice"] not in ("tr-TR-AhmetNeural", "tr-TR-EmelNeural"):
        problems.append("yalnızca doğal Türkçe nöral sesler (Ahmet/Emel) kullanılabilir")
    return problems


def mutate(c, st, base_id, k=2):
    base = all_styles(c, st)[base_id]
    pools = c["pools"]
    existing = [json.dumps({d: s.get(d) for d in DIMS}, sort_keys=True) for s in all_styles(c, st).values()]
    for _ in range(50):
        new = copy.deepcopy(base)
        dims = random.sample([d for d in DIMS if d in pools], k)
        for d in dims:
            opts = [o for o in pools[d] if o != base.get(d)]
            new[d] = copy.deepcopy(random.choice(opts))
        if json.dumps({d: new.get(d) for d in DIMS}, sort_keys=True) not in existing and not lint(new):
            n = sum(1 for g in st["generated"]) + 1
            new["id"] = f"varyant{n}_{date.today():%m%d}"
            new["name"] = f"{base_id} varyantı — değişen: " + ", ".join(DIM_TR[d] for d in dims)
            new["parent"] = base_id
            return new, dims
    return None, []


def review():
    c, st = cfg(), load_state()
    scores, vs = style_scores(st)
    act = active_ids(c, st)
    judged = {i: v for i, v in scores.items() if v[1] >= c["min_videos_to_judge"]}
    notes = []
    if vs:
        overall = sum(vs.values()) / len(vs)
        for i, (sc, n) in judged.items():
            if i in act and sc < overall * c["retire_below"] and len(act) > 2:
                st["status"][i] = "retired"
                act.remove(i)
                notes.append(f"EMEKLİ: {i} (skor {sc:.2f} < genel {overall:.2f} × {c['retire_below']}, {n} video)")
    if len(act) < c["min_active"]:
        base = max(judged, key=lambda i: judged[i][0]) if judged else (max(scores, key=lambda i: scores[i][0]) if scores else act[0])
        new, dims = mutate(c, st, base)
        if new:
            st["generated"].append(new)
            st["status"][new["id"]] = "active"
            notes.append(f"YENİ VARYANT: {new['id']} ({new['name']})")
    for n in notes:
        st["log"].append(f"{date.today()} {n}")
    save_state(st)
    print("\n".join(notes) or "Değişiklik yok (yeterli veri yok veya tüm paketler eşikte).")
    print(report_md(c, st))


def report_md(c=None, st=None):
    c, st = c or cfg(), st or load_state()
    scores, vs = style_scores(st)
    cnt = {}
    for h in st["history"]:
        cnt[h["style"]] = cnt.get(h["style"], 0) + 1
    cur, n = current_block(st)
    lines = ["| Stil | Durum | Video | Ölçülen | Skor |", "|---|---|---|---|---|"]
    for i, s in all_styles(c, st).items():
        sc = scores.get(i)
        lines.append(f"| {i} — {s['name']} | {st['status'].get(i, 'active')} | {cnt.get(i, 0)} | "
                     f"{sc[1] if sc else 0} | {f'{sc[0]:.2f}' if sc else '—'} |")
    lines.append(f"\nŞu anki blok: {cur} ({n}/{c['rotate_every']})"
                 + (f" · sıradaki blok: {st['next_override']}" if st.get("next_override") else ""))
    return "\n".join(lines)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "report"
    if cmd == "assign":
        forced = sys.argv[sys.argv.index("--style") + 1] if "--style" in sys.argv else None
        assign(Path(sys.argv[2]).resolve(), forced)
    elif cmd == "review":
        review()
    elif cmd == "next":
        st = load_state()
        if sys.argv[2] not in all_styles(st=st):
            raise SystemExit("Bilinmeyen stil")
        st["next_override"] = sys.argv[2]
        st["log"].append(f"{date.today()} sıradaki blok elle ayarlandı: {sys.argv[2]}")
        save_state(st)
        print("Sıradaki blok:", sys.argv[2])
    else:
        print(report_md())
