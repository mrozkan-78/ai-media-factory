---
name: yt-seo
description: Claude kanalı videosu için açıklama, etiketler, sabit yorum, Instagram açıklaması, yorum anahtar kelimesi ve DM metnini (metadata.json) yazar ve denetler. Paketten sonra, yayından önce kullan.
---
# yt-seo — açıklama + sabit yorum + DM metni

Çalışma klasörü: `kanal/`. Şema ve kurallar: `tools/meta_lint.py` başı. Örnek: `projects/p001_anthropic_skills/metadata.json`.

- **Açıklama** (YouTube): 2–3 cümle özet (videodaki bilgi, fazlası değil) → kurulum/komutlar → uyarılar →
  "Kaynaklar (<tarih>'de kontrol edildi)" + video.json'daki TÜM kaynak linkleri → `kanal.yaml channel.ai_disclosure`
  AYNEN → "Bağımsız kanal · Anthropic ile bağlantısı yoktur." Hashtag ≤5 (#Claude #YapayZeka #shorts …).
- **Etiketler**: 3–8 anlamlı arama terimi (Türkçe + araç adı). "Kazanılacak 3 arama" testi: biri bu videoyu hangi
  3 aramayla bulur? Etiketler bunları kapsamalı.
- **Sabit yorum** (YouTube'da liste/link burada): terminal kartlarındaki komutlar AYNEN + repo/doküman linki. ≤1200 kr.
- **Instagram** (hesap açılınca): `caption` içinde "Yorumlara <KELİME> yaz" + YZ beyanı; `keyword` = CTA kartındaki
  kelime; `dm_text` = DM aracına (ManyChat vb., kullanıcının hesabı) girilecek otomatik mesaj, link içerir.
  DM aracını ben kurmam/çalıştırmam; metni hazırlarım.
- `python tools/meta_lint.py projects/<id>` → 0 hata olmalı (QC de bunu kontrol eder).
Not: "az ve anlamlı etiket, 3 arama testi" youtube-agent-skill (MIT, © 2026 Jake Schincariol) yt-seo'dan uyarlandı.
