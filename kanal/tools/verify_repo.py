"""yt-verify: bir GitHub reposunu anlatmadan ÖNCE birincil kaynaktan doğrular ve kanıt dosyası yazar.

  python tools/verify_repo.py owner/repo [--id p002_ornek] [--shot]

Kontroller (eşikler config/kanal.yaml → verify):
  - repo var mı, arşivlenmiş mi (arşiv → RED)
  - lisans (SPDX; yoksa/izinli listede değilse → RED: "açık kaynak" diye anlatılamaz)
  - yıldız, son commit tarihi + kısa sha, son sürüm (varsa)
  - README'den kurulum/kullanım komutları (``` bloklarındaki satırlar) → senaryoda yalnızca BUNLAR kullanılır
  - README'de ücret/API anahtarı/OS şartı ipuçları (pricing, API key, macOS only…) → izleyiciye söylenmeli
Çıktı: research/<id>/facts.json (+ --shot ile research/<id>/github.png gerçek ekran görüntüsü, tools/shot.mjs).
Kontrol tarihi yazılır; video.json kaynakları bu dosyadan doldurulur. Uydurma yok: okunamayan alan null kalır.
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import json
import re
import subprocess
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from trend import get  # noqa: E402  (aynı GitHub oturum başlıkları)

ROOT = Path(__file__).resolve().parents[1]
HINTS = {"ücret/plan": r"\b(pricing|paid plan|subscription|pro plan|max plan|credits?)\b",
         "API anahtarı": r"\b(api[_ ]?key|ANTHROPIC_API_KEY|token)\b",
         "işletim sistemi": r"\b(macos only|mac only|linux only|windows (is )?not supported|requires macos)\b",
         "deneysel": r"\b(experimental|alpha|beta|preview|wip|work in progress)\b"}


def commands_from_readme(md: str) -> list[str]:
    cmds = []
    for block in re.findall(r"```(?:bash|sh|shell|console|zsh|powershell|text)?\n(.*?)```", md, re.S):
        for ln in block.splitlines():
            ln = ln.strip().lstrip("$> ").strip()
            if ln and not ln.startswith("#") and len(ln) < 140 and re.match(r"^(/|npx|npm|pip|uv|uvx|claude|git|brew|curl|docker|pnpm|yarn|go |cargo)", ln):
                cmds.append(ln)
    return list(dict.fromkeys(cmds))[:15]


def verify(full: str) -> dict:
    rules = yaml.safe_load((ROOT / "config" / "kanal.yaml").read_text(encoding="utf-8"))["verify"]
    today = dt.date.today().isoformat()
    r = get(f"https://api.github.com/repos/{full}").json()
    f = {"repo": r["full_name"], "url": r["html_url"], "checked": today, "description": r.get("description"),
         "stars": r["stargazers_count"], "forks": r["forks_count"], "archived": r["archived"],
         "license": (r.get("license") or {}).get("spdx_id"), "default_branch": r["default_branch"],
         "created": r["created_at"][:10], "topics": r.get("topics", []), "homepage": r.get("homepage") or None}
    c = get(f"https://api.github.com/repos/{full}/commits", params={"per_page": 1}).json()
    f["last_commit"] = {"sha": c[0]["sha"][:7], "date": c[0]["commit"]["committer"]["date"][:10]} if c else None
    try:
        rel = get(f"https://api.github.com/repos/{full}/releases/latest").json()
        f["latest_release"] = {"tag": rel.get("tag_name"), "date": (rel.get("published_at") or "")[:10]}
    except Exception:
        f["latest_release"] = None
    try:
        md = base64.b64decode(get(f"https://api.github.com/repos/{full}/readme").json()["content"]).decode("utf-8", "replace")
    except Exception:
        md = ""
    f["readme_chars"] = len(md)
    f["readme_commands"] = commands_from_readme(md)
    f["readme_hints"] = {k: sorted(set(m.lower() for m in re.findall(p, md, re.I)))[:5]
                         for k, p in HINTS.items() if re.search(p, md, re.I)}
    # karar
    reasons = []
    if rules["reject_archived"] and f["archived"]:
        reasons.append("repo arşivlenmiş (bakımsız)")
    if rules["reject_no_license"] and (not f["license"] or f["license"] == "NOASSERTION"):
        reasons.append("lisans yok/okunamadı — 'açık kaynak' diye anlatılamaz (LICENSE dosyasını elle kontrol et)")
    elif f["license"] and f["license"] not in rules["allowed_licenses"]:
        reasons.append(f"lisans {f['license']} izinli listede değil")
    warns = []
    if f["stars"] < rules["min_stars"]:
        warns.append(f"yıldız az ({f['stars']} < {rules['min_stars']})")
    if f["last_commit"]:
        age = (dt.date.today() - dt.date.fromisoformat(f["last_commit"]["date"])).days
        if age > rules["max_days_since_commit"]:
            warns.append(f"son commit {age} gün önce")
    if not f["readme_commands"]:
        warns.append("README'de kurulum komutu bulunamadı — komut kartı kullanma ya da resmî dokümandan doğrula")
    for k, v in f["readme_hints"].items():
        warns.append(f"README ipucu [{k}]: {', '.join(v)} — videoda belirtilmeli mi kontrol et")
    f["verdict"] = "RED" if reasons else "UYGUN"
    f["reasons"], f["warnings"] = reasons, warns
    return f


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("repo")
    ap.add_argument("--id")
    ap.add_argument("--shot", action="store_true")
    a = ap.parse_args()
    full = re.sub(r"^https?://github.com/", "", a.repo).strip("/")
    f = verify(full)
    out = ROOT / "research" / (a.id or full.replace("/", "__"))
    out.mkdir(parents=True, exist_ok=True)
    if a.shot:
        png = out / "github.png"
        r = subprocess.run(["node", str(ROOT / "tools" / "shot.mjs"), f["url"], str(png), "--w", "1280", "--h", "1400"],
                           capture_output=True, text=True, cwd=ROOT)
        f["screenshot"] = str(png.relative_to(ROOT)) if png.exists() else None
        if not png.exists():
            f["warnings"].append("ekran görüntüsü alınamadı: " + r.stderr[-200:])
    (out / "facts.json").write_text(json.dumps(f, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{f['verdict']}: {f['repo']} · {f['license']} · {f['stars']} yıldız · son commit "
          f"{(f['last_commit'] or {}).get('date')} ({(f['last_commit'] or {}).get('sha')}) · kontrol {f['checked']}")
    for x in f["reasons"]:
        print("  RED  ", x)
    for x in f["warnings"]:
        print("  UYARI", x)
    for c in f["readme_commands"][:8]:
        print("  komut:", c)
    print("→", out / "facts.json")
    return 0 if f["verdict"] == "UYGUN" else 1


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    sys.exit(main())
