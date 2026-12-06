---
name: research-topic
description: Yeni Türkçe kısa video için konu seçer ve iddiaları en az iki güvenilir kaynakla doğrular. Yeni video konusu, araştırma veya kaynak doğrulama istendiğinde kullan.
---
# Konu araştırması

1. Tekrarı önle: `.venv\Scripts\python.exe scripts/research.py used` ve `scripts/analytics.py report` (varsa en iyi kategorilere ağırlık ver).
2. Aday konu seç (config/content_rules.yaml kategorileri). Kriterler: ilk 3 sn'de kanca, 35–58 sn'de anlatılabilir,
   ≥2 bağımsız güvenilir kaynak (resmî kurum, ansiklopedi, akademik, köklü yayın), Wikimedia'da lisanslı görsel bolluğu,
   Türkçe'de az işlenmiş.
3. WebSearch "standard" ile ara; sayfa okumak gerekirse yalnızca 1–2 birincil kaynağı web-fetch ile oku ve
   sadece gereken iddiaları sor (tam sayfa context'e alınmaz).
4. `scripts/research.py new <id> "<konu>"` → tabloyu doldur: iddia | kaynak 1 | kaynak 2 | durum (✅ / ⚠️ tek kaynak).
4b. HİPOTEZLER (A/B final deneyi, 6.12.2026 — HER konuda doldur; deney kapalıyken de zararsızdır):
   Dosyanın sonuna `## Hipotezler` başlığı ve altında ```yaml bloğu ekle. Kanıtlanmış gerçeklerle doğrulanmamış
   açıklamaları KARIŞTIRMA: kanıtlanmış olanlar `kanitlanmis`, tartışılan açıklamalar `hipotezler` altına.
   ```yaml
   durum: cozulmedi            # cozulmedi | kismen | cozuldu (çözülmüş/kanıtlanmış olayda A/B YAPILMAZ)
   kanitlanmis:
     - "Sinyal 15 Ağustos 1977'de Big Ear teleskobunda 72 sn kaydedildi"
   hipotezler:
     - id: H1
       iddia: "Kuyruklu yıldızın hidrojen bulutu"     # kaynakların söylediğinin sadık özeti; abartı yok
       anahtar: [kuyruklu yıldız, hidrojen]            # senaryoda dayanak cümlesinde geçecek Türkçe terimler
       kaynaklar:                                      # HER kaynak ayrı satır
         - url: https://...
           yayinci: "..."
           destek: dogrudan    # dogrudan (hipotezi kendisi savunuyor/sunuyor) | aktarim (başkasının hipotezini aktarıyor) | karsi
           alinti: "kaynaktaki kısa ifade (≤25 kelime, olduğu gibi)"
           kopya_mi: hayir     # başka bir haberin kopyası / ajans metni yeniden yayını mı → evet ise SAYILMAZ
           dayandigi: ""       # sayfa başka bir HABER METNİNİN yeniden yayını/çevirisi ise (sendikasyon, ajans, "originally
                               # published on ...") o metnin url'si → aynı metin tek kaynak sayılır. Ör. NBC'deki Live Science yazısı.
   ```
   Bağımsızlık kuralı (ab_final.py denetler): aynı alan adı, aynı köke dayanan (aynı `dayandigi`) veya kopya kaynaklar
   TEK kaynak sayılır; alıntısı olmayan veya `karsi` kaynak destek sayılmaz. Her hipotez ≥2 bağımsız kaynak ister ve
   bunlardan en az biri BİRİNCİL olmalı (`dogrudan`: hipotezi öne süren çalışma/kurum); yalnızca haber aktarımları yetmez.
   Hipotezi reddeden önemli görüşleri (ör. keşfi yapan bilim insanının itirazı) `kanitlanmis` değil, senaryoda çekinceyle anlat.
   Alıntıyı gerçekten okuduğun sayfadan al; kaynak hipotezi desteklemiyorsa (sadece anıyorsa) `aktarim` ve çekinceyle yaz,
   reddediyorsa `karsi`. Emin değilsen hipotezi ekleme. Kontrol: `scripts/ab_final.py eligible <id>`.
5. Görsel adaylarını bul: `scripts/fetch_images.py search "<ingilizce sorgu>" 7` (yalnızca `OK` satırları uygun lisanslıdır).
