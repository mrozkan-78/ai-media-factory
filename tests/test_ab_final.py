"""A/B final deneyi testleri (6.12.2026). Gerçek durum/DB/ayar dosyalarına YAZMAZ: hepsi tests/ab_tmp altında.
Kullanım (worktree kökünden): .venv\\Scripts\\python.exe tests/test_ab_final.py
"""
import contextlib
import copy
import hashlib
import io
import json
import shutil
import sqlite3
import sys
from datetime import datetime, timedelta
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))
import db_guard  # noqa: E402  6.12.2026: üretim DB'sine erişim → ProdDBAccess (sessiz devam yok)
db_guard.install()
import ab_final as ab, format_manager as fm, analytics as an, public_stats as ps, style_manager as sm, script_lint  # noqa

T = ROOT / "tests" / "ab_tmp"
WATCH = [ROOT / "config" / x for x in ("format_state.json", "style_state.json", "experiments.yaml", "formats.yaml")] + \
        [ROOT / "analytics" / "performance.db", ROOT.parent / "analytics" / "performance.db",
         ROOT.parent / "config" / "format_state.json"]
md5 = lambda p: hashlib.md5(p.read_bytes()).hexdigest() if p.exists() else None
before = {p: md5(p) for p in WATCH}
res = []


def ok(name, cond, info=""):
    res.append((name, bool(cond)))
    print(("GEÇTİ " if cond else "KALDI ") + name + (f" — {info}" if info and not cond else ""))


def quiet(f, *a, **k):
    with contextlib.redirect_stdout(io.StringIO()):
        return f(*a, **k)


# ---------------- korumalı alan ----------------
if T.exists():
    shutil.rmtree(T)
(T / "sources").mkdir(parents=True)
(T / "pub").mkdir()
BASE_CFG = yaml.safe_load((ROOT / "config" / "experiments.yaml").read_text(encoding="utf-8"))


def set_cfg(**kw):
    c = copy.deepcopy(BASE_CFG)
    c["ab_final"].update(kw)
    (T / "experiments.yaml").write_text(yaml.safe_dump(c, allow_unicode=True), encoding="utf-8")


def reset_state():
    for f in ("experiment_state.json", "format_state.json"):
        (T / f).unlink(missing_ok=True)
    json.dump({"history": [], "log": []}, open(T / "format_state.json", "w", encoding="utf-8"))


ab.CFG_PATH, ab.STATE_PATH, ab.SOURCES, ab.DB = T / "experiments.yaml", T / "experiment_state.json", T / "sources", T / "p.db"
fm.STATE_PATH = T / "format_state.json"
script_lint.PUB = T / "pub"
an.DB = sm.DB = T / "p.db"
shutil.copy(ROOT / "config" / "style_state.json", T / "style_state.json")
sm.STATE_PATH = T / "style_state.json"
set_cfg()
reset_state()


def src(url, destek="dogrudan", alinti="kaynaktaki ifade", kopya="hayir", dayandigi=""):
    return {"url": url, "yayinci": "x", "destek": destek, "alinti": alinti, "kopya_mi": kopya, "dayandigi": dayandigi}


def H(hid, iddia, anahtar, kaynaklar):
    return {"id": hid, "iddia": iddia, "anahtar": anahtar, "kaynaklar": kaynaklar}


GOOD = {"durum": "cozulmedi", "kanitlanmis": ["Test sinyali 1977 yılında 72 saniye boyunca kaydedildi"],
        "hipotezler": [H("H1", "Kuyruklu yıldızın hidrojen bulutu", ["kuyruklu yıldız"],
                         [src("https://arxiv.org/abs/1"), src("https://www.space.com/a")]),
                       H("H2", "Manyetar patlamasıyla parlayan soğuk hidrojen bulutu", ["manyetar"],
                         [src("https://arxiv.org/abs/2"), src("https://www.popsci.com/b")])]}


def research(vid, blk, cat="gizem_cozulmemis"):
    body = f"# Test\n\nTarih: {vid} · Kategori: {cat}\n\n| İddia | K1 | K2 | Durum |\n|---|---|---|---|\n"
    if blk is not None:
        body += "\n## Hipotezler\n\n```yaml\n" + yaml.safe_dump(blk, allow_unicode=True) + "```\n"
    (T / "sources" / f"{vid}.md").write_text(body, encoding="utf-8")


