"""Anlatı formatı (video iskeleti) rotasyonu — kullanıcı kararı, 3.12.2026.

Stil paketi kaplamayı (ses/font/renk) değiştirir; format iskeleti değiştirir (bölüm sayısı, kanca, grafikler, tempo,
bölüm etiketi dili, final tipi). Format SENARYODAN ÖNCE seçilir ve her videoda değişir.

Kullanım:
  python scripts/format_manager.py pick <video_id> [--format <id>] [--ending <tip>]  # bugünün formatı + tarif
  python scripts/format_manager.py show <video_id>                                   # atanmış tarifi yeniden yazdır
  python scripts/format_manager.py report                                            # format performans tablosu
Durum: config/format_state.json
"""
import json
import random
import sys
from datetime import date, datetime

import yaml

import style_manager
from common import ROOT, save_json

CFG_PATH = ROOT / "config" / "formats.yaml"
STATE_PATH = ROOT / "config" / "format_state.json"


def cfg():
    return yaml.safe_load(CFG_PATH.read_text(encoding="utf-8"))


def load_state():
    if STATE_PATH.exists():
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    return {"history": [], "log": []}


def formats(c=None):
    return {f["id"]: f for f in (c or cfg())["formats"]}


def scores(st):
    vs = style_manager.video_scores()
    by = {}
    for h in st["history"]:
        if h["video_id"] in vs:
            by.setdefault(h["format"], []).append(vs[h["video_id"]])
    return {k: (sum(v) / len(v), len(v)) for k, v in by.items()}


def choose(c, st):
    recent = [h["format"] for h in st["history"][-c["no_repeat_last"]:]]
    cand = [i for i in formats(c) if i not in recent] or list(formats(c))
    import strategy  # 4.12.2026: aylık strateji varsa (v≥1) seçim onun format ağırlıklarıyla yapılır
    s, src = strategy.load()
    if s["version"] >= 1:
        w = {i: s["weights"]["formats"].get(i, 1.0) for i in cand}
        pick = strategy.pick_weighted(w)
        return pick, (f"strateji {src} ağırlığı {w[pick]} (adaylar: " +
                      ", ".join(f"{k}={v}" for k, v in sorted(w.items(), key=lambda kv: -kv[1])) + ")")
    used = {h["format"] for h in st["history"]}
    untried = [i for i in cand if i not in used]
    if untried:
        return random.choice(untried), "henüz denenmemiş format (keşif)"
    sc = scores(st)
    judged = [i for i in cand if sc.get(i, (0, 0))[1] >= c["min_videos_to_judge"]]
    if judged and random.random() >= c["explore_rate"]:
        best = max(judged, key=lambda i: sc[i][0])
        return best, f"en yüksek izleyici skoru ({sc[best][0]:.2f}, {sc[best][1]} video)"
    least = min(sc.get(i, (0, 0))[1] for i in cand)
    pick = random.choice([i for i in cand if sc.get(i, (0, 0))[1] == least])  # eşitlikte rastgele
    return pick, "en az veriye sahip format (keşif)"


def recipe(f, ending, c):
    lines = [f"FORMAT: {f['id']} — {f['name']}",
             f"KANCA: {f['hook']}",
             f"BÖLÜM SAYISI: {f['segments'][0]}–{f['segments'][1]}  ·  TEMPO: sahne başına ort. {f['pace_s'][0]}–{f['pace_s'][1]} sn",
             f"BÖLÜM ETİKETLERİ: {f['chapter_style']}",
             f"TERCİH EDİLEN GRAFİKLER: {', '.join(f['prefer_graphics'])}",
             f"KAÇINILACAK GRAFİKLER: {', '.join(f['avoid_graphics'])}",
             f"FİNAL: {ending} — {c['endings'][ending]}",
             "İSKELET:"] + [f"  - {s}" for s in f["skeleton"]]
    lines.append('script.json\'a yaz: "format": "%s", "ending": "%s"  (script_lint bunu denetler)' % (f["id"], ending))
    return "\n".join(lines)


def pick(video_id, forced=None, forced_ending=None):
    c, st = cfg(), load_state()
    fs = formats(c)
    for h in st["history"]:
        if h["video_id"] == video_id and not forced:
            print("(zaten atanmış)")
            print(recipe(fs[h["format"]], h["ending"], c))
            return h
    fid, why = (forced, "elle seçildi") if forced else choose(c, st)
    if fid not in fs:
        raise SystemExit(f"Bilinmeyen format: {fid}")
    last_end = st["history"][-1]["ending"] if st["history"] else None
    ends = [e for e in fs[fid]["endings"] if e != last_end] or fs[fid]["endings"]
    ending = forced_ending or random.choice(ends)
    h = {"video_id": video_id, "format": fid, "ending": ending, "at": datetime.now().isoformat(timespec="seconds")}
    st["history"] = [x for x in st["history"] if x["video_id"] != video_id] + [h]
    st["log"].append(f"{date.today()} {video_id}: {fid}/{ending} — {why}")
    save_json(STATE_PATH, st)
    print(f"Neden: {why}")
    print(recipe(fs[fid], ending, c))
    return h


def report_md():
    c, st = cfg(), load_state()
    sc = scores(st)
    cnt = {}
    for h in st["history"]:
        cnt[h["format"]] = cnt.get(h["format"], 0) + 1
    lines = ["| Format | Video | Ölçülen | Skor |", "|---|---|---|---|"]
    for i, f in list(formats(c).items()) + [("eski_sablon", {"name": "eski sabit şablon (3.12.2026 öncesi)"})]:
        s = sc.get(i)
        lines.append(f"| {i} — {f['name']} | {cnt.get(i, 0)} | {s[1] if s else 0} | {f'{s[0]:.2f}' if s else '—'} |")
    return "\n".join(lines)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "report"
    arg = lambda k: sys.argv[sys.argv.index(k) + 1] if k in sys.argv else None
    if cmd == "pick":
        pick(sys.argv[2], arg("--format"), arg("--ending"))
    elif cmd == "show":
        pick(sys.argv[2])
    else:
        print(report_md())
