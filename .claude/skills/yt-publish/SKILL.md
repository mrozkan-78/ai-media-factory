---
name: yt-publish
description: QC'den geçmiş Claude kanalı videosunu kullanıcının oturum açık Chrome'u ile YouTube'a yükler, sabit yorumu ekler ve analitiğe kaydeder. Claude kanalında yayınlama istendiğinde kullan.
---
# yt-publish — YouTube yükleme (Claude in Chrome)

Çalışma klasörü: `kanal/`. Kurallar: kullanıcı yayın onayı beklenmez; onayın yerini QC alır. Takip/beğeni/yorum
otomasyonu yok (yalnızca KENDİ videomuza sabit yorum). Şifre/CAPTCHA/2FA → dur, kullanıcıya bildir.

## Ön koşullar (biri eksikse YAYINLAMA, bildir)
- `config/kanal.yaml publish.youtube_channel_id` dolu ve `channel.name` yer tutucu değil.
- `out/<id>/qc.json` → `"passed": true` ve `"final": true`. `projects/<id>/metadata.json` + `cover/cover.png` var.
- `python tools/stats.py published-today` → 1 (bugün yayın yok). 0 ise YÜKLEME.

## Kilit (diğer kanalla ortak Chrome)
Depo kökünden: `python scripts/run_lock.py acquire chrome --wait 1800 --task claude-kanal --info "<id> yükleme"`.
Kilidi aldıktan SONRA `stats.py published-today`'i yeniden kontrol et. İş bitince (hata dahil) `release chrome`.

## Studio
1. `publish.youtube_studio_upload` ({cid} = kanal kimliği) → doğru kanalda olduğunu doğrula (kanal adı sağ üst).
   Yanlış hesapsa: hesap menüsü → "Hesap değiştir"; şifre isterse DUR.
2. `file_upload` → `out/<id>/video.mp4`. Başlık = metadata.title. Açıklama: ctrl+a + Delete, metadata.description
   (hashtag satırı en sonda). Kontrol: `document.querySelectorAll('#textbox')[1].innerText`.
3. Küçük resim: Studio "Küçük resim yükle" sunuyorsa `cover/cover.png`; sunmuyorsa videodan kare seç (kapak = ilk kare değil).
4. Gelişmiş: "Evet, yapay zeka kullanıldı / değiştirilmiş içerik" işaretle (doğrula); etiketler; çocuklara özel değil.
5. İleri ×3 → Herkese açık → Yayınla. `https://youtube.com/shorts/<ID>` linkini al, videonun açıldığını doğrula.
6. Videonun altına metadata.pinned_comment'i yorum olarak yaz → "Sabitle". Doğrula.
7. `python tools/stats.py published projects/<id> --url <link>` → analitik + state/topics.json.
Hata: hangi adımda kaldığını yaz; yarım taslağı "Gizli" bırak. Başarı uydurma.

## Instagram
`publish.instagram_handle` null iken uygulanmaz. Hesap + DM aracı kullanıcıya aittir; açılınca bu bölüm yazılır.
