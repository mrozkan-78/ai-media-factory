"""Aylık içerik stratejisi — kalıcı, sürümlü, geri alınabilir (kullanıcı kararı, 4.12.2026).

Aylık analiz, ölçülmüş videoların performansına göre FORMAT ve KATEGORİ ağırlıklarını ve hedef süreyi günceller;
günlük üretim bu dosyayı okur (format_manager seçimi, `strategy.py category`, `analytics.py insights`).
Yeterli veri yoksa ("YETERSİZ VERİ") strateji DEĞİŞMEZ. Her sürüm arşivlenir; hatalı sürümde önceki geçerli sürüme dönülür.

  python scripts/strategy.py show                               # aktif strateji (günlük üretim okur)
  python scripts/strategy.py category [--date YYYY-MM-DD]       # bugünün önerilen kategorisi (ağırlıklı, deterministik)
  python scripts/strategy.py monthly [--end D] [--force] [--dry-run]
        # ayın SON GÜNÜ değilse hiçbir şey yapmaz; değilse: aylık rapor + hüküm + karar tabloları +
        # (yeterli veri varsa) yeni strateji sürümü. --dry-run: hiçbir dosyaya yazmaz, yalnızca gösterir.
  python scripts/strategy.py rollback [--to N]                  # önceki (veya N.) sürüme dön
  python scripts/strategy.py history                            # sürüm geçmişi
  python scripts/strategy.py is-last-day [--date D]             # çıkış kodu 0 = ayın son günü
Dosyalar: config/strategy.yaml (aktif) · config/strategy_history/vNNN_<tarih>.yaml (her sürüm) · strategy_history/log.jsonl
"""
import calendar
import copy
import json
import os
import random
import statistics as stat
import sys
import zlib
from datetime import date, datetime, timedelta

import yaml

from common import ROOT

CFG = ROOT / "config" / "strategy.yaml"
HIST = ROOT / "config" / "strategy_history"
W_MIN, W_MAX = 0.3, 3.0   # ağırlık sınırları: hiçbir format/kategori tamamen kapanmaz (keşif sürer)
ALPHA = 1.0               # performans oranının ağırlığa etkisi (1 = doğrusal)


def rules():
    return yaml.safe_load((ROOT / "config" / "content_rules.yaml").read_text(encoding="utf-8"))


def known_formats():
    import format_manager
    return list(format_manager.formats())


def default():
    r = rules()
    return {"version": 0, "created_at": None, "period": None, "status": "varsayılan", "verdict": None,
            "weights": {"formats": {f: 1.0 for f in known_formats()}, "categories": {c: 1.0 for c in r["categories"]}},
            "duration": {"min": r["duration"]["min"], "max": r["duration"]["max"], "target": r["duration"]["default_target"]},
            "baseline": None, "changes": [], "parent": None}


def validate(s) -> list:
    """Strateji dosyası denetimi. Boş liste = geçerli."""
    p = []
    try:
        if not isinstance(s.get("version"), int) or s["version"] < 0:
            p.append("version geçersiz")
        w = s["weights"]
        kf, kc = set(known_formats()), set(rules()["categories"])
        for grp, known in (("formats", kf), ("categories", kc)):
            d = w[grp]
            if not isinstance(d, dict) or not d:
                p.append(f"weights.{grp} boş")
                continue
            for k, v in d.items():
                if k not in known:
                    p.append(f"bilinmeyen {grp}: {k}")
                if not isinstance(v, (int, float)) or not W_MIN - 1e-9 <= v <= W_MAX + 1e-9:
                    p.append(f"{grp}.{k} ağırlığı {v} [{W_MIN}, {W_MAX}] dışında")
        du = s["duration"]
        if not 45 <= du["min"] <= du["target"] <= du["max"] <= 90:
            p.append(f"süre geçersiz: {du} (45 ≤ min ≤ hedef ≤ max ≤ 90)")
    except (KeyError, TypeError, AttributeError) as e:
        p.append(f"yapı hatası: {e!r}")
    return p


