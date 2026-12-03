"""Görevler arası kilit (run lock) — 4.12.2026.

Kilitler (görev koordinasyonu):
  uretim  günlük üretim görevinin tüm çalışması  → aynı görevin ikinci kopyası çalışmaz
  yedek   21:00 yedek yayın görevi               → aynı görevin ikinci kopyası çalışmaz
  aylik   aylık değerlendirme görevi             → aynı görevin ikinci kopyası çalışmaz
  chrome  Chrome / YouTube Studio kullanımı (istatistik okuma, yükleme). Yükleme öncesi "bugün yayınlandı mı?"
          kontrolü ve posts kaydı BU KİLİT ALTINDA yapılır → çift yükleme olmaz. Yedek görev üretimi beklemez;
          iki görev yalnızca Chrome'u aynı anda kullanmamak için sıraya girer.

Sahip = oturum. Claude oturumunda: CLAUDE_PID (oturum boyunca yaşayan süreç) + o sürecin başlangıç zamanı
(PID yeniden kullanımına karşı) + CLAUDE_CODE_SESSION_ID. Claude dışında: çağıran kabuk. `run` alt komutunda: kendi süreci.
- Sahibi ölmüş kilit (beklenmeyen kapanma) sahipsizdir: arşive taşınır ve yeniden alınabilir.
- Sahibi YAŞAYAN kilit hiçbir zaman otomatik silinmez ve hiçbir süreç sonlandırılmaz — 6 saatten eskiyse
  "eski ama sahibi yaşıyor" (çıkış 4) diye raporlanır; karar kullanıcınındır.

Komutlar (çıkış kodları):
  acquire <ad> [--wait SN] [--task T] [--info "..."]  0 alındı / zaten sende · 3 meşgul · 4 meşgul ve >6 sa (sahibi yaşıyor) · 2 hata
  release <ad> [--force --reason "..."]               0 bırakıldı / zaten boş · 5 sahibi değilsin
  note <ad> "<adım>"                                  çalışma bilgisini günceller (yalnızca sahibi) · 5 sahibi değilsin
  status [<ad>]                                       durum; <ad> verilirse 0 boş · 3 dolu
  log <ad> "<mesaj>"                                  görevin kararını kilit günlüğüne yazar
  run <ad> [--wait SN] -- <komut ...>                 komutu kilit altında çalıştırır; hata/Ctrl+C dahil her durumda bırakır
Günlük: logs/locks.log · Kilitler: .locks/<ad>.lock · Kaldırılan sahipsiz kilitler: .locks/arsiv/
"""
import argparse
import atexit
import json
import os
import socket
import subprocess
import sys
import time
import uuid
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parent.parent
LOCK_DIR = Path(os.environ.get("AMF_LOCK_DIR") or ROOT / ".locks")
LOG = Path(os.environ.get("AMF_LOCK_LOG") or ROOT / "logs" / "locks.log")
STALE_H = 6
NAMES = {"uretim", "yedek", "aylik", "chrome"}
POLL_S = float(os.environ.get("AMF_LOCK_POLL", "10"))


# ---------------- yardımcılar ----------------
def now():
    return datetime.now().replace(microsecond=0)


def log(event, name, msg="", rec=None):
    LOG.parent.mkdir(parents=True, exist_ok=True)
    who = f"pid={rec['pid']} oturum={(rec.get('session') or '-')[:8]} görev={rec.get('task') or '-'}" if rec else ""
    line = f"{now().isoformat(sep=' ')} | {event:<16} | {name:<7} | {who} | {msg}".rstrip(" |")
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")
    print(f"KİLİT {event}: {name} — {msg}" if msg else f"KİLİT {event}: {name}")


def proc_start(pid):
    try:
        return psutil.Process(pid).create_time()
    except (psutil.NoSuchProcess, psutil.AccessDenied, ValueError):
        return None


