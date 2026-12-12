"""Telaffuz sözlüğü: yabancı kelimeleri seslendirme için Türkçe okunuşa çevirir (kelime sayısı korunur)."""
from __future__ import annotations

import re
from pathlib import Path

DEFAULT = Path(__file__).resolve().parents[1] / "config" / "telaffuz.yaml"
TOKEN = re.compile(r"^(?P<pre>[\"“(«]*)(?P<stem>[^\W\d_][\w.\-]*?)(?P<suf>['’][\wçğıöşüÇĞİÖŞÜ]+)?(?P<post>[.,:;!?…\"”)»]*)$")


def load(path: str | Path | None = None) -> dict[str, str]:
    p = Path(path) if path else DEFAULT
    out = {}
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if ":" in line:
            k, v = (x.strip() for x in line.split(":", 1))
            if k and v:
                if len(v.split()) != 1:
                    raise ValueError(f"telaffuz: '{k}' tek kelimeye karşılık gelmeli")
                out[k.casefold()] = v
    return out


def apply(text: str, lex: dict[str, str]) -> str:
    words = text.split()
    res = []
    for w in words:
        m = TOKEN.match(w)
        if m and m.group("stem").casefold() in lex:
            w = f'{m.group("pre")}{lex[m.group("stem").casefold()]}{m.group("suf") or ""}{m.group("post")}'
        res.append(w)
    assert len(res) == len(words)
    return " ".join(res)


def unknown_latin(text: str, lex: dict[str, str]) -> list[str]:
    """QC yardımcısı: Türkçeye özgü olmayan harf dizisi içeren ama sözlükte olmayan kelimeler (kaba sezgi)."""
    flags = []
    for w in text.split():
        m = TOKEN.match(w)
        if not m:
            continue
        s = m.group("stem")
        if s.casefold() in lex:
            continue
        if re.search(r"[wqx]|th|ck|ee|oo|sh|ph|^[A-Z]{2,}$", s):
            flags.append(s)
    return flags


if __name__ == "__main__":
    import sys
    lx = load()
    t = " ".join(sys.argv[1:])
    print(apply(t, lx)); print("sozlukte yok:", unknown_latin(t, lx))
