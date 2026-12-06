# Finans takibi (AGENTS.md alan notları)

## Güncel alan kuralı — 6 Aralık 2026

Finans uzmanının alan içi analizi genel Brain kararı değildir. Veri, tarih, kaynak, hesap ve profil doğrulanır; salt okuma ile finansal yan etki ayrılır. Core izin, risk ve gerçek işlem kanıtını yönetir; otomatik işlem yetkisi varsayılmaz.

Genel geliştirme, test temizliği ve kabul kuralları [AGENTS.md](../../AGENTS.md) içindedir. Aşağıdaki teknik kayıtların tarihteki uygulama ayrıntıları canlı koddan doğrulanır; eski test/uyumluluk/fallback zorunluluğu doğurmaz. Gerekli davranış, veri ve güvenlik sınırları korunur.

---

## BRAIN-03 alarm giriş noktası — #613, 13 Kasım 2026

`finance_domain.BRANCHES.alarm.entrypoints` gerçek typed `finance_alert_commands.execute_typed` girişini gösterir. Emekli `handle` simgesi FIN-004 denetimini atlatmak için tutulmaz; FIN-001..004 sınırları aynı kalır. Alarm seçimi model/Core sözleşmesindedir; para hareketi veya yeni finans authority'si eklenmez.

## Domain sınırı — 24 Ekim 2026

Finance, Communication'ın alt yolu değildir. Bugünkü kapsam kur/piyasa/varlık verisi ve kaynaklı **salt-okuma analiz** ile sınırlıdır; veri kaynağı veya model izin, hedef ya da para hareketi yetkisi vermez. Hesap bağlantısı, token/parola, emir, alım-satım, transfer ve dış portföy/finansal kayıt yazısı kapalıdır. `money_credential` Permission Gate'te `deny` kalır; `external_write` veya grant ile sessizce açılmaz. Bir kişiye finans bilgisi gönderme, Finance değil Communication'ın `message_out` hattıdır ve kesin alıcı/JIT onay ister. Ayrıntılı karar: [Finance Domain kararı](../architecture/JARVIS_FINANCE_DOMAIN_DECISION.md).


## F-002 TradeIntent + JIT approval (PR 4)
- RiskDecision yalnız `PASS` ise immutable fingerprint ile TradeIntent üretilebilir; plan yeniden hesaplanmaz. Receipt owner, intent/plan fingerprint, onay zamanı, expiry, channel, revoke ve consume durumunu taşır; owner/fingerprint/süre uyuşmazlığı fail-closed reddedilir.
- `ApprovedIntent` broker emri, execution permission veya para hareketi değildir. `money_effect` kapalı kalır; broker/exchange/order/effect dispatch eklenmez.

## Domain sözleşmesi — 26 Ekim 2026 (Faz 3-A)
- `modules/finance_domain.py` dört dalı tanımlar: `data` (read), `alarm` + takip listesi (local_reversible, yalnız kullanıcının kendi kaydı), `analysis` (read), `source_verification` (read). `route(kind)` sınırı uygular: alarm teslimi, kişiye gönderme ve yayın Communication'ındır; `account_read` ve `money_effect` kapalıdır.
- `check()` AST ile denetler: Finance modülü Communication/izin yazan modülü içe aktaramaz (FIN-001), `tool_finance` eylemi izinli sınıf dışında olamaz (FIN-002), göç planındaki konumlar ve dal giriş noktaları tanımlı kalır (FIN-003/004). Kod taşıyan PR `MIGRATION` satırını aynı PR'da günceller.
- Göç sırası: 3-B `watcher._finance_price` → `finance.quote`; 3-C alarm turu `watcher` → `finance_alert_tick.py`; 3-D ntfy başlığı finans alarmı olarak ayrılır; 3-E `domain_tools.exchange` → `finance.dated_rate`; 3-F CSV gelir/gider → `finance_analysis.py`. Ayrıntı: [Finance Domain sözleşmesi v1](../architecture/JARVIS_FINANCE_DOMAIN_CONTRACT_V1.md).
- 3-B tamamlandı: alarm fiyatı `finance.quote(kind, symbol)` ortak girişinden okunur; watcher ince yönlendiricidir. Kur, hisse, kripto ve gram altın için mevcut kaynak/önbellek ve hesaplama davranışı korunur. Sonraki açık göç adımı 3-C'dir.
- 3-C tamamlandı: kalıcı alarm turu, sessiz-saat kuyruğu, throttle ve kesinti kurtarma `finance_alert_tick` içindedir. Watcher mevcut arka plan döngüsünden ince sarmalayıcıyla çağırır; disk yolu ve kayıt biçimi korunur. Sonraki açık adım 3-D bildirim başlığıdır.