def _log(event: dict):
    HIST.mkdir(parents=True, exist_ok=True)
    event = {"at": datetime.now().isoformat(timespec="seconds"), **event}
    with open(HIST / "log.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(event, ensure_ascii=False) + "\n")


def archive_files():
    return sorted(HIST.glob("v*.yaml")) if HIST.exists() else []


def load():
    """(strateji, kaynak). Aktif dosya hatalıysa en yeni GEÇERLİ arşiv sürümü; hiçbiri yoksa varsayılan."""
    if CFG.exists():
        try:
            s = yaml.safe_load(CFG.read_text(encoding="utf-8"))
            prob = validate(s)
        except yaml.YAMLError as e:
            s, prob = None, [f"YAML okunamadı: {e}"]
        if not prob:
            return s, f"aktif v{s['version']}"
        for f in reversed(archive_files()):
            try:
                a = yaml.safe_load(f.read_text(encoding="utf-8"))
            except yaml.YAMLError:
                continue
            if not validate(a):  # en yeni geçerli arşiv (aynı sürümün sağlam kopyası dahil)
                return a, f"UYARI: aktif strateji hatalı ({'; '.join(prob)[:120]}) → arşivdeki geçerli v{a['version']} kullanılıyor"
        return default(), f"UYARI: aktif strateji hatalı ({'; '.join(prob)[:120]}), geçerli arşiv yok → varsayılan"
    return default(), "varsayılan (henüz strateji sürümü yok)"


def _atomic(path, s):
    """4.12.2026: atomik yazım (geçici dosya + os.replace) — eşzamanlı okuyan günlük görev yarım dosya görmez."""
    tmp = path.with_name(path.name + f".tmp{os.getpid()}")
    tmp.write_text(yaml.safe_dump(s, allow_unicode=True, sort_keys=False), encoding="utf-8")
    os.replace(tmp, path)


def _write(s):
    _atomic(CFG, s)


def save_new(s):
    """Yeni sürümü doğrular, arşive yazar ve aktif yapar. Hatalıysa YAZMAZ."""
    prob = validate(s)
    if prob:
        raise ValueError("yeni strateji geçersiz, kaydedilmedi: " + "; ".join(prob))
    HIST.mkdir(parents=True, exist_ok=True)
    f = HIST / f"v{s['version']:03d}_{(s.get('period') or [None, s['created_at'][:10]])[1]}.yaml"  # dönem sonu tarihiyle
    _atomic(f, s)
    _write(s)
    _log({"event": "yeni_surum", "version": s["version"], "parent": s["parent"], "file": f.name, "verdict": s["verdict"]})
    return f


def rollback(to=None):
    cur, _ = load()
    files = {int(f.name[1:4]): f for f in archive_files()}
    target = to if to is not None else cur.get("parent")
    if target is None or target == 0:
        if CFG.exists():
            CFG.unlink()
        _log({"event": "geri_alma", "from": cur.get("version"), "to": 0})
        return default()
    if target not in files:
        raise SystemExit(f"Arşivde v{target} yok. Mevcut: {sorted(files)}")
    s = yaml.safe_load(files[target].read_text(encoding="utf-8"))
    prob = validate(s)
    if prob:
        raise SystemExit(f"v{target} geçersiz: {prob}")
    s["status"] = f"geri alındı (v{cur.get('version')} → v{target}, {date.today()})"
    _write(s)
    _log({"event": "geri_alma", "from": cur.get("version"), "to": target})
    return s


# ---------------- hesaplama ----------------
def video_score(r, med):
    """0..1 birleşik skor (style_manager ile aynı formül): izlenme % (0.5) + izlemeye devam (0.3) + izlenme/medyan (0.2)."""
    parts, w = [], []
    if r["view_pct"] is not None:
        parts.append(min(r["view_pct"], 120) / 120); w.append(0.5)
    if r["swipe"] is not None:
        parts.append(1 - r["swipe"] / 100); w.append(0.3)
    if r["views"]:
        parts.append(min(r["views"] / med, 2) / 2); w.append(0.2)
    return sum(p * x for p, x in zip(parts, w)) / sum(w) if w else None


def measured_rows(end: date, days=30):
    import analytics as an
    c = an.db()
    s, e = (end - timedelta(days=days - 1)).isoformat(), end.isoformat()
    rows = an.latest_rows(c, s, e)
    act, _ = an.active_platforms()
    m = an.measured(rows, act)
    views = sorted(r["views"] for r in m if r["views"])
    med = stat.median(views) if views else 1
    for r in m:
        r["score"] = video_score(r, med)
    return c, rows, m, s, e


def decision_maps():
    """video_id → format / final / stil (kalıcı geçmiş dosyalarından)."""
    import format_manager
    import style_manager
    fs = format_manager.load_state()["history"]
    ss = style_manager.load_state()["history"]
    return ({h["video_id"]: h["format"] for h in fs}, {h["video_id"]: h["ending"] for h in fs},
            {h["video_id"]: h["style"] for h in ss})


def compute(end: date):
    """Yeni strateji önerisi. Dönüş: (öneri | None, hüküm, açıklama satırları)."""
    import analytics as an
    c, rows, m, s, e = measured_rows(end)
    verdict = an.evaluate_month(c, rows, s, e)
    cur, src = load()
    notes = [f"Kaynak strateji: {src}"]
    if verdict["verdict"] == "YETERSİZ VERİ":
        notes.append(f"YETERSİZ VERİ: {verdict['reason']}")
        return None, verdict, notes
    scored = [r for r in m if r["score"] is not None]
    allm = stat.mean(r["score"] for r in scored)
    fmap, _, _ = decision_maps()
    min_group = rules()["monthly_success"].get("min_group_videos", 3)
    new = copy.deepcopy(cur)
    changes = []
    for grp, key in (("formats", lambda r: fmap.get(r["id"])), ("categories", lambda r: r["category"])):
        for k, prev in cur["weights"][grp].items():
            g = [r["score"] for r in scored if key(r) == k]
            if len(g) < min_group:
                changes.append({"group": grp, "key": k, "from": prev, "to": prev, "n": len(g),
                                "why": f"veri az ({len(g)} < {min_group}) → korundu"})
                continue
            ratio = stat.mean(g) / allm
            w = round(max(W_MIN, min(W_MAX, prev * ratio ** ALPHA)), 3)
            new["weights"][grp][k] = w
            changes.append({"group": grp, "key": k, "from": prev, "to": w, "n": len(g),
                            "why": f"skor {stat.mean(g):.2f} / ort. {allm:.2f} = ×{ratio:.2f}"})
    # yeni formatlar (strateji sonrası eklenen) varsayılan 1.0 ile katılır
    for f in known_formats():
        new["weights"]["formats"].setdefault(f, 1.0)
    tgt, why = an.recommend(m)
    lo, hi = max(45, tgt - 12), min(90, tgt + 12)
    new["duration"] = {"min": lo, "max": hi, "target": tgt}
    new.update(version=cur["version"] + 1, parent=cur["version"], created_at=datetime.now().isoformat(timespec="seconds"),
               period=[s, e], status="aktif", verdict=verdict["verdict"], changes=changes,
               baseline={"measured_videos": len(m), "avg_views": an.mean(r["views"] for r in m),
                         "avg_view_pct": an.mean(r["view_pct"] for r in m), "avg_swipe": an.mean(r["swipe"] for r in m),
                         "avg_score": round(allm, 3)},
               duration_why=why)
    return new, verdict, notes


# ---------------- karar tabloları (aylık rapor) ----------------
def _visual(vid):
    """Yayınlanmış senaryodan görsel yaklaşım: paralaks oranı, YZ oranı (yoksa None)."""
    f = ROOT / "output" / "published" / vid / "script.json"
    if not f.exists():
        return None, None
    s = json.loads(f.read_text(encoding="utf-8"))
    shots = [sh for seg in s["segments"] for sh in seg["shots"]]
    img = [sh for sh in shots if sh["kind"] in ("ai", "archive", "nasa")]
    px = sum(str(sh.get("motion", "")).startswith("parallax") for sh in img)
    return (px / len(img) if img else None), (sum(sh["kind"] == "ai" for sh in shots) / len(shots) if shots else None)


def decision_tables(m):
    fmap, emap, smap = decision_maps()

    def bucket_d(r):
        d = r["duration"] or 0
        return "45–59 sn" if d < 60 else ("60–74 sn" if d < 75 else "75–90 sn")

    def bucket_px(r):
        px, _ = _visual(r["id"])
        return "bilinmiyor" if px is None else ("paralaks yok" if px == 0 else ("paralaks <%40" if px < 0.4 else "paralaks ≥%40"))

    dims = [("Format", lambda r: fmap.get(r["id"], "kayıt yok")), ("Final tipi", lambda r: emap.get(r["id"], "kayıt yok")),
            ("Stil", lambda r: smap.get(r["id"], "kayıt yok")), ("Kategori", lambda r: r["category"]),
            ("Süre", bucket_d), ("Görsel yaklaşım", bucket_px)]
    out = []
    for name, key in dims:
        by = {}
        for r in m:
            by.setdefault(key(r), []).append(r)
        out += ["", f"### {name}", "| Grup | Video | Ort. izlenme | İzlenme % | Kaydırma % | Skor |", "|---|---|---|---|---|---|"]
        for k, g in sorted(by.items(), key=lambda kv: -stat.mean(x["score"] or 0 for x in kv[1])):
            f = lambda xs: "—" if not [x for x in xs if x is not None] else round(stat.mean([x for x in xs if x is not None]), 1)
            out.append(f"| {k} | {len(g)} | {f([x['views'] for x in g])} | {f([x['view_pct'] for x in g])} | "
                       f"{f([x['swipe'] for x in g])} | {f([x['score'] for x in g])} |")
    return out


def comparison(cur, m):
    """Önceki ayın stratejisinin taban çizgisi ↔ bu ayın sonuçları."""
    import analytics as an
    b = cur.get("baseline")
    if not b:
        return ["", "### Önceki strateji ile karşılaştırma", "- Karşılaştırılacak önceki strateji sürümü yok (ilk değerlendirme)."]
    now = {"avg_views": an.mean(r["views"] for r in m), "avg_view_pct": an.mean(r["view_pct"] for r in m),
           "avg_swipe": an.mean(r["swipe"] for r in m)}
    lab = {"avg_views": "Ort. izlenme", "avg_view_pct": "Ort. izlenme %", "avg_swipe": "Kaydırma % (düşük iyi)"}
    out = ["", f"### Önceki strateji (v{cur['version']}, dönem {cur.get('period')}) ile karşılaştırma",
           "| Metrik | Strateji öncesi ay | Bu ay | Değişim |", "|---|---|---|---|"]
    for k in lab:
        a, z = b.get(k), now[k]
        out.append(f"| {lab[k]} | {a if a is not None else '—'} | {z if z is not None else '—'} | "
                   f"{'—' if a is None or z is None else f'{z - a:+.1f}'} |")
    return out


def is_last_day(d: date):
    return d.day == calendar.monthrange(d.year, d.month)[1]


def monthly(end: date, force=False, dry=False):
    import analytics as an
    if not force and not is_last_day(end):
        print(f"ATLANDI: {end} ayın son günü değil (son gün: {calendar.monthrange(end.year, end.month)[1]}).")
        return None
    cur, _ = load()
    rep = None
    if not dry:
        rep = an.write_report("monthly", end, 30)
    new, verdict, notes = compute(end)
    _, _, m, _, _ = measured_rows(end)
    lines = ["", "## Kararlara göre performans (format · final · stil · kategori · süre · görsel)"]
    lines += decision_tables(m) if m else ["- Ölçülmüş video yok."]
    lines += comparison(cur, m)
    lines += ["", "## Strateji", *[f"- {n}" for n in notes]]
    if new is None:
        lines.append(f"- **Strateji değiştirilmedi** (aktif: v{cur['version']}). Gerekçe: {verdict['reason']}")
    else:
        lines.append(f"- Yeni sürüm: **v{new['version']}** (önceki v{new['parent']}) · hüküm: {verdict['verdict']}")
        lines += ["", "| Grup | Anahtar | Eski | Yeni | Video | Gerekçe |", "|---|---|---|---|---|---|"]
        lines += [f"| {c['group']} | {c['key']} | {c['from']} | {c['to']} | {c['n']} | {c['why']} |" for c in new["changes"]]
        lines.append(f"- Süre: hedef {new['duration']['target']} sn, aralık {new['duration']['min']}–{new['duration']['max']} "
                     f"({new['duration_why']})")
        if not dry:
            f = save_new(new)
            lines.append(f"- Kaydedildi: config/strategy.yaml + arşiv config/strategy_history/{f.name}")
        else:
            lines.append("- DRY-RUN: hiçbir dosyaya yazılmadı.")
    if rep:
        with open(rep, "a", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
    print("\n".join(lines))
    return new


# ---------------- günlük kullanım ----------------
def pick_weighted(weights: dict, exclude=(), seed=None):
    cand = {k: v for k, v in weights.items() if k not in exclude and v > 0} or dict(weights)
    rng = random.Random(seed)
    keys = sorted(cand)
    return rng.choices(keys, weights=[cand[k] for k in keys], k=1)[0]


def last_category():
    import analytics as an
    r = an.db().execute("SELECT category FROM videos WHERE status IN ('published','approved') ORDER BY created_at DESC LIMIT 1").fetchone()
    return r[0] if r else None


def category_today(d: date):
    s, src = load()
    last = last_category()
    cat = pick_weighted(s["weights"]["categories"], exclude=(last,), seed=zlib.crc32(d.isoformat().encode()))
    return cat, s, src, last


def show():
    s, src = load()
    print(f"STRATEJİ: {src} · durum: {s.get('status')} · dönem: {s.get('period')} · hüküm: {s.get('verdict')}")
    print("  format ağırlıkları:", ", ".join(f"{k}={v}" for k, v in s["weights"]["formats"].items()))
    print("  kategori ağırlıkları:", ", ".join(f"{k}={v}" for k, v in s["weights"]["categories"].items()))
    print(f"  süre: hedef {s['duration']['target']} sn, aralık {s['duration']['min']}–{s['duration']['max']}")


if __name__ == "__main__":
    a = sys.argv[1:]
    cmd = a[0] if a else "show"
    opt = lambda k: a[a.index(k) + 1] if k in a else None
    d = date.fromisoformat(opt("--date") or opt("--end") or date.today().isoformat())
    if cmd == "show":
        show()
    elif cmd == "category":
        cat, s, src, last = category_today(d)
        print(f"ÖNERİLEN KATEGORİ: {cat} (strateji {src}; dünkü kategori {last} hariç; ağırlık {s['weights']['categories'][cat]})")
    elif cmd == "monthly":
        monthly(d, force="--force" in a, dry="--dry-run" in a)
    elif cmd == "rollback":
        s = rollback(int(opt("--to")) if opt("--to") else None)
        print(f"Aktif strateji artık v{s['version']} ({s['status']})")
    elif cmd == "history":
        for f in archive_files():
            s = yaml.safe_load(f.read_text(encoding="utf-8"))
            print(f"{f.name}: dönem {s.get('period')} · hüküm {s.get('verdict')} · ebeveyn v{s.get('parent')}")
        print("aktif:", load()[1])
    elif cmd == "is-last-day":
        sys.exit(0 if is_last_day(d) else 1)
