"""Test alt süreçleri için koruyucu (6.12.2026). Yalnızca db_guard.child_env() ile kurulan ortamda (PYTHONPATH bu klasörü
içerir ve AMF_TEST_DB_GUARD=1) Python başlarken yüklenir → alt süreç de üretim DB'sine erişemez (dolaylı erişim yok).
Canlı görevler bu klasörü PYTHONPATH'e koymaz; onlara etkisi yoktur."""
import os
import sys

if os.environ.get("AMF_TEST_DB_GUARD") == "1":
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    import db_guard

    db_guard.install()
    for _r in filter(None, os.environ.get("AMF_TEST_ALLOWED_ROOTS", "").split(os.pathsep)):
        db_guard.allow_root(_r)
