---
name: yt-audit
description: Claude kanalının haftalık denetimi: performans tablosu, kanal medyanına göre öne çıkan/geride kalan videolar, tutma analizi ve TEK düzeltme önerisi. Pazar günleri ya da haftalık rapor istendiğinde kullan.
---
# yt-audit — haftalık denetim (tek düzeltme)

Çalışma klasörü: `kanal/`.

1. Önce yt-stats ile ölçümleri güncelle (okunamayan = boş).
2. `python tools/stats.py report` → tablo. Ölçülmüş video < 5 ise: "YETERSİZ VERİ" de, öneri yapma.
3. `python tools/stats.py outliers-input > analytics/biz.json` → `python tools/outliers.py analytics/biz.json --shorts`
   → kanal medyanının 2× üstü/altı videolar. Ortak özelliklerine bak: konu türü (resmî repo / changelog / topluluk),
   kanca tipi, kart dizisi (videos.card_seq), süre, CTA kelimesi.
4. Tutma CSV'si izinle indirildiyse `tools/retention.py` → kanca kaybı (ilk 3 sn), uçurum anları ↔ hangi vuruş/kart.
5. Rapor (Türkçe, kısa): ne oldu (sayılarla) → neden (kanıtla; kanıt yoksa "bilinmiyor") → **TEK düzeltme**
   (bir sonraki haftaya uygulanacak tek değişiklik, ölçülebilir) → geçen haftanın düzeltmesi tuttu mu?
   `analytics/audit_<tarih>.md` + kullanıcıya bildirim.
Yasak: veri yokken trend uydurmak; birden fazla eşzamanlı değişiklik (etkisi ölçülemez).
Not: "tek düzeltme" ilkesi ve outliers/retention araçları youtube-agent-skill (MIT, © 2026 Jake Schincariol)
yt-audit/yt-viral/yt-retention'dan uyarlandı.
