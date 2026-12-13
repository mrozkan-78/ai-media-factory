---
name: yt-gunluk
description: Claude kanalının günlük üretim akışını uçtan uca çalıştırır (konu → doğrulama → senaryo → paket → seo → üretim+QC → yayın → kayıt). Claude kanalı için günlük video istendiğinde kullan.
---
# yt-gunluk — günlük akış (Claude kanalı)

Sıra: **yt-trend → yt-verify → yt-script → yt-package → yt-seo → yt-produce --final → yt-publish → rapor**.
Proje kimliği: `pNNN_<kisa_konu>` (state/topics.json'daki son numara + 1). Klasör: `kanal/projects/<id>/`.

- Her adımın denetimi (script_lint, package_lint, meta_lint, qc) HATA verirse düzelt; düzeltilemiyorsa o gün YAYIN YOK,
  nedeni raporda. Yarım/QC'siz video asla yayınlanmaz.
- Bugün yayın yapıldıysa (`tools/stats.py published-today` = 0) üretme.
- Kanal adı (kanal.yaml) ya da YouTube kanal kimliği boşsa: üretimi --final OLMADAN yap, yayınlama, bildir.
- Rapor (kısa): konu + neden, kaynaklar, süre, QC sonucu, kullanılan ElevenLabs kredisi (yaklaşık), yayın linki ya da
  yayınlanmama nedeni.
Zamanlanmış görev bağlantısı D aşamasında kullanıcı onayıyla kurulur.
