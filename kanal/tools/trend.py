"""yt-trend: Claude dünyasından konu ADAYLARI toplar (yalnızca herkese açık, oturumsuz kaynaklar; ücretsiz).

  python tools/trend.py [--days 14] [--limit 25] [--json]

Kaynaklar (birincil):
  1. anthropics/claude-code CHANGELOG.md          → son sürümlerin yeni özellikleri
  2. github.com/anthropics organizasyonu           → son güncellenen / yeni açılan resmî repolar
  3. GitHub arama: "claude" / "mcp" / "claude-code" konulu, son N günde açılmış, yıldızı hızlı artan repolar
Çıktı: state/trend_<tarih>.json — her adayın birincil kaynak linki, sinyal (yıldız/gün, sürüm), daha önce
işlendi mi (state/topics.json). Puan UYDURMAZ: yalnızca ölçülen sinyaller; seçimi model yapar (SKILL.md).
GITHUB_TOKEN .env'de varsa kullanılır (limit 60 → 5000 istek/sa); yoksa anonim. Değer yazdırılmaz.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / "state"
ENV_FILE = Path("C:/Users/Bayram/OneDrive/Desktop/AI-Media-Factory/.env")
UA = {"User-Agent": "kanal-trend-script", "Accept": "application/vnd.github+json"}


def gh_headers() -> dict:
    try:
        from dotenv import load_dotenv
        load_dotenv(ENV_FILE, override=False)
    except ImportError:
        pass
    h = dict(UA)
    if os.environ.get("GITHUB_TOKEN"):
        h["Authorization"] = f"Bearer {os.environ['GITHUB_TOKEN']}"
    return h


def get(url: str, **kw):
    r = requests.get(url, headers=gh_headers(), timeout=30, **kw)
    if r.status_code == 403 and "rate limit" in r.text.lower():
        raise RuntimeError("GitHub istek limiti doldu (anonim 60/sa). .env'e GITHUB_TOKEN eklenebilir.")
    r.raise_for_status()
    return r


def changelog(limit_versions: int = 4) -> list[dict]:
    txt = get("https://raw.githubusercontent.com/anthropics/claude-code/main/CHANGELOG.md").text
    out, cur = [], None
    for line in txt.splitlines():
        m = re.match(r"^##\s+(\d+\.\d+\.\d+)", line)
        if m:
            if cur:
                out.append(cur)
            if len(out) >= limit_versions:
                cur = None
                break
            cur = {"version": m.group(1), "items": []}
        elif cur and line.strip().startswith(("-", "*")):
            cur["items"].append(line.strip()[1:].strip())
    if cur and len(out) < limit_versions:
        out.append(cur)
    return [{"kind": "changelog", "title": f"Claude Code {v['version']}", "items": v["items"][:12],
             "url": "https://github.com/anthropics/claude-code/blob/main/CHANGELOG.md", "signal": f"{len(v['items'])} madde"}
            for v in out]


def org_repos(days: int) -> list[dict]:
    since = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)
    rs = get("https://api.github.com/orgs/anthropics/repos", params={"sort": "pushed", "per_page": 30}).json()
    out = []
    for r in rs:
        pushed = dt.datetime.fromisoformat(r["pushed_at"].replace("Z", "+00:00"))
        created = dt.datetime.fromisoformat(r["created_at"].replace("Z", "+00:00"))
        if pushed < since or r.get("archived") or r.get("private"):
            continue
        out.append({"kind": "anthropics_repo", "title": r["full_name"], "desc": r.get("description") or "",
                    "url": r["html_url"], "stars": r["stargazers_count"], "license": (r.get("license") or {}).get("spdx_id"),
                    "new": created >= since, "pushed": r["pushed_at"][:10],
                    "signal": ("YENİ repo, " if created >= since else "") + f"{r['stargazers_count']} yıldız"})
    return out


def rising(days: int, limit: int) -> list[dict]:
    since = (dt.date.today() - dt.timedelta(days=days)).isoformat()
    seen, out = set(), []
    for q in (f"claude in:name,description,topics created:>={since}", f"topic:mcp created:>={since}",
              f"claude-code in:name,description,topics created:>={since}"):
        items = get("https://api.github.com/search/repositories",
                    params={"q": q, "sort": "stars", "order": "desc", "per_page": 20}).json().get("items", [])
        for r in items:
            if r["full_name"] in seen or r.get("archived") or r["stargazers_count"] < 30:
                continue
            seen.add(r["full_name"])
            age = max(1, (dt.date.today() - dt.date.fromisoformat(r["created_at"][:10])).days)
            out.append({"kind": "github_rising", "title": r["full_name"], "desc": (r.get("description") or "")[:160],
                        "url": r["html_url"], "stars": r["stargazers_count"], "stars_per_day": round(r["stargazers_count"] / age, 1),
                        "license": (r.get("license") or {}).get("spdx_id"), "created": r["created_at"][:10],
                        "signal": f"{r['stargazers_count']} yıldız / {age} gün"})
    out.sort(key=lambda x: -x["stars_per_day"])
    return out[:limit]


def done_topics() -> set:
    f = STATE / "topics.json"
    return {t["key"] for t in json.loads(f.read_text(encoding="utf-8"))} if f.exists() else set()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=14)
    ap.add_argument("--limit", type=int, default=25)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    STATE.mkdir(exist_ok=True)
    cands, errors = [], []
    for name, fn in (("changelog", lambda: changelog()), ("anthropics", lambda: org_repos(a.days)),
                     ("rising", lambda: rising(a.days, a.limit))):
        try:
            cands += fn()
        except Exception as e:                       # bir kaynak düşerse diğerleri devam eder; hata raporlanır
            errors.append(f"{name}: {e}")
    done = done_topics()
    for c in cands:
        c["key"] = c["title"].lower()
        c["done_before"] = c["key"] in done
    res = {"date": dt.date.today().isoformat(), "days": a.days, "candidates": cands, "errors": errors}
    out = STATE / f"trend_{res['date']}.json"
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
    else:
        for c in cands:
            mark = "  (işlendi)" if c["done_before"] else ""
            print(f"[{c['kind']}] {c['title']} — {c['signal']}{mark}\n    {c['url']}")
            if c.get("desc"):
                print(f"    {c['desc']}")
            for it in c.get("items", [])[:5]:
                print(f"    • {it[:140]}")
        for e in errors:
            print("HATA:", e)
        print(f"\n{len(cands)} aday → {out}")
    return 0 if cands else 1


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    sys.exit(main())