# ---------------- 1. alan adı ve bağımsızlık ----------------
ok("1a reg_domain alt alan", ab.reg_domain("https://en.wikipedia.org/wiki/X") == "wikipedia.org")
ok("1b reg_domain ikinci düzey (com.tr)", ab.reg_domain("https://www.hurriyet.com.tr/a") == "hurriyet.com.tr")
ok("1c iki farklı site → 2", ab.independent_groups([src("https://a.com/1"), src("https://b.org/2")])[0] == 2)
ok("1d aynı site iki sayfa → 1", ab.independent_groups([src("https://a.com/1"), src("https://www.a.com/2")])[0] == 1)
n, notes = ab.independent_groups([src("https://a.com/1", dayandigi="https://arxiv.org/abs/9"),
                                  src("https://b.org/2", dayandigi="https://arxiv.org/abs/9")])
ok("1e farklı sitelerde aynı haber (aynı köken) → 1", n == 1, notes)
ok("1f köken + ondan aktaran haber → 1",
   ab.independent_groups([src("https://arxiv.org/abs/9"), src("https://b.org/2", dayandigi="https://arxiv.org/abs/9")])[0] == 1)
ok("1g kopya kaynak sayılmaz", ab.independent_groups([src("https://a.com/1"), src("https://b.org/2", kopya="evet")])[0] == 1)
ok("1h alıntısız kaynak sayılmaz", ab.independent_groups([src("https://a.com/1"), src("https://b.org/2", alinti="")])[0] == 1)
ok("1i karşı kaynak destek sayılmaz", ab.independent_groups([src("https://a.com/1"), src("https://b.org/2", destek="karsi")])[0] == 1)

# ---------------- 2. uygunluk ----------------
research("v-good", GOOD)
ok("2a iki geçerli hipotez → UYGUN", ab.eligible("v-good")[0], ab.eligible("v-good")[1])
b = copy.deepcopy(GOOD); b["durum"] = "cozuldu"; research("v-solved", b)
e = ab.eligible("v-solved")
ok("2b çözülmüş olay → UYGUN DEĞİL (sahte ikilem yok)", not e[0] and "cozuldu" in e[1], e[1])
research("v-noblock", None)
ok("2c Hipotezler bloğu yok → UYGUN DEĞİL", not ab.eligible("v-noblock")[0])
b = copy.deepcopy(GOOD); b["hipotezler"][1]["kaynaklar"] = [src("https://arxiv.org/abs/2")]; research("v-one", b)
ok("2d tek kaynaklı hipotez → seçenek olamaz → UYGUN DEĞİL", not ab.eligible("v-one")[0])
b = copy.deepcopy(GOOD)
b["hipotezler"][1]["kaynaklar"] = [src("https://x.com/1", dayandigi="https://arxiv.org/abs/2"),
                                   src("https://y.com/1", dayandigi="https://arxiv.org/abs/2")]
research("v-syn", b)
ok("2e iki sitede kopyalanmış aynı haber → UYGUN DEĞİL", not ab.eligible("v-syn")[0])
b = copy.deepcopy(GOOD); b["hipotezler"][1]["iddia"] = "Test sinyali 1977 yılında 72 saniye boyunca kaydedildi"
research("v-mix", b)
e = ab.eligible("v-mix")
ok("2f kanıtlanmış gerçek hipotez gibi yazılmış → sayılmaz", not e[0] and any("kanıtlanmış" in n for n in e[2]["notes"]))
b = copy.deepcopy(GOOD); b["durum"] = "bilinmiyor"; research("v-bad", b)
ok("2g geçersiz durum alanı → UYGUN DEĞİL", not ab.eligible("v-bad")[0])
b = copy.deepcopy(GOOD)
b["hipotezler"][1]["kaynaklar"] = [src("https://x.com/1", destek="aktarim"), src("https://y.org/1", destek="aktarim")]
research("v-noprim", b)
e = ab.eligible("v-noprim")
ok("2i yalnızca aktarım (birincil kaynak yok) → seçenek olamaz", not e[0] and any("birincil" in n for n in e[2]["notes"]))
research("v-nocat", GOOD, cat="")
ok("2h kategori yok → UYGUN DEĞİL", not ab.eligible("v-nocat")[0])

