"""yt-seo denetimi: projects/<id>/metadata.json (açıklama, etiketler, sabit yorum, Instagram açıklaması + DM metni).

  python tools/meta_lint.py projects/<id>
metadata.json şeması:
  {"title": "...", "description": "...", "tags": ["..."], "hashtags": ["#Claude", ...],
   "pinned_comment": "...",
   "instagram": {"caption": "...", "keyword": "SKILL", "dm_text": "..."}}
Kurallar: başlık package.json ile aynı · açıklamada YZ beyanı + bağımsızlık ibaresi + video.json'daki TÜM kaynak
linkleri · ≤ 5000 kr · hashtag ≤ 5 · sabit yorumda terminal kartlarındaki komutlar AYNEN + en az bir link ·
Instagram anahtar kelimesi = CTA anahtar kelimesi, açıklamada "yorumlara <KELİME> yaz", DM metninde link.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))


def main() -> int:
    from package_lint import has_phrase, tr_lower, _rules
    proj = Path(sys.argv[1]).resolve()
    K = yaml.safe_load((ROOT / "config" / "kanal.yaml").read_text(encoding="utf-8"))
    _, pr = _rules()
    v = json.loads((proj / "video.json").read_text(encoding="utf-8"))
    m = json.loads((proj / "metadata.json").read_text(encoding="utf-8"))
    pk = json.loads((proj / "package.json").read_text(encoding="utf-8")) if (proj / "package.json").exists() else {}
    E, W = [], []
    if pk.get("title") and m.get("title") != pk["title"]:
        E.append("metadata başlığı package.json başlığından farklı")
    if len(m.get("title", "")) > 100:
        E.append("başlık > 100 karakter")
    d = m.get("description", "")
    if not d:
        E.append("açıklama boş")
    if len(d) > 5000:
        E.append(f"açıklama {len(d)} kr (> 5000)")
    if K["channel"]["ai_disclosure"] not in d:
        E.append("açıklamada YZ beyanı (kanal.yaml channel.ai_disclosure) aynen yok")
    if "bağlantısı yoktur" not in d:
        E.append("açıklamada 'Anthropic ile bağlantısı yoktur' ibaresi yok")
    for s in v.get("sources", []):
        u = s["url"].replace("https://api.github.com/repos/", "https://github.com/")
        if u not in d and s["url"] not in d:
            E.append(f"açıklamada kaynak linki yok: {u}")
    low = tr_lower(m.get("title", "") + " " + d)
    hits = [p for p in list(K.get("banned_phrases", [])) + list(pr["clickbait"]) if has_phrase(low, p)]
    if hits:
        E.append("yasaklı/abartılı ifade: " + ", ".join(hits))
    if len(m.get("hashtags", [])) > 5:
        W.append("5'ten fazla hashtag")
    pc = m.get("pinned_comment", "")
    if not pc:
        E.append("sabit yorum boş")
    if len(pc) > K["cta"]["pinned_comment_max"]:
        E.append(f"sabit yorum {len(pc)} kr (> {K['cta']['pinned_comment_max']})")
    for b in v.get("beats", []):
        if b.get("card", {}).get("type") == "terminal":
            for ln in b["card"]["lines"]:
                if ln["text"] not in pc:
                    E.append(f"sabit yorumda komut aynen yok: {ln['text']}")
    if pc and not re.search(r"https?://", pc):
        E.append("sabit yorumda link yok")
    cta = next((b["card"] for b in v.get("beats", []) if b.get("card", {}).get("type") == "cta"), {})
    ig = m.get("instagram") or {}
    if ig:
        kw = cta.get("keyword", "")
        if ig.get("keyword") != kw:
            E.append(f"Instagram anahtar kelimesi ({ig.get('keyword')}) ≠ CTA ({kw})")
        if kw and not re.search(rf"yorum\w*\s+{re.escape(kw)}\s+yaz", ig.get("caption", ""), re.I):
            E.append(f"Instagram açıklamasında 'yorumlara {kw} yaz' çağrısı yok")
        if not re.search(r"https?://", ig.get("dm_text", "")):
            E.append("DM metninde link yok")
        if K["channel"]["ai_disclosure"] not in ig.get("caption", ""):
            W.append("Instagram açıklamasında YZ beyanı yok")
    else:
        W.append("instagram bölümü yok (hesap açılınca gerekli)")
    for e in E:
        print("  HATA ", e)
    for w in W:
        print("  UYARI", w)
    print(f"METADATA DENETİMİ: {len(E)} hata, {len(W)} uyarı")
    return 1 if E else 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    sys.exit(main())
