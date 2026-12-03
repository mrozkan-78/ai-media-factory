# Anlatıcı profilleri — canlıya alma (UYGULANDI 4.12.2026 02:25, kullanıcı onayıyla; master fast-forward)

Branch: `gelistirme/anlatici-profilleri` (worktree `.dev_voice`). Yedek: `backups/tts_yedek_20261204/` (SHA256 listeli)
ve git etiketi `yedek/tts-anlatici-oncesi` (= dbc423e). Zamanlanmış görevler DEĞİŞTİRİLMEZ (gerek yok: görevler
`run_pipeline.py`'yi çağırır, imza aynı).

## Değişen / eklenen dosyalar
| Dosya | Değişiklik |
|---|---|
| `config/narrators.yaml` (yeni) | 3 profil (ahmet/piper/emel), kurallar, fallback zinciri, `retries`, `max_streak`, `enabled` anahtarı |
| `scripts/narrator.py` (yeni) | deterministik seçim + gerekçe, dondurma, durum (`config/narrator_state.json`, ilk çalıştırmada oluşur), `explain` / `report` |
| `scripts/generate_voice.py` | profil + cümle başına yeniden deneme + videonun tamamı için fallback; Piper kelime zamanları konuşulan aralığa; `enabled: false` → birebir eski davranış |
| `scripts/analytics.py` | `videos` tablosuna `narrator, narrator_selected, narrator_rule, narrator_reason` (ilk `db()` çağrısında otomatik `ALTER TABLE ADD COLUMN`, mevcut satırlar korunur); `add` bunları yazar; `analytics.py narrators` özeti |
| `tests/test_anlatici.py`, `tests/anlatici_render.py` (yeni) | 31 birim/entegrasyon testi + üç sesle uçtan uca render/QC |

Dokunulmayanlar: `render_v2.py`, `quality_check.py`, `run_pipeline.py`, `style_manager.py`, `config/settings.yaml`,
`config/styles.yaml`, zamanlanmış görevler, analitik DB (yalnızca kopyasında test edildi).

## Canlıya alma adımları (onaydan sonra)
1. Çalışan üretim olmadığını doğrula: `scripts/run_lock.py status` (uretim/yedek BOŞ). 19:00–21:30 arası yapma.
2. `master`'a birleştir (fast-forward / merge commit). `assets/voices/tr_TR-dfki-medium.onnx` zaten canlıda var.
3. CLAUDE.md güncelle (kullanıcı kararı 4.12.2026):
   - "Sesler yalnızca doğal nöral (Ahmet/Emel); robotik ses yok" → "Sesler yalnızca `config/narrators.yaml` profilleri:
     Edge Ahmet (birincil), Piper dfki (ikinci anlatıcı, kullanıcı dinleme testiyle onayladı), Edge Emel (yedek)."
   - Stil rotasyonunun "ses" boyutu artık seslendirmeyi belirlemez (stil paketindeki `voice` alanı `enabled: true` iken
     kullanılmaz); ses = anlatıcı profili.
4. `produce-video` skill'ine bir satır: ses seçimini görmek için `scripts/narrator.py explain <proje>`; elle seçim
   `script.json` → `"narrator": "ahmet|piper|emel"`.
5. İlk canlı videodan sonra kontrol: `<proje>/narrator.json`, `timeline.json → narrator`, `analytics.py narrators`.

## Geri alma
- Hızlı: `config/narrators.yaml` → `enabled: false` (eski davranış birebir; testte doğrulandı).
- Tam: `git revert <birleştirme commit'i>` veya `git checkout yedek/tts-anlatici-oncesi -- scripts/generate_voice.py scripts/analytics.py`.
  Eklenen DB sütunları zararsızdır (eski kod onları okumaz).

## Açık konular (karar kullanıcıda)
- Kural tablosu (`rules`) başlangıç önerisidir: bilim_vucut / teknoloji_gelecek / az_bilinen kategorileri ve
  `tek_nesne` formatı → Piper; psikoloji → Emel; diğerleri → Ahmet. İzleyici verisi biriktikçe `analytics.py narrators`
  ile gözden geçirilmeli.
- Stil paketlerindeki ses varyantları (Ahmet +8%/-4Hz, Emel +5%/-3Hz) profil sistemine dahil edilmedi (kullanıcı
  yalnızca 3 sesi onayladı); `style_manager.mutate` yine de "ses" boyutunu değiştirebilir ama etkisizdir.

## Test sonuçları (4.12.2026, 01:50–02:10, bu branch'te)
- `tests/test_anlatici.py`: **31/31 geçti.** İçerik:
  - Kurallar: gizem → ahmet, bilim_vucut → piper, tek_nesne → piper, psikoloji → emel. Elle seçim kuralı ezer; bilinmeyen profil (freya) reddedilir.
  - Rastgelelik yok: aynı girdi 50 kez çalıştırıldı, sonuç hep aynı.
  - Çeşitlilik: üst üste 4 ahmet → emel seçilir; 3 ahmet → yine ahmet.
  - Üç ses aynı metni üretti: 21/21 kelime zamanlandı, ses süresi = timeline süresi.
  - Yeniden üretimde profil donuk kalır, geçmişe yeni kayıt eklenmez.
  - Fallback:
    - Edge çöktüğünde zincir ahmet → emel → piper işledi.
    - Kelime zamanı boş gelirse fallback devreye girdi.
    - Üç profil de çökünce üretim durdu (yarım ses yok).
    - Geçici hatada aynı profille yeniden denendi, fallback gerekmedi.
  - `enabled: false` iken eski yol birebir çalıştı.
  - Analitik: gerçek DB'nin KOPYASINDA sütun göçü, kayıt ve özet çalıştı.
- `tests/anlatici_render.py`: yayınlanmış `2026-12-03_tunguska` projesinin kopyası 3 sesle render edildi:

| Profil | Ses üretimi | Render | Video | QC (23 madde) | Altyazı olayı | Kayıt |
|---|---|---|---|---|---|---|
| ahmet | 29 sn | 114 sn | 62,33 sn (yayınlanan videoyla birebir aynı süre) | ✅ 23/23 | 61, hepsi kelime başında | narrator.json + timeline ✅ |
| piper | 20 sn | 130 sn | 70,71 sn | ✅ 23/23 | 61, hepsi kelime başında | ✅ |
| emel | 31 sn | 87 sn | 62,00 sn | ✅ 23/23 | 61, hepsi kelime başında | ✅ |

- **Var olan (yeni olmayan) iki durum:**
  - Son altyazı videodan ~0,08 sn sonra bitiyor. Yayınlanan Tunguska ve Phaistos videolarında da aynı; görünür etkisi yok.
  - Edge, tarihleri ("2 Şubat 1959") tek kelime sınırı olarak veriyor; bu kelimeler aynı zaman aralığını paylaşıyor (canlıda da öyle).
- **Piper notu:** aynı senaryo Piper'la ~8 sn daha uzun sürdü (70,7 sn; yine 45–90 aralığında). Senaryo hedef süreye
  göre yazılırken bu fark dikkate alınmalı. write-script kuralı "ses üretildikten sonra ±8 sn" bunu zaten yakalar.
- Test videoları yalnızca `tests/anlatici_tmp/render_*/` altında (git dışı). **Yayınlanmadı**, analitik DB'ye yazılmadı.
