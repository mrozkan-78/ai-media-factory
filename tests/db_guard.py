"""Test izolasyon koruyucusu (6.12.2026): testler üretim analitik veritabanına ERİŞEMEZ.

install()   → sqlite3.connect ve shutil kopyalama işlevlerini sarar. Hedef bir ÜRETİM veritabanıysa
              (adı performance.db, klasörü analytics, izinli geçici kökler dışında) ProdDBAccess fırlatır — sessiz devam yok.
snapshot()  → TEK izinli istisna: üretim DB'sinin salt okunur (mode=ro) sqlite yedeğini geçici test DB'sine alır.
fingerprint() → test öncesi/sonrası karşılaştırma için şema + içerik özeti (salt okunur, izinli).
Model/üretim kodu DEĞİŞMEZ; yalnızca test süreçleri bu modülü yükler.
"""
import contextlib
import hashlib
import os
import shutil
import sqlite3
import tempfile
from pathlib import Path
from urllib.parse import unquote, urlparse

MARK = "TEST İZOLASYON İHLALİ"


class ProdDBAccess(RuntimeError):
    pass


_allowed_roots = [Path(tempfile.gettempdir()).resolve()]
_bypass = 0
_orig = {}
_open = []  # test sürecinde açılan bağlantılar (sqlite3.Connection zayıf referans desteklemez); close_all ile kapatılır


def allow_root(p):
    """Bu kök altındaki analytics/performance.db dosyaları test DB'si sayılır (ör. tests/regress_tmp)."""
    _allowed_roots.append(Path(p).resolve())
    if os.environ.get("AMF_TEST_DB_GUARD") == "1":
        os.environ.update(child_env())


def child_env() -> dict:
    """Alt süreçlerin de koruyucuyla başlaması için ortam (sitecustomize + izinli kökler). Test süreci bunu
    os.environ'a ekler → her subprocess (env=dict(os.environ, ...) dahil) devralır."""
    site = str(Path(__file__).resolve().parent / "guard_site")
    pp = [x for x in os.environ.get("PYTHONPATH", "").split(os.pathsep) if x and x != site]
    return {"PYTHONPATH": os.pathsep.join([site] + pp), "AMF_TEST_DB_GUARD": "1",
            "AMF_TEST_ALLOWED_ROOTS": os.pathsep.join(str(r) for r in _allowed_roots)}


def _target(database, uri=False):
    s = os.fspath(database) if not isinstance(database, str) else database
    if s in ("", ":memory:"):
        return None
    if uri or s.startswith("file:"):
        u = urlparse(s)
        if u.scheme == "file":
            path = unquote(u.path or u.netloc or "")
            if len(path) > 2 and path[0] == "/" and path[2] == ":":  # file:/C:/...
                path = path[1:]
            if not path or "mode=memory" in (u.query or ""):
                return None
            s = path
    return Path(s).resolve()


def is_prod(p):
    if p is None:
        return False
    p = Path(p).resolve()
    if p.name != "performance.db" or p.parent.name != "analytics":
        return False
    return not any(p == r or r in p.parents for r in _allowed_roots)


def _check(p, what):
    if _bypass == 0 and is_prod(p):
        raise ProdDBAccess(f"{MARK}: test süreci üretim veritabanına {what} denedi → {p}")


def install():
    """Bu süreçte ve (child_env ile) bütün alt süreçlerinde üretim DB'sine erişimi kapatır."""
    os.environ.update(child_env())
    if _orig:
        return
    _orig["connect"] = sqlite3.connect

    def connect(database, *a, **k):
        _check(_target(database, k.get("uri", False)), "bağlanmayı")
        c = _orig["connect"](database, *a, **k)
        _open.append(c)
        return c

    sqlite3.connect = connect
    for name in ("copy", "copy2", "copyfile"):
        f = getattr(shutil, name)
        _orig[name] = f

        def wrap(src, dst, *a, _f=f, **k):
            _check(_target(src), "kopyalamayı (kaynak)")
            _check(_target(dst), "yazmayı (hedef)")
            return _f(src, dst, *a, **k)

        setattr(shutil, name, wrap)


def close_all():
    """Test süresince açılmış ve kapatılmamış sqlite bağlantılarını kapatır (geçici kök temizliği için)."""
    while _open:
        try:
            _open.pop().close()
        except Exception:
            pass


def remove_test_dbs(folder: Path, pattern="*.db", tries=20) -> list:
    """Geçici test DB'lerini siler (açık bağlantıları kapatır; Windows/OneDrive kısa süreli dosya tutuşunda yeniden dener).
    Silinemeyenleri döndürür — çağıran bunu açıkça raporlar."""
    import gc
    import time
    close_all()
    gc.collect()
    left = []
    for f in Path(folder).glob(pattern):
        for i in range(tries):
            try:
                f.unlink()
                break
            except PermissionError:
                close_all()
                gc.collect()
                time.sleep(0.25)
        if f.exists():
            left.append(str(f))
    return left


@contextlib.contextmanager
def _allowed():
    global _bypass
    _bypass += 1
    try:
        yield
    finally:
        _bypass -= 1


def snapshot(prod: Path, dst: Path) -> Path:
    """Üretim DB'sinin salt okunur kopyası (sqlite backup API, mode=ro). Testlerin tek izinli okuması."""
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    with _allowed():
        src = sqlite3.connect(f"file:{Path(prod).resolve().as_posix()}?mode=ro", uri=True)
        out = sqlite3.connect(dst)
        src.backup(out)
        out.close()
        src.close()
    return dst


def ro_query(db: Path, sql: str, args=()) -> list:
    """Üretim DB'sinden salt okunur (mode=ro) sorgu — yalnızca karşılaştırma amaçlı, izinli okuma."""
    with _allowed():
        c = sqlite3.connect(f"file:{Path(db).resolve().as_posix()}?mode=ro", uri=True)
        try:
            return c.execute(sql, args).fetchall()
        finally:
            c.close()


def fingerprint(db: Path) -> dict:
    """{tablo: (şema sql, satır sayısı, içerik sha256)} — salt okunur."""
    with _allowed():
        c = sqlite3.connect(f"file:{Path(db).resolve().as_posix()}?mode=ro", uri=True)
        out = {}
        for name, sql in c.execute("SELECT name, sql FROM sqlite_master WHERE type='table' ORDER BY name"):
            rows = sorted(map(repr, c.execute(f"SELECT * FROM [{name}]").fetchall()))
            out[name] = (sql, len(rows), hashlib.sha256("\n".join(rows).encode()).hexdigest())
        c.close()
    return out
