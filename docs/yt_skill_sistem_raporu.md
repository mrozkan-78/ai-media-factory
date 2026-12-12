# youtube-agent-skill: sistemin temeli olarak değerlendirme (12.12.2026)

**Kaynak:** https://github.com/Jakeschincariol/youtube-agent-skill
- Tek commit: `a2feb21`, 16.09.2026. 7.12'deki incelemeden beri değişmemiş.
- Lisans: MIT. Yazar: Jake Schincariol.

**İnceleme yöntemi:** Depo ayrı ve güvenilmez kabul edilen bir klasöre indirildi. Hiçbir kodu çalıştırılmadı; bütün dosyalar okundu.

## 1. Depo ne?

Toplam 68 KB:
- 11 `SKILL.md` (yönerge metinleri);
- 6 küçük Python aracı (535 satır, yalnızca standart kütüphane);
- `hooks.json`: 21 kanca formülü;
- `templates/voice.md`: ses profili şablonu;
- plugin/marketplace tanımı.

**Güvenlik:**
- Araçlarda ağ, alt süreç ya da dosya yazma yok.
- API anahtarı, hesap bağlantısı ya da ücretli servis yok.

**Asıl nitelik: kamerada konuşan bir insan içerik üreticisinin yazı asistanı.** README bunu açıkça söylüyor: "These skills write. You upload."
- Her skill şu soruyla biter: "ship it, or change it?". Yani son kararı bir insan verir.
- Video, görsel, ses, montaj üretmez; yükleme yapmaz; istatistik toplamaz.
- Varsayımı uzun video + ondan kesilen Shorts. Haftada 3 yükleme öneriyor.
- Ses profili kişinin kendi konuşma kayıtlarından çıkarılıyor.

## 2. Bizim kanal ne?

Yüzü olmayan, tamamen otomatik, **her gün** 45–90 sn Türkçe Shorts üreten bir hat:

araştırma (her iddia ≥2 kaynak) → senaryo → SDXL görseller → TTS anlatıcı → grafik/montaj → 23 maddelik QC → otomatik YouTube yükleme → istatistik → aylık strateji

## 3. Skill skill eşleştirme

Sütunlar: Skill · Ne yapar · Bizim hatta karşılığı · Doğrudan kullanılabilir mi?

| Skill | Ne yapar | Bizdeki karşılığı | Doğrudan kullanılabilir mi? |
|---|---|---|---|
| **yt-script** | 21 formülden 5 kanca, `hookscore.py` ile puan, `[ON SCREEN]` işaretli senaryo | `write-script` (script.json v2, sahne planı, format rotasyonu, kaynak şartı) | **Hayır, uyarlanmalı.** Puanlayıcı İngilizce regex; yazar da "hit/ıskayı neredeyse ayırmıyor" diyor. Kanca 15 sn (bizde 1–3 sn kuralı). Süre hesabı 150 kelime/dk (Türkçe TTS farklı). Kaynak doğrulama şartı yok. |
| **yt-package** | Başlık + kapak birlikte lint (`title.py`: 40/60 kr, tekrar, BÜYÜK harf) | Yalnızca uzunluk + yasaklı ifade | **Uyarlanarak evet.** Türkçe sürümü `.dev_yt` dalında hazır (`package_lint.py`). |
| **yt-retention** | Studio tutma CSV'si → kanca kaybı, uçurumlar, kayma | Yok (yalnızca ortalama izlenme yüzdesi) | **Uyarlanarak evet.** Orijinal Türkçe CSV'de hatalı ("45,3" → 453); düzeltilmiş sürüm dalda hazır (`retention.py`). CSV indirme senin iznini gerektirir. |
| **yt-viral** | Videoları kendi kanalının medyanına oranla sıralar | Elle rakip analizi | **Uyarlanarak evet** (`outliers.py` dalda). Veri toplama için `yt-dlp` öneriyor; kurulu değil, kurmak ayrı karar. |
| **yt-audit** | Kanal denetimi, sonunda TEK düzeltme | Haftalık/aylık raporlar | **İlke olarak evet.** Haftalık rapora "tek düzeltme" bölümü olarak eklenebilir. |
| **yt-seo** | Açıklama, az ve anlamlı etiket, "kazanılacak 3 arama" testi | `metadata.txt` | **Kısmen.** Shorts'ta etkisi düşük; sorgu testi ucuz bir ek. |
| **yt-comment** | Yorumları 4 gruba ayırıp cevap **taslağı** yazar | Yok | **Yalnızca taslak olarak.** Kural gereği yorum otomasyonu yok: cevabı sen gönderirsin. |
| **yt-plan** | Haftalık plan: 1 ana + 1 ucuz + 3 Shorts | Günlük otomasyon + aylık strateji | **Hayır.** Haftada 3 yükleme ve uzun video varsayımı günlük Shorts hattıyla çelişiyor. |
| **yt-shorts** | Uzun videodan Shorts adayı seçer | Uzun video yok | **Hayır** (uygulanamaz). |
| **yt-edit** | Konuşma kaydından ölü an/dolgu/tekrar kesim listesi | TTS'te dolgu ve tekrar olmaz; sessizlik QC'de denetleniyor | **Hayır.** |
| **yt-chapters** | Bölüm zaman damgaları | Shorts'ta bölüm yok | **Hayır.** |

