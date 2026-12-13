"""YouTube Studio "kitle elde tutma" (audience retention) dışa aktarımını okur; izleyicinin NEREDE ve NE SÖYLENİRKEN
gittiğini bulur (7.12.2026). Salt okur: ağ yok, veritabanı yok, proje klasörüne yazmaz.

  python scripts/retention.py <csv> --project <proje>          → süre/cümle/sahne proje dosyalarından (timeline/shots/script)
  python scripts/retention.py <csv> --duration 62 [--hook 3]   → yalnızca eğri
  ek: --axis pct|sec (konum ekseni zorla)  --json  --out <dosya.json> (yalnızca açıkça verilen yola yazar)

Uyarlama: youtube-agent-skill / yt-retention `retention.py` (c) 2026 Jake Schincariol, MIT —
bkz. third_party/youtube-agent-skill/LICENSE. Neler değişti:
- Türkçe yerel ayar: "45,3" ondalık virgül, "%" işareti, "0:15" zaman biçimi, Türkçe/İngilizce başlıklardan sütun seçimi
  (mutlak tutma göreli tutmaya tercih edilir). Kaynaktaki "virgülü sil" yaklaşımı 45,3'ü 453 yapıyordu.
- Shorts: kanca penceresi 30 sn değil content_rules.script.hook_max_seconds (3 sn); konum ekseni yüzde/saniye
  ayrımı süreye göre (Shorts'ta saniye ekseni de ≤100 olduğu için kaynaktaki "max≤100 → yüzde" kuralı yanlış olurdu);
  >100 % (tekrar izleme) ve 0–1 kesirli değerler desteklenir.
- Uçurum (cliff) anındaki cümle SRT yerine TTS kelime zamanlarından (timeline.json), ekrandaki sahne shots.json'dan.
- Eşik/"sağlıklı" değer UYDURULMAZ: kaynaktaki "%25 altı sağlıklı" uzun video içindir; burada yalnızca ölçülen
  kayıplar ve videonun kendi içindeki en büyük kaçak raporlanır.
"""
import csv
import json
import re
import statistics
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
POS_KEYS = ("konum", "position", "zaman", "time", "süre", "sure", "saniye", "second")
RET_PREF = ("mutlak", "absolute")
RET_KEYS = ("elde tutma", "tutma", "retention", "izleyici", "audience", "kitle")
RET_BAD = ("göreli", "goreli", "relative")
TIME_RE = re.compile(r"^\d{1,2}:\d{2}(:\d{2})?([.,]\d+)?$")


def tr_lower(s):
    return s.replace("I", "ı").replace("İ", "i").lower()


def parse_num(s):
    """'45,3' '45.3' '%45,3' '1.234,5' '0:15' → float (saniye için zaman biçimi). Okunamazsa None (asla 0)."""
    if s is None:
        return None
    s = str(s).strip().replace(" ", "").replace(" ", "").replace("%", "")
    if not s:
        return None
    if TIME_RE.match(s):
        parts = s.replace(",", ".").split(":")
        v = 0.0
        for p in parts:
            v = v * 60 + float(p)
        return v
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    elif "," in s:
        s = s.replace(",", "") if re.fullmatch(r"-?\d{1,3}(,\d{3}){2,}", s) else s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def load_csv(path):
    """→ (noktalar [(x, y)], bilgi {pos_header, ret_header, time_format})"""
    raw = Path(path).read_text(encoding="utf-8-sig", errors="replace")
    dialect = ";" if raw.count(";") > raw.count(",") and raw.count(";") > raw.count("\t") else (
        "\t" if raw.count("\t") > raw.count(",") else ",")
    rows = list(csv.reader(raw.splitlines(), delimiter=dialect))
    header, pi, ri = None, None, None
    for r in rows:
        if r and any(c.strip() and parse_num(c) is None for c in r):
            low = [tr_lower(c) for c in r]
            p = next((i for i, c in enumerate(low) if any(k in c for k in POS_KEYS)), None)
            rr = next((i for i, c in enumerate(low) if any(k in c for k in RET_PREF) and not any(b in c for b in RET_BAD)), None)
            if rr is None:
                rr = next((i for i, c in enumerate(low) if any(k in c for k in RET_KEYS)
                           and not any(b in c for b in RET_BAD) and i != p), None)
            if p is not None and rr is not None:
                header, pi, ri = r, p, rr
                break
    pts, time_fmt = [], False
    for r in rows:
        if r is header:
            continue
        if pi is not None:
            if len(r) <= max(pi, ri):
                continue
            x, y = parse_num(r[pi]), parse_num(r[ri])
            time_fmt |= bool(TIME_RE.match(r[pi].strip()))
        else:
            vals = [(c, parse_num(c)) for c in r]
            vals = [(c, v) for c, v in vals if v is not None]
            if len(vals) < 2:
                continue
            (cx, x), (_, y) = vals[0], vals[1]
            time_fmt |= bool(TIME_RE.match(cx.strip()))
        if x is not None and y is not None:
            pts.append((x, y))
    pts.sort()
    info = {"pos_header": header[pi] if header else None, "ret_header": header[ri] if header else None,
            "time_format": time_fmt}
    return pts, info


