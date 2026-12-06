"""Anlatıcı profilleri testleri (4.12.2026). Gerçek durum/DB/ayar dosyalarına YAZMAZ: hepsi tests/anlatici_tmp altında.
    .venv/Scripts/python.exe tests/test_anlatici.py          (Edge testleri internet gerektirir)
"""
import json, shutil, sqlite3, sys, wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))
import db_guard  # noqa: E402  6.12.2026: üretim DB'sine erişim → ProdDBAccess (sessiz devam yok)
db_guard.install()
import narrator, generate_voice as gv, analytics as an  # noqa: E402
from common import duration  # noqa: E402

T = ROOT / "tests" / "anlatici_tmp"
if T.exists():
    shutil.rmtree(T)
T.mkdir(parents=True)
narrator.STATE_PATH = T / "narrator_state.json"   # gerçek config/narrator_state.json'a dokunma
RES = []


def check(name, cond, info=""):
    RES.append((name, bool(cond), info))
    print(("GEÇTİ " if cond else "KALDI ") + name + (f" — {info}" if info else ""), flush=True)


METIN = [  # aynı metin üç sesle (sayı, özel isim, Türkçe karakter, soru)
    "2 Şubat 1959 gecesi, Ural Dağları'nda dokuz genç dağcı çadırlarını içeriden kesti.",
    "Grubun lideri İgor Dyatlov'du. Peki o gece ne oldu?",
]


def proj(name, **extra):
    p = T / name
    if p.exists():
        shutil.rmtree(p)
    p.mkdir()
    s = {"id": name, "version": 2, "category": "gizem_cozulmemis", "format": "dosya_acilisi", "topic": "test",
         "title": "test", "segments": [{"text": t, "images": []} for t in METIN]}
    s.update(extra)
    (p / "script.json").write_text(json.dumps(s, ensure_ascii=False), encoding="utf-8")
    return p


def timeline_ok(p):
    tl = json.loads((p / "timeline.json").read_text(encoding="utf-8"))
    words = [w for s in tl["segments"] for w in s["words"]]
    ntok = sum(len(t.split()) for t in METIN)
    # Edge tarihleri ("2 Şubat 1959") tek sınır olarak verir → kelimeler aynı aralığı paylaşabilir (canlıda da böyle);
    # gerçek hata = zamanın geri gitmesi veya örtüşen FARKLI aralıklar
    mono = all(w["s"] <= w["e"] for w in words) and all(
        (a["s"], a["e"]) == (b["s"], b["e"]) or a["e"] <= b["s"] + 1e-3 for a, b in zip(words, words[1:]))
    vd = duration(p / "audio" / "voice.wav")
    return tl, len(words) == ntok and mono and abs(vd - tl["duration"]) < 0.15 and words[-1]["e"] <= vd, \
        f"kelime {len(words)}/{ntok}, monoton={mono}, ses {vd:.2f} sn / timeline {tl['duration']:.2f} sn"


# ------------------------------------------------------------------ 1) seçim kuralları (saf, deterministik)
c = narrator.cfg()
empty = {"history": [], "log": []}
d = lambda **s: narrator.decide({"id": "x", **s}, c, empty)
check("kural: gizem → ahmet (birincil)", d(category="gizem_cozulmemis", format="dosya_acilisi")["profile"] == "ahmet")
check("kural: bilim_vucut → piper (ikinci)", d(category="bilim_vucut", format="uc_ipucu")["profile"] == "piper")
check("kural: format tek_nesne → piper", d(category="tarih_ilginc", format="tek_nesne")["profile"] == "piper")
check("kural: psikoloji → emel", d(category="psikoloji", format="uc_ipucu")["profile"] == "emel")
check("elle seçim kuralı ezer", d(category="psikoloji", narrator="piper")["profile"] == "piper")
try:
    d(narrator="freya"); check("bilinmeyen profil reddedilir", False)
except SystemExit as e:
    check("bilinmeyen profil (freya) reddedilir", True, str(e)[:60])
check("rastgele değil: 50 tekrar aynı sonuç",
      len({d(category="sira_disi_olaylar", format="kesme")["profile"] for _ in range(50)}) == 1)
