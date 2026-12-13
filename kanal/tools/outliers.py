"""Rakip / nişteki başarılı videoları, KENDİ KANALININ MEDYANINA ORANLA sıralar (7.12.2026). Salt okur: ağ yok,
veritabanı yok; girdiyi sen toplarsın (herkese açık sayfa, oturum açmadan — research/trends/ yöntemiyle).

  python scripts/outliers.py toplanan.json [--min 2.0] [--shorts] [--locale tr|en] [--json]

Girdi: [{"channel": "...", "title": "...", "views": 412000 | "1,2 Mn", "url": "...", "duration": 58}, ...]
(ya da {"videos": [...]}). Kanal başına en az 4 video yoksa medyan anlamsızdır → o kanal ATLANIR ve söylenir.

Uyarlama: youtube-agent-skill / yt-viral `swipe.py` (c) 2026 Jake Schincariol, MIT —
bkz. third_party/youtube-agent-skill/LICENSE. Neler değişti: Türkçe kısaltılmış sayılar ("1,2 B" = bin, "3,4 Mn",
"2 Mr"; "12.345" binlik nokta), yuvarlanmış sayılar "yaklaşık" diye işaretlenir; okunamayan izlenme 0 sayılmaz,
video dışarıda bırakılır ve raporlanır; --shorts (≤180 sn ya da /shorts/ adresi). Kaynağın İngilizce başlık
formülü sınıflandırıcısı (21 kalıp, İngilizce regex) Türkçe başlıklarda işe yaramadığı için ALINMADI.
"""
import json
import re
import statistics
import sys
from pathlib import Path

SUFFIX = {"tr": {"b": 1e3, "bin": 1e3, "mn": 1e6, "milyon": 1e6, "mr": 1e9, "milyar": 1e9},
          "en": {"k": 1e3, "m": 1e6, "b": 1e9}}
WORDS = r"(görüntüleme|izlenme|görüntülenme|views?|weergaven)"


def parse_views(v, locale="tr"):
    """→ (sayı | None, yaklaşık_mı)."""
    if v is None or isinstance(v, bool):
        return None, False
    if isinstance(v, (int, float)):
        return (float(v), False) if v >= 0 else (None, False)
    s = re.sub(WORDS, "", str(v).strip().lower()).replace(" ", " ").strip()
    m = re.fullmatch(r"([\d.,]+)\s*([a-zçğıöşü]+)?\.?", s)
    if not m:
        return None, False
    num, suf = m.group(1), (m.group(2) or "")
    if suf:
        mult = SUFFIX.get(locale, {}).get(suf)
        if mult is None:
            return None, False
        x = float(num.replace(",", ".")) if locale == "tr" else float(num.replace(",", ""))
        return x * mult, True
    if locale == "tr":
        if re.fullmatch(r"\d{1,3}(\.\d{3})+", num):
            return float(num.replace(".", "")), False
        # ek almamış ondalık ("1,2") izlenme sayısı olamaz → belirsiz, okunamadı (tahmin yok)
        return (float(num), False) if re.fullmatch(r"\d+", num) else (None, False)
    if re.fullmatch(r"\d{1,3}(,\d{3})+", num):
        return float(num.replace(",", "")), False
    try:
        return float(num), False
    except ValueError:
        return None, False


def is_short(v):
    d = v.get("duration")
    return "/shorts/" in str(v.get("url", "")) or (isinstance(d, (int, float)) and d <= 180)


def rank(rows, lo=1.5, shorts=False, locale="tr"):
    if isinstance(rows, dict):
        rows = rows.get("videos", [])
    unread, by = [], {}
    for r in rows:
        if shorts and not is_short(r):
            continue
        n, approx = parse_views(r.get("views"), locale)
        if n is None:
            unread.append({"channel": r.get("channel", "?"), "title": r.get("title", ""), "views": r.get("views")})
            continue
        by.setdefault(r.get("channel", "?"), []).append({**r, "_n": n, "_approx": approx})
    out, thin = [], []
    for ch, vids in by.items():
        if len(vids) < 4:
            thin.append({"channel": ch, "videos": len(vids), "reason": "4'ten az okunabilir video"})
            continue
        med = statistics.median(v["_n"] for v in vids)
        if med <= 0:  # sessizce kaybolmasın: raporlanır, sıralanmaz
            thin.append({"channel": ch, "videos": len(vids), "reason": "medyan 0 — oran hesaplanamaz"})
            continue
        for v in vids:
            out.append({"channel": ch, "title": v.get("title", ""), "views": int(v["_n"]), "approx": v["_approx"],
                        "median": int(med), "multiple": round(v["_n"] / med, 2),
                        "url": v.get("url", "")})
    hits = sorted((o for o in out if o["multiple"] is not None and o["multiple"] >= lo), key=lambda o: -o["multiple"])
    return {"threshold": lo, "channels": len(by), "ranked_videos": len(out), "outliers": hits,
            "skipped_thin_channels": thin, "unreadable_views": unread}


def show(r):
    print(f"\n{r['ranked_videos']} video, {r['channels']} kanal — kendi kanal medyanının ≥{r['threshold']}× üstündekiler:\n")
    for o in r["outliers"][:25]:
        ap = "≈" if o["approx"] else " "
        print(f"  {o['multiple']:5.2f}×  {ap}{o['views']:>10,}  medyan {o['median']:>9,}  {o['channel'][:20]:<20} {o['title'][:60]}")
    if not r["outliers"]:
        print("  eşiği geçen yok — kanal başına daha çok video topla ya da --min düşür")
    if any(o["approx"] for o in r["outliers"]):
        print("\n  ≈ : sayfadaki yuvarlanmış sayı (ör. '1,2 Mn'); oran yaklaşık.")
    if r["skipped_thin_channels"]:
        print("\n  ATLANDI (medyan anlamsız): " +
              ", ".join(f"{t['channel']} ({t['videos']} video: {t['reason']})" for t in r["skipped_thin_channels"]))
    if r["unreadable_views"]:
        print(f"  İZLENME OKUNAMADI ({len(r['unreadable_views'])} video, 0 sayılmadı): " +
              ", ".join(f"{u['channel']}: {u['views']!r}" for u in r["unreadable_views"][:6]))
    print("\n  Not: oran videonun kendi kanalına göre başarısını gösterir; NEDEN tuttuğunu söylemez.\n")


def main(argv):
    as_json, shorts = "--json" in argv, "--shorts" in argv
    a = [x for x in argv if x not in ("--json", "--shorts")]
    lo = float(a[a.index("--min") + 1]) if "--min" in a else 1.5
    loc = a[a.index("--locale") + 1] if "--locale" in a else "tr"
    files = [x for x in a if not x.startswith("--") and x not in (str(lo), loc) and not re.fullmatch(r"[\d.]+", x)]
    if not files or not Path(files[0]).exists():
        print(__doc__)
        return 2
    r = rank(json.loads(Path(files[0]).read_text(encoding="utf-8")), lo, shorts, loc)
    print(json.dumps(r, ensure_ascii=False, indent=1)) if as_json else show(r)
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    sys.exit(main(sys.argv[1:]))
