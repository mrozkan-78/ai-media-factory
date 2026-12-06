"""Sentetik veri üretici (testler için; yalnızca geçici DB kopyalarına yazar)."""
import sqlite3, json
from datetime import datetime, timedelta
def fill(db, n, start, good_fn, cat_fn=lambda i: "tarih_ilginc", fmt_fn=None, hours_after=48, followers=None, prefix="syn"):
    c=sqlite3.connect(db); hist=[]
    for i in range(n):
        vid=f"{prefix}_{i:02d}"; pub=start+timedelta(days=i); g=good_fn(i)
        c.execute("insert or replace into videos(id,topic,category,title,duration_s,created_at,status) values(?,?,?,?,?,?,?)",(vid,"t",cat_fn(i),f"Sentetik {i}",60,pub.isoformat(),"published"))
        c.execute("insert or replace into posts values(?,?,?,?)",(vid,"youtube","x",pub.isoformat()))
        c.execute("insert into stats(video_id,platform,captured_at,views,likes,comments,shares,avg_view_s,retention,swipe_away_pct) values(?,?,?,?,?,?,?,?,?,?)",
          (vid,"youtube",(pub+timedelta(hours=hours_after)).isoformat(), 2500 if g else 250, 40,4,2, 50 if g else 20, 85 if g else 35, 25 if g else 70))
        if fmt_fn: hist.append({"video_id":vid,"format":fmt_fn(i),"ending":"kesme","at":pub.isoformat()})
    if followers is not None:
        c.execute("insert into followers values('youtube',?,?)",((start+timedelta(days=n)).isoformat(),followers))
    c.commit(); return hist
