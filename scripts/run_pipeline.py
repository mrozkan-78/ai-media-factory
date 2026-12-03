"""Tek komutla üretim: ses -> görseller -> montaj -> kalite kontrol -> yayın metni.

Kullanım: python scripts/run_pipeline.py output/drafts/<id>
Model çağrısı YOK. Senaryo (script.json) ve kaynak dosyası önceden hazır olmalı.
"""
import json
import sys
from pathlib import Path

import fetch_images
import generate_script
import generate_voice
import quality_check
import render
from common import get_logger, load_script

log = get_logger("pipeline")


def write_metadata(project: Path) -> None:
    s = load_script(project)
    credits = json.loads((project / "credits.json").read_text(encoding="utf-8"))
    lines = [s["title"], "", s["description"], "", "Görseller (Wikimedia Commons):"]
    lines += [f"- {c['title'].removeprefix('File:')} — {c['artist'] or 'bilinmiyor'} — {c['license']} — {c['page']}"
              for c in credits]
    (project / "metadata.txt").write_text("\n".join(lines), encoding="utf-8")


def main(project: Path, legacy: bool = False) -> int:
    v2 = load_script(project).get("version") == 2
    problems = [] if v2 else generate_script.validate(project)
    if problems:
        log.error("Senaryo geçersiz: %s", problems)
        return 1
    if v2 and "format" not in load_script(project) and not legacy:
        # 4.12.2026: tekrar denetimi zorunlu — "format" alanı unutulursa denetim atlanamaz.
        # Eski (format öncesi) bir videoyu bilerek yeniden üretmek için: run_pipeline.py <proje> --legacy
        log.error("script.json'da 'format' yok → şablon denetimi atlanamaz. Önce format_manager.py pick <id>; "
                  "eski video yeniden üretimi ise --legacy")
        return 1
    if v2 and not legacy:
        import script_lint  # şablon/tekrar denetimi: kalırsa senaryo düzeltilmeden üretim yok
        if not script_lint.main(project):
            log.error("Şablon denetimi kaldı — senaryoyu düzeltip yeniden çalıştır")
            return 1
    if v2:
        import style_manager
        style_manager.assign(project)  # stil rotasyonu: atanmışsa korunur (yeniden render'da format değişmez)
    generate_voice.main(project)
    fetch_images.download(project)
    if v2:
        # YZ görselleri ayrı adım: scripts/generate_images.py (GPU, uzun sürer); eksikse yer tutucu + QC kalır
        import render_v2
        render_v2.main(project)
    else:
        render.main(project)
    write_metadata(project)
    ok = quality_check.main(project)
    if ok and v2:
        import upload_copy
        upload_copy.make(project)  # tarayıcı yüklemesi için <10 MB kopya
    log.info("SONUÇ: %s", "taslak hazır" if ok else "QC KALDI — yayınlama yok")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]).resolve(), legacy="--legacy" in sys.argv))
