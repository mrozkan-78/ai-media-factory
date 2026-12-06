---
name: publish-video
description: Onaylı (output/approved) ve QC'yi geçmiş videoyu Claude in Chrome ile YouTube Shorts ve Instagram Reels'e yükler, linkleri analitiğe kaydeder; ayrıca iki platformdan izlenme/beğeni/yorum istatistiklerini toplar. Yayınlama veya istatistik toplama istendiğinde kullan.
---
# Yayınlama (Claude in Chrome, kullanıcının oturum açık Chrome'u)

Hesaplar: YouTube "Gizemli Videolar by AI" (@gizemlivideolarbyai, kanal UCeBWzxOLn7MrE6Fq9OCRzOw) ·
~~Instagram @gizemlivideolarbyai~~ — **Meta 30.11.2026'da hesabı kapattı (itiraz reddedildi). Instagram adımlarını UYGULAMA, yeni hesap açma; kullanıcı açıkça isteyene kadar yalnızca YouTube.** Takip/beğeni/yorum otomasyonu yok; YouTube uyarı/doğrulama gösterirse dur ve bildir. Kullanıcı yayın kararını otomatik 21:00 yayınına devretti (30.11.2026).

## Ön koşullar (biri eksikse YAYINLAMA, bildir)
- `output/approved/<id>/qc_report.json` → `passed: true`; `upload_9mb.mp4` (<10 MB) ve `paylasim_metinleri.md` var.
- `output/approved/<id>/IPTAL` dosyası YOK (kullanıcı iptali).
- Araçlar: ToolSearch ile tek seferde yükle: tabs_context_mcp, tabs_create_mcp, tabs_close_mcp, navigate, computer, find,
  get_page_text, file_upload, javascript_tool. Yeni sekmede çalış, bitince kapat.

## Kilit (4.12.2026 — çift yükleme ve Chrome çakışmasını önler)
Chrome'u kullanan her iş (yükleme VE istatistik okuma) `chrome` kilidi altında yapılır:
`.venv\Scripts\python.exe scripts\run_lock.py acquire chrome --wait <sn> --task <görev> --info "<iş>"`
- Çıkış 0 → devam. 3 → başka görev Chrome'u kullanıyor: yükleme YAPMA / istatistiği atla; `run_lock.py log chrome "<ne yaptın>"`.
  4 → kilit 6 saatten eski ama sahibi yaşıyor: dokunma, kullanıcıya bildir.
- Yüklemede: kilidi aldıktan SONRA posts tablosu + output/published/'ı YENİDEN kontrol et (bugünün videosu varsa YÜKLEME);
  yükle → doğrula → posts kaydı → klasör taşıma → ancak ondan sonra `run_lock.py release chrome`.
- Hata/yarım kalma dahil her durumda iş bitince `release chrome`. Kilidi zorla bırakma (`--force`) yalnızca kullanıcı isterse.