Plan: `raporlar/finans-takibi-plan-2026-10-18.md`. Kapsam yalnız okuma: piyasa verisi, takip listesi, fiyat alarmı. Alım/satım, para hareketi, banka/borsa hesabı bağlantısı yok. Hamdi'nin kararı (2026-10-18): resmî kaynaklar + gayriresmî kaynaklar (BIST, gram altın) ayarsız, hazır açık; ~15 dk gecikme sorun değil, cevapta kaynak ve gecikme yazılır.

## Brain-owned currency reads — PR #531
- Doğal dilin finans isteği olup olmadığına ve istenen verinin türüne Brain karar verir: model `finance.read` yeteneği ve tipli alanları önerir. `finance.py` cümle ayrıştırmaz; `finance.answer`, `parse`, `is_conversion` ve bunların üretim çağrıları kaldırılmıştır. Model önerisi yoksa finans cümlesi için gizli bir kelime/regex yedeği çalışmaz.
- Core, `brain_core_map._finance_args` içinde `kind` (`rate`, `asset`, `stock`), para birimi/varlık/hisse kodları ve pozitif sonlu miktarı kapalı şemayla doğrular. `engine_intents.finance_read` yalnız doğrulanmış alanları `finance.request_from_slots` → `finance.answer_request` yoluna verir; ham kullanıcı cümlesi Finance domain'ine aktarılmaz. Discoverable `tool_finance.read` da yalnız `arguments_json` typed JSON kabul eder ve aynı Core doğrulamasını uygular. Kod tabloları şema/veri doğrulamasıdır, doğal dil niyet tanıyıcısı değildir.
- Desteklenen para birimi kodları `finance.CURRENCY_CODES`; JPY, TCMB'deki 100 birim gösterimine göre hesaplanır. Kaynak TCMB `today.xml` döviz satışıdır; TCMB kapsamı dışındaki kodlar veya TCMB hatasında Frankfurter v2 `/rate/{kod}/try` kullanılır. İstekler `public_sources.fetch` üzerinden HTTPS, boyut/süre sınırı ve gizlilik modu kontrolleriyle yapılır; XML'de ENTITY reddedilir. Önbellek 10 dk'dır. Cevap kaynak ve bülten tarihini, banka/döviz bürosu fiyat farkı uyarısını taşır.
- Hata davranışı korunur: gizlilik modu mesajı aynen, ağ yoksa `ollama_hint.NO_INTERNET`, kaynaklara erişilemiyorsa açık hata mesajı döner. TCMB hatası `diagnostics.record_failure` ile kaydedilir; Frankfurter yedeği cevapta belirtilir.

## Brain-owned asset and BIST reads — PR #531
- Varlık kodları `finance.FINANCE_ASSETS`, altın türleri `finance.GOLD_KINDS` ve hisse kodları `finance.STOCK_CODES` model şemasında sunulur. Altın miktarı PAXG/TRY verisinden 31,1034768'e bölünerek gram fiyatına çevrilir; kuyumcu/banka fiyatı farklı olabilir. Çeyrek/yarım/tam/Cumhuriyet/Reşat/Ata için güvenilir kaynak yoksa tahmini çarpan kullanılmaz.
- CoinGecko `simple/price?ids=<id>&vs_currencies=try` anahtarsız birincil kaynaktır; BtcTurk yalnız CoinGecko ulaşılamaz/bozuksa yedektir. Kaynak, günlük değişim ve son işlem zamanı cevapta yer alır; önbellek 60 sn'dir. PermissionError (gizlilik modu) yedeğe düşmez. Farklı hedef para için yerel TRY fiyatı TCMB (yoksa Frankfurter) kuru ile çevrilir; iki kaynak da cevapta yazılır.
- BIST için yalnız `STOCKS`/`STOCK_CODES` listesindeki hisseler ve XU100 kabul edilir; Yahoo Finance gayriresmî chart ucundan yalnız TRY fiyatı ve işlem zamanı alınır. Kaynak/son işlem saati ve yaklaşık 15 dk gecikme gösterilir; kapalıyken son kapanış notu, önceki kapanış yoksa günlük değişim verilmez. Yatırım tavsiyesi üretilmez.
- Test: `tests/test_brain_b3_finance_authority.py`, `tests/test_finance.py`, `tests/test_finance_bare_amount.py` ve `tests/test_finance_domain.py`. `scripts/finans_kaynak_testi.py` tipli isteklerle kaynak biçimini sınar; model çağrısı veya yazma yapmaz. Bu testler canlı modelin Türkçe semantik doğruluğunu ya da gerçek kaynak erişimini kanıtlamaz; exact-head Windows/PC kabulü ayrıca gerekir.