**Özet:**
- 4 skill bizim için gerçek değer taşıyor: package, retention, viral, script ilkeleri.
- 3 skill kısmen işe yarar: audit, seo, comment taslağı.
- 4 skill bu kanal biçimine uygulanamaz: plan, shorts, edit, chapters.

## 4. "Bütün sistem bu skiller üzerinde çalışsın" ne demek? Kritik bulgu

Depo bir üretim hattı değil. Şunları **hiç içermiyor**:

| Gerekli adım | Depoda var mı? | Bugün bizde |
|---|---|---|
| Konu seçimi + ≥2 kaynakla doğrulama | Yok (yalnızca "sayı uydurma") | `research-topic` |
| Görsel üretimi (SDXL), arşiv görseli + lisans | Yok | `generate_images.py`, arşiv modülü |
| Seslendirme (Edge/Piper anlatıcı) | Yok ("sen okursun" varsayımı) | `narrator.py` |
| Montaj, grafik, altyazı, müzik, 2.5D | Yok | `render_v2.py`, `motion.py` |
| Kalite kontrol (23 madde) | Yok | `quality_check` |
| YouTube'a yükleme | **Bilerek yok** | `publish-video` (Chrome) |
| İstatistik toplama, analitik DB | Yok | `analytics.py` |
| Format/stil rotasyonu, aylık strateji, görev kilidi | Yok | ilgili scriptler |

**Sonuç:** Depo **olduğu gibi** kurulup sistem yalnızca ondan çalıştırılırsa kanal video üretemez ve yayınlayamaz. Günlük otomasyon durur; sen her gün senaryoyu alıp videoyu elle yapmak ve yüklemek zorunda kalırsın.

**Ayrıca çelişen noktalar:**
- "ship it, or change it?" kapısı, yayın onayı beklenmez kuralınla çelişir.
- Haftada 3 yükleme, günlük yayınla çelişir.
- 15 sn kanca, 1–3 sn kuralıyla çelişir.
- `voice.md` kişisel kamera konuşmasına göre tasarlanmış; bizde TTS anlatıcı var.
- `voice.md` global `~/.claude/youtube/` klasörüne yazılıyor; proje dışında kalır.

## 5. Mimari seçenekleri

**A) Skill'ler yönetim katmanı, mevcut motor araç olarak altında (önerim).**
- Sistemin komut yüzeyi ve iş akışı bu 11 skill'in yapısına göre yeniden düzenlenir: `yt-script`, `yt-package`, `yt-retention`, `yt-viral`, `yt-audit`, `yt-seo`, `yt-comment` (yalnızca taslak).
- Hepsi Türkçeye ve Shorts'a uyarlanır.
- Uyarlanması mümkün olmayan 4 skill alınmaz ya da Shorts karşılığına dönüştürülür. Örneğin `yt-plan`, haftalık değil aylık stratejiyle bağlanır.
- Üretim ve yayın adımları (görsel, ses, montaj, QC, yükleme) eksik olduğu için aynı tarzda yeni skill'ler olarak eklenir: `yt-research`, `yt-produce`, `yt-publish`, `yt-stats`.
- "ship it?" kapısının yerini QC alır.
- Sonuç: tek bir, tutarlı skill seti; otomasyon korunur.

**B) Depoyu olduğu gibi kurmak (plugin/marketplace).**
- Kurulumu en kolay seçenek.
- Ama üretim ve yayın yok; İngilizce araçlar Türkçede yanlış sonuç verir.
- Mevcut skill'lerle ikinci bir paralel sistem oluşur: iki senaryo skill'i, iki kanca sistemi.
- Global kurulumda diğer projeleri de etkiler.

**C) Depoyu kurup mevcut sistemi aynen yanında tutmak.**
- Değişiklik çok az olur.
- Ama "sistemi tamamen değiştiriyoruz" hedefini karşılamaz ve çakışma riski taşır.

## 6. Elimizde hazır olanlar

`gelistirme/yt-skill-entegrasyon` dalı (`.dev_yt`, `1851140`), master'a birleştirilmedi:
- 3 aracın Türkçe uyarlaması: `package_lint.py`, `retention.py`, `outliers.py`.
- Bunların skill'leri.
- MIT lisans ve atıf dosyaları.
- Testler: 66 test, birleştirme öncesi doğrulamayla 142/142.

Bu dal A seçeneğinin ilk adımı olarak kullanılabilir.

## 7. Senin karar vermen gerekenler

1. Mimari: A, B ya da C.
2. Kalıcı kurallar yeni sistemde de geçerli mi?
   - Günlük yayın, onaysız yayın;
   - 45–90 sn süre, 1–3 sn kanca;
   - ≥2 kaynak şartı;
   - YZ beyanı;
   - ücretli servis yok.

   Depo bu kuralların çoğunu bilmiyor; A seçeneğinde hepsi korunur.
3. `yt-dlp` kurulsun mu? `yt-viral` veri toplamak için gerekiyor; açık kaynak, ücretsiz.
4. Tutma CSV'sini Studio'dan indirmeye izin var mı? `yt-retention` için gerekiyor.
5. Bekleyen iki dal ne olacak? `strateji-testleri` ve `yt-skill-entegrasyon`: yeni sisteme taşınsın mı, kapatılsın mı?

Sistemde henüz hiçbir şey değiştirilmedi. Tam yedek: `C:\Users\Bayram\AI-Media-Factory_yedekler\2026-12-12_sistem_tam_yedek`
