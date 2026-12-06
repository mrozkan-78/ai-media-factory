"""Bir scripts/ CLI komutunu İZOLE bir kökte çalıştırır (testler için, 6.12.2026).

  python tests/cli_sandbox.py <izole_kök> <script.py> [argümanlar...] [--gercek-kok]

common.ROOT izole köke yönlendirilir → analytics/strategy/style_manager/format_manager yollarını oradan hesaplar
(izole_kök/analytics/performance.db, izole_kök/config/...). db_guard kurulu: üretim DB'sine erişim → çıkış kodu 97
ve stderr'de "TEST İZOLASYON İHLALİ". `--gercek-kok` yalnızca negatif test içindir (verilen kök izinli sayılmaz; oradaki üretim DB'sine
erişimi koruyucu durdurmalıdır).
"""
import runpy
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent / "scripts"
sys.path[:0] = [str(HERE), str(SCRIPTS)]

import db_guard  # noqa: E402

db_guard.install()
root = Path(sys.argv[1]).resolve()
args = sys.argv[2:]
real = "--gercek-kok" in args
args = [a for a in args if a != "--gercek-kok"]
if not real:
    if not (root / "analytics" / "performance.db").exists():
        print(f"{db_guard.MARK}: izole kökte test DB'si yok → {root}", file=sys.stderr)
        sys.exit(98)
    db_guard.allow_root(root)
import common  # noqa: E402

common.ROOT = root  # --gercek-kok: kök İZİNLİ DEĞİL → oradaki performance.db'ye erişim koruyucuda durmalı
sys.argv = [str(SCRIPTS / args[0])] + args[1:]
try:
    runpy.run_path(str(SCRIPTS / args[0]), run_name="__main__")
except db_guard.ProdDBAccess as e:
    print(e, file=sys.stderr)
    sys.exit(97)
