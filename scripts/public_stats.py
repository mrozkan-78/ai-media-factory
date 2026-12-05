"""Herkese açık YouTube Shorts sayfasından izlenme / beğeni / yorum sayısı (6.12.2026, A/B final deneyi ölçümü).

  python scripts/public_stats.py probe <youtube_id> [...]   → yalnızca okur ve yazdırır (veritabanına yazmaz)
  python scripts/public_stats.py collect [--dry]            → posts tablosundaki tüm YouTube videoları → public_stats

Neden: Studio liste görünümü sayıları yuvarlıyor (1,1 B) ve yorum sütunu bazı günler okunamadı. Herkese açık sayfa
oturum gerektirmez, tam sayı verir; her iki deney grubunda AYNI yöntem kullanılır.
Kurallar: okunamayan değer NULL yazılır (asla 0 değil). Yorum için "0" yalnızca sayfa yorumların AÇIK olduğunu
gösterip sayı vermiyorsa yazılır (comments_state='sifir'); belirsizse NULL + comments_state='okunamadi'.
Not: herkese açık yorum sayısı, incelemede bekleyen/gizlenen yorumları içermez (Studio sayısından düşük olabilir).
Ayrı tablo: Studio `stats` satırlarına karışmaz (strateji en son stats satırını okur).
Etkileşim otomasyonu YOK: yalnızca sayfa okunur.
"""
import re
import sqlite3
import sys
import time
import urllib.request
from datetime import datetime

from common import ROOT

DB = ROOT / "analytics" / "performance.db"
SCHEMA = """CREATE TABLE IF NOT EXISTS public_stats(
  video_id TEXT, youtube_id TEXT, captured_at TEXT, views INT, likes INT, comments INT,
  comments_state TEXT, method TEXT)"""
METHOD = "public_shorts_html_v1"


def fetch(yid, timeout=20):
    r = urllib.request.Request(f"https://www.youtube.com/shorts/{yid}",
                               headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "tr-TR,tr;q=0.9"})
    return urllib.request.urlopen(r, timeout=timeout).read().decode("utf-8", "replace")


def _int(s):
    if s is None:
        return None
    d = re.sub(r"[^\d]", "", s)
    return int(d) if d else None


def parse(h):
    """HTML → {views, likes, comments, comments_state}. Bulunamayan → None."""
    g = lambda p: (re.search(p, h) or [None, None])[1]
    out = {"views": _int(g(r'"viewCount":"(\d+)"')), "likes": _int(g(r'"likeCount":"?(\d+)'))}
    n = g(r'"accessibilityText":"(\d[\d.,]*) yorum')
    if n is not None:
        out.update(comments=_int(n), comments_state="sayi")
    elif "Yorumları göster" in h and "Yorumları sırala" in h:
        out.update(comments=0, comments_state="sifir")      # yorumlar açık, sayı rozeti yok → 0
    else:
        out.update(comments=None, comments_state="okunamadi")
    return out


def collect(dry=False, pause=2.0):
    c = sqlite3.connect(DB)
    c.execute(SCHEMA)
    posts = c.execute("SELECT video_id, remote_id FROM posts WHERE platform='youtube' ORDER BY published_at").fetchall()
    now = datetime.now().isoformat(timespec="seconds")
    res = []
    for vid, url in posts:
        yid = url.rstrip("/").rsplit("/", 1)[-1]
        try:
            m = parse(fetch(yid))
        except Exception as e:  # ağ hatası: kayıt yazılmaz değil — NULL'larla yazılır ki eksik görünsün
            m = {"views": None, "likes": None, "comments": None, "comments_state": f"hata: {type(e).__name__}"}
        res.append((vid, yid, m))
        if not dry:
            c.execute("INSERT INTO public_stats VALUES(?,?,?,?,?,?,?,?)",
                      (vid, yid, now, m["views"], m["likes"], m["comments"], m["comments_state"], METHOD))
        time.sleep(pause)
    if not dry:
        c.commit()
    c.close()
    return res


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "probe":
        for yid in sys.argv[2:]:
            print(yid, parse(fetch(yid)))
    elif cmd == "collect":
        for vid, yid, m in collect(dry="--dry" in sys.argv):
            print(vid, yid, m)
    else:
        print(__doc__)
