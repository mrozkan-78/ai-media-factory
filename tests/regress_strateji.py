"""Strateji sistemi regresyon paketi. Kullanım: cd scripts && ../.venv/Scripts/python.exe ../tests/regress_strateji.py ../tests
Tüm yazmalar geçici klasöre yönlendirilir; gerçek performance.db / state / strategy dosyalarına yazılmaz."""
import sys, json, shutil, random, io, contextlib, calendar, hashlib, subprocess, os
from pathlib import Path
from datetime import date, datetime
from collections import Counter
SCR = Path(sys.argv[1]); sys.path[:0] = [os.getcwd(), str(SCR)]
import synth, sandbox
import strategy as stg, format_manager as fm, analytics as an, script_lint, run_pipeline
ROOTDIR = Path("..").resolve()
REAL = ROOTDIR / "analytics" / "performance.db"
WATCH = [REAL, ROOTDIR/"config/format_state.json", ROOTDIR/"config/style_state.json", ROOTDIR/"config/strategy.yaml"]
md5 = lambda p: hashlib.md5(p.read_bytes()).hexdigest() if p.exists() else None
before = {p: md5(p) for p in WATCH}
FM = ["dosya_acilisi", "uc_ipucu", "zaman_tuneli", "teori_duellosu", "harita_yolculugu", "tek_nesne"]
T = SCR / "regress_tmp"; res = []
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
db = sandbox.make(T/"s1", REAL)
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
    d = sandbox.make(T/tag, REAL); synth.fill(d, n, datetime(2026, 12, 4, 20), good, hours_after=hours, followers=foll)
    c = an.db(); rows = an.latest_rows(c); return an.evaluate_month(c, rows, "2026-12-02", "2026-12-31")["verdict"]
sandbox.make(T/"s2r", REAL); c = an.db()
ok("2a gerçek veri → YETERSİZ VERİ", an.evaluate_month(c, an.latest_rows(c), "2026-12-02", "2026-12-31")["verdict"] == "YETERSİZ VERİ")
ok("2b iyi ay (Instagram yok) → TUTTU", verdict("s2b", 24, lambda i: True) == "TUTTU")
ok("2c kötü ay → TUTMADI", verdict("s2c", 24, lambda i: False) == "TUTMADI")
ok("2d yayından <20 sa ölçüm → YETERSİZ", verdict("s2d", 24, lambda i: True, hours=5) == "YETERSİZ VERİ")
ok("2e 10 video → YETERSİZ", verdict("s2e", 10, lambda i: True) == "YETERSİZ VERİ")

# --- 3. strateji ---
def month(tag, good_fmt, end, keep=False):
    if not keep: sandbox.make(T/tag, REAL)
    d = an.DB; h = synth.fill(d, 24, datetime(end.year, end.month, 2, 20) if keep else datetime(2026, 12, 4, 20),
                             lambda i: FM[i % 6] == good_fmt, fmt_fn=lambda i: FM[i % 6], followers=150, prefix=tag)
    st = json.load(open(fm.STATE_PATH, encoding="utf-8")); st["history"] += h
    json.dump(st, open(fm.STATE_PATH, "w", encoding="utf-8")); return _q(stg.monthly, end)
sandbox.make(T/"s3r", REAL); n0 = _q(stg.monthly, date(2026, 12, 31))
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
sandbox.make(T/"s3dry", REAL); synth.fill(an.DB, 24, datetime(2026, 12, 4, 20), lambda i: True, followers=150)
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

# --- gerçek dosyalar değişmedi + CLI ---
after = {p: md5(p) for p in WATCH}
ok("Z gerçek DB/state/strateji dosyaları değişmedi", before == after)
env = dict(os.environ, PYTHONIOENCODING="utf-8")
for cmd in (["strategy.py", "show"], ["analytics.py", "insights"], ["style_manager.py", "report"]):
    rc = subprocess.run([sys.executable, *cmd], capture_output=True, env=env).returncode
    ok(f"CLI {' '.join(cmd)}", rc == 0)
shutil.rmtree(T, ignore_errors=True)
print(f"\nSONUÇ: {sum(x for _, x in res)}/{len(res)} geçti")
sys.exit(0 if all(x for _, x in res) else 1)
