# AI-Media-Factory

Türkçe kısa video (YouTube Shorts; Instagram 30.11.2026'dan beri devre dışı) üretim hattı — kanal "Gizemli Videolar by AI" (@gizemlivideolarbyai).
Windows 11, Python venv: `.venv\Scripts\python.exe`. Amaç: düzenli, kaliteli üretimle büyümek.

## Günlük otomasyon (kullanıcının açık talimatları, 30.11.2026; zaman planı 3.12.2026)
- `gizemli-gunluk-uretim` (~19:00): 19:00–19:10 YouTube istatistikleri (Chrome bağlı değilse bildirim + 10 dk deneme;
  veri okunmadan üretime geçilmez, okunamazsa raporda açıkça uyarı) → 19:10'dan itibaren `analytics.py insights` → konu →
  senaryo → üretim → QC → rapor → `output/approved/<id>` → **hazır olunca (~20:00) YouTube'a kendisi yükler** → `output/published/`.
  01:00'den sonra üretim yok; o günün videosu varsa üretmez.
- `gizemli-21-yayin` (~21:00): YEDEK — bugünün videosu yayınlanmamışsa approved'daki QC'li videoyu YouTube'a yükler; yayınlanmışsa hiçbir şey yapmaz.
- FORMAT ROTASYONU (3.12.2026, kullanıcı kararı): ses/font/renk/altyazı/geçiş/renk tonu/müzik her videoda değil,
  `rotate_every` (3) videoda bir değişir; seçim ve emeklilik izleyici verisine göre, iyi paketten otomatik varyant türetilir.
  `scripts/style_manager.py` (assign/review/report/next), paketler `config/styles.yaml`, durum `config/style_state.json`.
  ANLATICI (4.12.2026, kullanıcı kararı): ses = `config/narrators.yaml` profili — Edge Ahmet (birincil), Piper dfki
  (ikinci; kullanıcı dinleme testiyle onayladı), Edge Emel (yedek). Seçim deterministik, kural + gerekçe (`scripts/narrator.py`),
  fallback zinciri; `narrator.json` + analitik `narrator*` sütunları. Freya/EMA/Gemini ve diğer sesler KULLANILMAZ.
  Stil paketindeki `voice` alanı artık seslendirmeyi belirlemez. Geri alma: narrators.yaml `enabled: false`.
  Fontlar yalnızca OFL. Marka kimliği (kanal adı, YZ etiketi) sabit.
- ANLATI FORMATI (3.12.2026, kullanıcı kararı — tekdüze şablonu kaldırmak için): iskelet her videoda değişir.
  Senaryodan ÖNCE `scripts/format_manager.py pick <id>` (6 format, `config/formats.yaml`, durum `config/format_state.json`);
  `scripts/script_lint.py` son 3 yayınla aynı grafik dizisini, aynı finali/kapanış etiketini, kalıp YZ prompt'larını,
  hareket yığılmasını reddeder (run_pipeline çalıştırır). 2.5D paralaks: `scripts/motion.py` (yerel Depth-Anything V2, ücretsiz).
  Ücretli medya (fal/Runway) KULLANILMAZ — kullanıcı kredi/plan kararı verene kadar.
- Chrome'da iki Google hesabı var: Studio "Bayram Özkan" kanalında açılırsa youtube.com hesap menüsü → "Hesap değiştir" →
  "Gizemli Videolar by AI" (UCeBWzxOLn7MrE6Fq9OCRzOw). Video analizi: `studio.youtube.com/video/<ID>/analytics/hub_engagement`.
- **Yayın için kullanıcı onayı beklenmez** (kullanıcı kararı). Senaryo onayı da beklenmez. Onayın yerini kalite kuralları,
  QC (23 madde) ve veri analizi alır. QC'den geçmeyen / yarım video asla yayınlanmaz. Kullanıcı yalnızca yayını kontrol eder.
- Pazar günleri: `analytics.py weekly` + yorumlu haftalık rapor → kullanıcıya bildirim.
- AYLIK STRATEJİ (4.12.2026): her ayın SON GÜNÜ (Şubat dahil; görev 28–31'de tetiklenir, `strategy.py is-last-day`
  kapısı) `scripts/strategy.py monthly` → hüküm (TUTTU/TUTMADI/YETERSİZ VERİ; kapalı/verisiz platform başarısızlık sayılmaz;
  <15 ölçülmüş video = YETERSİZ VERİ → strateji DEĞİŞMEZ) + kararlara göre tablolar + yeni sürüm `config/strategy.yaml`
  (arşiv `config/strategy_history/vNNN_<dönem>.yaml`, `log.jsonl`). Geri alma: `strategy.py rollback [--to N]`.
  Günlük üretim stratejiyi okur: `format_manager.py pick` (format ağırlıkları), `strategy.py category` (kategori),
  `analytics.py insights` (süre aralığı). Bozuk strateji dosyasında son geçerli arşive, o da yoksa varsayılana düşer.
  TUTMAZSA ayrıca: kullanıcının viral örnekleri + o ayın viral içerikleri analiz edilir, konsept planı kullanıcıya sunulur.
- GÖREV KİLİDİ (4.12.2026): `scripts/run_lock.py` (acquire/release/status/note/log/run). Kilitler: `uretim`, `yedek`, `aylik`
  (aynı görevin ikinci kopyası çalışmaz) ve `chrome` (Chrome kullanan her iş; yükleme öncesi "yayınlandı mı" kontrolü bu kilit
  altında → çift yükleme yok). Yedek görev üretimi BEKLEMEZ; yalnızca Chrome için sıraya girer. Sahip = oturum süreci
  (CLAUDE_PID); sahibi ölmüş kilit sahipsizdir ve alınabilir; sahibi yaşayan kilit asla otomatik silinmez/süreç sonlandırılmaz
  (6 sa'ten eskiyse bildirilir). Görevler bitişte (hata dahil) kilitlerini bırakır. Günlük: `logs/locks.log`.
- Elle istek gelirse aynı akış bu oturumda da uygulanır. Yayınlanan: `output/published/`; veriler `analytics/performance.db`.

## Instagram (1.12.2026)
- @gizemlivideolarbyai Instagram hesabı Meta tarafından 30.11.2026'da kalıcı kapatıldı (topluluk standartları; itiraz reddedildi).
  Instagram yayını/istatistiği DEVRE DIŞI; yeni hesap açılmaz. Yalnızca YouTube. Takip/beğeni/yorum otomasyonu yapılmaz.

## Kesin kurallar (kullanıcının en baştaki talimatları — UNUTMA)
- Süre: en az 45 sn, en fazla 90 sn; hedef süre her gün `analytics.py insights` önerisinden (izleyici tutma verisine göre).
- Hikâye yapısı: kanca (1-3 sn) → bağlam (ne/nerede/ne zaman/neden önemli) → gelişme (neden-sonuç) → final (çıkarım/soru).
- Uydurma bilgi yok; her iddia ≥2 bağımsız kaynak; tek kaynaklı/kanıtlanmamış iddia "iddiaya göre/kanıtlanamadı" diye sunulur.
  Abartılı/yanıltıcı başlık yok. Gerçek olmayanı gerçekmiş gibi sunma yok.
- Görseller: sahne sahne plan; YZ sahneleri + grafik/harita/şema + lisansı doğrulanmış arşiv. Aynı görsel tekrar edilmez.
  Gerçek kişilerin yüzü YZ ile üretilmez. YZ sahnelerinde "TEMSİLÎ GÖRSEL · YZ"; platformlarda YZ beyanı her zaman açık.
- Lisans: PD/CC0/CC BY/CC BY-SA (NC/ND yok); atıf `credits.json` + `metadata.txt`. YZ: SDXL (OpenRAIL++).
- Ücretli servis/abonelik/API kullanıcı onayı olmadan YOK. Şifre girme, CAPTCHA çözme yok. `.env` okunmaz/yazdırılmaz.
- Başarısızlık gizlenmez; okunamayan metrik tahminle doldurulmaz; test edilmeyen şey "çalışıyor" denmez.
- Ayarlar: `config/settings.yaml`, `config/content_rules.yaml`. Varsayılan ("klasik") marka: lacivert `#0B1220`, amber `#FFB000`, Montserrat; diğer paketler `config/styles.yaml`.

## Akış ve araçlar
1. Konu + kaynak → skill `research-topic` → `research/sources/<id>.md`
2. Senaryo + sahne planı → skill `write-script` → `output/drafts/<id>/script.json` (version 2)
3. Üretim → skill `produce-video`: `generate_images.py` (SDXL, GPU) → `run_pipeline.py` (ses, arşiv, montaj, QC, <10 MB kopya)
4. Yayın + istatistik → skill `publish-video`

## Verimlilik
- Deterministik işler Python'da; model yalnızca konu, kaynak, senaryo, sahne planı, görsel seçimi ve rapor yorumu için.
- Çıktıları kısalt (`| tail`, `grep`). Görsel kontrol: tek kontak sayfası (ffmpeg `tile` / Pillow), küçük boyutta.
- Render önbellekli (`render/clipNN_*`); grafik kodu değişirse `render_v2.py <proje> --gfx`. Klasör taşımadan önce proje köküne `cd`.

## Claude kanalı (ikinci kanal, 13.12.2026 — kullanıcı kararı)
- Türkçe Shorts: Claude özellikleri, skill'ler, MCP, açık kaynak araçlar. Kanal adı henüz yok (`kanal/config/kanal.yaml`
  `channel.name` yer tutucu) → adı ve YouTube kanal kimliği (`publish.youtube_channel_id`) girilmeden final üretim/yayın YOK.
- Her şey `kanal/` altında; kurallar tek dosyada `kanal/config/kanal.yaml`. Akış skill'i `yt-gunluk`:
  yt-trend → yt-verify → yt-script → yt-package → yt-seo → yt-produce `--final` → yt-publish; ayrıca yt-stats, yt-audit.
  Üretim: `kanal/tools/produce.py projects/<id> [--final]` (lint → ses → HyperFrames → -14 LUFS → QC; QC'siz yayın yok).
- Anlatıcı: ElevenLabs "Ugur Kocaoglu" (N2FBE4YTmkEcLbmsoKSy), eleven_v4, sesin ORİJİNAL ayarları (hız dahil; voice_settings
  gönderilmez), API anahtarı `.env` ELEVENLABS_API_KEY (Starter plan; ~700 kredi/video, ses önbellekli). Kullanıcının
  kendi ses klonu İPTAL. Avatar D-1 (`C:/Users/Bayram/AI-Media-Factory_kisisel/avatar_katman`, git dışı).
- Resmî olmayan kanal: "Anthropic ile bağlantısı yoktur", Anthropic logosu kanal logosu olmaz; YZ beyanı her zaman açık.
  Her bilgi birincil kaynak (resmî doküman/README/LICENSE) ya da ≥2 bağımsız kaynak; denenmeyen komut "çalışıyor" denmez.
- Chrome ve `scripts/run_lock.py chrome` kilidi Gizemli kanalla ORTAK. youtube-agent-skill (MIT) atfı `kanal/third_party/`.
- Instagram: hesap + DM aracı kullanıcıda; açılana kadar yalnız YouTube. Gizemli kanalın 3 zamanlanmış görevi KAPALI (kullanıcı kararı).
