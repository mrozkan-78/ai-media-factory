"""Test korumalı alanı: tüm yazılabilir yolları geçici klasöre yönlendirir (gerçek veri/ayar dosyalarına yazılmaz)."""
import shutil, json
from pathlib import Path
import analytics as an, strategy as stg, format_manager as fm, style_manager as sm, ab_final, public_stats
def make(d: Path, real_db: Path, fmt_hist=None):
    if d.exists(): shutil.rmtree(d)
    (d/"reports").mkdir(parents=True)
    db=d/"p.db"; shutil.copy(real_db, db)
    an.DB=db; an.ROOT=d; sm.DB=db; ab_final.DB=db; public_stats.DB=db  # 6.12.2026: tüm DB yolları test kopyasına
    stg.CFG=d/"strategy.yaml"; stg.HIST=d/"strategy_history"
    fs=d/"format_state.json"; st={"history":[], "log":[]}
    st["history"]=json.load(open(fm.STATE_PATH,encoding="utf-8"))["history"]+(fmt_hist or [])
    json.dump(st,open(fs,"w",encoding="utf-8")); fm.STATE_PATH=fs
    ss=d/"style_state.json"; shutil.copy(sm.STATE_PATH, ss); sm.STATE_PATH=ss
    return db
