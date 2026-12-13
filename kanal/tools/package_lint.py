"""Başlık + kanca ("paket") denetimi — TAVSİYE niteliğinde, model çağrısı / ağ / veritabanı yok (7.12.2026).

  python tools/package_lint.py projects/<id>             → package.json başlığı/kapak metni + video.json ilk cümle
                                                          (+ timeline.json varsa gerçek süre)
  python tools/package_lint.py --title "..." [--hook "..."]
  ek: --json  (makine okunur)   --strict  (HATA varsa çıkış kodu 1; varsayılan her zaman 0)

Uyarlama: youtube-agent-skill / yt-package `title.py` + yt-script `hookscore.py` fikirleri
(c) 2026 Jake Schincariol, MIT — bkz. third_party/youtube-agent-skill/LICENSE.
Neler değişti: Türkçe küçük harf (I/ı, İ/i), Türkçe kelime/ek yapısı (5 harflik gövde), kanalın kendi kuralları
(content_rules: banned_phrases, script.hook_max_seconds, no_intro), Shorts'ta "kapak" = ilk kare olduğundan
başlık–kanca uyumu. 0–100 PUAN YOK: kaynak depo kendi puanının bir kanalın hit/ıska ayrımını "neredeyse hiç"
yapmadığını belirtiyor; uydurma kesinlik yerine yalnızca somut bulgular (HATA / UYARI / İYİ) raporlanır.
Hiçbir dosyaya yazmaz.
"""
import json
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent          # kanal/  (13.12.2026: Claude kanalına taşındı)
LETTERS = "a-zçğıöşüâîû"


def _rules():
    cr = yaml.safe_load((ROOT / "config" / "kanal.yaml").read_text(encoding="utf-8"))
    pr = yaml.safe_load((ROOT / "config" / "package_rules.yaml").read_text(encoding="utf-8"))
    return cr, pr


def tr_lower(s: str) -> str:
    return s.replace("I", "ı").replace("İ", "i").lower()


def words(s: str) -> list:
    return re.findall(rf"[{LETTERS}0-9']+", tr_lower(s))


def stems(s: str, stop) -> set:
    """Türkçe ekler yüzünden kelimenin ilk 5 harfi (ör. 'sinyali'/'sinyal' → 'sinya')."""
    out = set()
    for w in words(s):
        w = w.split("'")[0]
        if len(w) >= 4 and w not in stop and not w.isdigit():
            out.add(w[:5])
    return out


# Türkçe çekim ekleri (çoğul, iyelik, hâl, ek-fiil). İfadenin ardından YALNIZCA bunlardan oluşan bir zincir gelebilir:
# "şoke/şokta/efsaneyi/selamlar" yakalanır; "Şokola/Efsanevi/Mükemmeliyetçi/Selamet" gibi başka kelimeler yakalanmaz.
_SUFFIX = ("lar|ler|nın|nin|nun|nün|dan|den|tan|ten|ndan|nden|nda|nde|yla|yle|yın|yin|yun|yün|ken|dır|dir|dur|dür|"
           "tır|tir|tur|tür|ydı|ydi|dı|di|du|dü|tı|ti|tu|tü|da|de|ta|te|na|ne|ya|ye|la|le|nı|ni|nu|nü|yı|yi|yu|yü|sı|si|su|sü|ın|in|un|ün|"
           "ki|ı|i|u|ü|a|e")


def has_phrase(text_low: str, ph: str) -> bool:
    return re.search(rf"(?<![{LETTERS}0-9]){re.escape(tr_lower(ph))}['’]?(?:{_SUFFIX}){{0,3}}(?![{LETTERS}])",
                     text_low) is not None


def clean_title(t: str) -> str:
    """Hashtag'leri at (#shorts); emojiler korunur (uzunluğa sayılır)."""
    return re.sub(r"\s*#\w+", "", t).strip()


def subject_of(title: str, topic: str = "") -> str:
    t = clean_title(title)
    if ":" in t:
        return t.split(":", 1)[1].strip()
    m = re.split(r"[\U0001F300-\U0001FAFF☀-➿]", t, maxsplit=1)
    if len(m) == 2 and m[1].strip():
        return m[1].strip()
    return re.sub(r"\(.*?\)", "", topic or "").strip()


def first_sentence(text: str) -> str:
    parts = re.split(r"(?<=[.!?…])\s+", text.strip(), maxsplit=1)
    return parts[0] if parts else ""


def two_sentences(text: str) -> str:
    parts = re.split(r"(?<=[.!?…])\s+", text.strip())
    return " ".join(parts[:2])