# ---------------- 3. atama ----------------
set_cfg(enabled=False, measurement_ready=False)
ok("3a deney kapalı → atama yok", ab.assign("v-good") is None and not ab.STATE_PATH.exists())
set_cfg(enabled=True, measurement_ready=False)
ok("3b enabled ama ölçüm hazır değil → atama yok", ab.assign("v-good") is None and not ab.STATE_PATH.exists())
set_cfg(enabled=True, measurement_ready=True)
cats = ["gizem_cozulmemis", "tarih_gizem", "bilim_gizem"]
for i in range(18):
    research(f"e{i:02d}", GOOD, cat=cats[i % 3])
arms = [ab.assign(f"e{i:02d}")["arm"] for i in range(12)]
st = ab.load_state()
ok("3c 12 uygun video → 6 A/B + 6 kontrol", (arms.count("ab"), arms.count("kontrol")) == (6, 6), arms)
blocks_ok = all(sorted(x["order"]) == ["ab", "kontrol"] for x in st["ab_final"]["assignments"] if x.get("order"))
per = {}
for x in st["ab_final"]["assignments"]:
    per.setdefault(x["category"], []).append(x["arm"])
ok("3d her blok 1 A/B + 1 kontrol; her kategoride kollar dengeli (fark ≤1)",
   blocks_ok and all(abs(v.count("ab") - v.count("kontrol")) <= 1 for v in per.values()), per)
ok("3e atama yöntemi kayıtlı (blokta tohum/blok/sıra, kotada gerekçe)",
   all(x["category"] and (("tohum" in x["method"]) if x.get("order") else x["method"].startswith("kota"))
       for x in st["ab_final"]["assignments"]))
again = ab.assign("e03")
ok("3f aynı videoya ikinci çağrı aynı kolu döndürür (idempotent)", again["arm"] == arms[3] and len(ab.load_state()["ab_final"]["assignments"]) == 12)
r = ab.assign("e12")
ok("3g hedefler dolunca atama yok", r["arm"] is None and "tamamlandı" in r["method"])
r = ab.assign("v-solved")
ok("3h uygun olmayan konu → kol yok, gerekçe kayıtlı", r["arm"] is None and not r["eligible"] and "cozuldu" in r["eligibility_reason"])
first = [x["arm"] for x in ab.load_state()["ab_final"]["assignments"][:12]]
reset_state()
again = [ab.assign(f"e{i:02d}")["arm"] for i in range(12)]
ok("3i aynı tohum → aynı atama (tekrarlanabilir)", again == first)
reset_state()
seq = [{"arm": "ab", "category": "z", "method": "x", "video_id": f"q{i}", "eligible": True} for i in range(6)]
json.dump({"ab_final": {"assignments": seq, "log": []}}, open(ab.STATE_PATH, "w", encoding="utf-8"))
ok("3j A/B kotası dolu → sonraki uygun video kontrol", ab.assign("e00")["arm"] == "kontrol")
random_counts = []
for seed in range(40):
    reset_state(); set_cfg(enabled=True, measurement_ready=True, seed=seed)
    a = [ab.assign(f"e{i:02d}")["arm"] for i in range(6)]
    random_counts.append(a[0])
ok("3k farklı tohumlarda ilk kol değişir (gerçekten rastgele)", 8 < random_counts.count("ab") < 32, random_counts.count("ab"))

# ---------------- 4. format_manager entegrasyonu ----------------
set_cfg(enabled=False, measurement_ready=False)
reset_state()
f_td = fm.formats()["teori_duellosu"]
ends = set()
for i in range(40):
    reset_state()
    h = quiet(fm.pick, f"p{i}", "teori_duellosu")
    ends.add(h["ending"])
ok("4a soru_karti kapalı: teori_duellosu soru_karti seçmez, yedek final gelir", "soru_karti" not in ends and ends <= {"hukum", "kesme"}, ends)
ok("4b uc_ipucu / harita: soru_karti yerine 2 final", fm.allowed_endings(fm.formats()["uc_ipucu"]) == ["hukum", "kesme"]
   and fm.allowed_endings(fm.formats()["harita_yolculugu"]) == ["kesme", "dongu"])
