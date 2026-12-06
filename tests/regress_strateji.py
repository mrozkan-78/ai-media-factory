"""Strateji sistemi regresyon paketi. Kullanım: cd scripts && ../.venv/Scripts/python.exe ../tests/regress_strateji.py ../tests
Tüm yazmalar geçici klasöre yönlendirilir; gerçek performance.db / state / strategy dosyalarına yazılmaz."""
import sys, json, shutil, random, io, contextlib, calendar, hashlib, subprocess, os
from pathlib import Path
from datetime import date, datetime
from collections import Counter
SCR = Path(sys.argv[1]); sys.path[:0] = [os.getcwd(), str(SCR)]
# 6.12.2026 TEST İZOLASYONU: koruyucu, script modüllerinden ÖNCE kurulur. Bu süreçte üretim DB'sine (analytics/performance.db)
# bağlanan/kopyalayan her kod ProdDBAccess ile DURUR. Tek izinli okuma: db_guard.snapshot (mode=ro) → geçici test DB'si.
import db_guard; db_guard.install()
T = SCR / "regress_tmp"; res = []
db_guard.allow_root(T)
import synth, sandbox
import strategy as stg, format_manager as fm, analytics as an, script_lint, run_pipeline
ROOTDIR = Path("..").resolve()
REAL = ROOTDIR / "analytics" / "performance.db"
if not REAL.exists():  # git worktree: canlı DB ana checkout'ta
    _gc = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], capture_output=True, text=True, cwd=ROOTDIR).stdout.strip()
    REAL = Path(_gc).parent / "analytics" / "performance.db"
WATCH = [ROOTDIR/"config/format_state.json", ROOTDIR/"config/style_state.json", ROOTDIR/"config/strategy.yaml"]
md5 = lambda p: hashlib.md5(p.read_bytes()).hexdigest() if p.exists() else None
before = {p: md5(p) for p in WATCH}
fp_before = db_guard.fingerprint(REAL)
if T.exists(): shutil.rmtree(T)
BASE = db_guard.snapshot(REAL, T / "base.db")  # testlerin TEK veri kaynağı (geçici, izole)
FM = ["dosya_acilisi", "uc_ipucu", "zaman_tuneli", "teori_duellosu", "harita_yolculugu", "tek_nesne"]
# 6.12.2026: bu paket strateji sisteminin ESKİ davranışını sınar → A/B deneyi kuralları geçici bir kopyada kapatılır
# (soru_karti açık, deney kapalı). Yeni kurallar tests/test_ab_final.py'de sınanır.
import ab_final, yaml as _y
T.mkdir(parents=True, exist_ok=True)
_c = _y.safe_load(ab_final.CFG_PATH.read_text(encoding="utf-8"))
_c["ab_final"].update(enabled=False, measurement_ready=False, disable_soru_karti=False)
(T / "experiments.yaml").write_text(_y.safe_dump(_c, allow_unicode=True), encoding="utf-8")
ab_final.CFG_PATH, ab_final.STATE_PATH = T / "experiments.yaml", T / "experiment_state.json"
def ok(name, cond, info=""):
    res.append((name, bool(cond))); print(("GEÇTİ " if cond else "KALDI ") + name + (f" — {info}" if info else ""))
q = lambda f, *a, **k: (lambda o: (f(*a, **k), o))(None) if False else _q(f, *a, **k)
def _q(f, *a, **k):
    with contextlib.redirect_stdout(io.StringIO()): return f(*a, **k)

# --- 1. zorunlu denetim ---
src = Path(r"C:/Users/Bayram/OneDrive/Desktop/AI-Media-Factory/output/style_tests/format_test_uc_ipucu")
db = sandbox.make(T/"s1", BASE)
p = T/"s1"/"proj"; shutil.copytree(src, p, ignore=shutil.ignore_patterns("*.mp4", "render", "audio", "ai", "*.jpg", "*.png"))
s = json.loads((p/"script.json").read_text(encoding="utf-8"))
st = json.load(open(fm.STATE_PATH, encoding="utf-8"))
ok("1a pick kaydı yoksa denetim KALDI", not _q(script_lint.main, p))
st["history"].append({"video_id": s["id"], "format": s["format"], "ending": s["ending"], "date": "2026-12-03"})
json.dump(st, open(fm.STATE_PATH, "w", encoding="utf-8"))
ok("1b pick'li temiz senaryo GEÇTİ", _q(script_lint.main, p))
s2 = dict(s); s2.pop("format"); (p/"script.json").write_text(json.dumps(s2, ensure_ascii=False), encoding="utf-8")
ok("1c format alanı yoksa run_pipeline durur (1)", _q(run_pipeline.main, p) == 1)

