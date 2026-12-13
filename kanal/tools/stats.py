"""Kanal analitiği (SQLite, analytics/kanal.db — git dışı). Okunamayan metrik NULL kalır, tahminle doldurulmaz.

  python tools/stats.py published projects/<id> --url https://youtube.com/shorts/XXXX [--platform youtube]
  python tools/stats.py add <youtube_id> --views N [--likes N] [--comments N] [--avg-pct 63.2] [--avg-sec 31.5]
                               [--subs N] [--swipe-away 41.0] [--date YYYY-MM-DD]      (Studio'dan okunan değerler)
  python tools/stats.py report [--json]          → video başına son ölçüm + kanal medyanına oran
  python tools/stats.py outliers-input           → tools/outliers.py girdisi (kendi kanalımız, JSON)
  python tools/stats.py published-today          → bugün yayın yapıldı mı (çift yükleme kontrolü; 0=evet, 1=hayır)
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sqlite3
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "analytics" / "kanal.db"
SCHEMA = """
CREATE TABLE IF NOT EXISTS videos (id TEXT PRIMARY KEY, platform TEXT, url TEXT, youtube_id TEXT UNIQUE, title TEXT,
  topic_key TEXT, published_at TEXT, duration REAL, cta_keyword TEXT, card_seq TEXT);
CREATE TABLE IF NOT EXISTS stats (youtube_id TEXT, date TEXT, views INTEGER, likes INTEGER, comments INTEGER,
  avg_view_pct REAL, avg_view_sec REAL, subs_gained INTEGER, swipe_away_pct REAL, recorded_at TEXT,
  PRIMARY KEY (youtube_id, date));
"""


def db() -> sqlite3.Connection:
    DB.parent.mkdir(exist_ok=True)
    c = sqlite3.connect(DB)
    c.executescript(SCHEMA)
    return c


def yt_id(url: str) -> str | None:
    m = re.search(r"(?:shorts/|v=|youtu\.be/)([\w-]{11})", url)
    return m.group(1) if m else None


def cmd_published(a) -> int:
    proj = Path(a.project).resolve()
    v = json.loads((proj / "video.json").read_text(encoding="utf-8"))
    pk = json.loads((proj / "package.json").read_text(encoding="utf-8")) if (proj / "package.json").exists() else {}
    tl = json.loads((proj / "timeline.json").read_text(encoding="utf-8")) if (proj / "timeline.json").exists() else {}
    yid = yt_id(a.url)
    if not yid:
        sys.exit("URL'den video kimliği okunamadı")
    cta = next((b["card"].get("keyword") for b in v["beats"] if b["card"]["type"] == "cta"), None)
    with db() as c:
        c.execute("INSERT OR REPLACE INTO videos VALUES (?,?,?,?,?,?,?,?,?,?)",
                  (v["id"], a.platform, a.url, yid, pk.get("title") or v.get("title"), v.get("topic_key", v["id"]),
                   dt.datetime.now().isoformat(timespec="seconds"), tl.get("total"), cta,
                   ",".join(b["card"]["type"] for b in v["beats"])))
    tf = ROOT / "state" / "topics.json"
    topics = json.loads(tf.read_text(encoding="utf-8")) if tf.exists() else []
    key = v.get("topic_key", v["id"]).lower()
    if key not in {t["key"] for t in topics}:
        topics.append({"key": key, "id": v["id"], "date": dt.date.today().isoformat(), "url": a.url})
        tf.parent.mkdir(exist_ok=True)
        tf.write_text(json.dumps(topics, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"kaydedildi: {v['id']} → {yid}")
    return 0


def cmd_add(a) -> int:
    with db() as c:
        c.execute("INSERT OR REPLACE INTO stats VALUES (?,?,?,?,?,?,?,?,?,?)",
                  (a.youtube_id, a.date or dt.date.today().isoformat(), a.views, a.likes, a.comments, a.avg_pct,
                   a.avg_sec, a.subs, a.swipe_away, dt.datetime.now().isoformat(timespec="seconds")))
    print("ölçüm kaydedildi")
    return 0


def rows():
    with db() as c:
        c.row_factory = sqlite3.Row
        return [dict(r) for r in c.execute("""
          SELECT v.*, s.date, s.views, s.likes, s.comments, s.avg_view_pct, s.avg_view_sec, s.subs_gained, s.swipe_away_pct
          FROM videos v LEFT JOIN stats s ON s.youtube_id = v.youtube_id
           AND s.date = (SELECT MAX(date) FROM stats WHERE youtube_id = v.youtube_id)
          ORDER BY v.published_at""")]


def cmd_report(a) -> int:
    rs = rows()
    views = [r["views"] for r in rs if r["views"] is not None]
    med = statistics.median(views) if views else None
    for r in rs:
        r["x_median"] = round(r["views"] / med, 2) if med and r["views"] is not None else None
    if a.json:
        print(json.dumps({"median_views": med, "videos": rs}, ensure_ascii=False, indent=1))
        return 0
    print(f"{len(rs)} video, ölçülen {len(views)}, medyan izlenme {med}")
    for r in rs:
        print(f"  {r['published_at'][:10]} {r['id'][:28]:28s} izl={r['views']} ×med={r['x_median']} "
              f"izleme%={r['avg_view_pct']} kaydırma%={r['swipe_away_pct']} abone+={r['subs_gained']} ({r['date']})")
    return 0


def cmd_outliers_input(a) -> int:
    print(json.dumps([{"channel": "biz", "title": r["title"], "views": r["views"], "url": r["url"], "duration": r["duration"]}
                      for r in rows() if r["views"] is not None], ensure_ascii=False, indent=1))
    return 0


def cmd_published_today(a) -> int:
    today = dt.date.today().isoformat()
    n = sum(1 for r in rows() if (r["published_at"] or "").startswith(today))
    print(f"bugün yayınlanan: {n}")
    return 0 if n else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("published"); p.add_argument("project"); p.add_argument("--url", required=True)
    p.add_argument("--platform", default="youtube")
    p = sp.add_parser("add"); p.add_argument("youtube_id")
    for f, t in (("--views", int), ("--likes", int), ("--comments", int), ("--avg-pct", float), ("--avg-sec", float),
                 ("--subs", int), ("--swipe-away", float)):
        p.add_argument(f, type=t)
    p.add_argument("--date")
    p = sp.add_parser("report"); p.add_argument("--json", action="store_true")
    sp.add_parser("outliers-input")
    sp.add_parser("published-today")
    a = ap.parse_args()
    return {"published": cmd_published, "add": cmd_add, "report": cmd_report, "outliers-input": cmd_outliers_input,
            "published-today": cmd_published_today}[a.cmd](a)


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    sys.exit(main())
