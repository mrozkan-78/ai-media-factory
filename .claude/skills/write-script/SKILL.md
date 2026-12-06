---
name: write-script
description: Doğrulanmış kaynaklardan 45-90 saniyelik (hedef süre izleyici verisinden) hikâye odaklı Türkçe senaryo ve sahne sahne script.json (version 2) hazırlar. Senaryo yazma/düzeltme istendiğinde kullan.
---
# Senaryo + sahne planı

Günlük otomasyonda senaryo onayı beklenmez (kullanıcı kararı); kalite kuralları, şablon denetimi ve QC onayın yerini alır.

## 0. FORMAT (önce bu — 3.12.2026)
`scripts/format_manager.py pick <video_id>` → bugünün anlatı formatı + final tipi + iskelet (config/formats.yaml).
Format her videoda değişir; iskeleti, bölüm etiketlerinin dilini, tercih/kaçınılacak grafikleri ve tempoyu O BELİRLER.
ESKİ VİDEOLARI ŞABLON OLARAK KOPYALAMA (output/published/* yalnızca JSON alan adlarına bakmak için açılabilir).
script.json'a `"format": "<id>", "ending": "<tip>"` yaz. Yazınca `scripts/script_lint.py <proje>` → GEÇTİ olana kadar düzelt
(run_pipeline da çalıştırır; kalırsa üretim başlamaz).

Format seçimi aylık stratejinin format ağırlıklarını kullanır (`scripts/strategy.py show`); konu kategorisi için
`scripts/strategy.py category` önerisini esas al (dünkü kategori hariç, ağırlıklı).

## Süre
Önce `scripts/analytics.py insights` → "ÖNERİLEN SÜRE" (aylık strateji varsa onun aralığına sıkıştırılmış). Sınırlar: en az 45, en fazla 90 sn.
~16 karakter/sn: 45 sn ≈ 720 kr (güvenli alt sınır için ≥800 kr), 65 sn ≈ 1.040 kr, 90 sn ≈ 1.440 kr.
Ses üretildikten sonra süre hedefin ±8 sn dışındaysa metni kısalt/uzat.

## Yapı (değişmez kural, formatın içinde uygulanır)
KANCA (1-3 sn, formatın kanca tipi) → BAĞLAM (ne, nerede, ne zaman, neden önemli) → GELİŞME (neden-sonuç)
→ FİNAL (formatın final tipi: dongu | kesme | hukum | imza | ab_final). soru_karti A/B deneyi süresince KAPALI;
  question_card yalnızca ab_final'de.

## A/B final (yalnızca pick "A/B FİNAL DENEYİ: kol=ab" dediğinde — 6.12.2026)
- `"ending": "ab_final"` ve `"ab": {"question": "...?", "options": [{"key": "A", "hypothesis": "H1", "label": "..."},
  {"key": "B", "hypothesis": "H2", "label": "..."}]}`. Seçenekler YALNIZCA research Hipotezler'deki geçerli hipotezler
  (pick listeler); etiket ≤60 kr, hipotezin sadık kısa adı. Kanıtlanmış gerçeği seçenek yapma.
- Final ÖNCESİ anlatımda her hipotez için en az bir dayanak cümlesi: anahtar terimi içerir ve çekinceli
  ("2017'de bir ekip ... öne sürdü", "bir görüşe göre ... olabilir"). Kanıtlanmış bilgiyi kesin dille, hipotezi çekinceyle anlat.
- Son bölümde TEK `question_card` {question, a, b, hint}: metinler `ab` ile birebir aynı. Doğal, nötr soru
  ("Sence sinyal nereden geldi?"); "abone ol / beğen / kesin / şok / kaçırma" yok. Son bölüm ≤260 karakter (video uzamaz;
  süre yine insights hedefi).
- kol=kontrol ise: formatın normal finali; `ab` alanı ve question_card YOK. Kontrol videosunu A/B'ye benzetme.
- Açılış, altyazı, stil, anlatıcı ve süre deney yüzünden DEĞİŞTİRİLMEZ (tek değişken: final).
- Kısa, konuşma dilinde cümleler; sayıları TTS'nin okuyacağı biçimde yaz.
- Yalnızca kaynak tablosunda ✅ iddialar; ⚠️ olanlar "iddiaya göre / kanıtlanamadı" ile.
- İzleyici tutma düşükse (insights: ort. izlenme % < 50): kancayı daha somut yap, bağlamı kısalt, ilk 10 sn'de soruyu kur.
- "SENCE?" / "BUGÜNE BAKIŞ" gibi her videoda aynı kapanış etiketi yok (denetim son 3 videoyla karşılaştırır).

## script.json v2
`segments[]` = `text`, `chapter` (bölüm etiketi — formatın dilinde), `emph` (vurgu kelimeleri, noktalama dahil), `shots[]`:
- `{kind: ai, id, prompt (≤40 kelime, CLIP 77 token), motion, sfx, style?: space, pick?}`
- `{kind: graphic, graphic: <ad>, spec, w, sfx}`
- `{kind: archive|nasa, title: "File:...", motion}`

Grafikler: stat_cards, timeline2, verdict, versus, location_card (bounds), cause_chain, image_marks, framed_image, end_card,
**clue_card** {n, label, text, note}, **year_stamp** {year, place, note}, **question_card** {question, a, b, hint},
**quote_card** {quote, source, tag} (yalnızca kaynakta geçen gerçek alıntı; çeviri ise "çeviri" notu).

Hareket (motion): klasik zoom_in, zoom_out, push_fast, pan_left, pan_right, rise, shake ·
**2.5D paralaks** parallax_in, parallax_out, parallax_left, parallax_right, parallax_rise, parallax_orbit
(derinliği olan sahnelerde: ön planda nesne/ağaç/kişi silüeti olan YZ görselleri, fotoğraflar; harita/şema/belge taramasında KULLANMA).
Kurallar: ilk sahne güçlü hareketli görsel; en az 2 paralaks; tek hareket tipi görsel sahnelerin ≤%40'ı.
sfx (sound_design.SFX): whoosh, riser, impact, boom, sub_drop, note, ping, reveal, tick, wind, hum, crackle, morse, pencil,
power_down, typewriter (quote_card), glitch, heartbeat, paper. Her video/kullanımda otomatik farklı varyant sentezlenir;
yine de tek efekt kullanımların ≤%35'i (denetim). Efekti anlama göre seç: ipucu/sonuç → reveal, belge → paper/typewriter,
gerilim → heartbeat, sahne kırılması → glitch/sub_drop.

## Görsel dil
- `ai_style` her videoda yeniden yazılır (önceki videonunkiyle aynı olamaz); stil paketinin atmosferine uy.
- Aşınmış kalıplar yasak: "dust in the air", "single beam of light". Aynı 3 kelimelik ifade prompt'ların yarısından fazlasında olmaz.
- Kamera dilini çeşitlendir: geniş plan / yakın detay / kuş bakışı / alçak açı / siluet / makro.
- Durağan sahne ≤4,5 sn (grafik ≤7 sn); tempo formatın `pace_s` aralığında. Görsel tekrarı yok; gerçek kişi yüzü YZ ile üretilmez.