# --- 2. aylık hüküm ---
def verdict(tag, n, good, hours=48, foll=150):
    d = sandbox.make(T/tag, BASE); synth.fill(d, n, datetime(2026, 12, 4, 20), good, hours_after=hours, followers=foll)
    c = an.db(); rows = an.latest_rows(c); return an.evaluate_month(c, rows, "2026-12-02", "2026-12-31")["verdict"]
sandbox.make(T/"s2r", BASE); c = an.db()
ok("2a gerçek veri → YETERSİZ VERİ", an.evaluate_month(c, an.latest_rows(c), "2026-12-02", "2026-12-31")["verdict"] == "YETERSİZ VERİ")
ok("2b iyi ay (Instagram yok) → TUTTU", verdict("s2b", 24, lambda i: True) == "TUTTU")
ok("2c kötü ay → TUTMADI", verdict("s2c", 24, lambda i: False) == "TUTMADI")
ok("2d yayından <20 sa ölçüm → YETERSİZ", verdict("s2d", 24, lambda i: True, hours=5) == "YETERSİZ VERİ")
ok("2e 10 video → YETERSİZ", verdict("s2e", 10, lambda i: True) == "YETERSİZ VERİ")

# --- 3. strateji ---
def month(tag, good_fmt, end, keep=False):
    if not keep: sandbox.make(T/tag, BASE)
    d = an.DB; h = synth.fill(d, 24, datetime(end.year, end.month, 2, 20) if keep else datetime(2026, 12, 4, 20),
                             lambda i: FM[i % 6] == good_fmt, fmt_fn=lambda i: FM[i % 6], followers=150, prefix=tag)
    st = json.load(open(fm.STATE_PATH, encoding="utf-8")); st["history"] += h
    json.dump(st, open(fm.STATE_PATH, "w", encoding="utf-8")); return _q(stg.monthly, end)
sandbox.make(T/"s3r", BASE); n0 = _q(stg.monthly, date(2026, 12, 31))
ok("3a gerçek veri → strateji yok", n0 is None and not stg.CFG.exists())
v1 = month("s3", "uc_ipucu", date(2026, 12, 31))
w = stg.load()[0]["weights"]["formats"]
ok("3b başarılı format ağırlığı arttı", v1 and w["uc_ipucu"] > 1.5 and w["dosya_acilisi"] < 1, f"uc_ipucu {w['uc_ipucu']}")
ok("3c arşiv + log", (stg.HIST/"v001_2026-12-31.yaml").exists() and (stg.HIST/"log.jsonl").exists())
v2 = month("s3", "zaman_tuneli", date(2027, 1, 31), keep=True)
ok("3d ikinci ay v2 (parent v1)", v2 and v2["version"] == 2 and v2["parent"] == 1)
good = stg.CFG.read_text(encoding="utf-8"); stg.CFG.write_text("weights: {formats: {uc_ipucu: 99}}", encoding="utf-8")
s_, src_ = stg.load(); ok("3e bozuk dosya → son geçerli arşiv", s_["version"] == 2 and "arşiv" in src_, src_)
stg.CFG.write_text(good, encoding="utf-8"); _q(stg.rollback)
ok("3f rollback → v1", stg.load()[0]["version"] == 1)
bad = dict(stg.load()[0]); bad["weights"] = {"formats": {"uc_ipucu": 50}, "categories": {}}
try: stg.save_new(bad); ok("3g hatalı öneri reddedildi", False)
except ValueError: ok("3g hatalı öneri reddedildi", True)
sandbox.make(T/"s3dry", BASE); synth.fill(an.DB, 24, datetime(2026, 12, 4, 20), lambda i: True, followers=150)
_q(stg.monthly, date(2026, 12, 31), dry=True); ok("3h dry-run dosya yazmaz", not stg.CFG.exists() and not stg.HIST.exists())

# --- 3b. günlük kullanım ---
month("s3b", "uc_ipucu", date(2026, 12, 31))
def dist(n=1200):
    st = json.load(open(fm.STATE_PATH, encoding="utf-8")); c = fm.cfg(); random.seed(7)
    return Counter(fm.choose(c, st)[0] for _ in range(n))["uc_ipucu"] / n
