"""yt-script denetimi: video.json'u üretimden ÖNCE kurallara göre kontrol eder (ağ yok, kredi harcamaz).

  python tools/script_lint.py projects/<id> [--json]
Çıkış kodu: HATA varsa 1 (üretim durur), yalnız UYARI varsa 0.
Kurallar: config/kanal.yaml (süre, kanca, vuruş sayısı, kart tipleri, kaynak yaşı, yasaklı ifadeler).
"""
from __future__ import annotations

import datetime as dt
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

import yaml

ROOT = Path(__file__).resolve().parents[1]
CARD_FIELDS = {"hook": ["kicker", "headline"], "github": ["image", "url"], "list": ["number", "label", "items"],
               "tree": ["title", "lines"], "stat": ["big", "label", "chip", "foot"], "terminal": ["title", "lines"],
               "chat": ["label", "message"], "note": ["title", "text"], "cta": ["keyword", "pinned", "dm"]}
sys.path.insert(0, str(Path(__file__).resolve().parent))


def sentences(t: str) -> list[str]:
    return [p for p in re.split(r"(?<=[.!?…])\s+", t.strip()) if p]


def norm(w: str) -> str:
    return re.sub(r"[^\wçğıöşüÇĞİÖŞÜ']", "", w).lower()


def lint(proj: Path) -> dict:
    K = yaml.safe_load((ROOT / "config" / "kanal.yaml").read_text(encoding="utf-8"))
    from package_lint import has_phrase, tr_lower, _rules
    _, pr = _rules()
    v = json.loads((proj / "video.json").read_text(encoding="utf-8"))
    E, W, G = [], [], []
    beats, S = v.get("beats", []), K["script"]
    if not v.get("title"):
        E.append("title yok")
    lo, hi = S["beats"]
    if not lo <= len(beats) <= hi:
        E.append(f"{len(beats)} vuruş (kural {lo}–{hi})")
    if beats and beats[0].get("card", {}).get("type") != "hook":
        E.append("ilk vuruş 'hook' kartı değil")
    if beats and beats[-1].get("card", {}).get("type") != "cta":
        E.append("son vuruş 'cta' kartı değil")
    srcs = {s["id"]: s for s in v.get("sources", [])}
    today = dt.date.today()
    prim = 0
    for s in srcs.values():
        if not s.get("url") or not s.get("checked"):
            E.append(f"kaynak {s.get('id')}: url/checked eksik")
            continue
        age = (today - dt.date.fromisoformat(s["checked"])).days
        if age > K["sources"]["max_age_days"]:
            E.append(f"kaynak {s['id']} {age} gün önce kontrol edilmiş (≤ {K['sources']['max_age_days']}) — yeniden doğrula")
        host = urlparse(s["url"]).netloc.lower()
        if any(host == d or host.endswith("." + d) for d in K["sources"]["primary_domains"]):
            prim += 1
    if not srcs:
        E.append("kaynak listesi boş")
    elif not prim:
        E.append("birincil kaynak yok (resmî doküman / README / API)")
    facts = None
    rf = ROOT / "research" / v.get("id", proj.name) / "facts.json"
    if rf.exists():
        facts = json.loads(rf.read_text(encoding="utf-8"))
        if facts.get("verdict") != "UYGUN":
            E.append(f"yt-verify kararı {facts.get('verdict')}: {'; '.join(facts.get('reasons', []))}")
    total_chars = 0
    bad_all = list(K.get("banned_phrases", [])) + list(pr["clickbait"])
    for i, b in enumerate(beats):
        bid = b.get("id", f"#{i}")
        say = b.get("say", "").strip()
        if not say:
            E.append(f"[{bid}] say boş")
            continue
        total_chars += len(say)
        c = b.get("card", {})
        t = c.get("type")
        if t not in K["cards"]:
            E.append(f"[{bid}] bilinmeyen kart tipi {t}")
        else:
            miss = [f for f in CARD_FIELDS[t] if f not in c]
            if miss:
                E.append(f"[{bid}] {t} kartında eksik alan: {', '.join(miss)}")
        if t == "github" and c.get("image") and not (proj / c["image"]).exists():
            E.append(f"[{bid}] görsel yok: {c['image']}")
        if t not in ("hook", "cta") and not b.get("sources"):
            E.append(f"[{bid}] bilgi vuruşunda kaynak yok")
        for sid in b.get("sources", []):
            if sid not in srcs:
                E.append(f"[{bid}] tanımsız kaynak {sid}")
        words = [norm(w) for w in say.split()]
        for kw in b.get("keywords", []):
            if norm(kw) not in words:
                W.append(f"[{bid}] anahtar kelime metinde yok: {kw}")
        cues = [ln.get("cue") for ln in c.get("lines", []) + c.get("items", []) if isinstance(ln, dict) and ln.get("cue")]
        for cue in cues:
            if not any(w.startswith(norm(cue)) for w in words):
                W.append(f"[{bid}] cue '{cue}' metinde geçmiyor (vurgu zamanı tahmine düşer)")
        for sen in sentences(say):
            n = len(sen.split())
            if n > S["max_words_per_sentence"]:
                W.append(f"[{bid}] uzun cümle ({n} kelime): {sen[:60]}…")
        cap = b.get("caption")
        if cap:
            cnt = sum(int(m.group(1)) if (m := re.fullmatch(r".+\|(\d+)", tok)) else 1 for tok in cap.split())
            if cnt != len(say.split()):
                E.append(f"[{bid}] caption {cnt} kelime ≠ say {len(say.split())} kelime")
        low = tr_lower(say)
        hits = [p for p in bad_all if has_phrase(low, p)]
        if hits:
            E.append(f"[{bid}] yasaklı/abartılı ifade: {', '.join(hits)}")
        if t == "terminal":
            known = set((facts or {}).get("readme_commands", []))
            for ln in c.get("lines", []):
                cmd = ln.get("text", "")
                if known and not any(cmd.strip() == k or cmd.strip() in k or k in cmd for k in known):
                    W.append(f"[{bid}] komut README'de bulunamadı, elle doğrula: {cmd}")
                if not known:
                    W.append(f"[{bid}] komut doğrulama kaydı yok (research/<id>/facts.json): {cmd}")
        if t == "cta":
            kw = str(c.get("keyword", ""))
            if len(kw) > K["cta"]["keyword_max_len"] or kw != kw.upper():
                E.append(f"[{bid}] CTA anahtar kelimesi BÜYÜK harf ve ≤{K['cta']['keyword_max_len']} kr olmalı: {kw}")
    cps, gap = K["chars_per_second"], 0.35
    est = total_chars / cps + gap * max(0, len(beats) - 1) + 1.0
    tl = proj / "timeline.json"
    real = json.loads(tl.read_text(encoding="utf-8")).get("total") if tl.exists() else None
    dur, src = (real, "timeline") if real and (proj / "audio").exists() else (round(est, 1), f"tahmin {cps} kr/sn")
    if dur < S["min_seconds"] or dur > S["max_seconds"]:
        E.append(f"süre {dur} sn ({src}) — kural {S['min_seconds']}–{S['max_seconds']} sn")
    elif not S["target_seconds"][0] <= dur <= S["target_seconds"][1]:
        W.append(f"süre {dur} sn ({src}) hedef aralık dışında {S['target_seconds']}")
    else:
        G.append(f"süre {dur} sn ({src})")
    if beats:
        h = sentences(beats[0]["say"])[0]
        hs = round(len(h) / cps, 2)
        (W if hs > S["hook_max_seconds"] else G).append(f"kanca ilk cümle ≈{hs} sn (≤ {S['hook_max_seconds']}): {h}")
    return {"project": proj.name, "errors": E, "warnings": W, "good": G, "est_seconds": dur}


def main() -> int:
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    if not a:
        print(__doc__)
        return 2
    r = lint(Path(a[0]).resolve())
    if "--json" in sys.argv:
        print(json.dumps(r, ensure_ascii=False, indent=1))
    else:
        for e in r["errors"]:
            print("  HATA ", e)
        for w in r["warnings"]:
            print("  UYARI", w)
        for g in r["good"]:
            print("  İYİ  ", g)
        print(f"SENARYO DENETİMİ: {len(r['errors'])} hata, {len(r['warnings'])} uyarı")
    return 1 if r["errors"] else 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    sys.exit(main())
