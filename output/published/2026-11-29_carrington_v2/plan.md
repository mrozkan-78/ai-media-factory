# v2 — Carrington Olayı: Güneş'in Telgrafları Ele Geçirdiği Gün
Durum: **ONAY BEKLİYOR** (render yapılmadı) · Hedef süre: ~80–88 sn · Eski taslak korunuyor (`2026-11-29_carrington/`)

## Konu kararı
Konu korunuyor. Güçlü yanı: tek bir sahnede başlayıp (pilsiz telgraf) bugüne bağlanan gerçek bir neden-sonuç zinciri var:
Güneş patlaması → plazma bulutu → manyetik alan sarsıntısı → tellerde akım → kıvılcım/çöküş → "uzay havası" bilimi → 1989 Quebec karartması → 2012 kıl payı → bugün.
v1'in sorunu konu değil anlatımdı: bağlam yoktu, "neden" anlatılmadı, olaylar sıralandı.

## Senaryo (13 bölüm, ~1.390 karakter)
| # | Yapı | Metin |
|---|---|---|
| 1 | KANCA | Boston'da bir telgraf memuru, pilleri sökülmüş bir makineyle mesaj gönderdi. Teldeki akımı bir güneş fırtınası yaratıyordu. |
| 2 | BAĞLAM | O yıllarda telgraf, dünyanın interneti gibiydi. Şehirleri bağlayan uzun teller, haberleri dakikalar içinde taşıyordu. |
| 3 | BAĞLAM | 1 Eylül 1859. İngiliz astronom Richard Carrington, Güneş lekelerini çizerken iki göz kamaştırıcı ışık gördü. |
| 4 | GELİŞME | Bu, gözlemlenen ilk güneş patlamasıydı. Güneş, milyarlarca ton elektrik yüklü gazı uzaya fırlatmıştı. |
| 5 | GELİŞME | Bu dev bulut, normalde günler süren yolu yaklaşık on yedi saatte aldı ve Dünya'ya çarptı. |
| 6 | GELİŞME | Kutup ışıkları Küba'dan, hatta ekvatora yakın Kolombiya'dan görüldü. |
| 7 | NEDEN | Ama asıl etki görünmezdi: Manyetik alandaki sarsıntı, uzun telgraf tellerinde güçlü akımlar oluşturdu. |
| 8 | SONUÇ | Hatlar çöktü, makinelerden kıvılcımlar çıktı, bazı operatörleri elektrik çarptı. |
| 9 | KANCAYA DÖNÜŞ | Boston ve Portland arasındaki operatörler ise pilleri söküp iki saat boyunca yalnızca bu akımla haberleşti. |
| 10 | ÖNEM | Carrington, Güneş'teki patlamayla bu fırtına arasında bir bağ olabileceğinden şüphelendi. Bugün buna uzay havası diyoruz. |
| 11 | BUGÜNE KÖPRÜ | Tehlike geçmişte kalmadı. 1989'da daha zayıf bir fırtına, Kanada'da Quebec'in elektrik şebekesini doksan saniyede çökertti; altı milyon kişi karanlıkta kaldı. |
| 12 | GERİLİM | 2012'de ise Carrington büyüklüğünde bir fırtına, Dünya'yı yaklaşık bir hafta farkla ıskaladı. |
| 13 | FİNAL | Bugün hayatımız telgraftan çok daha fazlasına bağlı. Sence dünya yeni bir Carrington fırtınasına hazır mı? |

Kaynak eşlemesi: `research/sources/2026-11-29_carrington.md` (+ 1989 Quebec: Wikipedia "March 1989 geomagnetic storm", NOAA NESDIS, Scientific American).

## Sahne planı
Tür: **YZ** = yerel yapay zekâ görseli (temsilî) · **GRAFİK** = Python ile üretilen harita/şema/zaman çizelgesi · **ARŞİV** = lisansı doğrulanmış kamu malı tarihî belge · **NASA** = NASA kamu malı gerçek Güneş görüntüsü/videosu

