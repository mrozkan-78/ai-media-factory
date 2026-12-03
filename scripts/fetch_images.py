"""Wikimedia Commons'tan lisansı uygun görselleri bulur/indirir (API anahtarı gerekmez).

Kullanım:
  python scripts/fetch_images.py search "solar flare" [n]   -> aday listesi (kısa çıktı)
  python scripts/fetch_images.py download <proje_klasörü>   -> script.json'daki görselleri indirir
Her görselin lisansı ve atfı <proje>/credits.json'a yazılır.
"""
import re
import sys
import time
from pathlib import Path

import requests

from common import get_logger, load_script, load_settings, save_json

API = "https://commons.wikimedia.org/w/api.php"
S = load_settings()
HEAD = {"User-Agent": S["images"]["user_agent"]}
log = get_logger("images")


def _clean(html: str) -> str:
    return re.sub(r"<[^>]+>", "", html or "").strip()


def _license_ok(lic: str) -> bool:
    lic = lic.lower()
    if "nc" in lic.split() or "-nc" in lic or "nd" in lic.replace("-", " ").split():
        return False
    return any(lic.startswith(a) or a in lic for a in S["images"]["allowed_licenses"])


def query(params: dict) -> list:
    base = {"action": "query", "format": "json", "prop": "imageinfo",
            "iiprop": "url|extmetadata|size", "iiurlwidth": S["images"]["thumb_width"]}
    r = requests.get(API, params={**base, **params}, headers=HEAD, timeout=30)
    r.raise_for_status()
    out = []
    for p in (r.json().get("query", {}).get("pages", {}) or {}).values():
        ii = (p.get("imageinfo") or [{}])[0]
        md = ii.get("extmetadata", {})
        lic = _clean(md.get("LicenseShortName", {}).get("value", ""))
        out.append({"title": p.get("title"), "w": ii.get("width"), "h": ii.get("height"),
                    "thumb": ii.get("thumburl") or ii.get("url"), "page": ii.get("descriptionurl"),
                    "license": lic, "ok": _license_ok(lic),
                    "artist": _clean(md.get("Artist", {}).get("value", ""))[:120]})
    return out


def search(q: str, n: int = 8) -> list:
    return query({"generator": "search", "gsrsearch": f"filetype:bitmap {q}", "gsrnamespace": 6, "gsrlimit": n})


def download(project: Path) -> None:
    script = load_script(project)
    img_dir = project / "images"
    img_dir.mkdir(exist_ok=True)
    credits = []
    titles = []
    for seg in script["segments"]:
        titles += seg.get("images", [])
        for sh in seg.get("shots", []):  # v2: sahne bazlı yapı
            t = sh.get("title") or sh.get("spec", {}).get("title", "")
            if t.startswith("File:"):
                titles.append(t)
    for title in titles:
        if True:
            info = query({"titles": title})[0]
            if not info.get("thumb"):
                raise SystemExit(f"Görsel bulunamadı: {title}")
            if not info["ok"]:
                raise SystemExit(f"Lisans uygun değil ({info['license']}): {title}")
            dest = img_dir / (re.sub(r"[^\w.-]", "_", title.removeprefix("File:"))[:80])
            dest = dest.with_suffix(".jpg") if dest.suffix.lower() not in (".jpg", ".jpeg", ".png") else dest
            if not dest.exists():
                for attempt in range(5):  # Wikimedia 429 sınırına karşı bekle-tekrar dene
                    r = requests.get(info["thumb"], headers=HEAD, timeout=60)
                    if r.status_code != 429:
                        break
                    time.sleep(int(r.headers.get("Retry-After", 0)) or 10 * (attempt + 1))
                r.raise_for_status()
                dest.write_bytes(r.content)
                time.sleep(3)
            credits.append({"file": dest.name, **{k: info[k] for k in ("title", "license", "artist", "page")}})
            log.info("ok %s (%s)", title, info["license"])
    save_json(project / "credits.json", credits)


if __name__ == "__main__":
    if sys.argv[1] == "search":
        for c in search(sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 8):
            print(("OK " if c["ok"] else "-- ") + f"{c['w']}x{c['h']} [{c['license']}] {c['title']}")
    else:
        download(Path(sys.argv[2]))
