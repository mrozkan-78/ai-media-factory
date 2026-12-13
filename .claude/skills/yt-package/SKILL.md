---
name: yt-package
description: Claude kanalı videosu için başlık + kapak paketini (package.json, cover.png) hazırlar ve Türkçe paket denetiminden geçirir. Senaryodan sonra, yayından önce kullan.
---
# yt-package — başlık + kapak

Çalışma klasörü: `kanal/`.

1. `projects/<id>/package.json`: `{"title", "cover_text", "cover_accent", "cover_chip"}`
   - Başlık ≤60 kr (ilk ~40 kr konuyu taşımalı), somut (araç adı, sayı), abartısız; `#shorts` yazma (açıklamada).
   - Kapak metni ≤4 kelime, başlığı tekrar etmez, tamamlar. `cover_accent`: kobalt vurgulanacak tek kelime.
   - `cover_chip`: repo adı ya da özellik adı (mono yazı).
2. `python tools/package_lint.py projects/<id>` → HATA = düzelt. Kanca–başlık uyumu uyarılarını değerlendir
   (kanca başlığı teyit etmeli ama aynen tekrarlamamalı).
3. `python tools/cover.py projects/<id>` → `cover/cover.png` + `cover_kucuk.jpg`. Küçük önizlemeye bak: metin
   telefonda okunuyor mu? Okunmuyorsa kelimeyi kısalt.
Kapak dili kanalın kendisinindir (kâğıt zemin, kobalt, Montserrat, D-1 avatar); başka hesapların kapak stili kopyalanmaz.
Not: `package_lint.py` youtube-agent-skill (MIT, © 2026 Jake Schincariol) title.py/hookscore.py'den Türkçeye uyarlandı.
