"""Senaryo tekrar/şablon denetimi (kullanıcı kararı, 3.12.2026): videolar birbirinin kopyası olmasın.

  python scripts/script_lint.py <proje>      → HATA varsa çıkış kodu 1 (run_pipeline de çağırır, üretimi durdurur)

Denetlenen: format/final uyumu (config/formats.yaml), son yayınlarla aynı grafik dizisi, tek grafiğe/harekete yığılma,
paralaks sayısı, hareketli kanca, final tipi ve son bölüm etiketi tekrarı, YZ prompt kalıpları, ai_style tekrarı, tempo.
Yalnızca "format" alanı olan (3.12.2026 sonrası) senaryolara uygulanır.
"""
import json
import re
import sys
from collections import Counter
from pathlib import Path

import yaml

import format_manager
import graphics
import motion
from common import ROOT, load_script

PUB = ROOT / "output" / "published"
IMAGE_KINDS = ("ai", "archive", "nasa")
CPS = 16.0  # TTS karakter/sn (write-script)


def shots_of(s):
    return [sh for seg in s["segments"] for sh in seg["shots"]]


def gseq(s):
    return [sh["graphic"] for sh in shots_of(s) if sh["kind"] == "graphic"]


def trigrams(xs):
    return {tuple(xs[i:i + 3]) for i in range(len(xs) - 2)}


def recent_scripts(exclude_id, n):
    out = []
    for d in sorted(PUB.iterdir(), reverse=True):
        f = d / "script.json"
        if d.is_dir() and f.exists() and d.name != exclude_id:
            out.append(json.loads(f.read_text(encoding="utf-8")))
        if len(out) >= n:
            break
    return out


def norm_words(t):
    return re.findall(r"[a-zçğıöşü0-9]+", t.lower())


