---
name: yt-script
description: Claude kanalı için doğrulanmış bilgilerden 45–60 sn'lik Türkçe senaryo + kart planı (projects/<id>/video.json) yazar ve script_lint ile denetler. Claude kanalında senaryo yazma/düzeltme istendiğinde kullan.
---
# yt-script — senaryo (video.json)

Çalışma klasörü: `kanal/`. Örnek: `projects/p001_anthropic_skills/video.json`. Kurallar: `config/kanal.yaml`.

## Yapı (5–9 vuruş)
kanca (`hook` kartı, ≤3 sn, sonuçla açıl) → ne/nedir → kanıt (`github`/`stat`/`tree`) → nasıl (`terminal`/`list`)
→ örnek (`chat`) → uyarı (`note`, varsa) → CTA (`cta` kartı, anahtar kelime BÜYÜK harf).

## Kurallar
- Her vuruş: `id`, `say` (anlatıcı metni), `card` (tip + alanlar), bilgi vuruşlarında `sources` (["S1", ...]).
- `sources[]`: `{id, url, what, checked}` — yalnızca `research/<id>/facts.json` / notlarda doğrulanan bilgi.
  Sayı, komut, lisans, tarih **aynen** kaynaktaki gibi. Terminal kartındaki komutlar README/dokümandakiyle birebir.
- Cümleler kısa (≤18 kelime), konuşma dili, "siz" değil "sen". Yabancı terimler yazıldığı gibi; ElevenLabs okur.
- Kanca: soru/sonuç/rakam; "merhaba, bugün, bu videoda, abone ol" YOK. Abartı/clickbait YOK (package_rules).
- Kart alanları: hook(kicker, headline[<em>vurgu</em>], tags) · github(image, crop, url, date, badges) ·
  list(number, label, items[{name, desc, cue}]) · tree(title, lines[{name, desc, cue}], foot) ·
  stat(big, label, chip, foot) · terminal(title, lines[{text, cue}]) · chat(label, message) · note(title, text) ·
  cta(keyword, pinned, dm). `cue` = o satırın vurgulanacağı, `say` içinde geçen kelime.
- `keywords`: altyazıda vurgulanacak kelimeler (`say` içinde aynen geçmeli). `point: true`: avatar kartı vurgular.
- `caption` (isteğe bağlı): ekranda farklı yazım; `207|3` = 1 ekran kelimesi 3 konuşma kelimesini kapsar.
- Ses/kanal/avatar alanlarını yazma: `config/kanal.yaml`'dan gelir.

## Denetim
`python tools/script_lint.py projects/<id>` → HATA varsa düzelt (üretim başlamaz). UYARI'ları değerlendir.
Süre tahmini 13,5 karakter/sn (Uğur Kocaoğlu ölçümü); gerçek süre üretimden sonra timeline'dan gelir.
Not: kanca/yapı ilkeleri youtube-agent-skill (MIT, © 2026 Jake Schincariol) yt-script'ten uyarlandı (15 sn kanca → 3 sn, Türkçe).
