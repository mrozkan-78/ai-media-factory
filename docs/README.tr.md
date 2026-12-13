# AI-Media-Factory

Türkçe, kaynaklı ve özgün kısa videolar (YouTube Shorts / Instagram Reels) üreten yarı otomatik hat.
Durum (29.11.2026): **MVP çalışıyor** — senaryodan QC'si geçmiş MP4 taslağa tek komut. Yayınlama henüz bağlı değil.

## Kurulum (yapıldı)
| Bileşen | Sürüm / not |
|---|---|
| Python | 3.12.10, proje ortamı `.venv` |
| Git | 2.56.1 |
| FFmpeg | 9.1 full build (libass, zoompan, loudnorm var) |
| Python paketleri | `requirements.txt` (edge-tts, piper-tts, Pillow, PyYAML, requests, python-dotenv) |
| Piper Türkçe ses | `assets/voices/tr_TR-dfki-medium.onnx` (resmî depoda tek Türkçe ses) |

Yeniden kurmak için: `python -m venv .venv` → `.venv\Scripts\python.exe -m pip install -r requirements.txt`

## Kullanım
```powershell
.venv\Scripts\python.exe scripts/generate_script.py new 2026-11-30_konu "Konu" bilim_vucut   # iskelet
.venv\Scripts\python.exe scripts/generate_script.py check output/drafts/2026-11-30_konu      # kural kontrolü
.venv\Scripts\python.exe scripts/run_pipeline.py output/drafts/2026-11-30_konu               # üret + QC
```
Taslak klasörü: `<id>.mp4`, `metadata.txt` (başlık, açıklama, görsel atıfları), `qc_report.json`, `script.json`.

## v2 üretim (30.11.2026'dan itibaren standart)
1. Senaryo + sahne planı (`plan.md`, `script.json` version 2) → **kullanıcı onayı**.
2. `scripts/generate_images.py <proje> --seeds 2` — yerel SDXL (RTX 5060, ~21 sn/görsel). En iyi varyant `"pick"` ile seçilir.
3. `scripts/run_pipeline.py <proje>` — ses, arşiv görselleri, `graphics.py` animasyonları, `sound_design.py` müzik/efekt,
   `render_v2.py` montaj (geçişler, bölüm etiketi, YZ etiketi, ilerleme çubuğu, vurgulu altyazı), 23 maddelik QC.
- FLUX.1-schnell'e geçmek için: Hugging Face hesabı + model sayfasında lisans onayı + `.env` → `HF_TOKEN` (siz girersiniz).
- Modeller `models/` altında (git dışı, ~6,5 GB).

## Mimari
| Dosya | Görev | Model gerekir mi |
|---|---|---|
| `research.py` | kaynak şablonu, işlenmiş konular | Konu bulma/doğrulama: **evet** (Claude) |
| `generate_script.py` | iskelet + kural/süre doğrulama | Metin yazımı: **evet** (Claude) |
| `generate_voice.py` | cümle cümle TTS, kelime zamanları, sessizlik kırpma | hayır |
| `fetch_images.py` | Wikimedia Commons arama/indirme, lisans filtresi, atıf | hayır |
| `render.py` | 9:16 kompozisyon, Ken Burns, karaoke altyazı, loudnorm | hayır |
| `quality_check.py` | 19 otomatik kontrol (çözünürlük, fps, ses, sessizlik, siyah/donmuş kare, altyazı=senaryo, lisans, süre) | hayır |
| `analytics.py` | SQLite performans DB + kategori raporu | hayır |
| `publish.py` | yayın ön kontrolü (yükleme henüz yok) | hayır |

## Seslendirme değerlendirmesi
- **edge-tts (tr-TR-AhmetNeural)** — ilk videoda kullanıldı. Doğal, kelime zamanlaması veriyor. Ücretsiz ama Microsoft'un
  resmî olmayan uç noktasını kullanır: hizmet her an değişebilir ve ticari kullanım koşulları net değildir.
