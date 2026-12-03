"""Anlatıcı (seslendirme) profili seçimi — kullanıcı kararı 4.12.2026.

Profiller: config/narrators.yaml (ahmet = birincil, piper = ikincil, emel = yedek). Seçim RASTGELE DEĞİL:
  1) script.json "narrator" alanı (elle seçim)  2) ilk eşleşen kural (kategori / anlatım formatı)
  3) çeşitlilik: tercih edilen profil son `max_streak` videonun hepsinde kullanıldıysa listedeki sıradaki profil.
Gerekçe: <proje>/narrator.json (+ timeline.json, config/narrator_state.json, analytics videos.narrator*).
Proje için seçim bir kez yapılır ve dondurulur (yeniden render'da ses değişmez).

    python scripts/narrator.py explain <proje>     # neyin seçileceğini gösterir, hiçbir şey yazmaz
    python scripts/narrator.py report              # geçmiş + profil kullanım dağılımı
"""
import json
import sys
from datetime import date, datetime
from pathlib import Path

import yaml

from common import ROOT, load_script, save_json

CFG_PATH = ROOT / "config" / "narrators.yaml"
STATE_PATH = ROOT / "config" / "narrator_state.json"


def cfg() -> dict:
    return yaml.safe_load(CFG_PATH.read_text(encoding="utf-8"))


def enabled() -> bool:
    try:
        return bool(cfg().get("enabled"))
    except FileNotFoundError:
        return False


def load_state() -> dict:
    if STATE_PATH.exists():
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    return {"history": [], "log": []}


def save_state(st: dict) -> None:
    tmp = STATE_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(STATE_PATH)


def _match(when: dict, script: dict) -> bool:
    for key in ("category", "format"):
        allowed = (when or {}).get(key)
        if allowed and script.get(key) not in allowed:
            return False
    return True


def streak(history: list, profile: str, exclude_id=None) -> int:
    n = 0
    for h in reversed([h for h in history if h["video_id"] != exclude_id]):
        if h["profile"] != profile:
            break
        n += 1
    return n


def decide(script: dict, c: dict = None, st: dict = None) -> dict:
    """Saf karar fonksiyonu (dosya yazmaz)."""
    c = c or cfg()
    st = st or load_state()
    profiles = c["profiles"]
    manual = script.get("narrator")
    if manual:
        if manual not in profiles:
            raise SystemExit(f"script.json 'narrator' bilinmeyen profil: {manual} (geçerli: {', '.join(profiles)})")
        return {"profile": manual, "rule": "elle", "reason": "senaryoda elle seçildi (script.json narrator)"}
    rule = next((r for r in c["rules"] if _match(r.get("when"), script)), None)
    if rule is None:
        prefer, rid, why = [next(iter(profiles))], "yok", "eşleşen kural yok → ilk profil"
    else:
        prefer = [p for p in rule["prefer"] if p in profiles]
        rid = rule["id"]
        why = f"kural '{rid}': {rule.get('neden', '')} (kategori={script.get('category')}, format={script.get('format')})"
    pick = prefer[0]
    ms = int(c.get("max_streak", 0) or 0)
    if ms and len(prefer) > 1:
        n = streak(st["history"], pick, exclude_id=script.get("id"))
        if n >= ms:
            alt = next((p for p in prefer[1:] if streak(st["history"], p, exclude_id=script.get("id")) < ms), None)
            if alt:
                why += f" | çeşitlilik: '{pick}' son {n} videoda üst üste kullanıldı → '{alt}'"
                pick = alt
    return {"profile": pick, "rule": rid, "reason": why}


def chain(profile: str, c: dict = None) -> list:
    c = c or cfg()
    out = [profile] + [p for p in c.get("fallback", {}).get(profile, []) if p != profile]
    return [p for i, p in enumerate(out) if p in c["profiles"] and p not in out[:i]]


def select(project: Path) -> dict:
    """Projenin anlatıcı kaydı: dondurulmuşsa onu, yoksa yeni karar (narrator.json'a henüz yazılmaz)."""
    nj = project / "narrator.json"
    if nj.exists():
        rec = json.loads(nj.read_text(encoding="utf-8"))
        rec["frozen"] = True
        return rec
    d = decide(load_script(project))
    d["frozen"] = False
    return d


def record(project: Path, decision: dict, used: str, failures: list) -> dict:
    """Sonucu projeye ve durum dosyasına yazar. used = gerçekten seslendiren profil (fallback sonrası)."""
    c = cfg()
    p = c["profiles"][used]
    script = load_script(project)
    rec = {
        "profile": used,
        "name": p["name"],
        "role": p["role"],
        "engine": p["engine"],
        "params": {k: v for k, v in p.items() if k not in ("name", "role", "engine")},
        "selected": decision.get("selected", decision["profile"]),
        "rule": decision["rule"],
        "reason": decision["reason"],
        "fallback_used": used != decision.get("selected", decision["profile"]),
        "failures": failures,
        "at": datetime.now().isoformat(timespec="seconds"),
    }
    save_json(project / "narrator.json", rec)
    if not decision.get("frozen"):
        st = load_state()
        st["history"] = [h for h in st["history"] if h["video_id"] != script["id"]] + [
            {"video_id": script["id"], "profile": used, "selected": rec["selected"], "rule": rec["rule"], "at": rec["at"]}]
        st["log"].append(f"{date.today()} {script['id']}: {used} — {rec['reason']}"
                         + (f" | FALLBACK: {rec['selected']} başarısız" if rec["fallback_used"] else ""))
        save_state(st)
    return rec


def report() -> str:
    st, c = load_state(), cfg()
    cnt = {k: sum(1 for h in st["history"] if h["profile"] == k) for k in c["profiles"]}
    fb = sum(1 for h in st["history"] if h["profile"] != h.get("selected", h["profile"]))
    lines = ["Anlatıcı kullanımı: " + ", ".join(f"{k}={v}" for k, v in cnt.items()) + f" | fallback: {fb}"]
    lines += st["log"][-10:]
    return "\n".join(lines)


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "explain":
        prj = Path(sys.argv[2]).resolve()
        s = select(prj)
        print(json.dumps({**s, "zincir": chain(s.get("selected", s["profile"]))}, ensure_ascii=False, indent=1))
    elif len(sys.argv) >= 2 and sys.argv[1] == "report":
        print(report())
    else:
        print(__doc__)
