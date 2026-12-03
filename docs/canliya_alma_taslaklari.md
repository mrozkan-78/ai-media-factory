# Canlıya alma taslakları (UYGULANMADI — kullanıcı onayı bekliyor)

Branch: `gelistirme/strateji-sistemi`. Onaydan sonra sırayla:
1. `git merge gelistirme/strateji-sistemi` (master'a).
2. Aylık görev: zamanlama + prompt aşağıdaki gibi değiştirilir.
3. Günlük görev promptuna aşağıdaki iki ek yapılır.

## 1. `gizemli-aylik-degerlendirme`
- Zamanlama: `30 22 30 * *` → **`30 22 28-31 * *`** (Şubat'ta 30 olmadığı için eski hâli Şubat'ı atlıyordu).
  Görev 28–31 günlerinin her birinde tetiklenir; ilk adımdaki kapı yalnızca ayın son gününde devam ettirir
  (2026–2030 arası 60 ayın her birinde tam 1 kez — test edildi).
- Açıklama: "Her ayın son günü 22:30: aylık hüküm, kararlara göre performans, sürümlü strateji güncellemesi."

### Yeni prompt
```
Sen "Gizemli Videolar by AI" (YouTube @gizemlivideolarbyai) kanalının strateji sorumlususun.
Proje: C:\Users\Bayram\OneDrive\Desktop\AI-Media-Factory (Python: .venv\Scripts\python.exe). Önce CLAUDE.md'yi oku;
kurallara harfiyen uy (doğruluk, kaynak, ücretli servis yok, başarısızlık gizlenmez, okunamayan veri tahminle doldurulmaz).
Instagram 30.11.2026'dan beri kapalı: Instagram verisi ARANMAZ, eksikliği başarısızlık sayılmaz. Kullanıcıyla Türkçe konuş.

0. KAPI: `scripts/strategy.py is-last-day` → çıkış kodu 0 değilse (bugün ayın son günü değil) HİÇBİR ŞEY YAPMADAN bitir.
1. Güncel veri: publish-video skill'i "İstatistik toplama" ile YouTube son değerlerini topla. Chrome bağlı değilse
   eldeki verilerle devam et ve raporun en üstüne "Güncel veri okunamadı, <tarih saat> verisi kullanıldı" yaz.
2. `scripts/strategy.py monthly` → reports/monthly/<tarih>.md + .json:
   hüküm (TUTTU / TUTMADI / YETERSİZ VERİ), ölçüt tablosu, kararlara göre tablolar (format, final, stil, kategori,
   süre, görsel yaklaşım), önceki strateji ile karşılaştırma, strateji değişiklik tablosu.
   - YETERSİZ VERİ → strateji DEĞİŞMEZ (script zaten değiştirmez). Konsept revizyonu YAPILMAZ.
   - Script hata verirse strateji dosyasına elle yazma; hatayı rapora ve bildirime koy.
3. Raporun sonuna kısa yorum: en iyi/en kötü 3 video ve olası nedenleri, tabloların söyledikleri.
   Yalnızca ≥3 videolu gruplardan genelleme yap; küçük gruplar "veri az" diye işaretlenir.
4. TUTMADI ise (YETERSİZ VERİ'de değil):
   a. research/trends/ altındaki kullanıcı örneklerini incele; WebSearch ile bu ayın Türkçe/global viral
      bilgi-gizem-tarih-bilim Shorts içeriklerini araştır → research/trends/<tarih>.md (kaynaklı; kopya değil özgün uyarlama).
   b. reports/monthly/<tarih>_konsept.md: gelecek ay konsept ÖNERİSİ. Bu öneri config dosyalarına UYGULANMAZ;
      kullanıcıya sunulur (kalite/doğruluk kuralları değişmez).
   c. Kullanıcı viral örnek göndermediyse bildirimde iste.
5. Yeni strateji sürümü hatalı görünürse (ör. tek bir grup aşırı ağırlık aldı ve veri az) `scripts/strategy.py rollback`
   ile önceki sürüme dön ve bunu raporla.
6. Bildirim: "Aylık değerlendirme: <TUTTU/TUTMADI/YETERSİZ VERİ> (<geçen>/<ölçülen> ölçüt, <n> ölçülmüş video).
   Strateji: <değişmedi | vN (önceki vM)>. Rapor: reports/monthly/<tarih>.md"
```

## 2. `gizemli-gunluk-uretim` prompt eklemeleri
- Adım 2 (ANALİZ) sonuna:
  "`scripts/strategy.py show` → aktif strateji sürümü; `scripts/strategy.py category` → bugünün önerilen kategorisi.
  Konuyu bu kategoriden seç (uygun doğrulanabilir konu yoksa başka kategori seç ve rapora nedenini yaz).
  insights'taki süre zaten strateji aralığına sıkıştırılmıştır."
- Adım 8 (RAPOR) içine: "STRATEJİ (sürüm + kaynak; format seçim gerekçesi pick çıktısındaki 'Neden' satırı)".

## Geri dönüş planı
- Kod: merge commit geri alınır (`git revert -m 1 <merge-commit>`); merge öncesi master = `d48897c`.
- Strateji: `scripts/strategy.py rollback [--to N]`; dosya silinirse sistem varsayılana (tüm ağırlıklar 1.0) düşer.
- Görevler: eski promptlar `backups/2026-12-04_tam_yedek/zamanlanmis_gorevler/`.
