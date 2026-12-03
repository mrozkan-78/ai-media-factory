"""Performans veritabanı ve analiz (SQLite). Model çağrısı yok.

  python scripts/analytics.py add <proje>                     -> videoyu kaydet/güncelle (durum korunur)
  python scripts/analytics.py status <id> <draft|approved|published|rejected>
  python scripts/analytics.py stats <id> <youtube|instagram> views=.. likes=.. comments=.. shares=.. saves=..
                                    avg_view_s=.. view_pct=.. swipe_away_pct=..
  python scripts/analytics.py followers <youtube|instagram> <sayı>   -> takipçi/abone anlık görüntüsü
  python scripts/analytics.py insights        -> son verilerle özet + önerilen video süresi ve kategori
  python scripts/analytics.py weekly [YYYY-MM-DD]   -> reports/weekly/<tarih>.md (son 7 gün)
  python scripts/analytics.py monthly [YYYY-MM-DD]  -> reports/monthly/<tarih>.md + başarı ölçütü kontrolü
  python scripts/analytics.py topics          -> işlenen konular (tekrarı önlemek için)
Okunamayan metrik boş bırakılır; hiçbir değer tahminle doldurulmaz.
"""
import sqlite3
import statistics as st
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import yaml

from common import ROOT, duration, load_script

DB = ROOT / "analytics" / "performance.db"
RULES = yaml.safe_load((ROOT / "config" / "content_rules.yaml").read_text(encoding="utf-8"))
SCHEMA = """
CREATE TABLE IF NOT EXISTS videos(
  id TEXT PRIMARY KEY, topic TEXT, category TEXT, title TEXT, duration_s REAL,
  created_at TEXT, status TEXT DEFAULT 'draft');
CREATE TABLE IF NOT EXISTS posts(
  video_id TEXT, platform TEXT, remote_id TEXT, published_at TEXT,
  PRIMARY KEY(video_id, platform));
CREATE TABLE IF NOT EXISTS stats(
  video_id TEXT, platform TEXT, captured_at TEXT, views INT, likes INT, comments INT, shares INT,
  followers_gained INT, avg_view_s REAL, retention REAL);
CREATE TABLE IF NOT EXISTS followers(platform TEXT, captured_at TEXT, count INT);
"""
EXTRA_COLS = {"saves": "INT", "swipe_away_pct": "REAL"}  # retention sütunu = ortalama izlenme yüzdesi (%)


def db():
    c = sqlite3.connect(DB)
    c.executescript(SCHEMA)
    have = {r[1] for r in c.execute("PRAGMA table_info(stats)")}
    for col, typ in EXTRA_COLS.items():
        if col not in have:
            c.execute(f"ALTER TABLE stats ADD COLUMN {col} {typ}")
    return c


def add(project: Path):
    s = load_script(project)
    mp4 = project / f"{s['id']}.mp4"
    dur = round(duration(mp4), 2) if mp4.exists() else None
    with db() as c:
        c.execute("""INSERT INTO videos(id,topic,category,title,duration_s,created_at,status) VALUES(?,?,?,?,?,?,'draft')
                     ON CONFLICT(id) DO UPDATE SET topic=excluded.topic, category=excluded.category,
                     title=excluded.title, duration_s=COALESCE(excluded.duration_s, videos.duration_s)""",
                  (s["id"], s["topic"], s["category"], s["title"], dur, datetime.now().isoformat(timespec="seconds")))


def set_status(vid, status):
    with db() as c:
        c.execute("UPDATE videos SET status=? WHERE id=?", (status, vid))