ok("4c question_card soru_karti kapalıyken tercih listesinde yok", "question_card" not in fm.prefer_graphics(f_td, "hukum"))
ok("4d deney kapalı: format geçmişine kol yazılmaz", "arm" not in h and not ab.STATE_PATH.exists())
set_cfg(enabled=False, measurement_ready=False, disable_soru_karti=False)
ok("4e disable_soru_karti=false → eski final listesi birebir",
   all(fm.allowed_endings(f) == f["endings"] and fm.prefer_graphics(f, "hukum") == f["prefer_graphics"] for f in fm.formats().values()))
set_cfg(enabled=True, measurement_ready=True)
reset_state()
out = {}
for i in range(4):
    research(f"k{i}", GOOD, cat="tarih_gizem")
    h = quiet(fm.pick, f"k{i}", "dosya_acilisi")
    out[h["arm"]] = out.get(h["arm"], []) + [h["ending"]]
ok("4f A/B kolu → ending=ab_final", out.get("ab") and all(e == "ab_final" for e in out["ab"]), out)
ok("4g kontrol kolu → normal final (ab_final/soru_karti değil)",
   out.get("kontrol") and all(e not in ("ab_final", "soru_karti") for e in out["kontrol"]), out)
research("k-no", None)
h = quiet(fm.pick, "k-no", "dosya_acilisi")
ok("4h uygun olmayan konu → mevcut final sistemi", h["arm"] is None and h["ending"] in fm.allowed_endings(fm.formats()["dosya_acilisi"]))
try:
    quiet(fm.pick, "k-no3", "dosya_acilisi", "ab_final")
    forced_ok = False
except SystemExit:
    forced_ok = True
ok("4i ab_final elle zorlanamaz (atama yoksa)", forced_ok)

# ---------------- 5. senaryo doğrulama ----------------
reset_state()
set_cfg(enabled=True, measurement_ready=True)
research("s-ab", GOOD)
json.dump({"ab_final": {"assignments": [
    {"video_id": "s-ab", "experiment": "ab_final", "arm": "ab", "category": "gizem_cozulmemis", "eligible": True,
     "eligibility_reason": "test", "method": "test"},
    {"video_id": "s-ct", "experiment": "ab_final", "arm": "kontrol", "category": "gizem_cozulmemis", "eligible": True,
     "eligibility_reason": "test", "method": "test"}], "log": []}}, open(ab.STATE_PATH, "w", encoding="utf-8"))
Q, LA, LB = "Sence sinyal nereden geldi?", "Kuyruklu yıldız", "Manyetar ve hidrojen bulutu"
SCR = {"id": "s-ab", "ending": "ab_final",
       "ab": {"question": Q, "options": [{"key": "A", "hypothesis": "H1", "label": LA},
                                         {"key": "B", "hypothesis": "H2", "label": LB}]},
       "segments": [{"text": "Sinyal 1977'de 72 saniye sürdü.", "shots": []},
                    {"text": "2017'de bir ekip sinyalin bir kuyruklu yıldızdan gelmiş olabileceğini öne sürdü. "
                             "2024'te başka bir ekip ise bir manyetar patlamasının hidrojen bulutunu parlatmış olabileceğini savundu.",
                     "shots": []},
                    {"text": "İki açıklama da kanıtlanamadı. Sence hangisi?", "shots": [
                        {"kind": "graphic", "graphic": "question_card", "spec": {"question": Q, "a": LA, "b": LB}}]}]}
ok("5a geçerli A/B senaryosu → hata yok", ab.validate(SCR) == ([], []), ab.validate(SCR))


def bad(mut, label, needle):
    s = copy.deepcopy(SCR)
    mut(s)
    e = ab.validate(s)[0]
    ok(label, any(needle in x for x in e), e)


bad(lambda s: s["ab"]["options"][1].update(hypothesis="H9"), "5b kaynakta olmayan hipotez → HATA", "kaynakta olmayan")
bad(lambda s: s["segments"][1].update(text="Başka bir şey anlatıldı."), "5c dayanak anlatılmamış → HATA", "dayanağı anlatımda yok")
bad(lambda s: s["segments"][1].update(text="Sinyal bir kuyruklu yıldızdan geldi. Manyetar hidrojeni parlattı."),
    "5d hipotez kesin dille (çekincesiz) → HATA", "kanıtlanmış gibi")
