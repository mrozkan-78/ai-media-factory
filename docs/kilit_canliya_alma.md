# Görev kilidi — canlıya alma taslağı (UYGULANMADI — kullanıcı onayı bekliyor)

Branch: `gelistirme/run-lock` (worktree `.dev_lock/`). Onaydan sonra:
1. `git merge --no-ff gelistirme/run-lock` (master'a).
2. Üç görevin promptuna aşağıdaki ekler yapılır. Zamanlamalar DEĞİŞMEZ (19:00 / 21:00 / ayın son günü 22:30).

Ortak kısaltma: `RL` = `.venv\Scripts\python.exe scripts\run_lock.py` (proje kökünden).
Çıkış kodları: acquire 0 alındı · 3 meşgul · 4 meşgul + 6 sa'ten eski ama sahibi yaşıyor · 2 araç hatası.

## Koordinasyon tablosu
| Görev | Tüm çalışma kilidi | Chrome | Diğer görevi bekler mi? |
|---|---|---|---|
| 19:00 günlük | `uretim` | istatistik: `chrome --wait 600`; yükleme: `chrome --wait 1800` | Hayır. Yalnızca Chrome için sıraya girer |
| 21:00 yedek | `yedek` | yükleme: `chrome --wait 1200` | Hayır. `uretim` kilidine BAKMAZ; üretim sürerken de çalışır |
| Aylık | `aylik` | istatistik: `chrome --wait 300` (alamazsa eldeki veri) | Hayır |

Çift yükleme koruması: yükleme öncesi "bugün yayınlandı mı?" kontrolü, yükleme ve posts kaydı aynı `chrome` kilidi
altında yapılır. Önce kilidi alan yükler, sonra gelen yeniden kontrolde yayınlanmış görür ve yüklemez.

## 1. `gizemli-gunluk-uretim` ekleri
- En başa (ÖNCE KONTROL'den önce) yeni adım:
  "0. KİLİT: `RL acquire uretim --task gizemli-gunluk-uretim --info "0. başlangıç"`.
   - 0 → devam.
   - 3 → bu görevin başka bir kopyası çalışıyor: `RL log uretim "ikinci kopya — hiçbir şey yapmadan çıktı"`, bildirim gönderme, bitir.
   - 4 → `RL status` çıktısını kullanıcıya bildir ("üretim kilidi 6 saatten eski ama sahibi yaşıyor — bugün üretim yapılmadı, kontrol edin"), bitir. Kilidi zorla bırakma, süreç sonlandırma.
   - 2 veya başka hata → kullanıcıya bildir ve bitir (kilitsiz üretim yapma).
   Ana adımlarda `RL note uretim "<adım no ve adı>"` ile çalışma bilgisini güncelle."
- Adım 1 (istatistik) başına: "`RL acquire chrome --wait 600 --task gizemli-gunluk-uretim --info istatistik`; 3/4 ise
  1d yolunu uygula (sebep: Chrome başka görevde) ve `RL log chrome "istatistik atlandı: Chrome kilitli"`. Okuma bitince `RL release chrome`."
- Adım 9 (yayın): "Yüklemeden önce `RL acquire chrome --wait 1800 --task gizemli-gunluk-uretim --info "yükleme <id>"`.
  3/4 ise yükleme YAPMA, video approved'da kalsın, `RL log chrome "yükleme ertelendi: Chrome kilitli"` ve rapora yaz.
  Kilidi alınca posts tablosu + output/published/ YENİDEN kontrol (yayınlanmışsa yükleme). Yükle, doğrula, posts kaydı,
  klasör taşıma; sonra `RL release chrome`."
- En sona yeni adım: "12. BİTİŞ (her durumda: başarı, QC kalması, hata, 01:00 sınırı, ÖNCE KONTROL'de erken çıkış):
  `RL release chrome` (tutuyorsan) ve `RL release uretim`. Kilidi bırakmadan görevi bitirme."

## 2. `gizemli-21-yayin` ekleri
- En başa: "0. KİLİT: `RL acquire yedek --task gizemli-21-yayin`. 3 → `RL log yedek "ikinci kopya — çıktı"`, bitir.
  4 → kullanıcıya bildir, bitir. `uretim` kilidine BAKMA (üretim sürse de bu görev çalışır; yalnızca Chrome için sıraya girer)."
- Adım 4'ten önce: "`RL acquire chrome --wait 1200 --task gizemli-21-yayin --info "yedek yükleme <id>"`.
  3/4 → yükleme YAPMA: `RL log chrome "yedek yükleme yapılmadı: Chrome kilitli (muhtemelen günlük görev yüklüyor)"`, bitir.
  Kilidi alınca 1. adımı YENİDEN uygula (bu arada yayınlanmış olabilir)."
- En sona: "BİTİŞ (her durumda): `RL release chrome` (tutuyorsan), `RL release yedek`."

## 3. `gizemli-aylik-degerlendirme` ekleri
- Kapıdan (0) hemen sonra: "`RL acquire aylik --task gizemli-aylik-degerlendirme`. 3 → `RL log aylik "ikinci kopya — çıktı"`, bitir.
  4 → bildir, bitir."
- Adım 1 (istatistik): "`RL acquire chrome --wait 300 --task gizemli-aylik-degerlendirme --info istatistik`; alamazsan eldeki
  verilerle devam et ve rapora yaz. Okuma bitince `RL release chrome`."
- En sona: "BİTİŞ (her durumda): `RL release chrome` (tutuyorsan), `RL release aylik`."

## Geri dönüş
- Kod: `git revert -m 1 <merge-commit>`.
- Görev promptları: canlıya almadan hemen önce mevcut 3 prompt `backups/2026-12-04_kilit_oncesi/` altına kopyalanır;
  geri dönüşte oradan yüklenir.
- Takılan kilit (sahibi yaşıyor ama görev bitmiş görünüyor) için kullanıcı kararıyla:
  `RL status` → `RL release <ad> --force --reason "<neden>"` (süreç sonlandırılmaz; kilit arşivlenir).