## YouTube (Studio)
1. `https://studio.youtube.com/channel/UCeBWzxOLn7MrE6Fq9OCRzOw/videos/upload?d=ud` → `find` "file input" → `file_upload` upload_9mb.mp4.
2. Başlık kutusu: ctrl+a, başlığı yaz. Açıklama: alanı tıkla, **ctrl+a + Delete**, tam metni yaz (kanal alt metni dahil);
   hashtag satırı EN SONDA ve sonrasında yeni satır olmasın (öneri açılır penceresi Enter'ı yutar). Kontrol:
   `document.querySelectorAll('#textbox')[1].innerText`.
3. "Gelişmiş ayarları göster" → "Evet, yapay zeka kullanıldı" (doğrula: `[role=radio]` aria-checked) → Etiketler alanına virgüllü etiketler.
   Kitle kanal varsayılanından "çocuklara özel değil" gelir — doğrula.
4. "İleri" ×3 → "Herkese açık" → "Yayınla". Sonra `.../videos/short` sayfasında videonun "Herkese açık" olduğunu ve ID'sini
   (`a[href*="/video/"]`) al → `https://youtube.com/shorts/<ID>`.

## Instagram (web)
1. `https://www.instagram.com/` → "Yeni Gönderi Oluştur" → "Gönderi" → `find` file input → `file_upload`.
2. "Tamam" (Reels bilgi notu) → kırpma simgesi (sol alt) → **Orijinal** (yoksa kare kırpılır!) → İleri → İleri (kapak: ilk kare).
3. Açıklama kutusu: tam metin (hashtag'ler en sonda). **"AI etiketi ekle"** anahtarını aç → "Paylaş".
4. "Reel videon paylaşıldı" görünene kadar bekle (30–60 sn). Link: `instagram.com/gizemlivideolarbyai/reels/` → `a[href*="/reel/"]`.

## Sonrası
- `analytics/performance.db`: posts tablosuna (video_id, platform, url, zaman) ekle; videos.status='published'.
- Klasörü `output/published/`'a taşı (önce `cd` ile proje köküne geç — klasörün içindeyken taşıma kilitlenir).
- Hata olursa: hangi adımda kaldığını yaz, yarım kalan taslağı Studio'da "Gizli" bırak, kullanıcıya bildir. Asla başarı uydurma.

# İstatistik toplama
Her gün, yayınlanmış her video için (posts tablosu) iki platformdan EN SON değerleri oku. Asıl önemli metrik
izleyici tutma: ortalama izlenme süresi ve izlenme yüzdesi — video süresi kararı buna göre verilir.
- YouTube: ÖNCE kanal analiz sayfası (kullanıcının verdiği, 1.12.2026'da çalışan link):
  `https://studio.youtube.com/channel/UCeBWzxOLn7MrE6Fq9OCRzOw/analytics/hub_overview` → genel bakış + "İçerik" sekmesi
  (video bazında izlenme, ortalama izlenme süresi/yüzdesi); oradan videoya tıklayarak video analizine geç.
  Video sayfası doğrudan (`https://studio.youtube.com/video/<ID>/analytics/tab-overview/period-default`) "Maalesef bir hata
  oluştu" verebiliyor (1.12.2026) — o zaman hub üzerinden git.
  Oku: görüntüleme, "Ortalama izlenme süresi" (sn'ye çevir), "Ortalama izlenme yüzdesi" (%), Shorts'ta "Kaydırılarak geçilen"
  / "İzlemeye devam eden" oranı (geçen % → swipe_away_pct), beğeni, yorum, paylaşım. Etiketler değişebilir; anlamca eşleştir.
  Sayfa metni boşsa `get_page_text` yerine `find`/`javascript_tool` (innerText) kullan.
- Instagram: reel sayfası → "Analizleri gör" (veya Profesyonel pano → İçerik) → Oynatma/İzlenme, "Ortalama izlenme süresi",
  beğeni, yorum, paylaşım, kaydetme. Izgara görünümündeki sayı (`/reels/` sayfasında a[href*="/reel/"] innerText) yalnızca izlenmedir.
- Takipçi: YouTube Studio kontrol paneli "Mevcut abone sayısı"; Instagram profil başlığındaki takipçi sayısı →
  `scripts/analytics.py followers <youtube|instagram> <sayı>` (günde bir kez).
- Kaydet: `.venv\Scripts\python.exe scripts/analytics.py stats <id> <youtube|instagram> views=.. likes=.. comments=..
  shares=.. saves=.. avg_view_s=.. view_pct=.. swipe_away_pct=..`
  Okunamayan değeri yazma (boş kalsın) ve raporda "okunamadı" de; asla tahminle doldurma. 2–3 denemede yüklenmeyen sayfayı atla.
- OKUNAMAYAN ≠ 0 (6.12.2026): bir metrik sayfada görünmüyorsa `comments=` gibi BOŞ geç (NULL kaydedilir); "0" yalnızca
  sayfa gerçekten 0 gösteriyorsa yazılır. Studio liste görünümündeki yuvarlanmış sayılar (1,1 B) yerine video analiz
  sayfasındaki tam sayıyı kullan; tam sayı yoksa views'ı boş bırak.
- Herkese açık sayım (A/B final deneyinin ölçüm yöntemi, oturum gerektirmez): `scripts/public_stats.py collect` →
  her video için tam izlenme, beğeni, yorum `public_stats` tablosuna (yorum okunamazsa NULL). Studio `stats`'ın yerine
  geçmez; tutma/kaydırma/paylaşım yalnızca Studio'dan gelir.
- Sonra `scripts/analytics.py insights` → önerilen süre ve kategori sıralaması.
