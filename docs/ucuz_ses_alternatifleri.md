# Klon sese ucuz alternatifler: kısa rapor (13.12.2026)

**Neden bu rapor:** Kullanıcı, kendi klon sesine kıyasla daha akıcı ve robotik olmayan, çok ucuz bir ses istedi.

**Ölçek:**
- Bir video ~700 karakter seslendirme (p001: 693).
- Günde 1 video → ayda ~21.000 karakter. Bu çok küçük bir hacim; çoğu servisin ücretsiz veya en alt paketine sığar.

**Bilgilerin durumu:**
- Fiyatlar 13.12.2026'da web'den toplandı. Bir kısmı üçüncü taraf sitelerden geldi; resmî sayfada teyit edilmeli.
- **Hiçbir servis denenmedi, dinlenmedi.** Hesap açılmadı, para harcanmadı.

## Karşılaştırma

| Seçenek | Türkçe | Aylık maliyet (bizim hacim) | Kendi sesin? | Ticari kullanım | Not |
|---|---|---|---|---|---|
| **Google Cloud TTS, Chirp 3 HD** | ✅ tr-TR resmî listede | **0 $**: ayda 1 M karakter ücretsiz, sonra 30 $/1 M | ❌ hazır sesler | ✅ | Faturalandırma hesabı (kart) şart; ücretsiz sınır aşılırsa otomatik ücret alınır |
| **ElevenLabs Starter** | ✅ (amiral model listesinde) | **6 $/ay** (yıllıkta ~5 $), 30.000 kredi; 1 karakter ≈ 1 kredi → sığar | ✅ Instant Voice Clone dahil | ✅ Starter'dan itibaren (ücretsiz plan ticari değil) | Bir kaynak "ilk ay 1 $, 15.12.2026'ya kadar" diyor (doğrulanmadı) |
| **Azure Speech, Neural HD (Dragon HD Omni)** | ⚠️ çok dilli sesler tr-TR destekliyor; Türkçe kalite doğrulanmadı | ~0,5 $ (HD ~22 $/1 M; ücretsiz kotaya dahil değil) | ❌ | ✅ | Ücretsiz 500 bin karakter yalnızca standart sesler için geçerli. Standart Türkçe sesler (Ahmet/Emel) zaten Edge ile kullandığımız sesler, kazanç yok |
| **OpenAI gpt-4o-mini-tts** | ⚠️ Türkçe resmî olarak doğrulanmadı | ~0,5 $ (~0,015 $/dk; kısa metinde 2 katı raporlanmış) | ❌ | ✅ | Bir model sayfası "deprecated" diyor, durumu belirsiz; aksan riski var |
| MiniMax Audio Starter | ✅ (bir rehbere göre WER %1,5) | 5 $/ay | ✅ klon | ✅ | Az bilinen; veri işleme koşulları incelenmedi |
| Fish Audio Plus | ⚠️ doğrulanmadı | 15 $/ay | ✅ | ✅ (Plus) | UTF-8 bayt başına ücret: ç/ğ/ş/ü daha pahalı |
| Cartesia Pro | ⚠️ doğrulanmadı | 5 $/ay + kullanım | ✅ | ✅ | |

## Öneri

1. **Önce ücretsiz dinleme testi (para yok).** Aynı p001 metnini üç sesle üretip dinle sayfasına koyalım:
   - Google Chirp 3 HD: ücretsiz kotada.
   - ElevenLabs: ücretsiz plan, yalnızca test için (ticari kullanım yok).
   - Şu anki klonun.
2. **Kendi sesin akıcı olsun istiyorsan:** ElevenLabs Starter (6 $/ay), kendi kayıtlarınla Instant Voice Clone. Bilinen en akıcı Türkçe klon yolu bu ve hacmimize rahatça sığıyor.
3. **Kendi sesin şart değilse:** Google Chirp 3 HD. Maliyeti fiilen 0, ama kart bağlı bir Google Cloud hesabı gerekiyor.

## Kullanıcının yapması gerekenler (onaydan sonra)
- **Hesap:** Hesabı kendin açarsın; ödeme bilgisini kendin girersin.
- **API anahtarı:** Anahtarı kendin `.env` dosyasına yazarsın. Ben `.env` dosyasını okumam ve yazdırmam; kod anahtarı yalnızca çalışırken ortamdan alır.
- **Harcama limiti:** Google'da bütçe uyarısı ya da kota sınırı koymanı öneririm (beklenmedik ücrete karşı).

## Kaynaklar
- Google fiyat: https://cloud.google.com/text-to-speech/pricing · Chirp 3 HD dilleri: https://docs.cloud.google.com/text-to-speech/docs/chirp3-hd
- ElevenLabs: https://elevenlabs.io/pricing · https://elevenlabs.io/pricing/api · özet: https://www.cartesia.ai/learn/elevenlabs-pricing , https://alanslui.com/decisions/elevenlabs-pricing/
- Azure: https://learn.microsoft.com/azure/ai-services/speech-service/high-definition-voices · fiyat özeti: https://texttolab.com/blog/azure-text-to-speech-pricing
- OpenAI: https://developers.openai.com/api/docs/models/gpt-4o-mini-tts
- MiniMax / Fish / Cartesia: https://www.toolcolumn.com/learn/low-cost-ai-text-to-speech-api · https://www.activepieces.com/blog/fish-audio-pricing-plans-and-api-costs-2026
