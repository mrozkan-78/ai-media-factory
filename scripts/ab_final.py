"""A/B final deneyi (kullanıcı kararı, 6.12.2026) — keşif amaçlı, kontrollü deney.

  python scripts/ab_final.py eligible <video_id>   → konu A/B finale uygun mu (gerekçeyle); hiçbir şey yazmaz
  python scripts/ab_final.py status                → deney durumu: açık mı, kaç A/B / kontrol, atamalar
  python scripts/ab_final.py readiness             → veri toplama altyapısı yeterli mi (deneyi açmadan önce)
  python scripts/ab_final.py report                → deney raporu (Markdown, stdout)

Atama `format_manager.pick` içinden `assign()` ile yapılır; yalnızca config/experiments.yaml'da
`enabled: true` VE `measurement_ready: true` iken. Durum: config/experiment_state.json.

Uygunluk (research/sources/<id>.md içindeki "## Hipotezler" YAML bloğu):
- durum: cozulmedi | kismen  (cozuldu → kanıtlanmış olay, A/B YOK)
- en az 2 hipotez; her biri birbirinden BAĞIMSIZ ≥2 destekleyici kaynakla. Bağımsızlık: aynı alan adı, aynı
  kökene dayanan (dayandigi) ya da kopya (kopya_mi: evet) kaynaklar TEK kaynak sayılır; alıntısız kaynak sayılmaz.
- "kanitlanmis" listesindeki gerçekler hipotez/seçenek olamaz (karıştırılmaz).
"""
import json
import random
import re
import sqlite3
import statistics as stat
import sys
from datetime import datetime, timedelta
from urllib.parse import urlparse

import yaml

from common import ROOT, save_json

CFG_PATH = ROOT / "config" / "experiments.yaml"
STATE_PATH = ROOT / "config" / "experiment_state.json"
SOURCES = ROOT / "research" / "sources"
DB = ROOT / "analytics" / "performance.db"
EXP = "ab_final"

OPEN_STATES = {"cozulmedi", "kismen"}
SUPPORT = {"dogrudan", "aktarim"}
HEDGES = ("iddia", "öne sür", "one sur", "hipotez", "teori", "olabilir", "olabileceğ", "görüş", "tahmin",
          "düşünül", "kanıtlanamadı", "kanıtlanmadı", "ihtimal", "savun", "öner", "sanılıyor", "muhtemel")
BANNED_ASK = ("abone", "beğen", "like", "yorum yapmazsan", "kesin", "%100", "yüzde yüz", "herkes", "şok",
              "inanamayacaksın", "inanamayacaksınız", "kaçırma", "hemen")
SECOND_LEVEL = {"co", "com", "org", "net", "gov", "edu", "ac", "gen", "bel", "k12"}


# ---------------- yardımcılar ----------------
def cfg():
    return yaml.safe_load(CFG_PATH.read_text(encoding="utf-8"))[EXP]


def active(c=None):
    c = c or cfg()
    return bool(c.get("enabled")) and bool(c.get("measurement_ready"))


def load_state():
    if STATE_PATH.exists():
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    return {EXP: {"assignments": [], "log": []}}


def tr_lower(t):
    return (t or "").replace("I", "ı").replace("İ", "i").lower()


def words(t):
    return set(re.findall(r"[a-zçğıöşüâîû0-9]+", tr_lower(t)))


def overlap(a, b):
    wa, wb = {w for w in words(a) if len(w) > 2}, {w for w in words(b) if len(w) > 2}
    return len(wa & wb) / max(1, min(len(wa), len(wb)))


def reg_domain(url):
    host = (urlparse(url if "//" in url else "//" + url).hostname or "").lower()
    host = host[4:] if host.startswith("www.") else host
    p = host.split(".")
    if len(p) >= 3 and p[-2] in SECOND_LEVEL and len(p[-1]) == 2:
        return ".".join(p[-3:])
    return ".".join(p[-2:])