def me(kind=None):
    """Bu çağrının sahip kimliği."""
    if kind == "process":
        pid, k = os.getpid(), "süreç"
    elif os.environ.get("AMF_LOCK_OWNER_PID"):  # testler için
        pid, k = int(os.environ["AMF_LOCK_OWNER_PID"]), "test"
    elif os.environ.get("CLAUDE_PID") and proc_start(int(os.environ["CLAUDE_PID"])):
        pid, k = int(os.environ["CLAUDE_PID"]), "claude-oturumu"
    else:
        pid, k = os.getppid(), "kabuk"
    session = os.environ.get("AMF_LOCK_SESSION", os.environ.get("CLAUDE_CODE_SESSION_ID", "")) if kind != "process" else ""
    return {"pid": pid, "pid_started": proc_start(pid), "owner_kind": k, "session": session}


def owner_alive(rec):
    """Sahip süreç gerçekten yaşıyor mu? (PID var + başlangıç zamanı aynı → aynı süreç; erişim yoksa güvenli taraf: yaşıyor)"""
    try:
        p = psutil.Process(int(rec["pid"]))
        if p.status() == psutil.STATUS_ZOMBIE:
            return False
        st = rec.get("pid_started")
        return st is None or abs(p.create_time() - float(st)) < 2
    except psutil.NoSuchProcess:
        return False
    except psutil.AccessDenied:
        return True


def same_owner(rec, m):
    if rec.get("session") and m.get("session") and rec["session"] == m["session"]:
        return True  # aynı oturum (oturum süreci yeniden başlamış olabilir)
    return int(rec["pid"]) == m["pid"] and m["pid_started"] is not None and rec.get("pid_started") is not None \
        and abs(float(rec["pid_started"]) - m["pid_started"]) < 2


def age_h(rec):
    return (now() - datetime.fromisoformat(rec["started"])).total_seconds() / 3600


def path(name):
    return LOCK_DIR / f"{name}.lock"


def _retry(fn, *a):
    """Windows'ta dosya o an başka süreçte açıksa kısa aralıklarla yeniden dene."""
    for i in range(60):
        try:
            return fn(*a)
        except PermissionError:
            if i == 59:
                raise
            time.sleep(0.05)


def read(name):
    f = path(name)
    if not f.exists():
        return None
    try:
        return json.loads(_retry(f.read_text, "utf-8"))
    except FileNotFoundError:
        return None
    except (json.JSONDecodeError, OSError, UnicodeDecodeError):
        return {"_bozuk": True}


def write(name, rec):
    LOCK_DIR.mkdir(parents=True, exist_ok=True)
    tmp = LOCK_DIR / f".{name}.{os.getpid()}.tmp"
    tmp.write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    _retry(os.replace, tmp, path(name))


def archive(name, why):
    a = LOCK_DIR / "arsiv"
    a.mkdir(parents=True, exist_ok=True)
    dst = a / f"{name}_{now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}.json"
    _retry(os.replace, path(name), dst)
    return dst


@contextmanager
def guard():
    """Kısa süreli iç kilit: kontrol-et-ve-yaz işlemini atomik yapar (milisaniyeler)."""
    LOCK_DIR.mkdir(parents=True, exist_ok=True)
    g = LOCK_DIR / ".guard"
    t0 = time.time()
    while True:
        try:
            fd = os.open(g, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, json.dumps({"pid": os.getpid(), "t": time.time()}).encode())
            os.close(fd)
            break
        except (FileExistsError, PermissionError):  # Windows: silinmekte olan dosya PermissionError verir
            try:  # iç kilidi tutan süreç öldüyse (iç kilit yalnızca ms tutulur) kaldır
                info = json.loads(g.read_text())
                dead = (info["pid"] == os.getpid() or not psutil.pid_exists(info["pid"])  # kendi sızıntımız / ölü süreç
                        or time.time() - info["t"] > 30)
            except (OSError, ValueError, KeyError):
                dead = time.time() - g.stat().st_mtime > 30 if g.exists() else False
            if dead:
                try:
                    _retry(g.unlink)
                except OSError:
                    pass
                continue
            if time.time() - t0 > 20:
                raise TimeoutError("iç kilit 20 sn alınamadı")
            time.sleep(0.02)
    try:
        yield
    finally:
        try:
            _retry(g.unlink)  # başka süreç o an okuyorsa Windows silmeyi reddeder → yeniden dene
        except FileNotFoundError:
            pass