def decide_axis(xs, info, duration, forced=None):
    if forced in ("pct", "sec"):
        return forced, "zorlandı (--axis)"
    h = tr_lower(info.get("pos_header") or "")
    if info.get("time_format"):
        return "sec", "zaman biçimi (dd:ss)"
    if "%" in h or "yüzde" in h or "percent" in h:
        return "pct", f"başlık: {info['pos_header']}"
    if any(k in h for k in ("saniye", "second", "(s)", "sn")):
        return "sec", f"başlık: {info['pos_header']}"
    mx = max(xs)
    if duration:
        if mx > duration * 1.05:
            return "pct", f"en büyük konum {mx:g} > süre {duration:g}"
        if abs(mx - duration) <= max(2.0, 0.05 * duration) and abs(mx - 100) > 2:
            return "sec", f"en büyük konum {mx:g} ≈ süre {duration:g}"
        if abs(mx - 100) <= 2:
            return "pct", f"en büyük konum {mx:g} ≈ 100 (Studio varsayılanı: video konumu %)"
    if mx <= 1.0:
        return "frac", "konum 0–1 arası"
    return "pct", "VARSAYIM: konum ekseni yüzde (başlık/süre ayırt etmedi) — gerekirse --axis"


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _read_json(f, notes):
    if not f.exists():
        notes.append(f"{f.name} yok")
        return None
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except (ValueError, OSError) as e:
        notes.append(f"{f.name} okunamadı ({type(e).__name__}) — yok sayıldı")
        return None


def load_project(project):
    """Bozuk/eksik dosya ya da kayıt ÇÖKERTMEZ ve TAHMİNLE DOLDURULMAZ: atlanır, 'notes' ile raporlanır."""
    p = Path(project)
    out = {"duration": None, "words": [], "shots": [], "ending": None, "format": None, "notes": []}
    n = out["notes"]
    t = _read_json(p / "timeline.json", n)
    if isinstance(t, dict):
        d = t.get("duration")
        out["duration"] = float(d) if _num(d) and d > 0 else None
        segs = t.get("segments") if isinstance(t.get("segments"), list) else []
        raw = [w for s in segs if isinstance(s, dict) and isinstance(s.get("words"), list) for w in s["words"]]
        out["words"] = [w for w in raw if isinstance(w, dict) and isinstance(w.get("w"), str)
                        and _num(w.get("s")) and _num(w.get("e"))]
        if len(out["words"]) < len(raw):
            n.append(f"timeline.json: {len(raw) - len(out['words'])} geçersiz kelime kaydı atlandı")
        if not out["words"]:
            n.append("timeline.json: geçerli kelime yok — cümle eşlemesi yapılmadı")
        if not out["duration"] and out["words"]:
            out["duration"] = out["words"][-1]["e"]
    elif t is not None:
        n.append("timeline.json beklenen biçimde değil — yok sayıldı")
    sh = _read_json(p / "shots.json", n)
    if isinstance(sh, list):
        out["shots"] = [s for s in sh if isinstance(s, dict) and _num(s.get("start")) and _num(s.get("end"))]
        if len(out["shots"]) < len(sh):
            n.append(f"shots.json: {len(sh) - len(out['shots'])} geçersiz sahne kaydı atlandı")
    elif sh is not None:
        n.append("shots.json beklenen biçimde değil — yok sayıldı")
    s = _read_json(p / "script.json", n)
    if isinstance(s, dict):
        out["ending"], out["format"] = s.get("ending"), s.get("format")
    return out


def interp(ts, ys, t):
    if t <= ts[0]:
        return ys[0]
    for i in range(1, len(ts)):
        if ts[i] >= t:
            a, b = ts[i - 1], ts[i]
            return ys[i - 1] + (ys[i] - ys[i - 1]) * ((t - a) / (b - a) if b > a else 0)
    return ys[-1]


