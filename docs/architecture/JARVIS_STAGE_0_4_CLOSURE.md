# Jarvis Aşama 0–4 kapanışı ve sonraki sıra

**Durum:** Kapandı — 1 Aralık 2026 (`main@7f11bf42`)
**Tarih:** 24 Ekim 2026 (kapanış kaydı: 1 Aralık 2026)

Bu belge Aşama 0–4 mimarisinin "tamamlandı" kabulünü ölçülebilir kılar ve sonraki işleri kapsamlarına göre sıralar. Yeni runtime, permission otoritesi veya execution engine tanımlamaz.

## 0–4 kapanış kriteri

Aşağıdaki dört kanıt aynı güncel `main` tabanı için mevcut olmadan 0–4 "mimari olarak kapandı" diye ilan edilmez:

1. `modules.architecture_guard` BLOCKER üretmeden geçer; bilinen WARNING'ler ya açık bir defer kaydına ya da ayrı kabul edilmiş iş kartına bağlıdır.
2. Tam `python -X utf8 -m modules.validation` sonucu `Tüm test grupları başarılı.` olur.
3. Güncel `main`de self-hosted Windows doğrulaması ve ilgili gerçek Windows PC acceptance kanıtı vardır. Kapsam dışı canlı hesap/cihaz/news senaryosu, ilgisiz doküman veya yerel-hook PR'ını bloklayan bir kabul kapısı değildir.
4. En az bir temsilci durable uçtan uca senaryo şu hattı kanıtlar: `intent → effect → worker → crash/restart → reconcile → WorkerResult fence → Reducer/CAS evidence`; doğrulanmış receipt sonrası dış etki tekrar etmez.

Bu kriterler yalnız mevcut omurganın kabulüdür; tüm ürün alanlarının veya gelecek subscription tasarımının tamamlandığı iddiası değildir.

## Sonraki işlerin sırası

1. **RuntimeEvent subscription borcu:** Yalnız kalıcı subscription identity, lifecycle, resume/fan-out ve gerçek producer gerektiğinde açılır. Ayrıntı: [Durable RuntimeEvent subscription notu](../roadmap-runtime-event-subscription-notu.md). Mevcut `source_watch` bu iş açılmadan yapay biçimde GoalState'e bağlanmaz.
2. **Finance domain kararı:** Finance, Communication'ın alt yolu değildir. Salt-okuma piyasa/kur analizi ile gelecekteki para/hak-sahipliği etkileri ayrı capability/effect politikalarıyla tasarlanır. Alım-satım, hesap bağlantısı veya para hareketi bu kararın kapsamında değildir.
3. **Sağlayıcı dayanıklılık paketi:** 429, yedeksiz sağlayıcı, Ollama'nın kurulu olmaması ve çevrimdışı durum anlaşılır sonuç, sınırlı retry ve fail-closed davranışla ele alınır. Bu paket 0–4 blocker'ı değildir; yeni sağlayıcı, ücretli fallback veya gizli otomatik retry eklemez.
4. **Canonical GoalState geçişi:** Legacy compatibility görünümü daraltılır; canonical GoalState tek source of truth olacak şekilde ayrı migration ve geri dönüş planıyla ele alınır. Büyük-bang migration yapılmaz.

## Gelecek alan eşleme notu

| Gelecek alan | Doğru sahiplik / önkoşul | Şimdiki durum |
|---|---|---|
| Düşük donanım | Görsel teslimat/deneyim kabulü; ölçüm ve gerçek PC kanıtı | Planlı, runtime çekirdeğine eklenmez |
| Cümle ayrımı ve giriş kalitesi | Tek giriş/intent sınıflandırması; ses-yazı regresyonları | Alan düzeyi iş, yeni planner değildir |
| Sosyal medya | Communication/publish capability; kesin hedef, JIT izin, receipt/evidence | Gelecek ürün alanı |
| WhatsApp/Telegram | Communication/message_out capability; hesap ve alıcı sınırı | Gelecek ürün alanı |
| Finansal analiz | Ayrı Finance domain; varsayılan salt okuma | Ayrı karar kartı |
| Para/hak-sahipliği etkisi | Finance domain + `external_write`/uygun effect politikası + açık onay | Tasarlanmadı, otomatik açılmaz |

Bu tablo eski kapalı PR'ları arşivlemek için değildir. Yalnız ileride yeniden gündeme gelecek alanların doğru mimari sınırını korur.

## Operasyonel sınır

Private Free repoda GitHub ruleset sunucu tarafında enforce edilmez. Mevcut koruma: PR prosedürü, `testler-windows`, PC watcher, Main bekçisi ve repo-yerel Git hook'larıdır. `--no-verify`, başka makine veya doğrudan API push bu yerel hook'ları aşabilir; ücretli plan/organizasyon değişikliği ayrı maliyet kararıdır.

## Kapanış kaydı — 1 Aralık 2026

**Baseline:** `main@7f11bf429d15b857d7920e9716f248a9ed8b92d4` (`T110: kota ozeti onbellekten okunan token'i gostersin (#987)`).
**Kaynak ağacı:** `00fa80704f05ceb1e5d6c9b29cf25087abea9e52`.

| # | Kriter | Kanıt | Sonuç |
|---|---|---|---|
| 1 | Guard BLOCKER=0 | `modules.architecture_guard` → `OK — mimari ihlal veya açık uyarı bulunmadı.`; 36/36 guard testi geçti. | PASS |
| 2 | Tam validation | Windows CI [`46669954202`](https://github.com/hamdkose-ctrl/Jarvis-v2/actions/runs/46669954202), `Tam doğrulama (Python, JavaScript ve smoke)` adımı `success`; çıktı `Tüm test grupları başarılı.` | PASS |
| 3 | Windows CI + gerçek PC | Exact `7f11bf42` Windows CI koşusu başarılı. Aynı kaynak ağacı `00fa8070` için PC watcher raporu `%LOCALAPPDATA%\Jarvis\pc-acceptance\reports\5be220d91a714d7fae8bac1209b8477a289e82b8.json` `status=passed`, `validation.exit_code=0` ve `Tüm test grupları başarılı.`; 116 odaklı test de geçti. Ayrı canlı desktop/news kapsamı çalıştırılmadı. | PASS |
| 4 | Durable E2E | `intent → effect → worker → crash/restart → reconcile → WorkerResult fence → Reducer/CAS evidence` hattı 68 testte; manifest/gate/fence 12 testte geçti. Doğrulanmış receipt sonrası ikinci dış etki yok. | PASS |

**Kapanış kararı:** Dört kriter 1 Aralık 2026 baseline'ında karşılandı; Aşama 0–4 mimari omurgası kapandı. Bu kayıt tüm ürün alanlarının, canlı hesap/cihaz senaryolarının veya gelecek subscription tasarımının tamamlandığı iddiası değildir.