def stats(vid, platform, kv):
    f = {k: float(v) for k, v in (x.split("=") for x in kv)}
    with db() as c:
        c.execute("""INSERT INTO stats(video_id,platform,captured_at,views,likes,comments,shares,followers_gained,
                     avg_view_s,retention,saves,swipe_away_pct) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                  (vid, platform, datetime.now().isoformat(timespec="seconds"), f.get("views"), f.get("likes"),
                   f.get("comments"), f.get("shares"), f.get("followers"), f.get("avg_view_s"),
                   f.get("view_pct"), f.get("saves"), f.get("swipe_away_pct")))


def followers(platform, count):
    with db() as c:
        c.execute("INSERT INTO followers VALUES(?,?,?)", (platform, datetime.now().isoformat(timespec="seconds"), int(count)))


# ---------------- analiz ----------------
def latest_rows(c, since=None, until=None):
    """Her (video, platform) için en son istatistik + video bilgisi."""
    q = """SELECT s.video_id, s.platform, s.views, s.likes, s.comments, s.shares, s.saves, s.avg_view_s, s.retention,
                  s.swipe_away_pct, v.duration_s, v.category, v.title, p.published_at
           FROM stats s
           JOIN (SELECT video_id, platform, MAX(captured_at) m FROM stats GROUP BY video_id, platform) t
             ON t.video_id=s.video_id AND t.platform=s.platform AND t.m=s.captured_at
           JOIN videos v ON v.id=s.video_id
           LEFT JOIN posts p ON p.video_id=s.video_id AND p.platform=s.platform"""
    rows = [dict(zip(["id", "platform", "views", "likes", "comments", "shares", "saves", "avg_view_s", "view_pct",
                      "swipe", "duration", "category", "title", "published"], r)) for r in c.execute(q)]
    for r in rows:
        if r["view_pct"] is None and r["avg_view_s"] and r["duration"]:
            r["view_pct"] = round(100 * r["avg_view_s"] / r["duration"], 1)  # Instagram: süreden hesapla
    if since or until:
        rows = [r for r in rows if r["published"] and (not since or r["published"][:10] >= since)
                and (not until or r["published"][:10] <= until)]
    return rows


def mean(vals):
    vals = [v for v in vals if v is not None]
    return round(st.mean(vals), 1) if vals else None


def recommend(rows):
    """Önerilen süre (45–90 sn) ve kategori. Az veri varsa varsayılan + gerekçe."""
    d = RULES["duration"]
    scored = [r for r in rows if r["views"] and r["view_pct"] is not None and r["duration"]]
    if len(scored) < 4:
        return d["default_target"], f"Yeterli izlenme süresi verisi yok ({len(scored)} kayıt); varsayılan {d['default_target']} sn."
    for r in scored:  # izlenme × izlenme yüzdesi: hem dağıtım hem tutma
        r["score"] = r["views"] * r["view_pct"] / 100
    top = sorted(scored, key=lambda r: r["score"], reverse=True)[: max(2, len(scored) // 3)]
    target = st.median(r["duration"] for r in top)
    avg_pct = mean(r["view_pct"] for r in scored)
    if avg_pct is not None and avg_pct < 50:
        target -= 8  # izleyici erken çıkıyor → daha sıkı anlatım
    target = int(max(d["min"], min(d["max"], round(target))))
    return target, f"En iyi {len(top)} videonun medyan süresi + ort. izlenme %{avg_pct} → {target} sn."


def category_rank(rows):
    by = {}
    for r in rows:
        if r["views"] is not None:
            by.setdefault(r["category"], []).append(r["views"] * (r["view_pct"] or 50) / 100)
    return sorted(((k, round(st.mean(v)), len(v)) for k, v in by.items()), key=lambda x: -x[1])


def fmt(v, suf=""):
    return "—" if v is None else f"{v}{suf}"


def platform_table(rows):
    out = ["| Platform | Video | Ort. izlenme | Ort. izlenme süresi | Ort. izlenme % | Beğeni | Yorum | Paylaşım |",
           "|---|---|---|---|---|---|---|---|"]
    for pf in ("youtube", "instagram"):
        rr = [r for r in rows if r["platform"] == pf]
        if not rr:
            continue
        s = lambda k: sum(r[k] or 0 for r in rr) if any(r[k] is not None for r in rr) else None
        out.append(f"| {pf} | {len(rr)} | {fmt(mean(r['views'] for r in rr))} | {fmt(mean(r['avg_view_s'] for r in rr), ' sn')} | "
                   f"{fmt(mean(r['view_pct'] for r in rr), '%')} | {fmt(s('likes'))} | {fmt(s('comments'))} | {fmt(s('shares'))} |")
    return out


def follower_delta(c, pf, since, until):
    rows = [r for r in c.execute("SELECT captured_at, count FROM followers WHERE platform=? ORDER BY captured_at", (pf,))
            if since <= r[0][:10] <= until]
    if not rows:
        return None, None
    return rows[-1][1], rows[-1][1] - rows[0][1]


def write_report(kind, end: date, days: int):
    c = db()
    start = end - timedelta(days=days - 1)
    s, e = start.isoformat(), end.isoformat()
    rows = latest_rows(c, s, e)
    prev = latest_rows(c, (start - timedelta(days=days)).isoformat(), (start - timedelta(days=1)).isoformat())
    lines = [f"# {'Haftalık' if kind == 'weekly' else 'Aylık'} rapor — {s} → {e}", "",
             f"Yayınlanan video: {len({r['id'] for r in rows})} · Kaynak: analytics/performance.db (son ölçümler)", ""]
    lines += platform_table(rows) + [""]
    if prev:
        cur_v, prev_v = mean(r["views"] for r in rows), mean(r["views"] for r in prev)
        lines.append(f"Önceki döneme göre ort. izlenme: {fmt(prev_v)} → {fmt(cur_v)}")
    for pf in ("youtube", "instagram"):
        tot, dlt = follower_delta(c, pf, s, e)
        lines.append(f"{pf} takipçi/abone: {fmt(tot)} (dönem içi değişim: {fmt(dlt)})")
    lines += ["", "## Video bazında", "| Video | Platform | Süre | İzlenme | Ort. izlenme sn | İzlenme % | Beğeni | Yorum |",
              "|---|---|---|---|---|---|---|---|"]
    for r in sorted(rows, key=lambda r: -(r["views"] or 0)):
        lines.append(f"| {r['title'][:45]} | {r['platform']} | {fmt(r['duration'])} | {fmt(r['views'])} | "
                     f"{fmt(r['avg_view_s'])} | {fmt(r['view_pct'])} | {fmt(r['likes'])} | {fmt(r['comments'])} |")
    tgt, why = recommend(latest_rows(c))
    lines += ["", "## Kategori sıralaması (izlenme × izlenme %)"]
    lines += [f"- {k}: skor {v} ({n} kayıt)" for k, v, n in category_rank(rows)] or ["- veri yok"]
    lines += ["", f"## Öneri", f"- Hedef süre: **{tgt} sn** — {why}"]
    if kind == "monthly":
        lines += ["", "## Başarı ölçütleri (config/content_rules.yaml → monthly_success)"]
        ms = RULES["monthly_success"]
        checks = []
        for pf in ("youtube", "instagram"):
            v = mean(r["views"] for r in rows if r["platform"] == pf)
            checks.append((f"{pf} ort. izlenme/video ≥ {ms['avg_views_per_video']}", v is not None and v >= ms["avg_views_per_video"], v))
        pct = mean(r["view_pct"] for r in rows)
        checks.append((f"ort. izlenme % ≥ {ms['avg_view_pct']}", pct is not None and pct >= ms["avg_view_pct"], pct))
        tot = sum((follower_delta(c, pf, s, e)[0] or 0) for pf in ("youtube", "instagram"))
        checks.append((f"toplam takipçi ≥ {ms['followers_total']}", tot >= ms["followers_total"], tot))
        for name, ok, val in checks:
            lines.append(f"- {'✅' if ok else '❌'} {name} (gerçekleşen: {fmt(val)})")
        passed = sum(ok for _, ok, _ in checks)
        verdict = "TUTTU" if passed >= len(checks) - 1 else "TUTMADI"
        lines += ["", f"**Sonuç: konsept {verdict}** ({passed}/{len(checks)} ölçüt). "
                  + ("Mevcut konseple devam." if verdict == "TUTTU" else
                     "Viral video/kanal analizi yapılıp gelecek ayın konsepti revize edilecek.")]
    out = ROOT / "reports" / kind / f"{e}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(out)
    return out


def insights():
    c = db()
    rows = latest_rows(c)
    print("\n".join(platform_table(rows)))
    tgt, why = recommend(rows)
    print(f"ÖNERİLEN SÜRE: {tgt} sn — {why}")
    print("KATEGORİ:", ", ".join(f"{k}({v})" for k, v, _ in category_rank(rows)) or "veri yok")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "insights"
    arg_date = lambda i: date.fromisoformat(sys.argv[i]) if len(sys.argv) > i else date.today()
    if cmd == "add":
        add(Path(sys.argv[2]).resolve())
    elif cmd == "status":
        set_status(sys.argv[2], sys.argv[3])
    elif cmd == "stats":
        stats(sys.argv[2], sys.argv[3], sys.argv[4:])
    elif cmd == "followers":
        followers(sys.argv[2], sys.argv[3])
    elif cmd == "insights":
        insights()
    elif cmd == "weekly":
        write_report("weekly", arg_date(2), 7)
    elif cmd == "monthly":
        write_report("monthly", arg_date(2), 30)
    elif cmd in ("report", "topics"):
        for r in db().execute("SELECT created_at, category, topic, status FROM videos ORDER BY created_at DESC"):
            print(" | ".join(map(str, r)))