def concrete(t: str) -> list:
    """Sayı/tarih + özel ad. Özel ad: kesme işaretli büyük harfli kelime (Türkçede özel ad eki: "Sibirya'da",
    cümle başında da sayılır) ya da cümle ortasında büyük harfle başlayan kelime. Başlık Düzeni'nde (kelimelerin
    çoğu büyük harfle başlıyorsa) yalnızca kesme işaretli adlar ve sayılar sayılır."""
    nums = [n.rstrip(".,") for n in re.findall(r"\d[\d.,]*", t)]
    toks = [w.strip(".,:;!?…\"“”") for w in t.split()]
    alpha = [w for w in toks if w[:1].isalpha()]
    title_case = alpha and sum(w[:1].isupper() for w in alpha) / len(alpha) > 0.6
    names = []
    for i, w in enumerate(toks):
        if not w[:1].isupper():
            continue
        if "'" in w or "’" in w:
            names.append(w)
        elif i > 0 and not title_case:
            names.append(w)
    return nums + names


def check_title(title: str, topic: str = "", hook: str = "") -> dict:
    cr, pr = _rules()
    R, stop = pr["title"], set(pr["stopwords"])
    errs, warns, good = [], [], []
    full = title.strip()
    n = len(full)
    if not full:
        return {"errors": ["başlık boş"], "warnings": [], "good": [], "chars": 0}
    if n > R["hard_max"]:
        errs.append(f"{n} karakter — YouTube sınırı {R['hard_max']}")
    elif n > R["desktop_cut"]:
        warns.append(f"{n} karakter — masaüstü aramada ~{R['desktop_cut']}. karakterden sonrası kesilir")
    else:
        good.append(f"{n} karakter (≤ {R['desktop_cut']})")
    core = clean_title(full)
    subj = subject_of(full, topic)
    if len(core) > R["mobile_cut"]:
        head = core[:R["mobile_cut"]].rsplit(" ", 1)[0]
        ss = stems(subj, stop)
        if ss and not (ss & stems(head, stop)):
            warns.append(f'mobilde görünen kısım ≈ "{head}…" — konu adı ("{subj}") görünmüyor; '
                         "ad/yıl öne alınabilir")
        else:
            good.append(f'mobilde görünen kısım ≈ "{head}…" konuyu taşıyor')
    low = tr_lower(core)
    hits = [p for p in list(cr.get("banned_phrases", [])) + list(pr["clickbait"]) if has_phrase(low, p)]
    if hits:
        errs.append("abartılı/yanıltıcı ifade (CLAUDE.md kuralı): " + ", ".join(sorted(set(hits))))
    caps = [w for w in core.split() if sum(ch.isalpha() for ch in w) > 2 and w.isupper()]
    if len(caps) > R["max_caps_words"]:
        warns.append(f"{len(caps)} kelime TAMAMI BÜYÜK ({', '.join(caps)}) — ikiden fazlası spam gibi okunur")
    c = concrete(core)
    if c:
        good.append("somut öğe: " + ", ".join(c[:4]))
    else:
        warns.append("sayı, tarih ya da özel ad yok — en güvenilir tek iyileştirme")
    if core.rstrip().endswith("?"):
        good.append("başlık açık bir soru")
    front = [w for w in words(core)[:3] if w not in stop]
    if not front:
        warns.append("ilk üç kelime dolgu — konuyu öne al")
    return {"chars": n, "subject": subj, "errors": errs, "warnings": warns, "good": good}


def hook_seconds(project: Path, sent: str):
    """timeline.json (build.py çıktısı): ilk vuruşun kelime başlangıçları; k. kelimenin bitişi ≈ (k+1). kelimenin başı."""
    tl = project / "timeline.json" if project else None
    if not tl or not tl.exists():
        return None
    t = json.loads(tl.read_text(encoding="utf-8"))
    beats = t.get("beats", [])
    ws = [w for b in beats for w in b.get("words", [])]
    k = len(sent.split())
    if not ws or k == 0 or k > len(ws):
        return None
    if k < len(ws):
        return round(ws[k][1], 2)
    return round(beats[0]["start"] + beats[0]["dur"], 2) if beats else None