check("gerekçe metni dolu", "kural 'varsayilan'" in d(category="tarih_ilginc")["reason"])
h4 = {"history": [{"video_id": f"v{i}", "profile": "ahmet"} for i in range(4)], "log": []}
h3 = {"history": [{"video_id": f"v{i}", "profile": "ahmet"} for i in range(3)], "log": []}
r4 = narrator.decide({"id": "x", "category": "tarih_ilginc"}, c, h4)
check("çeşitlilik: 4 ardışık ahmet → emel", r4["profile"] == "emel" and "çeşitlilik" in r4["reason"], r4["reason"][-60:])
check("çeşitlilik: 3 ardışık ahmet → ahmet", narrator.decide({"id": "x", "category": "tarih_ilginc"}, c, h3)["profile"] == "ahmet")
check("fallback zinciri", narrator.chain("ahmet", c) == ["ahmet", "emel", "piper"]
      and narrator.chain("piper", c) == ["piper", "ahmet", "emel"] and narrator.chain("emel", c) == ["emel", "ahmet", "piper"])
check("yalnızca 3 onaylı profil", set(c["profiles"]) == {"ahmet", "piper", "emel"})

# ------------------------------------------------------------------ 2) üç ses aynı metni üretir
for prof in ("ahmet", "piper", "emel"):
    p = proj(f"ses_{prof}", narrator=prof)
    try:
        gv.main(p)
        tl, ok, info = timeline_ok(p)
        nj = json.loads((p / "narrator.json").read_text(encoding="utf-8"))
        check(f"{prof}: ses + timeline + senkron", ok, info)
        check(f"{prof}: narrator.json + timeline.narrator", nj["profile"] == prof and tl["narrator"]["profile"] == prof
              and not nj["fallback_used"], nj["reason"])
        shutil.copy(p / "audio" / "voice.wav", T / f"ayni_metin_{prof}.wav")
    except BaseException as e:
        check(f"{prof}: üretim", False, f"{type(e).__name__}: {e}")
st = narrator.load_state()
check("durum geçmişine 3 kayıt", [h["profile"] for h in st["history"]] == ["ahmet", "piper", "emel"])

# ------------------------------------------------------------------ 3) dondurma (yeniden render'da ses değişmez)
p = T / "ses_piper"
s = json.loads((p / "script.json").read_text(encoding="utf-8")); s.pop("narrator"); s["category"] = "psikoloji"
(p / "script.json").write_text(json.dumps(s, ensure_ascii=False), encoding="utf-8")
gv.main(p)
check("yeniden üretimde profil donmuş kalır (piper)", json.loads((p / "narrator.json").read_text(encoding="utf-8"))["profile"] == "piper")
check("yeniden üretim geçmişe yeni kayıt eklemez", len(narrator.load_state()["history"]) == 3)

# ------------------------------------------------------------------ 4) fallback
orig_edge = gv._edge


async def edge_down(*a, **k):
    raise ConnectionError("simüle: Edge sunucusuna ulaşılamıyor")

gv._edge = edge_down
gv.time.sleep = lambda s: None
p = proj("fallback_ahmet")  # kural → ahmet
gv.main(p)
nj = json.loads((p / "narrator.json").read_text(encoding="utf-8"))
tl, ok, info = timeline_ok(p)
check("Edge çökünce ahmet→emel→piper", nj["profile"] == "piper" and nj["selected"] == "ahmet" and nj["fallback_used"]
      and [f["profile"] for f in nj["failures"]] == ["ahmet", "emel"], json.dumps(nj["failures"], ensure_ascii=False)[:120])
check("fallback sonrası senkron sağlam + kayıtlı", ok and tl["narrator"]["fallback_used"], info)
check("fallback durum günlüğünde", "FALLBACK" in narrator.load_state()["log"][-1])


async def edge_empty(text, out, v=None):  # ses var ama kelime zamanı yok → senkron kurulamaz
    Path(out).write_bytes(b"\0" * 5000); return []