def norm_url(u):
    u = (u or "").strip().lower()
    u = re.sub(r"^https?://(www\.)?", "", u)
    return u.rstrip("/")


# ---------------- araştırma dosyası ----------------
def parse_research(vid):
    """→ (kategori, hipotez bloğu | None, hata | None)"""
    f = SOURCES / f"{vid}.md"
    if not f.exists():
        return None, None, f"araştırma dosyası yok: research/sources/{vid}.md"
    t = f.read_text(encoding="utf-8")
    m = re.search(r"Kategori:\s*([a-z_]+)", t)
    cat = m.group(1) if m else None
    h = re.search(r"^##\s*Hipotezler.*?```ya?ml\s*\n(.*?)```", t, re.S | re.M)
    if not h:
        return cat, None, "'## Hipotezler' YAML bloğu yok"
    try:
        blk = yaml.safe_load(h.group(1)) or {}
    except yaml.YAMLError as e:
        return cat, None, f"Hipotezler bloğu okunamadı: {e}"
    if not isinstance(blk, dict):
        return cat, None, "Hipotezler bloğu sözlük değil"
    return cat, blk, None


def independent_groups(sources):
    """Destekleyici kaynakları bağımsız gruplara ayır (union-find). Dönüş: (grup sayısı, notlar)."""
    notes, ok = [], []
    for s in sources or []:
        url = (s or {}).get("url", "")
        if not url:
            notes.append("url'siz kaynak sayılmadı")
        elif str(s.get("destek", "")).lower() not in SUPPORT:
            notes.append(f"{reg_domain(url)}: destek='{s.get('destek')}' → destekleyici sayılmadı")
        elif str(s.get("kopya_mi", "hayir")).lower() in ("evet", "true", "yes"):
            notes.append(f"{reg_domain(url)}: kopya/yeniden yayın → sayılmadı")
        elif not str(s.get("alinti", "")).strip():
            notes.append(f"{reg_domain(url)}: alıntı yok → desteği gösterilemedi, sayılmadı")
        else:
            ok.append(s)
    parent = list(range(len(ok)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    keys = []
    for s in ok:
        origin = norm_url(s.get("dayandigi") or "")
        keys.append({reg_domain(s["url"]), "u:" + norm_url(s["url"])} | ({"u:" + origin, reg_domain(origin)} if origin else set()))
    for i in range(len(ok)):
        for j in range(i + 1, len(ok)):
            if keys[i] & keys[j]:
                a, b = find(i), find(j)
                if a != b:
                    parent[a] = b
                    notes.append(f"{reg_domain(ok[i]['url'])} ~ {reg_domain(ok[j]['url'])}: aynı alan adı/köken → tek kaynak")
    return len({find(i) for i in range(len(ok))}), notes


def check_hypotheses(blk):
    """→ (geçerli hipotezler {id: h}, notlar)"""
    proven = [str(x) for x in (blk.get("kanitlanmis") or [])]
    valid, notes = {}, []
    for h in blk.get("hipotezler") or []:
        hid, claim = str(h.get("id", "?")), str(h.get("iddia", ""))
        if not claim.strip():
            notes.append(f"{hid}: iddia boş"); continue
        if not h.get("anahtar"):
            notes.append(f"{hid}: anahtar terim yok (videoda dayanak denetimi için gerekli)"); continue
        clash = [p for p in proven if overlap(claim, p) >= 0.6]
        if clash:
            notes.append(f"{hid}: kanıtlanmış bir gerçekle aynı ('{clash[0][:50]}') → hipotez sayılmaz"); continue
        n, gn = independent_groups(h.get("kaynaklar"))
        notes += [f"{hid}: {x}" for x in gn]
        if n < 2:
            notes.append(f"{hid}: bağımsız destekleyici kaynak {n} < 2 → seçenek olamaz"); continue
        primary = [s for s in h.get("kaynaklar") or [] if str(s.get("destek", "")).lower() == "dogrudan"
                   and str(s.get("alinti", "")).strip() and str(s.get("kopya_mi", "hayir")).lower() not in ("evet", "true", "yes")]
        if not primary:  # hipotezi bizzat öne süren/sunan kaynak yoksa yalnızca aktarımlara dayanılmaz
            notes.append(f"{hid}: birincil (destek: dogrudan) kaynak yok → seçenek olamaz"); continue
        valid[hid] = h
        notes.append(f"{hid}: GEÇERLİ ({n} bağımsız kaynak)")
    return valid, notes


def eligible(vid):
    """→ (uygun mu, gerekçe, ayrıntı)"""
    cat, blk, err = parse_research(vid)
    info = {"category": cat, "valid": {}, "notes": []}
    if err:
        return False, err, info
    durum = str(blk.get("durum", "")).strip().lower()
    info["durum"] = durum
    if durum == "cozuldu":
        return False, "konu kanıtlanmış/çözülmüş (durum: cozuldu) → sahte ikilem kurulmaz", info
    if durum not in OPEN_STATES:
        return False, f"durum alanı geçersiz: '{durum}' (cozulmedi | kismen | cozuldu)", info
    valid, notes = check_hypotheses(blk)
    info.update(valid=valid, notes=notes)
    if len(valid) < 2:
        return False, f"en az 2 geçerli hipotez gerekli, {len(valid)} var", info
    if not cat:
        return False, "araştırma dosyasında kategori yok (eşleştirme için gerekli)", info
    return True, f"{len(valid)} geçerli hipotez ({', '.join(valid)}), durum={durum}", info


# ---------------- atama ----------------
def assignment(vid, st=None):
    st = st or load_state()
    return next((a for a in st[EXP]["assignments"] if a["video_id"] == vid), None)


def counts(st):
    a = st[EXP]["assignments"]
    return sum(x["arm"] == "ab" for x in a), sum(x["arm"] == "kontrol" for x in a)


def assign(vid):
    """format_manager.pick çağırır. Dönüş: atama kaydı (arm: 'ab' | 'kontrol' | None) veya deney kapalıysa None."""
    c = cfg()
    if not active(c):
        return None
    st = load_state()
    prev = assignment(vid, st)
    if prev:
        return prev
    ok, why, info = eligible(vid)
    rec = {"video_id": vid, "experiment": EXP, "category": info.get("category"), "eligible": ok,
           "eligibility_reason": why, "arm": None, "method": None, "at": datetime.now().isoformat(timespec="seconds")}
    n_ab, n_ct = counts(st)
    if ok:
        if n_ab >= c["target_ab"] and n_ct >= c["target_control"]:
            rec["method"] = "deney tamamlandı (hedefler doldu) → atama yok"
        elif n_ab >= c["target_ab"]:
            rec.update(arm="kontrol", method="kota: A/B hedefi doldu → kontrol")
        elif n_ct >= c["target_control"]:
            rec.update(arm="ab", method="kota: kontrol hedefi doldu → A/B")
        else:
            prior = [x for x in st[EXP]["assignments"]
                     if x["category"] == rec["category"] and str(x.get("method", "")).startswith("tabakalı")]
            n, bs = len(prior), int(c["block_size"])
            block, pos = n // bs, n % bs
            order = (["ab", "kontrol"] * bs)[:bs]
            random.Random(f"{c['seed']}:{rec['category']}:{block}").shuffle(order)
            rec.update(arm=order[pos], block=block, pos=pos, order=order,
                       method=f"tabakalı blok rastgele (kategori={rec['category']}, blok={block}, sıra={'/'.join(order)}, "
                              f"tohum={c['seed']})")
        rec["hypotheses"] = sorted(info["valid"])
    st[EXP]["assignments"].append(rec)
    st[EXP]["log"].append(f"{rec['at']} {vid}: uygun={ok} kol={rec['arm']} — {why}" +
                          (f" · {rec['method']}" if rec["method"] else ""))
    save_json(STATE_PATH, st)
    return rec


# ---------------- senaryo doğrulama (script_lint çağırır) ----------------
def sentences(t):
    return [x.strip() for x in re.split(r"(?<=[.!?…])\s+", t or "") if x.strip()]


def validate(s):
    """→ (hatalar, uyarılar). Deney durumundan bağımsız kurallar + atanan kola göre kurallar."""
    c = cfg()
    errs, warns = [], []
    ending = s.get("ending")
    qcards = [sh for seg in s["segments"] for sh in seg["shots"] if sh.get("graphic") == "question_card"]
    if c.get("disable_soru_karti"):
        if ending == "soru_karti":
            errs.append("soru_karti finali devre dışı (A/B final deneyi; config/experiments.yaml)")
        if qcards and ending != "ab_final":
            errs.append("question_card yalnızca ab_final finalinde kullanılabilir")
    a = assignment(s["id"])
    arm = a and a.get("arm")
    if arm == "kontrol":
        if ending == "ab_final" or "ab" in s:
            errs.append("bu video deneyde KONTROL grubunda: ab_final/ab alanı kullanılamaz")
        return errs, warns
    if ending != "ab_final":
        if "ab" in s:
            errs.append("'ab' alanı yalnızca ab_final finalinde olur")
        return errs, warns
    if arm != "ab":
        errs.append("ab_final yalnızca deneyin A/B koluna atanmış videoda kullanılabilir (format_manager pick atar)")
        return errs, warns

    ab = s.get("ab") or {}
    ok, why, info = eligible(s["id"])
    if not ok:
        errs.append(f"konu A/B için artık uygun değil: {why}")
        return errs, warns
    valid = info["valid"]
    opts = ab.get("options") or []
    q = str(ab.get("question", "")).strip()
    if len(opts) != 2 or [o.get("key") for o in opts] != ["A", "B"]:
        errs.append("ab.options tam olarak iki seçenek (A, B) olmalı")
        return errs, warns
    if not q.endswith("?"):
        errs.append("ab.question bir soru olmalı ('?' ile biter)")
    for txt in [q] + [str(o.get("label", "")) for o in opts]:
        bad = [b for b in BANNED_ASK if b in tr_lower(txt)]
        if bad:
            errs.append(f"yönlendirici/yemleyici ifade: '{bad[0]}' → '{txt[:60]}'")
    if opts[0].get("hypothesis") == opts[1].get("hypothesis"):
        errs.append("iki seçenek aynı hipoteze dayanıyor")
    _, blk, _ = parse_research(s["id"])
    proven = [str(x) for x in (blk.get("kanitlanmis") or [])]
    narr = " ".join(seg["text"] for seg in s["segments"])
    sents = sentences(narr)
    for o in opts:
        hid, lab = o.get("hypothesis"), str(o.get("label", "")).strip()
        if hid not in valid:
            errs.append(f"seçenek {o.get('key')}: '{hid}' araştırmadaki geçerli hipotezlerden değil "
                        f"(geçerli: {', '.join(valid)}) → kaynakta olmayan iddia")
            continue
        if not lab or len(lab) > 60:
            errs.append(f"seçenek {o['key']}: etiket boş ya da 60 karakterden uzun")
        if any(overlap(lab, p) >= 0.6 for p in proven):
            errs.append(f"seçenek {o['key']}: kanıtlanmış bir gerçeği seçenek gibi sunuyor")
        keys = [tr_lower(k) for k in valid[hid]["anahtar"]]
        basis = [x for x in sents if any(k in tr_lower(x) for k in keys)]
        if not basis:
            errs.append(f"seçenek {o['key']} ({hid}): dayanağı anlatımda yok (anahtar: {', '.join(keys)})")
        elif not any(any(m in tr_lower(x) for m in HEDGES) for x in basis):
            errs.append(f"seçenek {o['key']} ({hid}): dayanak cümlesi hipotezi kanıtlanmış gibi sunuyor "
                        f"(ör. 'öne sürüldü', 'bir görüşe göre', 'olabilir' gibi bir çekince yok)")
    last = s["segments"][-1]
    lq = [sh for sh in last["shots"] if sh.get("graphic") == "question_card"]
    if len(qcards) != 1 or not lq:
        errs.append("ab_final: son bölümde tam olarak bir question_card olmalı")
    else:
        sp = lq[0].get("spec", {})
        if (sp.get("question", "").strip(), sp.get("a", "").strip(), sp.get("b", "").strip()) != (
                q, str(opts[0].get("label", "")).strip(), str(opts[1].get("label", "")).strip()):
            errs.append("question_card metni ab.question / ab.options ile birebir aynı değil")
        hint = sp.get("hint", "Yorumlara A ya da B yaz")
        bad = [b for b in BANNED_ASK if b in tr_lower(hint)]
        if bad:
            errs.append(f"kart ipucu yönlendirici: '{bad[0]}'")
    if len(last["text"]) > int(c["max_final_segment_chars"]):
        errs.append(f"A/B bölümü {len(last['text'])} karakter > {c['max_final_segment_chars']} (video uzamamalı)")
    return errs, warns


def final_row(s):
    """analytics.finals tablosu için satır (script.json + atama)."""
    a = assignment(s["id"]) or {}
    ab = s.get("ab") or {}
    o = ab.get("options") or [{}, {}]
    hyp = None
    if s.get("ending") == "ab_final":
        _, blk, _ = parse_research(s["id"])
        ids = {x.get("hypothesis") for x in o}
        hyp = json.dumps([h for h in (blk or {}).get("hipotezler", []) if str(h.get("id")) in ids], ensure_ascii=False)
    return {"video_id": s["id"], "final_type": s.get("ending"), "experiment": a.get("experiment"), "arm": a.get("arm"),
            "eligible": None if not a else int(bool(a.get("eligible"))), "eligibility_reason": a.get("eligibility_reason"),
            "assign_method": a.get("method"), "question": ab.get("question"),
            "option_a": o[0].get("label") if len(o) > 0 else None, "option_b": o[1].get("label") if len(o) > 1 else None,
            "hypotheses_json": hyp}


# ---------------- ölçüm ----------------
def _near(c, table, cols, vid, target, tol_h, extra=""):
    rows = c.execute(f"SELECT captured_at, {cols} FROM {table} WHERE video_id=? {extra}", (vid,)).fetchall()
    best = None
    for r in rows:
        d = abs((datetime.fromisoformat(r[0]) - target).total_seconds()) / 3600
        if d <= tol_h and (best is None or d < best[0]):
            best = (d, r)
    return best[1] if best else None


def metrics(c, vid, cf):
    p = c.execute("SELECT published_at FROM posts WHERE video_id=? AND platform='youtube'", (vid,)).fetchone()
    if not p or not p[0]:
        return None
    tgt = datetime.fromisoformat(p[0]) + timedelta(hours=cf["compare_age_h"])
    tol = cf["age_tolerance_h"]
    m = {"published_at": p[0]}
    pub = _near(c, "public_stats", "views, likes, comments, comments_state", vid, tgt, tol) if _has(c, "public_stats") else None
    stu = _near(c, "stats", "views, shares, avg_view_s, retention, swipe_away_pct", vid, tgt, tol, "AND platform='youtube'")
    pv = pub[1] if pub else None
    m["views"] = pv
    m["comment_rate"] = (pub[3] / pv * 100) if pub and pv and pub[3] is not None else None
    m["like_rate"] = (pub[2] / pv * 100) if pub and pv and pub[2] is not None else None
    sv = stu[1] if stu else None
    m["share_rate"] = (stu[2] / sv * 100) if stu and sv and stu[2] is not None else None
    m["avg_view_s"] = stu[3] if stu else None
    m["view_pct"] = stu[4] if stu else None
    m["swipe_pct"] = stu[5] if stu else None
    return m


def _has(c, t):
    return bool(c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (t,)).fetchone())


METRICS = [("comment_rate", "Yorum/izlenme %"), ("like_rate", "Beğeni/izlenme %"), ("share_rate", "Paylaşım/izlenme %"),
           ("avg_view_s", "Ort. izlenme sn"), ("view_pct", "İzlenme %"), ("swipe_pct", "Kaydırıp geçme %")]


def f1(v, nd=2):
    return "—" if v is None else f"{v:.{nd}f}"


def report_md():
    cf, st = cfg(), load_state()
    A = st[EXP]["assignments"]
    n_ab, n_ct = counts(st)
    L = ["# A/B final deneyi — rapor", "",
         f"> **KEŞİF AMAÇLI.** Hedef örneklem {cf['target_ab']} A/B + {cf['target_control']} kontrol; şu an {n_ab} + {n_ct}. "
         "Bu büyüklükte fark istatistiksel olarak kanıtlanamaz; sonuçlar yalnızca yön gösterir. "
         "Format/stil/anlatıcı rotasyonu sürdüğü için karıştırıcı etkiler vardır (tabloda gösterilir). "
         "Bu rapor stratejiyi, format ağırlıklarını veya final listesini OTOMATİK DEĞİŞTİRMEZ.", "",
         f"Durum: enabled={cf['enabled']} · measurement_ready={cf['measurement_ready']} · "
         f"karşılaştırma yaşı {cf['compare_age_h']}±{cf['age_tolerance_h']} sa · atama: kategori içinde 2'li blok rastgele "
         f"(tohum {cf['seed']})", ""]
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True) if DB.exists() else None
    fm = {}
    try:
        import format_manager, style_manager
        fm = {h["video_id"]: h for h in format_manager.load_state()["history"]}
        sm = {h["video_id"]: h.get("style") for h in style_manager.load_state()["history"]}
    except Exception:
        sm = {}
    nar = dict(con.execute("SELECT id, narrator FROM videos")) if con else {}
    dur = dict(con.execute("SELECT id, duration_s FROM videos")) if con else {}
    rows = []
    for a in A:
        if a["arm"] is None:
            continue
        m = metrics(con, a["video_id"], cf) if con else None
        rows.append((a, m))
    L += ["## Videolar", "", "| Video | Kol | Kategori | Format | Stil | Anlatıcı | Süre | " +
          " | ".join(x[1] for x in METRICS) + " |", "|" + "---|" * (7 + len(METRICS))]
    missing = 0
    for a, m in rows:
        vals = [f1(m.get(k)) if m else "—" for k, _ in METRICS]
        missing += sum(v == "—" for v in vals)
        L.append(f"| {a['video_id']} | {a['arm']} | {a['category']} | {fm.get(a['video_id'], {}).get('format', '—')} | "
                 f"{sm.get(a['video_id'], '—')} | {nar.get(a['video_id']) or '—'} | {f1(dur.get(a['video_id']), 0)} | "
                 + " | ".join(vals) + " |")
    L += ["", f"Eksik metrik hücresi: {missing} (okunamayan değer boş bırakılır, tahmin yazılmaz).", "",
          "## Kol medyanları", "", "| Metrik | A/B (n) | Kontrol (n) |", "|---|---|---|"]
    for k, lab in METRICS:
        cell = []
        for arm in ("ab", "kontrol"):
            v = [m[k] for a, m in rows if a["arm"] == arm and m and m.get(k) is not None]
            cell.append(f"{f1(stat.median(v)) if v else '—'} ({len(v)})")
        L.append(f"| {lab} | {cell[0]} | {cell[1]} |")
    L += ["", "## Eşleşmiş çiftler (aynı kategori, en yakın yayın tarihi)", ""]
    used, pairs = set(), []
    abs_ = [(a, m) for a, m in rows if a["arm"] == "ab"]
    cts = [(a, m) for a, m in rows if a["arm"] == "kontrol"]
    for a, m in abs_:
        cand = [(x, y) for x, y in cts if x["category"] == a["category"] and x["video_id"] not in used]
        if not cand:
            L.append(f"- {a['video_id']}: aynı kategoride eşleşecek kontrol yok (eşleşmedi)")
            continue
        x, y = min(cand, key=lambda t: abs((datetime.fromisoformat(t[0]["at"]) - datetime.fromisoformat(a["at"])).days))
        used.add(x["video_id"])
        pairs.append((a, m, x, y))
        L.append(f"- {a['video_id']} ↔ {x['video_id']}: yorum/izlenme {f1(m and m.get('comment_rate'))} vs "
                 f"{f1(y and y.get('comment_rate'))} · izlenme % {f1(m and m.get('view_pct'))} vs {f1(y and y.get('view_pct'))}")
    L += ["", "## Uygun bulunmayan konular (deney dışı, mevcut final sistemi)", ""]
    L += [f"- {a['video_id']}: {a['eligibility_reason']}" for a in A if not a["eligible"]] or ["- yok"]
    if con:
        con.close()
    return "\n".join(L)