bad(lambda s: s["segments"][2]["shots"][0]["spec"].update(a="Uzaylılar"), "5e kart metni ≠ seçenek → HATA", "birebir")
bad(lambda s: s["ab"].update(question="Abone ol ve söyle: hangisi?"), "5f yemleyici soru → HATA", "yemleyici")
bad(lambda s: s["ab"].update(question="Sence hangisi."), "5g soru işareti yok → HATA", "soru olmalı")
bad(lambda s: s["ab"]["options"][1].update(hypothesis="H1"), "5h iki seçenek aynı hipotez → HATA", "aynı hipoteze")
bad(lambda s: s["segments"][2].update(text="x" * 300), "5i A/B bölümü uzun → HATA", "uzamamalı")
bad(lambda s: s["ab"]["options"][0].update(label="Test sinyali 1977 yılında 72 saniye boyunca kaydedildi"),
    "5j kanıtlanmış gerçek seçenek yapılmış → HATA", "kanıtlanmış bir gerçeği")
bad(lambda s: s["segments"][2]["shots"][0]["spec"].update(hint="Hemen yorumla!"), "5k yönlendirici kart ipucu → HATA", "ipucu")
bad(lambda s: s["segments"][0]["shots"].append({"kind": "graphic", "graphic": "question_card", "spec": {}}),
    "5l iki question_card → HATA", "tam olarak bir")
s = copy.deepcopy(SCR); s["id"] = "s-ct"
ok("5m kontrol kolunda ab_final → HATA", any("KONTROL" in x for x in ab.validate(s)[0]))
s = copy.deepcopy(SCR); s["id"] = "s-ct"; s["ending"] = "hukum"; s.pop("ab")
ok("5n kontrol kolunda question_card → HATA", any("question_card" in x for x in ab.validate(s)[0]))
s["segments"][2]["shots"] = []
ok("5o kontrol kolunda normal final → hata yok", ab.validate(s) == ([], []))
s = copy.deepcopy(SCR); s["id"] = "s-none"
ok("5p atanmamış videoda ab_final → HATA", any("A/B koluna atanmış" in x for x in ab.validate(s)[0]))
s = {"id": "s-none", "ending": "soru_karti", "segments": SCR["segments"]}
ok("5r soru_karti finali → HATA (çakışma yok)", any("soru_karti" in x for x in ab.validate(s)[0]))
set_cfg(enabled=False, measurement_ready=False, disable_soru_karti=False)
ok("5s disable_soru_karti=false → eski soru_karti senaryosu hatasız", ab.validate(s) == ([], []))
set_cfg(enabled=True, measurement_ready=True)

# ---------------- 6. analitik ----------------
c = an.db()
tabs = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
ok("6a finals + public_stats tabloları oluşur", {"finals", "public_stats"} <= tabs)
proj = T / "proj_s-ab"; proj.mkdir()
sc = copy.deepcopy(SCR); sc.update(topic="t", category="gizem_cozulmemis", title="T")
(proj / "script.json").write_text(json.dumps(sc, ensure_ascii=False), encoding="utf-8")
an.add(proj)
row = an.db().execute("SELECT final_type, arm, question, option_a, option_b, hypotheses_json FROM finals WHERE video_id='s-ab'").fetchone()
ok("6b A/B videosu ayrı işaretlenir (tür, kol, soru, seçenekler, hipotezler)",
   row and row[:5] == ("ab_final", "ab", Q, LA, LB) and "H1" in row[5] and "arxiv" in row[5], row)
an.stats("s-ab", "youtube", ["views=100", "comments=", "shares=0", "likes=null", "view_pct=?"])
r = an.db().execute("SELECT views, comments, shares, likes, retention FROM stats WHERE video_id='s-ab'").fetchone()
ok("6c okunamayan metrik NULL, gerçek 0 → 0", r == (100, None, 0, None, None), r)
cols_before = [r[1] for r in db_guard.ro_query(ROOT.parent / "analytics" / "performance.db", "PRAGMA table_info(stats)")]     if (ROOT.parent / "analytics" / "performance.db").exists() else None
cols_now = [r[1] for r in an.db().execute("PRAGMA table_info(stats)")]
ok("6d stats/videos tablo yapısı değişmedi", cols_before is None or cols_now == cols_before, (cols_before, cols_now))

