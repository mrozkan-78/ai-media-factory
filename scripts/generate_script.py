"""Senaryo iskeleti oluşturur ve script.json'u içerik kurallarına göre doğrular (model çağrısı yok).

Senaryo METNİNİ Claude yazar (write-script skill). Bu dosya yalnızca deterministik işleri yapar:
  python scripts/generate_script.py new <id> "<konu>" <kategori>   -> boş script.json iskeleti
  python scripts/generate_script.py check <proje>                  -> kural ve süre kontrolü
"""
import re
import sys
from pathlib import Path

import yaml

from common import ROOT, load_script, save_json

RULES = yaml.safe_load((ROOT / "config" / "content_rules.yaml").read_text(encoding="utf-8"))


def validate(project: Path) -> list:
    s = load_script(project)
    p = []
    for k in ("id", "title", "description", "sources_file", "segments", "category"):
        if not s.get(k):
            p.append(f"eksik alan: {k}")
    if s.get("category") not in RULES["categories"]:
        p.append(f"bilinmeyen kategori: {s.get('category')}")
    text = " ".join(seg["text"] for seg in s.get("segments", []))
    est = len(text) / RULES["chars_per_second"]
    lo, hi = RULES["target_seconds"]
    if not lo <= est <= hi:
        p.append(f"tahmini süre {est:.0f}s hedef dışında ({lo}-{hi}s); metin {len(text)} karakter")
    for seg in s.get("segments", []):
        if not seg.get("images"):
            p.append(f"görselsiz bölüm: {seg['text'][:30]}")
    low = text.lower()
    for w in RULES["banned_phrases"]:
        if w in low:
            p.append(f"yasaklı/abartılı ifade: '{w}'")
    if len(s.get("title", "")) > 100:
        p.append("başlık 100 karakterden uzun")
    if not (ROOT / s.get("sources_file", "-")).exists():
        p.append("kaynak dosyası yok")
    return p


def new(pid: str, topic: str, category: str) -> Path:
    d = ROOT / "output" / "drafts" / pid
    d.mkdir(parents=True, exist_ok=True)
    save_json(d / "script.json", {"id": pid, "category": category, "topic": topic, "title": "",
                                  "title_overlay": "", "description": "",
                                  "sources_file": f"research/sources/{pid}.md",
                                  "segments": [{"text": "", "images": []}]})
    return d


if __name__ == "__main__":
    if sys.argv[1] == "new":
        print(new(sys.argv[2], sys.argv[3], sys.argv[4]))
    else:
        probs = validate(Path(sys.argv[2]).resolve())
        print("OK" if not probs else "\n".join(probs))
        sys.exit(1 if probs else 0)
