# Üçüncü taraf bileşenler (kanal/)

| Bileşen | Sürüm | Lisans | Kullanım |
|---|---|---|---|
| HyperFrames (heygen-com/hyperframes) | 0.10.36 | Apache-2.0 | HTML kompozisyon → MP4 render (yerel; telemetri kapalı: HYPERFRAMES_NO_TELEMETRY=1, DO_NOT_TRACK=1) |
| Playwright | 1.66.0 | Apache-2.0 | Kartlar için gerçek web sayfası ekran görüntüsü (kurulu Chrome, geçici profil) |
| GSAP (`vendor/gsap.min.js`) | 3.15.1 | GSAP Standard "no charge" License (https://gsap.com/standard-license) — OSI açık kaynak değil, ticari kullanım dahil ücretsiz | Zaman çizelgesi animasyonları (HyperFrames'in varsayılanı) |
| Montserrat | — | SIL OFL 1.1 (`vendor/fonts/OFL.txt`) | Başlık/altyazı fontu |
| JetBrains Mono | — | SIL OFL 1.1 (`vendor/fonts/OFL_jetbrainsmono.txt`) | Kod/terminal fontu |
| edge-tts (geçici anlatıcı) | 7.4.1 | LGPL-3.0 (kütüphane); ses Microsoft çevrimiçi hizmeti | Yalnızca prototip; B aşamasında kullanıcının sesiyle değişecek |
| Chatterbox Multilingual V3 (resemble-ai/chatterbox @ab55923, model ResembleAI/chatterbox) | 0.1.7 | MIT (kod + model kartı); depo arşivlenmiş, güncelleme yok | Kullanıcının sesiyle Türkçe seslendirme (`tools/voice_clone.py`). Ayrı venv `C:\Users\Bayram\kanal_ses` (OneDrive/git dışı): torch 2.11+cu128, `--no-deps` (torch==2.6 sabiti RTX 5060/sm_120'de çalışmaz); spacy-pkuseg kaldırıldı (Çince, gereksiz indirme yapıyordu). Her çıktıda duyulmaz PerTh filigranı. |
| pyworld (JeremyCCHsu/Python-Wrapper-for-World-Vocoder) + WORLD (M. Morise) | 0.3.5 | MIT + BSD türü (değiştirilmiş BSD) | `tools/prosody.py`: neşeli tonlama (perde salınımı genişletme, hafif tizleştirme, tempo) |