| # | Plan | Tür | Görsel | Hareket / geçiş | Ses efekti |
|---|---|---|---|---|---|
| 1a | 0–3 sn | YZ | Gece, gaz lambası ışığında telgraf odası; memurun eli Mors anahtarında, sökülmüş pil kabloları masada sarkıyor | hızlı yakınlaşma | Mors tıkırtısı |
| 1b | | YZ | Pencereden kızıl-yeşil gökyüzü, tellerde hafif mavi kıvılcım | yavaş kaydırma | elektrik cızırtısı |
| 2a | | YZ | 1850'ler şehir manzarası, direkler boyunca uzanan telgraf telleri | sağa kaydırma | rüzgâr |
| 2b | | GRAFİK | Harita: ABD doğu kıyısı ve Avrupa telgraf ağı ışıyan çizgilerle çiziliyor | çizgiler animasyonla belirir | — |
| 3a | | GRAFİK | Konum kartı "1 EYLÜL 1859 · REDHILL, İNGİLTERE" | kart kayarak girer | whoosh |
| 3b | | ARŞİV | Carrington'ın gerçek portresi (Maull & Polyblank, kamu malı) | yavaş yakınlaşma | — |
| 3c | | YZ | Gözlemevi içi: teleskop Güneş görüntüsünü bir kâğıda yansıtıyor, el leke çiziyor | yakınlaşma | kalem sesi |
| 3d | | ARŞİV | Carrington'ın 1859 orijinal çizimi; iki parlama noktası (A, B) amber halkayla işaretleniyor | işaretlere zoom | parlama "ping" |
| 4a | | NASA | Gerçek güneş patlaması görüntüsü (SDO) | yavaş yakınlaşma | derin uğultu |
| 4b | | YZ | Güneş'ten kopan dev plazma bulutu, sinematik uzay sahnesi | dışarı kayma | patlama "boom" |
| 5a | | GRAFİK | Şema: Güneş → Dünya, 150 milyon km; "normalde 2–4 gün" çizgisi silinip "≈17 saat" yazılıyor | sayaç animasyonu | tik-tak hızlanır |
| 5b | | YZ | Plazma bulutu Dünya'nın manyetik alanına çarpıyor (alan çizgileri büküyor) | sarsıntı efekti | çarpma |
| 6a | | GRAFİK | Dünya haritası: aurora görülen yerler (Küba, Hawaii, Kolombiya) sırayla parlıyor, ekvator çizgisi vurgulu | nokta nokta zoom | yumuşak "ding" |
| 6b | | YZ | 1859 Karayip kasabası, kıpkırmızı-yeşil gökyüzüne bakan insanlar | yavaş yükselme | kalabalık mırıltısı |
| 7a | | GRAFİK | Neden-sonuç şeması: manyetik alan dalgalanır → uzun tel → indüklenen akım (oklarla) | adım adım belirir | elektrik vınlaması |
| 8a | | YZ | Telgraf makinesinden saçılan kıvılcımlar, tutuşan kâğıt şeridi | hızlı yakınlaşma | kıvılcım çatırtısı |
| 8b | | YZ | Elektrik çarpmasıyla elini geri çeken operatör (yüz net değil, temsilî) | kısa sarsıntı | cızırtı |
| 9a | | GRAFİK | Harita: Boston ↔ Portland hattı, üzerinde "PİL: YOK · SÜRE: ~2 SAAT" etiketi | hat boyunca kayma | Mors tıkırtısı |
| 9b | | YZ | Sökülmüş piller masada, makine çalışmaya devam ediyor | yavaş yakınlaşma | Mors |
| 10a | | YZ | Carrington masasında, not defteri ve manyetometre kayıtları (temsilî, yüz arkadan) | yavaş kaydırma | — |
| 10b | | GRAFİK | Başlık kartı "UZAY HAVASI" + basit tanım ikonu | ölçek "pop" | whoosh |
| 11a | | GRAFİK | Zaman çizelgesi 1859 → 1989; kart "13 MART 1989 · QUEBEC" | çizelge kayar | whoosh |
| 11b | | YZ | Gece şehir ışıklarının blok blok söndüğü kar altında bir Kanada şehri | ışıklar söner (2 kare geçişi) | elektrik "kesilme" sesi |
| 11c | | GRAFİK | Sayaç "90 SANİYE" → "6 MİLYON KİŞİ" | sayı animasyonu | — |
| 12a | | NASA | 2012 CME'sinin gerçek STEREO görüntüsü | yakınlaşma | uğultu |
| 12b | | GRAFİK | Yörünge şeması: Dünya'nın bir hafta önceki konumu — fırtına tam o noktadan geçiyor | yörünge animasyonu | gerilim yükselişi |
| 13a | | YZ | Modern şehir gece; uydular, veri merkezi, elektrik hatları | yavaş geri çekilme | sessizleşme |
| 13b | | GRAFİK | Son kart: soru metni büyük, alt bantta seri imzası | sabit + hafif nefes | tek nota |