def check_hook(text: str, title: str = "", project: Path = None) -> dict:
    cr, pr = _rules()
    stop = set(pr["stopwords"])
    errs, warns, good = [], [], []
    sent = first_sentence(text)
    if not sent:
        return {"errors": ["ilk cümle boş"], "warnings": [], "good": [], "first_sentence": ""}
    cps = float(cr.get("chars_per_second", 16.0))
    lim = float(cr.get("script", {}).get("hook_max_seconds", 3))
    real = hook_seconds(project, sent)
    sec, src = (real, "timeline") if real is not None else (round(len(sent) / cps, 2), f"tahmin {cps:g} kr/sn")
    if sec > lim:
        warns.append(f"ilk cümle {sec:.2f} sn ({src}) — kural: kanca ≤ {lim:g} sn (kanal.yaml script.hook_max_seconds)")
    else:
        good.append(f"ilk cümle {sec:.2f} sn ({src}) ≤ {lim:g} sn")
    low = tr_lower(sent)
    intro = [p for p in pr["intro_phrases"] if has_phrase(low, p)]
    if intro:
        errs.append("kancada giriş/selam/abone çağrısı (no_intro kuralı): " + ", ".join(intro))
    bad = [p for p in list(cr.get("banned_phrases", [])) + list(pr["clickbait"]) if has_phrase(low, p)]
    if bad:
        errs.append("kancada abartılı ifade: " + ", ".join(sorted(set(bad))))
    cur = [p for p in pr["curiosity"] if has_phrase(low, p)] + (["?"] if sent.rstrip().endswith("?") else [])
    con = concrete(sent)
    if cur:
        good.append("merak işareti: " + ", ".join(cur))
    if con:
        good.append("somut öğe: " + ", ".join(con[:4]))
    if not cur and not con:
        warns.append("ilk cümlede ne merak işareti ne somut öğe (sayı/ad/yer) var — özet gibi duruyor")
    align = None
    if title:
        ts, hs = stems(clean_title(title), stop), stems(two_sentences(text), stop)
        shared = ts & hs
        align = {"shared": sorted(shared), "title_stems": len(ts)}
        if ts and not shared:
            warns.append("ilk iki cümle başlığın vaadini teyit etmiyor (ortak kelime yok) — izleyici 'yanlış video' sanabilir")
        elif ts and len(shared) / len(ts) >= 0.8:
            warns.append("ilk iki cümle başlığı neredeyse aynen tekrarlıyor — başlık ekranda zaten görünüyor, "
                         "kanca yeni bir şey söylemeli")
        else:
            good.append("kanca başlığı teyit ediyor: " + ", ".join(sorted(shared)[:5]))
    return {"first_sentence": sent, "seconds": sec, "seconds_source": src, "alignment": align,
            "errors": errs, "warnings": warns, "good": good}


def lint_project(project: Path) -> dict:
    v = json.loads((project / "video.json").read_text(encoding="utf-8"))
    pk_f = project / "package.json"
    pk = json.loads(pk_f.read_text(encoding="utf-8")) if pk_f.exists() else {}
    title = pk.get("title") or v.get("title", "")
    text = " ".join(b["say"] for b in v.get("beats", [])[:2])
    r = {"project": project.name, "title": title,
         "title_check": check_title(title, v.get("topic", "")),
         "hook_check": check_hook(text, title, project)}
    cover = pk.get("cover_text", "")
    if cover:
        n = len(cover.split())
        r["title_check"]["good" if n <= 4 else "errors"].append(f"kapak metni {n} kelime (kural ≤ 4): {cover}")
    elif pk_f.exists():
        r["title_check"]["errors"].append("package.json'da cover_text yok")
    return r


def show(r: dict) -> None:
    if r.get("title"):
        print(f'\nBAŞLIK  "{r["title"]}"')
    for part, name in (("title_check", "başlık"), ("hook_check", "kanca")):
        c = r.get(part)
        if not c:
            continue
        if part == "hook_check":
            print(f'KANCA   "{c.get("first_sentence", "")}"')
        for e in c["errors"]:
            print(f"  HATA   [{name}] {e}")
        for w in c["warnings"]:
            print(f"  UYARI  [{name}] {w}")
        for g in c["good"]:
            print(f"  İYİ    [{name}] {g}")
    ne = sum(len(r[p]["errors"]) for p in ("title_check", "hook_check") if r.get(p))
    nw = sum(len(r[p]["warnings"]) for p in ("title_check", "hook_check") if r.get(p))
    print(f"PAKET DENETİMİ (tavsiye): {ne} hata, {nw} uyarı")


def main(argv) -> int:
    as_json, strict = "--json" in argv, "--strict" in argv
    a = [x for x in argv if x not in ("--json", "--strict")]
    if "--title" in a or "--hook" in a:
        title = a[a.index("--title") + 1] if "--title" in a else ""
        hook = a[a.index("--hook") + 1] if "--hook" in a else ""
        r = {"title": title}
        if title:
            r["title_check"] = check_title(title)
        if hook:
            r["hook_check"] = check_hook(hook, title)
    elif a and (Path(a[0]) / "video.json").exists():
        r = lint_project(Path(a[0]).resolve())
    else:
        print(__doc__)
        return 2
    if as_json:
        print(json.dumps(r, ensure_ascii=False, indent=1))
    else:
        show(r)
    errs = sum(len(r[p]["errors"]) for p in ("title_check", "hook_check") if r.get(p))
    return 1 if (strict and errs) else 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    sys.exit(main(sys.argv[1:]))
