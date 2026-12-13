---
name: yt-trend
description: Claude kanalı için konu adayı bulur (Claude Code changelog, anthropics GitHub repoları, yükselen claude/MCP repoları) ve bugünün konusunu seçer. Claude kanalında yeni video konusu istendiğinde kullan.
---
# yt-trend — konu seçimi (Claude kanalı)

Çalışma klasörü: `kanal/`. Python: `C:/Users/Bayram/OneDrive/Desktop/AI-Media-Factory/.venv/Scripts/python.exe`.

1. `python tools/trend.py --days 14` → `state/trend_<tarih>.json` (sinyaller ölçülmüş; puan uydurulmaz). Kaynak hatası
   olursa raporda yaz, diğer kaynaklarla devam et.
2. `(işlendi)` işaretli adayları ele (state/topics.json). Aynı repoyu/özelliği 30 gün içinde tekrar anlatma.
3. Seçim ölçütleri (sırayla):
   - İzleyiciye **bugün işe yarar** bir şey mi? (kurulabilir araç, yeni komut/özellik, ücretsiz kaynak)
   - **Birincil kaynakla doğrulanabilir** mi? (resmî doküman, README, LICENSE, changelog)
   - Ekranda **gösterilebilir** mi? (gerçek ekran görüntüsü, komut, çıktı)
   - Haber değeri: son 14 gün, yıldız/gün hızı, resmî duyuru.
   - Kurumsal/yalnız-kurumsal yönetim özellikleri (gateway, managed settings) genelde izleyiciye uymaz.
4. Çıktı: seçilen konu + 1 cümle "neden bugün" + birincil kaynak linkleri + 2 yedek aday. Sonra **yt-verify**.

Yasak: tahmini izlenme/puan uydurmak; kaynağı olmayan söylenti; Anthropic adına konuşur gibi anlatım.
Not: Fikir yapısı youtube-agent-skill (MIT, © 2026 Jake Schincariol) "yt-viral/yt-plan" ilkelerinden uyarlandı;
bkz. `kanal/third_party/youtube-agent-skill/`.