def said_at(words, t0, t1, pad=1.5):
    ws = [w["w"] for w in words if w["e"] >= t0 - pad and w["s"] <= t1 + pad]
    return " ".join(ws)[:160]


def shot_at(shots, t0, t1):
    on = next((s for s in shots if s["start"] <= t0 < s["end"]), None)
    cut = any(t0 - 0.5 <= s["start"] <= t1 + 0.5 for s in shots if s["start"] > 0)
    if not on:
        return None, cut
    label = on.get("graphic") or on.get("id") or on.get("kind")
    return {"kind": on.get("kind"), "label": label, "chapter": on.get("chapter"),
            "start": round(on["start"], 2), "end": round(on["end"], 2)}, cut


def analyse(pts, duration=None, hook_s=3.0, axis=None, axis_why="", proj=None):
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    if max(ys) <= 3.0:  # 0–1(+tekrar) kesir → yüzde
        ys = [y * 100 for y in ys]
    if axis == "pct":
        if not duration:
            raise SystemExit("konum ekseni yüzde ama süre yok → --duration ya da --project ver")
        ts = [x / 100.0 * duration for x in xs]
    elif axis == "frac":
        if not duration:
            raise SystemExit("konum ekseni 0–1 ama süre yok → --duration ya da --project ver")
        ts = [x * duration for x in xs]
    else:
        ts = list(xs)
    dur = duration or ts[-1]
    start = ys[0]
    at_hook = interp(ts, ys, hook_s)
    res = {"points": len(pts), "duration_s": round(dur, 2), "axis": axis, "axis_reason": axis_why,
           "start_pct": round(start, 1), "end_pct": round(ys[-1], 1), "hook_window_s": hook_s,
           "at_hook_pct": round(at_hook, 1), "hook_loss_pp": round(start - at_hook, 1),
           "at_10s_pct": round(interp(ts, ys, 10.0), 1) if dur >= 10 else None,
           "at_half_pct": round(interp(ts, ys, dur / 2), 1)}
    # aralık başına kayıp hızı (yüzde puanı / sn)
    iv = []
    for i in range(1, len(ts)):
        dt = ts[i] - ts[i - 1]
        if dt <= 0:
            continue
        d = ys[i - 1] - ys[i]
        iv.append({"t0": ts[i - 1], "t1": ts[i], "loss": d, "rate": d / dt})
    mid = [v for v in iv if v["t0"] >= hook_s and v["t1"] <= 0.95 * dur]
    pos = [v["rate"] for v in mid if v["rate"] > 0]
    base = statistics.median(pos) if pos else 0.0
    thr = max(3 * base, 1.0)
    raw = [v for v in iv if v["t0"] >= hook_s and v["rate"] >= thr and v["loss"] >= 0.8]
    cliffs = []
    for v in raw:  # bitişik aralıkları tek olaya birleştir
        if cliffs and abs(cliffs[-1]["t1"] - v["t0"]) < 1e-6:
            cliffs[-1]["t1"], cliffs[-1]["loss"] = v["t1"], cliffs[-1]["loss"] + v["loss"]
        else:
            cliffs.append(dict(v))
    cliffs.sort(key=lambda c: -c["loss"])
    out_c = []
    for c in cliffs[:5]:
        e = {"from_s": round(c["t0"], 2), "to_s": round(c["t1"], 2), "lost_pp": round(c["loss"], 1)}
        if proj:
            e["said"] = said_at(proj["words"], c["t0"], c["t1"])
            sh, cut = shot_at(proj["shots"], c["t0"], c["t1"])
            e["shot"], e["near_cut"] = sh, cut
        out_c.append(e)
    res["cliffs"] = out_c
    cliff_loss = sum(c["loss"] for c in cliffs)
    mid_total = sum(v["loss"] for v in mid)
    res["slide_pp_per_s"] = round(base, 3)
    res["mid_loss_pp"] = round(mid_total, 1)
    res["mid_loss_excl_cliffs_pp"] = round(mid_total - sum(c["loss"] for c in cliffs if c["t1"] <= 0.95 * dur), 1)
    tail = [(t, y) for t, y in zip(ts, ys) if t >= 0.85 * dur]
    if len(tail) >= 2:
        lo = min(y for _, y in tail)
        res["end_rise_pp"] = round(ys[-1] - lo, 1)
        res["loop_signal"] = ys[-1] - lo >= 1.0
    if proj:
        res["ending"], res["format"] = proj.get("ending"), proj.get("format")
        res["project_notes"] = proj.get("notes", [])
    # tek en büyük kaçak (kaynak ilkesi: beş şey değil, BİR değişiklik)
    cand = [("kanca", start - at_hook), ("uçurum", out_c[0]["lost_pp"] if out_c else 0.0),
            ("kayma", res["mid_loss_excl_cliffs_pp"])]
    k, v = max(cand, key=lambda x: x[1])
    fix = {"kanca": "ilk cümle ve ilk sahne: kancayı kısalt/somutlaştır (package_lint), ilk sahne hareketli mi kontrol et",
           "uçurum": "o andaki cümle/sahne: konu geçişini işaretle, bağlam yükünü azalt ya da o sahneyi değiştir",
           "kayma": "tempo: bağlamı kısalt, sahne başına süreyi formatın pace_s alt sınırına yaklaştır"}[k]
    res["biggest_leak"] = {"kind": k, "lost_pp": round(v, 1), "change": fix}
    return res


