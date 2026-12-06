"""run_lock senaryo testleri — yalnızca geçici klasörde (AMF_LOCK_DIR / AMF_LOCK_LOG). Gerçek .locks, veritabanı,
yayınlar ve zamanlanmış görevlere dokunmaz.  Kullanım: cd scripts && ../.venv/Scripts/python.exe ../tests/test_run_lock.py"""
import json, os, subprocess, sys, tempfile, threading, time
from datetime import datetime, timedelta
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(SCRIPTS.parent / "tests"))
import db_guard  # noqa: E402  6.12.2026: bu süreç + tüm alt süreçler üretim DB'sine erişemez
db_guard.install()
TMP = Path(tempfile.mkdtemp(prefix="runlock_test_"))
os.environ.update(AMF_LOCK_DIR=str(TMP / "locks"), AMF_LOCK_LOG=str(TMP / "locks.log"), AMF_LOCK_POLL="0.1")
import run_lock as rl  # noqa: E402  (ortam değişkenlerinden sonra)

PY = sys.executable
res = []


def ok(name, cond, info=""):
    res.append(bool(cond)); print(("GEÇTİ " if cond else "KALDI ") + name + (f" — {info}" if info else ""))


def sleeper(sec=120):
    """Sahip rolündeki gerçek, canlı süreç (oturum süreci yerine)."""
    return subprocess.Popen([PY, "-c", f"import time; time.sleep({sec})"])


def cli(owner, session, *args, timeout=60):
    env = dict(os.environ, AMF_LOCK_OWNER_PID=str(owner), AMF_LOCK_SESSION=session, PYTHONIOENCODING="utf-8")
    env.pop("CLAUDE_PID", None)
    p = subprocess.run([PY, str(SCRIPTS / "run_lock.py"), *args], env=env, capture_output=True, text=True,
                       encoding="utf-8", timeout=timeout)
    return p.returncode, p.stdout


def logtext():
    return (TMP / "locks.log").read_text(encoding="utf-8") if (TMP / "locks.log").exists() else ""


def lockrec(name):
    f = TMP / "locks" / f"{name}.lock"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None


