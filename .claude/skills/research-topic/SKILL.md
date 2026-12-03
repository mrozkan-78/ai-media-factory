---
name: research-topic
description: Yeni Türkçe kısa video için konu seçer ve iddiaları en az iki güvenilir kaynakla doğrular. Yeni video konusu, araştırma veya kaynak doğrulama istendiğinde kullan.
---
# Konu araştırması

1. Tekrarı önle: `.venv\Scripts\python.exe scripts/research.py used` ve `scripts/analytics.py report` (varsa en iyi kategorilere ağırlık ver).
2. Aday konu seç (config/content_rules.yaml kategorileri). Kriterler: ilk 3 sn'de kanca, 35–58 sn'de anlatılabilir,
   ≥2 bağımsız güvenilir kaynak (resmî kurum, ansiklopedi, akademik, köklü yayın), Wikimedia'da lisanslı görsel bolluğu,
   Türkçe'de az işlenmiş.
3. WebSearch "standard" ile ara; sayfa okumak gerekirse yalnızca 1–2 birincil kaynağı web-fetch ile oku ve
   sadece gereken iddiaları sor (tam sayfa context'e alınmaz).
4. `scripts/research.py new <id> "<konu>"` → tabloyu doldur: iddia | kaynak 1 | kaynak 2 | durum (✅ / ⚠️ tek kaynak).
5. Görsel adaylarını bul: `scripts/fetch_images.py search "<ingilizce sorgu>" 7` (yalnızca `OK` satırları uygun lisanslıdır).