def readiness():
    """Veri toplama altyapısının durumu. Deneyi açmadan önce kullanıcıya sunulur; hiçbir şey yazmaz."""
    out, ok = [], True
    if not DB.exists():
        return False, ["analitik veritabanı yok"]
    c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    since = (datetime.now() - timedelta(days=7)).isoformat()
    pubs = [r[0] for r in c.execute("SELECT video_id FROM posts WHERE platform='youtube'")]
    if not _has(c, "public_stats"):
        ok = False
        out.append("public_stats tablosu yok → herkese açık sayfadan izlenme/beğeni/yorum toplanmıyor")
    else:
        n = c.execute("SELECT COUNT(DISTINCT video_id), SUM(comments IS NULL), COUNT(*) FROM public_stats WHERE captured_at>=?",
                      (since,)).fetchone()
        out.append(f"public_stats (7 gün): {n[0]}/{len(pubs)} video, {n[2]} kayıt, yorumu okunamayan {n[1] or 0}")
        if n[0] < len(pubs) or (n[1] or 0) > 0:
            ok = False
    s = c.execute("SELECT COUNT(DISTINCT video_id), SUM(retention IS NULL), SUM(swipe_away_pct IS NULL), "
                  "SUM(shares IS NULL), COUNT(*) FROM stats WHERE platform='youtube' AND captured_at>=?", (since,)).fetchone()
    out.append(f"Studio stats (7 gün): {s[0]}/{len(pubs)} video, {s[4]} kayıt; izlenme% boş {s[1]}, kaydırma% boş {s[2]}, "
               f"paylaşım boş {s[3]}")
    if not s[4] or (s[1] or 0) > s[4] * 0.2:
        ok = False
        out.append("Studio tutma verisi eksik (>%20 boş) → izlenme süresi/oranı karşılaştırılamaz")
    c.close()
    return ok, out


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "eligible":
        ok, why, info = eligible(sys.argv[2])
        print("UYGUN" if ok else "UYGUN DEĞİL", "—", why)
        for n in info.get("notes", []):
            print("  ·", n)
    elif cmd == "report":
        print(report_md())
    elif cmd == "readiness":
        ok, lines = readiness()
        print("\n".join(lines))
        print("VERİ ALTYAPISI:", "HAZIR" if ok else "HAZIR DEĞİL")
        sys.exit(0 if ok else 1)
    else:
        c, st = cfg(), load_state()
        n_ab, n_ct = counts(st)
        print(f"A/B final deneyi: {'AKTİF' if active(c) else 'KAPALI'} (enabled={c['enabled']}, "
              f"measurement_ready={c['measurement_ready']}) · A/B {n_ab}/{c['target_ab']} · kontrol {n_ct}/{c['target_control']}")
        for line in st[EXP]["log"][-10:]:
            print(" ", line)
