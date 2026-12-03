"""Araştırma yardımcıları (model çağrısı yok).

  python scripts/research.py new <id> "<konu>"   -> research/sources/<id>.md şablonu
  python scripts/research.py used                -> daha önce işlenen konular (tekrar önleme)
Konu bulma ve kaynak doğrulama Claude tarafından (research-topic skill, WebSearch) yapılır.
"""
import sys

from common import ROOT

TEMPLATE = """# {topic} — Kaynak doğrulama

Tarih: {id} · Kategori:

| İddia (senaryoda) | Kaynak 1 | Kaynak 2 | Durum |
|---|---|---|---|
|  |  |  |  |

URL'ler:
-
"""

if __name__ == "__main__":
    if sys.argv[1] == "new":
        f = ROOT / "research" / "sources" / f"{sys.argv[2]}.md"
        if not f.exists():
            f.write_text(TEMPLATE.format(topic=sys.argv[3], id=sys.argv[2]), encoding="utf-8")
        print(f)
    elif sys.argv[1] == "used":
        for f in sorted((ROOT / "research" / "sources").glob("*.md")):
            print(f.stem, "—", f.read_text(encoding="utf-8").splitlines()[0].lstrip("# "))
