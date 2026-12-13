---
name: yt-stats
description: Claude kanalı videolarının YouTube Studio istatistiklerini (izlenme, ortalama izleme %, kaydırma, abone) Chrome ile okuyup analytics/kanal.db'ye yazar. İstatistik toplama istendiğinde kullan.
---
# yt-stats — istatistik toplama

Çalışma klasörü: `kanal/`. Chrome işi → `chrome` kilidi (yt-publish'teki gibi).

1. `python tools/stats.py report` → kayıtlı videolar ve son ölçüm tarihleri.
2. Her video (yayından ≥24 sa sonra; ilk 7 gün her gün, sonra haftada bir): Studio →
   `studio.youtube.com/video/<ID>/analytics/tab-overview` ve `.../tab-engagement`:
   izlenme (tam sayı; yuvarlanmış "1,2 B" yerine detay sayfası), beğeni, yorum, ortalama izleme yüzdesi ve süresi,
   "kaydırarak geçmedi" oranı (Shorts akışı), abone kazancı.
3. `python tools/stats.py add <ID> --views N --likes N --comments N --avg-pct X --avg-sec X --swipe-away X --subs N`
   Okunamayan değeri **verme** (NULL kalır); tahminle doldurma. Raporda "okunamadı" yaz.
4. Tutma eğrisi CSV'si (Studio "Dışa aktar") indirilecekse önce kullanıcı izni gerekir (dosya indirme);
   izin varsa: `python tools/retention.py <csv> projects/<id>`.
