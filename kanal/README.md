# kanal/ — Claude anlatım kanalı üretim motoru (PROTOTİP, A aşaması)

Akış: `projects/<id>/video.json` (vuruşlar, kart tipleri, kaynaklar) → `tools/build.py` (TTS + kelime zamanları →
HyperFrames `index.html`, `timeline.json`) → `npx hyperframes render` → `out/<id>.mp4`.

```powershell
$env:HYPERFRAMES_NO_TELEMETRY="1"; $env:DO_NOT_TRACK="1"
..\.venv\Scripts\python.exe tools\build.py projects\p001_anthropic_skills   # ana checkout venv'i
cd projects\p001_anthropic_skills; npx --prefix ..\.. hyperframes render . -o ..\..\out\p001.mp4 -q looks
node tools\shot.mjs <url> <png> [--selector css]                               # gerçek ekran görüntüsü
```

Kart tipleri: `hook`, `github` (gerçek ekran görüntüsü + rozet), `list`, `stat`, `terminal` (harf harf yazım),
`chat`, `note` (uyarı), `cta` (sabit yorum + "yorumlara X yaz"). Altyazı kelime kelime; `keywords` kobalt çip olur;
`caption` alanında `207|3` = bir ekran kelimesi üç konuşma kelimesini kapsar.

Bilinen sınırlar (prototip): avatar ve ses GEÇİCİ; vuruş içi Edge cümle duraklamaları ~1,2 sn; lint "alt
kompozisyona böl" uyarıları (hata değil); QC henüz yok (C aşaması).