def lint(project: Path):
    s = load_script(project)
    errs, warns = [], []
    if "format" not in s:
        return errs, ["'format' alanı yok — eski senaryo, şablon denetimi atlandı"]
    c = format_manager.cfg()
    R = c["rules"]
    fs = format_manager.formats(c)
    f = fs.get(s["format"])
    if not f:
        return [f"bilinmeyen format: {s['format']}"], warns
    st = format_manager.load_state()
    mine = next((h for h in st["history"] if h["video_id"] == s["id"]), None)
    if not mine:  # 4.12.2026: uyarı değil hata — format seçimi atlanarak senaryo yazılamaz
        errs.append("format_state'te bu video yok → önce: format_manager.py pick <video_id>")
    elif (mine["format"], mine["ending"]) != (s["format"], s.get("ending")):
        errs.append(f"format/final atanandan farklı: atanan {mine['format']}/{mine['ending']}, senaryo {s['format']}/{s.get('ending')}")
    ending = s.get("ending")
    if ending not in c["endings"]:
        errs.append(f"bilinmeyen final tipi: {ending}")

    segs, shots = s["segments"], shots_of(s)
    lo, hi = f["segments"]
    if not lo <= len(segs) <= hi:
        errs.append(f"bölüm sayısı {len(segs)} — format {lo}–{hi} istiyor")

    # bilinmeyen grafik / hareket
    for sh in shots:
        if sh["kind"] == "graphic" and sh["graphic"] not in graphics.GRAPHICS:
            errs.append(f"bilinmeyen grafik: {sh['graphic']}")
        if sh["kind"] in IMAGE_KINDS and sh.get("motion", "zoom_in") not in motion.MOTIONS:
            errs.append(f"bilinmeyen hareket: {sh.get('motion')}")

    g = gseq(s)
    bad = sorted(set(g) & set(f["avoid_graphics"]))
    if bad:
        errs.append(f"bu formatta kaçınılacak grafik kullanılmış: {', '.join(bad)}")
    gc = [x for x in g if x not in f.get("repeatable", [])]
    if len(gc) >= 3:
        top, k = Counter(gc).most_common(1)[0]
        if k / len(gc) > R["max_graphic_share"]:
            errs.append(f"'{top}' grafiklerin %{k / len(gc) * 100:.0f}'i (sınır %{R['max_graphic_share'] * 100:.0f})")

    imgs = [sh for sh in shots if sh["kind"] in IMAGE_KINDS]
    mv = [sh.get("motion", "zoom_in") for sh in imgs]
    if len(mv) >= 4:
        top, k = Counter(mv).most_common(1)[0]
        if k / len(mv) > R["max_motion_share"]:
            errs.append(f"'{top}' hareketi görsel sahnelerin %{k / len(mv) * 100:.0f}'i (sınır %{R['max_motion_share'] * 100:.0f})")
    npx = sum(motion.is_parallax(m) for m in mv)
    if npx < R["min_parallax_shots"]:
        errs.append(f"paralaks sahne sayısı {npx} < {R['min_parallax_shots']}")
    first = shots[0]
    if R["hook_must_move"] and not (first["kind"] in IMAGE_KINDS and (
            motion.is_parallax(first.get("motion", "")) or first.get("motion") in ("push_fast", "shake"))):
        errs.append("ilk sahne (kanca) güçlü hareketli bir görsel olmalı (parallax_* / push_fast / shake)")

    # final tipi uyumu
    last_seg_g = [sh.get("graphic") for sh in segs[-1]["shots"] if sh["kind"] == "graphic"]
    last = shots[-1]
    need = {"soru_karti": "question_card" in last_seg_g, "ab_final": "question_card" in last_seg_g,
            "hukum": "verdict" in last_seg_g,
            "imza": last.get("graphic") == "end_card",
            "dongu": last["kind"] != "graphic", "kesme": last["kind"] != "graphic"}
    if ending in need and not need[ending]:
        errs.append(f"final '{ending}' ile son bölüm uyuşmuyor ({c['endings'][ending]})")
    if ending != "imza" and "end_card" in g:
        errs.append("end_card yalnızca 'imza' finalinde kullanılır")

    # son yayınlarla karşılaştırma
    rec = recent_scripts(s["id"], R["history_window"])
    mine_tri = trigrams(g)
    for r in rec:
        shared = mine_tri & trigrams(gseq(r))
        if len(shared) > R["max_shared_graphic_trigrams"]:
            errs.append(f"{r['id']} ile aynı grafik dizisi: " + "; ".join("→".join(t) for t in sorted(shared)))
    if R["same_last_chapter_banned"]:
        lc = segs[-1]["chapter"].strip().upper()
        if any(r["segments"][-1]["chapter"].strip().upper() == lc for r in rec):
            errs.append(f"son bölüm etiketi '{segs[-1]['chapter']}' son videolarda zaten kullanıldı")
    if R["ending_differs_from_last"]:
        hist = st["history"]
        prev = hist[:hist.index(mine)] if mine else hist
        # ab_final: kol rastgele atanır (A/B final deneyi, 6.12.2026) → art arda gelebilir
        if prev and prev[-1]["ending"] == ending and ending != "ab_final":
            errs.append(f"final tipi '{ending}' bir önceki videoyla ({prev[-1]['video_id']}) aynı")
    if R["ai_style_must_change"] and rec and s.get("ai_style", "").strip() == rec[0].get("ai_style", "").strip():
        errs.append("ai_style bir önceki videoyla birebir aynı")

    # efekt çeşitliliği
    import sound_design
    sfx = [sh["sfx"] for sh in shots if sh.get("sfx")]
    unknown = sorted({x for x in sfx if x not in sound_design.SFX})
    if unknown:
        errs.append(f"bilinmeyen efekt: {', '.join(unknown)}")
    if len(sfx) >= 4:
        top, k = Counter(sfx).most_common(1)[0]
        if k / len(sfx) > R.get("max_sfx_share", 1):
            errs.append(f"'{top}' efekti kullanımların %{k / len(sfx) * 100:.0f}'i (sınır %{R['max_sfx_share'] * 100:.0f})")

    # YZ prompt kalıpları
    prompts = [sh["prompt"] for sh in shots if sh["kind"] == "ai"] + [s.get("ai_style", "")]
    low = [p.lower() for p in prompts]
    for ph in R["banned_stock_phrases"]:
        n = sum(ph in p for p in low)
        if n:
            errs.append(f"aşınmış kalıp ifade '{ph}' {n} prompt'ta")
    ai_prompts = [p for p in prompts[:-1]]
    if len(ai_prompts) >= 4:
        cnt = Counter(t for p in ai_prompts for t in trigrams(norm_words(p)))
        for t, k in cnt.most_common(3):
            if k / len(ai_prompts) > R["max_prompt_phrase_share"]:
                errs.append(f"'{' '.join(t)}' ifadesi YZ prompt'larının {k}/{len(ai_prompts)}'inde")

    # A/B final deneyi (6.12.2026): kaynak/hipotez/dayanak/soru kuralları + soru_karti çakışması
    import ab_final
    e2, w2 = ab_final.validate(s)
    errs += e2
    warns += w2

    # tempo (tahmini): metin süresi / sahne sayısı
    est = sum(len(seg["text"]) for seg in segs) / CPS
    pace = est / max(len(shots), 1)
    plo, phi = f["pace_s"]
    if not plo - 0.4 <= pace <= phi + 0.4:
        errs.append(f"tempo: sahne başına ~{pace:.1f} sn (format {plo}–{phi}) → sahne sayısını ayarla")
    return errs, warns


def main(project: Path) -> bool:
    errs, warns = lint(project)
    for w in warns:
        print("UYARI:", w)
    for e in errs:
        print("HATA:", e)
    print("ŞABLON DENETİMİ:", "GEÇTİ" if not errs else f"KALDI ({len(errs)} hata)")
    return not errs


if __name__ == "__main__":
    sys.exit(0 if main(Path(sys.argv[1]).resolve()) else 1)