Tekrar eden görsel yok. YZ sahnelerinde gerçek kişilerin yüzü üretilmez (Carrington yalnızca gerçek portresiyle); YZ görsellerine küçük "Temsilî görsel" etiketi konur.

## Görsel kimlik (tüm videolarda aynı, logo introsu yok)
- Renk: koyu lacivert `#0B1220` zemin, amber vurgu `#FFB000`, beyaz metin. Tüm görsellere aynı renk tonlaması + hafif film greni + vinyet.
- Yazı: Montserrat ExtraBold (açık lisans, OFL). Altyazı 2–3 kelime, alt-orta güvenli alanda; anahtar kelimeler (tarih, sayı, isim) amber ve hafif büyüyerek vurgulanır.
- Sabit öğeler: sol üstte bölüm etiketi (ör. "1859 · LONDRA"), altta ince ilerleme çubuğu, konum/tarih kartları, 1,5 sn bitiş kartı.
- Geçişler: 6–8 karelik kaydırma/whoosh; sahne başına 2,5–4 sn.

## Ses
- Seslendirme: edge-tts Ahmet (v1 ile aynı); istenirse Emel (kadın) ile karşılaştırma.
- Müzik: Python ile üretilen özgün ambiyans (telif riski sıfır); konuşma sırasında otomatik kısılır (ducking), ses seviyesi -22 LUFS civarı.
- Efektler: Mors tıkırtısı, cızırtı, whoosh, boom — sentezle üretilir, telifsiz.

## Görsel üretim yöntemi
| Seçenek | Durum | Lisans / maliyet | Değerlendirme |
|---|---|---|---|
| **FLUX.1-schnell, yerel (önerilen)** | Kurulmadı | Apache 2.0 (ticari serbest), ücretsiz, sınırsız | RTX 5060 8 GB + 32 GB RAM ile 4-bit modda çalışır; görsel başı tahmini 30–60 sn. İndirme ~35 GB (resmî Black Forest Labs deposu) + CUDA 12.8 için PyTorch (~3 GB). |
| SDXL, yerel (yedek) | Kurulmadı | OpenRAIL++ (ticari serbest), ücretsiz | ~7 GB, daha hızlı ama kalite/komut uyumu FLUX'tan düşük. |
| Canva "generate-image" (oturumda bağlı) | Mevcut | Ücretsiz planda kredi sınırlı | Etkileşimli kullanım için; otomasyona ve 25+ görsele uygun değil. Yedek. |
| Haritalar, şemalar, zaman çizelgesi | Python (Pillow + Natural Earth kamu malı harita verisi) | ücretsiz | Marka renkleriyle tutarlı, tamamen özgün. |

Not: Gerçekçi YZ sahneleri içeren videolarda YouTube'un "değiştirilmiş veya yapay içerik" beyanı işaretlenmelidir.
