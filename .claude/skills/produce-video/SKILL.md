---
name: produce-video
description: script.json'dan YZ görselleri, seslendirme, grafik, müzik/efekt, montaj ve kalite kontrolle MP4 taslak üretir; QC hatalarını giderir. Video render/üretim/yeniden oluşturma istendiğinde kullan.
---
# Video üretimi (v2)

```
.venv\Scripts\python.exe scripts/generate_images.py output/drafts/<id> --seeds 2   # ~21 sn/görsel, RTX 5060
.venv\Scripts\python.exe scripts/run_pipeline.py output/drafts/<id> 2>&1 | Select-Object -Last 6
```
- STİL (3.12.2026): format her `rotate_every` (3) videoda bir değişir. `run_pipeline` stili otomatik atar
  (`scripts/style_manager.py assign`, `style.json` + script.json `"style"`); atanmışsa korur. Paketler `config/styles.yaml`,
  durum/geçmiş `config/style_state.json`. Elle: `style_manager.py assign <proje> --style <id>` / `next <id>` / `report`.
  YZ görsel prompt'larını paletle uyumlu yaz (ör. arşiv: sepya, kırmızı dosya: yüksek kontrast) ama gerçek kişi yüzü yok.
  Grafik klip önbelleği stil adını içerir; stil değişirse grafikler yeniden üretilir.
- FORMAT + ŞABLON DENETİMİ (3.12.2026): `run_pipeline` önce `scripts/script_lint.py` çalıştırır (script.json'da "format"
  varsa); KALDI ise üretim başlamaz → hataları senaryoda düzelt (grafik dizisi, final, paralaks, prompt kalıpları, tempo).
- 2.5D PARALAKS: `parallax_*` hareketleri yerel derinlik modeliyle (models/depth-anything-v2-small, Apache-2.0, GPU) üretilir;
  derinlik `render/depth_*.npy` önbelleğinde. Model/GPU hatasında sahne otomatik zoompan'a düşer (log'da "paralaks başarısız").
  Kontak sayfasında ön plan kenarlarında yırtılma/bükülme varsa o sahnenin hareketini klasik harekete çevir.
- ANLATICI (4.12.2026): ses `config/narrators.yaml` profilinden (ahmet/piper/emel) kural + gerekçeyle seçilir, ilk üretimde
  `narrator.json`'a dondurulur. Gör: `scripts/narrator.py explain <proje>`; elle: script.json `"narrator": "ahmet|piper|emel"`.
  Piper ~%10–15 daha uzun okur → süre kontrolünü ses üretildikten sonra yap. Özet: `analytics.py narrators`.
- Müzik her videoda id'den türetilen tohumla değişir (akor sırası, tempo ±%8).
  Efektler de her video ve her kullanımda farklı parametrelerle sentezlenir (`audio/sfx/`; kütüphane `assets/sfx` değişmez).
- YZ varyantlarını tek kontak sayfasında incele (küçük boyut); en iyisini script.json'da `"pick": 1` ile seç.
  Hatalı/anakronik görseli sil ve prompt'u düzeltip yeniden üret.
- Çıktılar: `<id>.mp4`, `shots.json`, `subs.ass`, `audio/mix.wav`, `credits.json`, `ai/manifest.json`, `metadata.txt`, `qc_report.json`.
- Kare kontrolü: `ffmpeg -i <mp4> -vf "select='not(mod(n\,240))',scale=216:384,tile=10x1" -frames:v 1 -fps_mode vfr <scratchpad>/sheet.jpg`

QC kalırsa `qc_report.json`:
- `yer_tutucu_yok` / `yz_kayitlari` → generate_images eksik sahneleri üret.
- `sure_aralikta` → metni kısalt/uzat. `uzun_sessizlik_yok` → cümle bölünmesi. `altyazi_senaryo_eslesmesi` → TTS'nin farklı okuduğu kelime.
- `sahne_sureleri` → `w` ağırlıklarını değiştir veya sahne ekle. `gorsel_tekrari_yok` → tekrar eden kaynağı değiştir.
Başarıdan sonra: `scripts/analytics.py add output/drafts/<id>`.