# ---------------- 7. herkese açık sayım ayrıştırma ----------------
ok("7a yorum sayısı", ps.parse('"viewCount":"1257" "likeCount":"24" "accessibilityText":"3 yorumu göster"') ==
   {"views": 1257, "likes": 24, "comments": 3, "comments_state": "sayi"})
ok("7b yorum açık, rozet yok → 0 (sifir)", ps.parse('"viewCount":"5" Yorumları göster Yorumları sırala')["comments"] == 0)
m = ps.parse('"viewCount":"5"')
ok("7c belirsiz → NULL (0 değil)", m["comments"] is None and m["comments_state"] == "okunamadi" and m["likes"] is None)
ok("7d binlik ayraç", ps.parse('"accessibilityText":"1.234 yorumu göster"')["comments"] == 1234)

# ---------------- 8. rapor ve hazırlık ----------------
c = an.db()
now = datetime.now()
json.dump({"ab_final": {"assignments": [], "log": []}}, open(ab.STATE_PATH, "w", encoding="utf-8"))
st = ab.load_state()
for i, arm in enumerate(["ab", "kontrol", "ab", "kontrol"]):
    vid = f"r{i}"
    pub = now - timedelta(days=10 - i)
    st["ab_final"]["assignments"].append({"video_id": vid, "experiment": "ab_final", "arm": arm, "category": "gizem_cozulmemis",
                                          "eligible": True, "eligibility_reason": "t", "method": "t", "at": pub.isoformat()})
    c.execute("INSERT INTO posts VALUES(?,?,?,?)", (vid, "youtube", f"https://youtube.com/shorts/x{i}", pub.isoformat()))
    t72 = (pub + timedelta(hours=70)).isoformat()
    c.execute("INSERT INTO public_stats VALUES(?,?,?,?,?,?,?,?)", (vid, f"x{i}", t72, 1000, 20, 4 if arm == "ab" else 1, "sayi", "t"))
    c.execute("INSERT INTO stats(video_id,platform,captured_at,views,shares,avg_view_s,retention,swipe_away_pct) VALUES(?,?,?,?,?,?,?,?)",
              (vid, "youtube", t72, 1000, 2, 30, 50, 45 if i != 3 else None))
    c.execute("INSERT INTO public_stats VALUES(?,?,?,?,?,?,?,?)", (vid, f"x{i}", (pub + timedelta(hours=200)).isoformat(),
                                                                   9999, 99, 99, "sayi", "t"))
c.commit()
json.dump(st, open(ab.STATE_PATH, "w", encoding="utf-8"))
rep = ab.report_md()
ok("8a rapor keşif amaçlı uyarısı + otomatik değişiklik yok", "KEŞİF AMAÇLI" in rep and "OTOMATİK DEĞİŞTİRMEZ" in rep)
ok("8b aynı yaştaki (~72 sa) anlık görüntü kullanılır", "0.40" in rep and "0.10" in rep and "9.90" not in rep, rep[-900:])
ok("8c eksik metrik sayılır, tahmin yazılmaz", "Eksik metrik hücresi: 1" in rep, rep)
ok("8d eşleşmiş çiftler aynı kategoriden", rep.count("↔") == 2)
ok_r, lines = ab.readiness()
ok("8e hazırlık denetimi eksik veride HAZIR DEĞİL der", not ok_r, lines)

# ---------------- 9. gerçek dosyalar değişmedi ----------------
after = {p: md5(p) for p in WATCH}
ok("9a gerçek durum/ayar/DB dosyaları değişmedi", after == before, [str(p) for p in WATCH if after[p] != before[p]])
# 6.12.2026: geçici test DB'si bitişte silinir; diğer çıktılar inceleme için kalır
_left = db_guard.remove_test_dbs(T)
print("temizlik: geçici test DB'si " + ("SİLİNDİ" if not _left else f"SİLİNEMEDİ → {_left}"))

if all(r[1] for r in res):  # başarılıysa geçici klasör tamamen silinir; başarısızsa inceleme için kalır
    shutil.rmtree(T, ignore_errors=True)
print("temizlik: geçici klasör " + ("SİLİNDİ" if not T.exists() else f"KALDI → {T}"))
print(f"\nSONUÇ: {sum(r[1] for r in res)}/{len(res)} GEÇTİ")
sys.exit(0 if all(r[1] for r in res) else 1)