def show(r, path):
    print(f"\nTUTMA ANALİZİ  {path}   {r['points']} nokta, süre {r['duration_s']} sn, eksen {r['axis']} ({r['axis_reason']})")
    print(f"  başlangıç %{r['start_pct']}  →  {r['hook_window_s']:g}. sn %{r['at_hook_pct']}  "
          f"(KANCA KAYBI {r['hook_loss_pp']} puan)")
    if r.get("at_10s_pct") is not None:
        print(f"  10. sn %{r['at_10s_pct']}   yarı %{r['at_half_pct']}   son %{r['end_pct']}")
    print("  UÇURUMLAR (izleyicinin toplu gittiği anlar)")
    for c in r["cliffs"]:
        line = f"    -{c['lost_pp']:4.1f} puan  {c['from_s']:5.1f}–{c['to_s']:5.1f} sn"
        if c.get("shot"):
            sh = c["shot"]
            line += f"   sahne {sh['kind']}:{sh['label']} [{sh.get('chapter') or '-'}]" + ("  (sahne geçişinde)" if c.get("near_cut") else "")
        print(line)
        if c.get("said"):
            print(f"              \"{c['said']}\"")
    if not r["cliffs"]:
        print("    yok — kayıp tek tek anlarda değil, yayılmış (kayma)")
    print(f"  KAYMA  orta bölümde medyan {r['slide_pp_per_s']} puan/sn; uçurumlar hariç toplam {r['mid_loss_excl_cliffs_pp']} puan")
    if "loop_signal" in r:
        print(f"  SON    son %15'te dipten +{r['end_rise_pp']} puan" + ("  → tekrar izleme/döngü belirtisi" if r["loop_signal"] else ""))
    if r.get("ending"):
        print(f"  final tipi: {r['ending']}  format: {r.get('format')}")
    for note in r.get("project_notes", []):
        print(f"  NOT    {note}")
    b = r["biggest_leak"]
    print(f"  EN BÜYÜK KAÇAK: {b['kind'].upper()} ({b['lost_pp']} puan) → {b['change']}\n")


def main(argv):
    as_json = "--json" in argv
    a = [x for x in argv if x != "--json"]
    opt = lambda k: a[a.index(k) + 1] if k in a and a.index(k) + 1 < len(a) else None  # noqa: E731
    vals = {opt(k) for k in ("--project", "--duration", "--hook", "--axis", "--out")}
    files = [x for x in a if not x.startswith("--") and x not in vals]
    if not files or not Path(files[0]).exists():
        print(__doc__)
        return 2
    cr = yaml.safe_load((ROOT / "config" / "kanal.yaml").read_text(encoding="utf-8"))
    hook_s = float(opt("--hook") or cr.get("script", {}).get("hook_max_seconds", 3))
    proj = load_project(opt("--project")) if opt("--project") else None
    duration = float(opt("--duration")) if opt("--duration") else (proj or {}).get("duration")
    pts, info = load_csv(files[0])
    if len(pts) < 8:
        print(f"HATA: CSV'den en az 8 veri noktası okunamadı ({len(pts)}) — dosya Studio'nun tutma dışa aktarımı mı?")
        return 1
    axis, why = decide_axis([p[0] for p in pts], info, duration, opt("--axis"))
    if axis in ("pct", "frac") and not duration and proj:
        for note in proj["notes"]:
            print(f"NOT: {note}")
    r = analyse(pts, duration, hook_s, axis, why, proj)
    r["source"] = {"csv": str(files[0]), **info}
    if opt("--out"):
        Path(opt("--out")).write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
    if as_json:
        print(json.dumps(r, ensure_ascii=False, indent=1))
    else:
        show(r, files[0])
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass
    sys.exit(main(sys.argv[1:]))
