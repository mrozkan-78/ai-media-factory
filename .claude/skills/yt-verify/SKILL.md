---
name: yt-verify
description: Claude kanalında anlatılacak repo/özelliği birincil kaynaktan doğrular (lisans, arşiv, yıldız, son commit, README komutları, ekran görüntüsü) ve mümkünse güvenli klasörde dener. Konu seçildikten sonra, senaryodan önce kullan.
---
# yt-verify — doğrulama (anlatmadan önce)

Çalışma klasörü: `kanal/`.

1. GitHub reposu ise: `python tools/verify_repo.py owner/repo --id <proje_id> --shot`
   → `research/<id>/facts.json` (+ `github.png`). **RED** ise konu düşer (arşiv, lisanssız, izinsiz lisans) → yedek aday.
2. Özellik/komut ise (Claude Code changelog vb.): resmî dokümanı (code.claude.com/docs, docs.anthropic.com) oku,
   ilgili paragrafı `research/<id>/notes.md`'ye **link + kontrol tarihi** ile yaz. Changelog satırı tek başına yeterli
   değil: davranışı dokümandan ya da denemeden teyit et.
3. **Deneme (mümkünse):** `C:/Users/Bayram/kanal_deneme/<id>/` altında, proje dışında, gizli anahtar/kişisel veri olmadan:
   - Yalnızca README/dokümandaki komutlar. Ücretli API anahtarı, hesap açma, şifre, CAPTCHA → deneme YAPMA, "denenmedi" yaz.
   - Komut ve gerçek çıktıyı `research/<id>/deneme.md`'ye kaydet. Ekran görüntüsü gerekiyorsa `node tools/shot.mjs`.
   - Denenmeyen hiçbir şey videoda "çalışıyor" diye anlatılmaz.
4. Kaynak kuralı: birincil kaynak (resmî doküman/README/LICENSE/API) tek başına yeterli; ikincil kaynak (blog/haber)
   en az 2 bağımsız kaynak ister, yoksa "iddiaya göre" diye anlatılır ya da hiç anlatılmaz.
5. Uyarılar (ücret, API anahtarı, OS şartı, deneysel) videoda/sabit yorumda **söylenir**.
6. Kişi yüzü: GitHub ekran görüntüsünde katkıcı avatarları kırpılır (build.py `crop`).