with_s = dist(); shutil.move(stg.CFG, T/"held.yaml"); shutil.move(stg.HIST, T/"held_h")
without = dist(); shutil.move(T/"held.yaml", stg.CFG); shutil.move(T/"held_h", stg.HIST)
ok("3i strateji uc_ipucu seçimini artırıyor", with_s > without + 0.1, f"{without:.0%} → {with_s:.0%}")
last2 = [h["format"] for h in json.load(open(fm.STATE_PATH, encoding="utf-8"))["history"][-2:]]
st = json.load(open(fm.STATE_PATH, encoding="utf-8")); c = fm.cfg()
ok("3j son 2 format yine yasak", not any(fm.choose(c, st)[0] in last2 for _ in range(300)))
out = io.StringIO()
with contextlib.redirect_stdout(out): an.insights()
ok("3k insights strateji aralığını uyguluyor", "STRATEJİ aktif v1" in out.getvalue())

# --- 4. rapor tabloları ---
r = (T/"s3b"/"reports"/"monthly"/"2026-12-31.md").read_text(encoding="utf-8")
ok("4a rapor tabloları", all(x in r for x in ["### Format", "### Final tipi", "### Stil", "### Kategori", "### Süre", "### Görsel yaklaşım", "## Strateji"]))
ok("4b JSON hüküm dosyası", (T/"s3b"/"reports"/"monthly"/"2026-12-31.json").exists())

# --- 5. son gün ---
bad = [(y, m) for y in range(2026, 2031) for m in range(1, 13)
       if sum(stg.is_last_day(date(y, m, d)) for d in range(28, calendar.monthrange(y, m)[1] + 1)) != 1]
ok("5a 60 ayda tam 1 son gün (Şubat/artık yıl)", not bad)
ok("5b 30 Ocak'ta ATLANDI", _q(stg.monthly, date(2027, 1, 30)) is None)

# --- CLI duman testleri: İZOLE kökte (common.ROOT → geçici kök; üretim DB'si koruyucuyla kapalı) ---
n_core = len(res)
env = dict(os.environ, PYTHONIOENCODING="utf-8")
CLI = SCR / "cli_sandbox.py"
CR = T / "cli_root"
(CR / "analytics").mkdir(parents=True); (CR / "reports").mkdir(); (CR / "output" / "published").mkdir(parents=True)
_live_cfg = ROOTDIR / "config"
shutil.copytree(_live_cfg, CR / "config", ignore=lambda d, names: [x for x in names if not (Path(d, x).is_dir() or x.endswith((".yaml", ".json", ".jsonl")))
                                                                      or any(k in x.lower() for k in ("secret", "token", "credential", ".env"))])
shutil.copy(BASE, CR / "analytics" / "performance.db")
for cmd in (["strategy.py", "show"], ["analytics.py", "insights"], ["style_manager.py", "report"]):
    r = subprocess.run([sys.executable, str(CLI), str(CR), *cmd], capture_output=True, env=env, text=True, encoding="utf-8")
    ok(f"CLI {' '.join(cmd)} (izole kök)", r.returncode == 0, (r.stderr or "")[-300:] if r.returncode else "")
_t = {x for x in db_guard.fingerprint(CR / "analytics" / "performance.db")}
ok("I1 CLI'ler izole test DB'sini kullandı (analytics.db() tabloları test DB'sinde)", {"videos", "stats", "finals", "public_stats"} <= _t)

# --- NEGATİF testler: üretim DB'sine erişim AÇIK HATA ile durmalı ---
import sqlite3
def raises(f):
    try: f(); return False
    except db_guard.ProdDBAccess as e: return db_guard.MARK in str(e)
ok("N1 sqlite3.connect(üretim DB) → ProdDBAccess", raises(lambda: sqlite3.connect(REAL)))
ok("N2 salt okunur URI (mode=ro) bile → ProdDBAccess", raises(lambda: sqlite3.connect(f"file:{REAL.as_posix()}?mode=ro", uri=True)))
_save = an.DB; an.DB = REAL
ok("N3 analytics.db() üretim yoluna yönlendirilirse → ProdDBAccess", raises(an.db)); an.DB = _save
ok("N4 shutil.copy(üretim DB → geçici) → ProdDBAccess", raises(lambda: shutil.copy(REAL, T / "kacak.db")) and not (T / "kacak.db").exists())
_rel = os.path.relpath(REAL, os.getcwd())
ok("N5 göreli yol (" + _rel.replace(os.sep, "/") + ") → ProdDBAccess", raises(lambda: sqlite3.connect(_rel)))
_fake = ROOTDIR / "tests" / "_sahte_kok" / "analytics" / "performance.db"
ok("N6 izinli kök dışındaki her analytics/performance.db → ProdDBAccess, dosya oluşmaz", raises(lambda: sqlite3.connect(_fake)) and not _fake.exists())
r = subprocess.run([sys.executable, str(CLI), str(REAL.parent.parent), "analytics.py", "insights", "--gercek-kok"], capture_output=True, env=env, text=True, encoding="utf-8")
ok("N7 CLI gerçek köke yönlendirilirse sessiz devam etmez (rc=97 + ihlal mesajı)", r.returncode == 97 and db_guard.MARK in (r.stderr or ""), f"rc={r.returncode}")
_c8 = sqlite3.connect(BASE)
ok("N8 koruyucuyla izole DB'ye erişim serbest (yanlış pozitif yok)", _c8.execute("select count(*) from videos").fetchone()[0] >= 0); _c8.close()