# ---------------- işlemler ----------------
def try_acquire(name, task, info, m):
    """Bir deneme. Dönüş: (kod, kayıt)."""
    with guard():
        rec = read(name)
        if rec and rec.get("_bozuk"):
            dst = archive(name, "bozuk")
            log("BOZUK_KALDIRILDI", name, f"okunamayan kilit dosyası arşivlendi: {dst.name}")
            rec = None
        if rec and same_owner(rec, m):
            rec.update(pid=m["pid"], pid_started=m["pid_started"], updated=now().isoformat())
            write(name, rec)
            return 0, rec, "zaten bu oturumda (yeniden giriş)"
        if rec and not owner_alive(rec):
            dst = archive(name, "sahipsiz")
            log("SAHİPSİZ_KALDIRILDI", name, f"sahip süreç yok (PID {rec['pid']} sonlanmış/yeniden kullanılmış); "
                f"yaş {age_h(rec):.1f} sa; arşiv: {dst.name}", rec)
            rec = None
        if rec:
            return (4 if age_h(rec) > STALE_H else 3), rec, ""
        rec = {"name": name, "task": task or name, "token": uuid.uuid4().hex, **m,
               "host": socket.gethostname(), "started": now().isoformat(), "updated": now().isoformat(),
               "info": info or "", "cmd": " ".join(sys.argv[:6])}
        write(name, rec)
        return 0, rec, "alındı"


def acquire(name, wait=0, task=None, info=None, m=None):
    m = m or me()
    deadline = time.time() + wait
    first = True
    while True:
        code, rec, msg = try_acquire(name, task, info, m)
        if code == 0:
            log("ALINDI", name, msg + (f" · {info}" if info else ""), rec)
            return 0, rec
        req = f"isteyen PID {m['pid']} ({m['owner_kind']}), görev {task or '-'}; "
        held = req + f"tutan PID {rec['pid']} ({rec.get('owner_kind')}), görev {rec.get('task')}, {age_h(rec):.1f} sa önce, adım: {rec.get('info') or '-'}"
        if first and wait:
            log("BEKLENİYOR", name, f"dolu: {held}; en çok {wait} sn beklenecek")
        first = False
        if time.time() >= deadline:
            if code == 4:
                log("ESKİ_AMA_YAŞIYOR", name, f"{STALE_H} saatten eski ama sahibi yaşıyor → SİLİNMEDİ, süreç sonlandırılmadı. {held}", rec)
            else:
                log("ALINAMADI", name, f"dolu: {held}", rec)
            return code, rec
        time.sleep(min(POLL_S, max(0.05, deadline - time.time())))


def release(name, force=False, reason="", m=None):
    m = m or me()
    with guard():
        rec = read(name)
        if not rec:
            log("ZATEN_BOŞ", name, "bırakılacak kilit yok")
            return 0
        if rec.get("_bozuk") or same_owner(rec, m):
            _retry(path(name).unlink)
            log("BIRAKILDI", name, f"süre {age_h(rec):.2f} sa" if not rec.get("_bozuk") else "bozuk kilit silindi", None if rec.get("_bozuk") else rec)
            return 0
        if force:
            dst = archive(name, "zorla")
            log("ZORLA_BIRAKILDI", name, f"neden: {reason or '-'}; sahip PID {rec['pid']} (süreç SONLANDIRILMADI); arşiv {dst.name}", rec)
            return 0
        log("BIRAKMA_REDDİ", name, f"isteyen PID {m['pid']} sahibi değil (sahip PID {rec['pid']}, görev {rec.get('task')})", rec)
        return 5


def note(name, text, m=None):
    m = m or me()
    with guard():
        rec = read(name)
        if not rec or rec.get("_bozuk") or not same_owner(rec, m):
            log("NOT_REDDİ", name, "kilit sende değil")
            return 5
        rec.update(info=text, updated=now().isoformat())
        write(name, rec)
    return 0


