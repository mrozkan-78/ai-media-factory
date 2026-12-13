---
name: yt-produce
description: Claude kanalı videosunu video.json'dan üretir (ElevenLabs ses, HyperFrames render, -14 LUFS) ve QC'den geçirir. Claude kanalında video üretme/yeniden üretme istendiğinde kullan.
---
# yt-produce — üretim + QC

Çalışma klasörü: `kanal/`. Uzun sürer (render ~1 dk): arka planda çalıştır.

`python tools/produce.py projects/<id> [--final]`
1. script_lint (HATA → dur) 2. build.py (ElevenLabs Uğur Kocaoğlu, eleven_v4, sesin orijinal ayarları; ses
   `audio/e_<hash>.wav` önbellekli — metin değişmezse kredi harcanmaz; değişen her vuruş ≈ karakter sayısı kadar kredi)
3. HyperFrames render (lint 0 hata) → loudnorm -14 LUFS (yalnız burada, tek sefer) 4. `tools/qc.py` → `out/<id>/qc.json`.

- `--final`: taslak etiketi kalkar; kanal adı yer tutucuysa ya da proje PROTOTİP ise REDDEDİLİR. Yayın adayı her zaman --final.
- QC HATA → düzelt, yeniden üret. QC'den geçmeyen video **asla** yayınlanmaz. Ölçülemeyen madde geçti sayılmaz.
- Görsel kontrol: `out/<id>/kontak.jpg` (tek kontak sayfası) — kart taşması, altyazı-kart çakışması, avatar.
- Kredi kontrolü: ElevenLabs kalan kredi < 2.000 ise üretmeden önce bildir (Starter: aylık ~30 bin).
- Hata: anahtar yok / 401 / 402 → üretim durur, kullanıcıya bildir; başka sese/motora sessizce geçme.
Yedek sesler (kütüphane sesi kaldırılırsa): kanal.yaml `voice.backup_voices` — değişiklik kullanıcı kararıdır.