# N9 kapsam: çalıştırılabilir her test dosyası koruyucuyu script modüllerinden önce kurar
_suites = sorted(SCR.glob("test_*.py")) + sorted(SCR.glob("regress_*.py")) + [SCR / "anlatici_render.py", SCR / "cli_sandbox.py"]
_miss = [f.name for f in _suites if "db_guard.install()" not in f.read_text(encoding="utf-8")]
ok("N9 tüm test paketlerinde koruyucu kurulu", not _miss and len(_suites) >= 6, f"eksik: {_miss}" if _miss else f"{len(_suites)} dosya")
# N10 dolaylı erişim: koruyucuyu devralan sıradan bir alt süreç de üretim DB'sine bağlanamaz
r = subprocess.run([sys.executable, "-c", f"import sqlite3; sqlite3.connect(r'{REAL}')"], capture_output=True, env=env, text=True, encoding="utf-8")
ok("N10 alt süreç (subprocess) de üretim DB'sine bağlanamaz", r.returncode != 0 and db_guard.MARK in (r.stderr or ""), f"rc={r.returncode}")
# N11 fallback yok: izole kökte test DB'si yoksa üretim DB'sine düşülmez, açık hata
_nf = T / "bos_kok"; (_nf / "config").mkdir(parents=True)
r = subprocess.run([sys.executable, str(CLI), str(_nf), "analytics.py", "insights"], capture_output=True, env=env, text=True, encoding="utf-8")
ok("N11 izole DB yoksa fallback YOK (rc=98 + ihlal mesajı, DB oluşmaz)",
   r.returncode == 98 and db_guard.MARK in (r.stderr or "") and not (_nf / "analytics").exists(), f"rc={r.returncode}")
# N12 fallback yok: modül yönlendirmesi kaçarsa (DB yolu varsayılan üretim yoluna döner) hata, sessiz devam yok
import importlib
_keep = an.DB; importlib.reload(an)  # yönlendirme yok → DB varsayılan (üretim) yoluna döner
ok("N12 yönlendirilmemiş analytics.db() → ProdDBAccess", raises(an.db), str(an.DB)); an.DB = _keep

# --- gerçek dosyalar değişmedi (TÜM testlerden SONRA) + temizlik ---
after = {p: md5(p) for p in WATCH}
fp_after = db_guard.fingerprint(REAL)
ok("Z gerçek state/strateji dosyaları değişmedi", before == after)
ok("Z2 üretim DB şeması + tüm tablo içerikleri değişmedi", fp_before == fp_after,
   "" if fp_before == fp_after else str({k for k in set(fp_before) | set(fp_after) if fp_before.get(k) != fp_after.get(k)}))
import gc; db_guard.close_all(); gc.collect()
shutil.rmtree(T, ignore_errors=True)
ok("C geçici test kökü (DB'ler dahil) silindi", not T.exists())
# Önceki 27'lik paketin karşılığı: 23 strateji testi + 3 CLI + Z (artık izole kökte / DB parmak iziyle)
legacy = res[:n_core] + [x for x in res[n_core:] if x[0].startswith(("CLI ", "Z "))]
iso = [x for x in res[n_core:] if x not in legacy]
print()
print(f"SONUÇ (strateji paketi, eski 27'lik kapsam): {sum(x for _, x in legacy)}/{len(legacy)} geçti")
print(f"SONUÇ (yeni izolasyon/negatif testler): {sum(x for _, x in iso)}/{len(iso)} geçti")
print(f"SONUÇ: {sum(x for _, x in res)}/{len(res)} geçti")
sys.exit(0 if all(x for _, x in res) else 1)
