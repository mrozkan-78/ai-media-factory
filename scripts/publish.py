"""Yayınlama — HENÜZ AKTİF DEĞİL.

Kurallar:
- Yalnızca output/approved/ içindeki (kullanıcının onayladığı) ve qc_report.json'u 'passed' olan videolar yüklenir.
- YouTube: YouTube Data API v3 (OAuth 2.0, kanal sahibinin yetkisi). Doğrulanmamış (unverified) API projelerinden
  yüklenen videolar Google tarafından 'private' kilitlenir; herkese açık yayın için uygulama denetimi gerekir.
- Instagram: Instagram Graph API (Business/Creator hesabı + bağlı Facebook Sayfası + Meta Developer uygulaması,
  instagram_content_publish izni). Video herkese açık bir URL'den çekilir (yerel dosya doğrudan gönderilemez).
Kimlik bilgileri hazır olana kadar bu betik hiçbir şey yüklemez.
"""
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

from common import ROOT

load_dotenv(ROOT / ".env")


def preflight(project: Path) -> list:
    p = []
    if project.parent.name != "approved":
        p.append("video output/approved/ altında değil (kullanıcı onayı yok)")
    qc = project / "qc_report.json"
    if not qc.exists() or not json.loads(qc.read_text(encoding="utf-8")).get("passed"):
        p.append("kalite kontrol geçilmemiş")
    if not (ROOT / os.getenv("YOUTUBE_CLIENT_SECRET_FILE", "config/youtube_client_secret.json")).exists():
        p.append("YouTube OAuth istemci dosyası yok")
    if not os.getenv("IG_ACCESS_TOKEN"):
        p.append("Instagram erişim anahtarı yok")
    return p


if __name__ == "__main__":
    probs = preflight(Path(sys.argv[1]).resolve())
    print("Yayın hazır değil:\n- " + "\n- ".join(probs) if probs else "Ön kontrol geçti — yükleme modülü henüz yazılmadı.")
    sys.exit(1)