def status(name=None):
    names = [name] if name else sorted(NAMES | {p.stem for p in LOCK_DIR.glob("*.lock")})
    busy = False
    for n in names:
        rec = read(n)
        if not rec:
            print(f"{n:<7} BOŞ")
            continue
        if rec.get("_bozuk"):
            print(f"{n:<7} BOZUK dosya (bir sonraki acquire arşivler)")
            busy = True
            continue
        alive = owner_alive(rec)
        busy = busy or alive
        flag = "" if not alive else (f"  ⚠ {STALE_H} saatten eski — sahibi yaşıyor, elle kontrol et" if age_h(rec) > STALE_H else "")
        print(f"{n:<7} {'DOLU' if alive else 'SAHİPSİZ (sahip süreç yok → alınabilir)'} · görev {rec.get('task')} · "
              f"PID {rec['pid']} ({rec.get('owner_kind')}) · başlangıç {rec['started']} ({age_h(rec):.1f} sa) · "
              f"son güncelleme {rec.get('updated')} · adım: {rec.get('info') or '-'}{flag}")
    return (3 if busy else 0) if name else 0


@contextmanager
def held(name, wait=0, task=None, info=None):
    """Python içinden: with held("chrome", wait=600): ...  — süreç sahipli; hata/çıkışta bırakılır."""
    m = me("process")
    code, rec = acquire(name, wait, task, info, m)
    if code:
        raise RuntimeError(f"kilit alınamadı: {name} (kod {code})")
    done = []

    def _rel():
        if not done:
            done.append(1)
            release(name, m=m)
    atexit.register(_rel)
    try:
        yield rec
    finally:
        _rel()


def main(argv=None):
    ap = argparse.ArgumentParser(description="Görev kilidi")
    sp = ap.add_subparsers(dest="cmd", required=True)
    a = sp.add_parser("acquire"); a.add_argument("name"); a.add_argument("--wait", type=int, default=0)
    a.add_argument("--task"); a.add_argument("--info")
    r = sp.add_parser("release"); r.add_argument("name"); r.add_argument("--force", action="store_true"); r.add_argument("--reason", default="")
    n = sp.add_parser("note"); n.add_argument("name"); n.add_argument("text")
    s = sp.add_parser("status"); s.add_argument("name", nargs="?")
    lg = sp.add_parser("log"); lg.add_argument("name"); lg.add_argument("text")
    ru = sp.add_parser("run"); ru.add_argument("name"); ru.add_argument("--wait", type=int, default=0)
    argv = list(sys.argv[1:] if argv is None else argv)
    run_cmd = argv[argv.index("--") + 1:] if "--" in argv else []  # run <ad> [--wait N] -- <komut>
    o = ap.parse_args(argv[:argv.index("--")] if "--" in argv else argv)
    if getattr(o, "name", None) and o.name not in NAMES and not os.environ.get("AMF_LOCK_ANY"):
        print(f"HATA: bilinmeyen kilit '{o.name}' (geçerli: {', '.join(sorted(NAMES))})")
        return 2
    if o.cmd == "acquire":
        return acquire(o.name, o.wait, o.task, o.info)[0]
    if o.cmd == "release":
        return release(o.name, o.force, o.reason)
    if o.cmd == "note":
        return note(o.name, o.text)
    if o.cmd == "status":
        return status(o.name)
    if o.cmd == "log":
        log("GÖREV_KARARI", o.name, o.text, None)
        return 0
    if o.cmd == "run":
        cmd = run_cmd
        if not cmd:
            print("HATA: run <ad> -- <komut>")
            return 2
        try:
            with held(o.name, o.wait, task="run", info=" ".join(cmd)[:120]):
                return subprocess.call(cmd)
        except RuntimeError as e:
            print(f"HATA: {e}")
            return 3
        except KeyboardInterrupt:
            return 130


if __name__ == "__main__":
    sys.exit(main())