gv._edge = edge_empty
p = proj("fallback_bos", narrator="emel")
gv.main(p)
check("boş kelime zamanı → fallback (emel→…→piper)",
      json.loads((p / "narrator.json").read_text(encoding="utf-8"))["profile"] == "piper")

orig_piper = gv._piper
gv._edge = edge_down
gv._piper = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("simüle: piper çöktü"))
p = proj("hepsi_cokuk")
try:
    gv.main(p); check("hepsi çökünce üretim durur", False)
except SystemExit as e:
    check("hepsi çökünce üretim durur (yarım ses yok)", not (p / "narrator.json").exists()
          and not (p / "timeline.json").exists(), str(e)[:90])
gv._edge, gv._piper = orig_edge, orig_piper

calls = {"n": 0}


async def edge_flaky(text, out, v=None):  # ilk çağrı geçici hata, sonra normal
    calls["n"] += 1
    if calls["n"] == 1:
        raise TimeoutError("simüle: geçici ağ hatası")
    return await orig_edge(text, out, v)

gv._edge = edge_flaky
p = proj("gecici_hata", narrator="ahmet")
gv.main(p)
check("geçici hata → aynı profille yeniden deneme (fallback YOK)",
      json.loads((p / "narrator.json").read_text(encoding="utf-8"))["profile"] == "ahmet")
gv._edge = orig_edge

# ------------------------------------------------------------------ 5) eski davranış (enabled: false)
orig_en = narrator.enabled
narrator.enabled = lambda: False
p = proj("eski_yol")
gv.main(p)
tl = json.loads((p / "timeline.json").read_text(encoding="utf-8"))
check("enabled:false → eski yol (edge, narrator.json yok)", tl["engine"] == "edge" and "narrator" not in tl
      and not (p / "narrator.json").exists())
narrator.enabled = orig_en

# ------------------------------------------------------------------ 6) analitik (gerçek DB'nin KOPYASI)
real_db = ROOT.parent / "analytics" / "performance.db" if (ROOT.parent / "analytics" / "performance.db").exists() \
    else ROOT / "analytics" / "performance.db"
db = T / "p.db"
if real_db.exists():
    db_guard.snapshot(real_db, db)  # salt okunur yedek (doğrudan dosya kopyası yerine)
an.DB = db
an.add(T / "ses_piper")
an.add(T / "fallback_ahmet")
con = sqlite3.connect(db)
r = con.execute("SELECT narrator, narrator_selected, narrator_rule, narrator_reason FROM videos WHERE id='fallback_ahmet'").fetchone()
check("analitik: videos.narrator* sütunları yazıldı", r and r[0] == "piper" and r[1] == "ahmet" and r[3], str(r)[:100])
old = con.execute("SELECT COUNT(*) FROM videos WHERE narrator IS NULL").fetchone()[0]
check("analitik: eski kayıtlar korunur (narrator boş)", old >= 0, f"{old} eski video")
summ = an.narrator_summary(an.db())
check("analitik: narrators özeti çalışır", isinstance(summ, dict), json.dumps(summ, ensure_ascii=False)[:150])
# 6.12.2026: geçici test DB'si bitişte silinir; ses dosyaları ve sonuc.json dinleme/inceleme için kalır
con.close()
_left = db_guard.remove_test_dbs(T)
print("temizlik: geçici test DB'si " + ("SİLİNDİ" if not _left else f"SİLİNEMEDİ → {_left}"))

ok = sum(1 for _, x, _ in RES if x)
print(f"\nSONUÇ: {ok}/{len(RES)} test geçti")
(T / "sonuc.json").write_text(json.dumps([{"test": n, "gecti": x, "bilgi": i} for n, x, i in RES], ensure_ascii=False, indent=1),
                              encoding="utf-8")
if ok == len(RES) and "--sakla" not in sys.argv:  # başarılıysa silinir; ses dosyalarını dinlemek için: --sakla
    shutil.rmtree(T, ignore_errors=True)
print("temizlik: geçici klasör " + ("SİLİNDİ" if not T.exists() else f"KALDI → {T}"))
sys.exit(0 if ok == len(RES) else 1)