A, B, C = sleeper(), sleeper(), sleeper()
try:
    # 1. normal tamamlanma
    c, _ = cli(A.pid, "S-A", "acquire", "uretim", "--task", "gizemli-gunluk-uretim", "--info", "1. istatistik")
    r = lockrec("uretim")
    ok("01 acquire → 0", c == 0)
    ok("02 kilit dosyası: görev, PID, başlangıç, çalışma bilgisi", r and r["task"] == "gizemli-gunluk-uretim" and r["pid"] == A.pid
       and r["started"] and r["info"] == "1. istatistik" and r["pid_started"], f"alanlar: {sorted(r)}")
    ok("03 status <ad> dolu → 3", cli(B.pid, "S-B", "status", "uretim")[0] == 3)
    c, _ = cli(A.pid, "S-A", "note", "uretim", "5. üretim")
    ok("04 note (sahibi) çalışma bilgisini günceller", c == 0 and lockrec("uretim")["info"] == "5. üretim")
    # 2. aynı görev ikinci kez
    c, out = cli(B.pid, "S-B", "acquire", "uretim", "--task", "gizemli-gunluk-uretim")
    ok("05 ikinci kopya alamaz → 3 ve loglanır", c == 3 and "ALINAMADI" in logtext() and lockrec("uretim")["pid"] == A.pid)
    ok("06 aynı oturum yeniden alır (yeniden giriş) → 0", cli(A.pid, "S-A", "acquire", "uretim")[0] == 0)
    ok("07 başkası bırakamaz → 5, kilit duruyor", cli(B.pid, "S-B", "release", "uretim")[0] == 5 and lockrec("uretim"))
    ok("08 not başkası yazamaz → 5", cli(B.pid, "S-B", "note", "uretim", "x")[0] == 5)
    c, _ = cli(A.pid, "S-A", "release", "uretim")
    ok("09 normal tamamlanma: sahibi bırakır → 0, dosya yok", c == 0 and lockrec("uretim") is None and "BIRAKILDI" in logtext())
    ok("10 boş kilidi bırakmak zararsız → 0", cli(A.pid, "S-A", "release", "uretim")[0] == 0)
    ok("11 status boş → 0", cli(A.pid, "S-A", "status", "uretim")[0] == 0)

    # 3. beklenmeyen kapanma (sahip süreç ölür)
    D = sleeper()
    cli(D.pid, "S-D", "acquire", "uretim", "--info", "5. üretim")
    D.kill(); D.wait()
    c, out = cli(B.pid, "S-B", "acquire", "uretim")
    arch = list((TMP / "locks" / "arsiv").glob("uretim_*.json"))
    ok("12 sahibi ölen kilit sahipsiz sayılır, arşivlenip alınır", c == 0 and lockrec("uretim")["pid"] == B.pid and arch
       and "SAHİPSİZ_KALDIRILDI" in logtext())
    cli(B.pid, "S-B", "release", "uretim")

    # 4. bayat (>6 sa) ama sahibi YAŞIYOR → silinmez, süreç öldürülmez
    cli(C.pid, "S-C", "acquire", "aylik")
    r = lockrec("aylik"); r["started"] = (datetime.now() - timedelta(hours=7)).replace(microsecond=0).isoformat()
    (TMP / "locks" / "aylik.lock").write_text(json.dumps(r), encoding="utf-8")
    c, _ = cli(B.pid, "S-B", "acquire", "aylik")
    ok("13 >6 sa + sahibi yaşıyor → 4, kilit duruyor", c == 4 and lockrec("aylik")["pid"] == C.pid and "ESKİ_AMA_YAŞIYOR" in logtext())
    ok("14 sahip süreç sonlandırılmadı", C.poll() is None)
    c, out = cli(B.pid, "S-B", "status")
    ok("15 status bayat uyarısı gösterir", "saatten eski" in out)
    # 5. bayat ve sahibi ölü → kaldırılır
    C.kill(); C.wait()
    c, _ = cli(B.pid, "S-B", "acquire", "aylik")
    ok("16 >6 sa + sahibi ölü → kaldırılır, alınır", c == 0 and lockrec("aylik")["pid"] == B.pid)
    cli(B.pid, "S-B", "release", "aylik")
    # 6. PID yeniden kullanımı: PID canlı ama başlangıç zamanı farklı → başka süreç → sahipsiz
    E = sleeper()
    cli(E.pid, "S-E", "acquire", "yedek")
    r = lockrec("yedek"); r["pid_started"] -= 5000; r["session"] = "S-ESKI"
    (TMP / "locks" / "yedek.lock").write_text(json.dumps(r), encoding="utf-8")
    ok("17 PID yeniden kullanımı ayırt edilir (canlı süreç öldürülmeden)", cli(B.pid, "S-B", "acquire", "yedek")[0] == 0 and E.poll() is None)
    cli(B.pid, "S-B", "release", "yedek"); E.kill()
    # 7. bozuk kilit dosyası ve ölü iç kilit
    (TMP / "locks" / "chrome.lock").write_text("{yarım", encoding="utf-8")
    ok("18 bozuk kilit dosyası arşivlenir, alınır", cli(B.pid, "S-B", "acquire", "chrome")[0] == 0 and "BOZUK_KALDIRILDI" in logtext())
    cli(B.pid, "S-B", "release", "chrome")
    (TMP / "locks" / ".guard").write_text(json.dumps({"pid": 999999, "t": time.time()}))
    ok("19 ölü sürecin iç kilidi işlemi kilitlemez", cli(B.pid, "S-B", "acquire", "chrome")[0] == 0)
    cli(B.pid, "S-B", "release", "chrome")

    # 8. bekleme: dolu kilit süre içinde boşalırsa alınır
    cli(A.pid, "S-A", "acquire", "chrome")
    threading.Timer(1.0, lambda: cli(A.pid, "S-A", "release", "chrome")).start()
    t0 = time.time(); c, _ = cli(B.pid, "S-B", "acquire", "chrome", "--wait", "15")
    ok("20 --wait: boşalınca alır", c == 0 and 0.8 < time.time() - t0 < 10 and "BEKLENİYOR" in logtext(), f"{time.time() - t0:.1f} sn")
    cli(B.pid, "S-B", "release", "chrome")
    cli(A.pid, "S-A", "acquire", "chrome")
    t0 = time.time(); c, _ = cli(B.pid, "S-B", "acquire", "chrome", "--wait", "2")
    ok("21 --wait süresi dolunca 3", c == 3 and time.time() - t0 >= 1.9)
    cli(A.pid, "S-A", "release", "chrome")

    # 9. eşzamanlı 8 süreç aynı anda (beklemesiz) → tam 1 kazanan
    owners = [sleeper() for _ in range(8)]
    out = [None] * 8
    def go(i): out[i] = cli(owners[i].pid, f"S-{i}", "acquire", "uretim")[0]
    th = [threading.Thread(target=go, args=(i,)) for i in range(8)]
    [t.start() for t in th]; [t.join() for t in th]
    ok("22 eşzamanlı 8 süreç: tam 1 kazanır", sorted(out) == [0] + [3] * 7, str(out))
    win = out.index(0); cli(owners[win].pid, f"S-{win}", "release", "uretim")
    [o.kill() for o in owners]
    # 10. run: eşzamanlı 6 iş seri çalışır (aralıklar çakışmaz)
    trace = TMP / "trace.txt"
    job = f"import time,os; f=open(r'{trace}','a'); f.write(f'B {{time.time()}}\\n'); f.flush(); time.sleep(0.4); f.write(f'E {{time.time()}}\\n')"
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    ps = [subprocess.Popen([PY, str(SCRIPTS / "run_lock.py"), "run", "chrome", "--wait", "60", "--", PY, "-c", job], env=env,
                           stdout=subprocess.DEVNULL) for _ in range(6)]
    codes = [p.wait() for p in ps]
    ev = [l.split() for l in trace.read_text().splitlines()]
    seq = "".join(e[0] for e in ev)
    ok("23 run: 6 eşzamanlı iş sırayla, hiç çakışma yok", codes == [0] * 6 and seq == "BE" * 6, seq)
    ok("24 run sonrası kilit bırakıldı", lockrec("chrome") is None)
    # 11. hata: komut başarısız → kod iletilir, kilit bırakılır
    p = subprocess.run([PY, str(SCRIPTS / "run_lock.py"), "run", "aylik", "--", PY, "-c", "raise SystemExit(7)"], env=env, capture_output=True)
    ok("25 hata senaryosu: çıkış kodu 7 iletilir, kilit bırakılır", p.returncode == 7 and lockrec("aylik") is None)
    try:
        with rl.held("yedek"):
            raise ValueError("test hatası")
    except ValueError:
        pass
    ok("26 Python içinde istisna → kilit bırakıldı", lockrec("yedek") is None)
    # 12. run sarmalayıcısı sert öldürülür (beklenmeyen kapanma) → sonraki alır
    w = subprocess.Popen([PY, str(SCRIPTS / "run_lock.py"), "run", "aylik", "--", PY, "-c", "import time; time.sleep(60)"], env=env,
                         stdout=subprocess.DEVNULL)
    for _ in range(100):
        if lockrec("aylik"): break
        time.sleep(0.1)
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(w.pid)], capture_output=True); w.wait()
    ok("27 sert öldürülen sürecin kilidi sahipsiz → alınır", lockrec("aylik") and cli(B.pid, "S-B", "acquire", "aylik")[0] == 0)
    cli(B.pid, "S-B", "release", "aylik")

    # 13. koordinasyon: günlük üretim 'uretim' tutarken yedek görev engellenmez; yükleme chrome altında + yeniden kontrol
    posts = TMP / "posts.txt"
    def publish(owner, session, who):
        c, _ = cli(owner, session, "acquire", "chrome", "--wait", "30")
        assert c == 0
        done = posts.exists() and "2026-12-04" in posts.read_text()
        if not done:  # kilit altında yeniden kontrol → yükle → kaydet
            time.sleep(0.5)
            with open(posts, "a") as f: f.write(f"2026-12-04 {who}\n")
        cli(owner, session, "release", "chrome")
    G, Y = sleeper(), sleeper()
    cli(G.pid, "S-G", "acquire", "uretim", "--task", "gizemli-gunluk-uretim")
    ok("28 yedek görev, üretim sürerken kendi kilidini alır (gereksiz engel yok)", cli(Y.pid, "S-Y", "acquire", "yedek")[0] == 0)
    t1 = threading.Thread(target=publish, args=(G.pid, "S-G", "gunluk")); t2 = threading.Thread(target=publish, args=(Y.pid, "S-Y", "yedek"))
    t1.start(); t2.start(); t1.join(); t2.join()
    n = posts.read_text().count("2026-12-04")
    ok("29 aynı anda yayın denemesi: tam 1 yükleme (çift yükleme yok)", n == 1, posts.read_text().strip())
    cli(Y.pid, "S-Y", "release", "yedek"); cli(G.pid, "S-G", "release", "uretim"); G.kill(); Y.kill()

    # 14. gerçek oturum kimliği (CLAUDE_PID) — test ortamında
    env2 = dict(os.environ, PYTHONIOENCODING="utf-8"); env2.pop("AMF_LOCK_OWNER_PID", None); env2.pop("AMF_LOCK_SESSION", None)
    if os.environ.get("CLAUDE_PID"):
        subprocess.run([PY, str(SCRIPTS / "run_lock.py"), "acquire", "uretim"], env=env2, capture_output=True)
        r = lockrec("uretim")
        ok("30 Claude oturumunda sahip = CLAUDE_PID (oturum süreci)", r and r["pid"] == int(os.environ["CLAUDE_PID"]) and r["owner_kind"] == "claude-oturumu")
        p = subprocess.run([PY, str(SCRIPTS / "run_lock.py"), "release", "uretim"], env=env2, capture_output=True)
        ok("31 aynı oturumun ayrı komutu bırakabilir", p.returncode == 0 and lockrec("uretim") is None)
    ok("32 bilinmeyen kilit adı reddedilir → 2", cli(A.pid, "S-A", "acquire", "baska")[0] == 2)

    # 15. strateji atomik yazımı: yazarken eşzamanlı okuyan hiç yarım dosya görmez
    import strategy, yaml
    target = TMP / "strategy.yaml"; strategy._atomic(target, {"version": 0})
    errs, stop = [], threading.Event()
    def reader():
        while not stop.is_set():
            try:
                d = yaml.safe_load(target.read_text(encoding="utf-8"))
                if not isinstance(d, dict) or "pad" not in d and d.get("version") != 0: errs.append(d)
            except Exception as e:
                if not isinstance(e, PermissionError): errs.append(repr(e))
    t = threading.Thread(target=reader); t.start()
    for i in range(300):
        for _ in range(5):
            try: strategy._atomic(target, {"version": i, "pad": "x" * 20000}); break
            except PermissionError: time.sleep(0.01)
    stop.set(); t.join()
    ok("33 strateji dosyası atomik yazılıyor (300 yazım, okuyucu yarım dosya görmedi)", not errs, str(errs[:2]))
finally:
    for p in (A, B, C):
        p.kill()

print("\n--- kilit günlüğünden örnek ---")
print("\n".join(logtext().splitlines()[:6]))
# 6.12.2026: başarılıysa geçici klasör silinir; başarısızsa inceleme için kalır
if all(res):
    import shutil
    shutil.rmtree(TMP, ignore_errors=True)
print(f"\nSONUÇ: {sum(res)}/{len(res)} geçti  (geçici klasör: {TMP} — " + ("silindi" if not TMP.exists() else "KALDI") + ")")
sys.exit(0 if all(res) else 1)