- **Piper dfki** — tamamen yerel ve açık; ancak belirgin şekilde robotik. Yedek motor (`settings.yaml voice.engine: piper`).
- Gelir elde etmeye başlanınca önerilen: resmî lisanslı TTS (Azure Speech ücretsiz katmanı ayda 0,5M karakter;
  ya da ElevenLabs ücretli) — **onayınız olmadan kurulmaz.**

## Yayınlama kurulumu (sizin adımlarınız)
**YouTube Data API v3**
1. console.cloud.google.com → yeni proje → "YouTube Data API v3"ü etkinleştir.
2. OAuth onay ekranı (External, test kullanıcısı = kendi hesabınız) → OAuth istemci kimliği (Desktop app) → JSON'u
   `config/youtube_client_secret.json` olarak kaydedin.
3. Not: Denetlenmemiş API projeleriyle yüklenen videolar **private** kilitlenir. Herkese açık yayın için Google'ın
   API denetimine başvurmak gerekir (ücretsiz, birkaç hafta sürebilir). Kota: günlük 10.000 birim, bir yükleme ≈ 1.600.

**Instagram Graph API**
1. Instagram hesabını Professional (Creator veya Business) yapın ve bir Facebook Sayfasına bağlayın.
2. developers.facebook.com → uygulama oluştur → Instagram ürünü → `instagram_content_publish` izni.
3. Graph API videoyu **herkese açık bir URL'den** çeker; yerel MP4 için geçici barındırma gerekir (ör. bulut depolama).
4. Uzun ömürlü erişim anahtarını `.env` → `IG_ACCESS_TOKEN` olarak siz girin.

## Günlük otomasyon ve maliyet
- Ses → render → QC adımları tamamen yerel ve ücretsiz; Windows Görev Zamanlayıcısı ile çalıştırılabilir.
  Bilgisayar kapalıyken/uykudayken çalışmaz.
- **Konu araştırma ve senaryo yazımı yapay zekâ gerektirir.** Seçenekler:
  1. Claude Code / Claude Desktop içinde elle başlatmak ("bugünün videosunu üret") — aboneliğinizin kullanım
     limitlerinden düşer, ek fatura yok. Önerilen başlangıç.
  2. Claude Desktop "scheduled tasks" — bilgisayar açıkken zamanlanmış çalışır, yine abonelik limitlerinden düşer.
  3. Anthropic API ile tam otomatik — **abonelikten ayrı, kullanım başına ücretli.** Video başına birkaç bin token
     (Sonnet ile tahminen birkaç sent). Onayınız olmadan kurulmaz.

## Claude Code hook'larını etkinleştirme (sizin yapmanız gerekir)
`.claude/hooks/guard.py` hazır ve test edildi (`.env`'yi git'e ekleme/okuma girişimini engeller; Python sözdizimi ve
`script.json` kurallarını her düzenlemeden sonra modelsiz kontrol eder). Claude'un kendi yapılandırmasını değiştirmesi
güvenlik gereği engellendiğinden, bunu `.claude/settings.json` dosyasına **siz** ekleyin:
```json
{
  "permissions": { "deny": ["Read(./.env)", "Read(./.env.*)", "Edit(./.env)"] },
  "hooks": {
    "PreToolUse":  [{ "matcher": "Bash|PowerShell", "hooks": [{ "type": "command", "command": "\"$CLAUDE_PROJECT_DIR/.venv/Scripts/python.exe\" \"$CLAUDE_PROJECT_DIR/.claude/hooks/guard.py\"" }] }],
    "PostToolUse": [{ "matcher": "Write|Edit",      "hooks": [{ "type": "command", "command": "\"$CLAUDE_PROJECT_DIR/.venv/Scripts/python.exe\" \"$CLAUDE_PROJECT_DIR/.claude/hooks/guard.py\"" }] }]
  }
}
```

## Bilinen sınırlar / sonraki adımlar
- Arka plan müziği yok (lisansı net, ücretsiz müzik kütüphanesi seçilmeli: ör. YouTube Audio Library, elle indirilir).
- Görseller Wikimedia ile sınırlı; Pexels/Pixabay anahtarı girilirse video klip desteği eklenebilir.
- Yazım denetimi yok; altyazı = senaryo birebir kontrol ediliyor, senaryo yazımını Claude gözden geçiriyor.
