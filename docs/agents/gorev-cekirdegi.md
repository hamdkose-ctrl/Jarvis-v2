# Çalışma Bağlamı ve Bağımsız Araştırma — 5 Aralık 2026

- B027/B028: masaüstünde eski ekin ham metne zorla eklenmesi kaldırıldı. Brain'in mevcut tek anlamsal istemi etkin ders/pending sorunun konu kilidi olmadığını, bağımsız canlı bilgi isteğinde mevcut uygun canlı yeteneği seçmesini açıkça söyler. Kompakt Groq ve ortak istem aynı politikayı kullanır. Core/state gate, raw research query eşleşmesi, worker ve izin kapıları değişmez; deprem regex'i veya ikinci router yok. Bağımsız istek çalışma oturumunu tüketmez.
- Birincil Brain model zarfı ve gerçek typed Router üzerinden aktif ders sorusu varken deprem/hava/haber/fiyat araştırması Core task sahibine ham cümleyle gider; ders kaydı ve bekleyen soru değişmez. Regresyon: `tests/test_brain_b4d_research.py`; araştırma yürütücüsünün çıktısı fixture’dır.
- Otomatik DOM/model-fixture ve mevcut research wiring testleri canlı Brain/model araştırma kabulü değildir. Kabul senaryoları `../reviews/STUDY_PHYSICAL_REVIEW_2026-12-05.md`.

---

# T170 — Otonomi durdurmayı adım ortasına taşı (4 Aralık 2026)

Durdurma artık yalnız adım sınırında değil: `pc_autonomy.CancelToken`
`abort`u anında, kuyruk `should_stop`unu 0,5 sn aralıkla okur; ilk True
kalıcıdır ve okuma hatası fail-closed durur. `pc_hands._pause` 50 ms'lik
dilimlerle bekler; pencere/Enter/tıklama/kopyalama beklemeleri iptal edilebilir.
`pc_task` runner'ları `abort`u `_invoke` ile yalnız gerektiğinde geçirir;
eski test/çağrı biçimleri korunur. Kuyruk adım ortasında yalnız okur, kirayı
dakikada bir yeniler; `stop()` yan etkisi adım sınırında kalır. Kanıt:
`test_pc_autonomy_cancel` 23/23, PC/otonomi hedefli 132/132;
`architecture_guard` OK; tam paket 8.373 OK (skipped=5). Dürüst sınır:
OS/UI syscall'u ortasında kesilemez, zorla sonlandırma yok; kuyruk yoklaması
0,5 sn, kira yenileme 60 sn; `serbest` modu açılmaz.

---

# T169 — Google OAuth token yenilemesi egress kapısında (4 Aralık 2026)

`google_api._creds` doğrudan `creds.refresh` ve `AuthorizedHttp` iç
`_request` üzerinden gelen token yenilemesi artık `API_WRITE/PRIVATE` olarak
`egress_gate` kararından geçiyor. Hedef allowlist yalnız üç Google token uç
noktasına izin verir; liste dışı `EGRESS_DESTINATION_NOT_ALLOWED`. Refresh
gövdesi kapıya verilmez (credential'ın kendi sağlayıcısına zorunlu değişimi);
redirect kapalı; `gizli`/`yerel` modda ağ çağrısı oluşmaz. `EgressDenied` `PermissionError`'a
çevrilmez; `health()` yanlış izin uyarısı vermez. Kanıt: yeni testler 6/6,
`test_google_egress_gate` 13/13, `test_egress_gate` 24/24, hedefli 58/58;
tam paket 8.350 OK (skipped=5). Dürüst sınır: ilk tarayıcı izin akışı dışarıda; refresh
gövdesi taranmıyor; allowlist tam URL; `_request` özel alan; diğer kütüphane
içi taşımalar hâlâ envanterde görünmeyebilir.

---

# T168 — Edge TTS taşıması egress kapısında (4 Aralık 2026)

Edge TTS'in sıcak `aiohttp` WebSocket bağlantısı `HTTP_REQUEST/PUBLIC` ve
`audit=False`; gerçek SSML gönderimi `MESSAGE_SEND/CONVERSATION` ile
`_turn_locked` içinde; soğuk `edge_tts.Communicate` yolu `_stream` içinde
kapılı. Bağlantı kararı `edge_tts`/`aiohttp` içe aktarımından önce verilir.
`gizli` modda Edge sesleri `VOICE_PRIVACY_ONLINE_DISABLED`, `yerel` modda
`VOICE_PRIVACY_LOCAL_ONLY` ile en başta reddedilir; kullanıcıya ses tercihinin
korunduğu ve yanıtın yazılı kaldığı söylenir. Yerel Piper/Windows etkilenmez.
Envanter `aiohttp.ClientSession`, `.ws_connect`, `edge_tts.Communicate` görür.
Kanıt: yeni egress 6/6, envanter 6/6, runtime köprüsü 66/66, hedefli 107/107;
tam paket 8.343 OK (skipped=5). Dürüst sınır: mod değişmeden önce açılmış sıcak soket
proaktif kapatılmaz (sonraki gönderimler reddedilir); bağlantı kararı audit
halkasında yok; `permission=True` çağrı başına UI onayı değil; envanter
kütüphane içi taşımayı görmez; `gizli` modda çevrimiçi ses bilinçli olarak
kapalıdır.

---

# T167 — Ham TCP yoklamaları egress kapısında (4 Aralık 2026)

`web.Sampler._ping`, `diagnose.check_internet` ve `ollama_hint._probe` artık
`egress_gate.require` ile `HTTP_REQUEST`/`PUBLIC` kararı alıyor. `gizli`/`yerel`
modda soket açılmaz; arayüz göstergesi çevrimdışı kalır, teşhis "Yoklama kapalı"
uyarısı verir, Ollama ipucu yanlış "internet yok" demez. `check(audit=False)`
yalnız 20 saniyelik gösterge yoklamasını son-30 halkasından çıkarır; karar yine
uygulanır. Envanter `socket.create_connection` çağrılarını da tarar; üç üretim
çağrısı da kapılıdır. Kanıt: `test_egress_probes` 7/7, envanter 4/4,
`test_egress_gate` 23/23 + `test_egress_privacy_mode` 10/10; tam paket 8.334 OK.
Dürüst sınır: `aiohttp`/WebSocket ve kütüphane içi taşımalar bu dilimde değil;
`audit=False` kararları güvenlik halkasında görünmez; `permission=True` çağrı
başına arayüz onayı değildir.

---

# T166 — Google REST taşıması egress kapısında (4 Aralık 2026)

Üç `AuthorizedHttp` kurulumu (`google_api._service`, `google_api.tasks_service`,
`publish_services.google_service`) `_authorized_http` / `_gate_authorized_client`
üzerinden merkezi kapıya bağlandı. GET/HEAD/OPTIONS `HTTP_REQUEST`,
POST/PUT/PATCH/DELETE `API_WRITE`; `PRIVATE`, `permission=True`, gövde kapıya
verilir. Keşif isteği dahil kapı reddederse ağ çağrısı başlamaz. Kanıt:
`test_google_egress_gate` 7/7; Google ağ 6/6, brain08 21/21, publish 17/17; tam
paket 8.326 OK. Dürüst sınır: OAuth token yenileme/ilk izin `_creds` içinde kapı
dışında; httplib2 redirect hedefi yeniden değerlendirilmez; `permission=True`
çağrı başına UI onayı değil hesap iznidir; `gizli`/`yerel` modda API kapalıdır
ama token yenilemesi denenebilir.

---

# T165 — Gizlilik modu tek egress kapısında (4 Aralık 2026)

`egress_gate` yerel olmayan hedeflerde `privacy.mode()` kararını uygular:
`yerel` hiçbir uzak çağrıya izin vermez; `gizli` web işlemlerini kapatır.
`gizli` modda `MODEL_CALL` açık kalır (bulut metni maskelenir sözleşmesi);
`yerel` modda model çağrısı da kapalıdır. Loopback serbesttir;
`privacy.mode()` hata verirse fail-closed `EGRESS_PRIVACY_MODE_UNKNOWN`; ayar
dosyası okunamazsa mevcut `privacy` davranışı geçerlidir (mod `normal`). Kanıt: `test_egress_privacy_mode`
10/10, `test_egress_gate` 23/23, `test_egress_audit` 4/4; etkilenen dokuz
test dosyası yeşil. Dürüst sınır: gizli modda model metninin maskelendiğini
kapı doğrulamaz; `public_sources` kendi kapısını kullanır; LAN uzak sayılır;
çağrı başına onay/approval economy ve `serbest` yoktur.

---

# T164 — Egress kararları güvenlik ekranında (4 Aralık 2026)

`egress_gate` son 30 kararı yalnız bellekte tutar; `/api/egress_recent` ve
Ayarlar › Güvenlik › **Dış çağrı kararları** kartı gösterir. Kayıtta işlem,
ana makine adı, amaç, veri sınıfı, izin/ret, gerekçe kodu ve redakte gerekçe
vardır; tam URL, sorgu, istek gövdesi ve credential yoktur. Kanıt:
`test_egress_audit` 4/4, `test_egress_gate` 23/23, köprü kayması 5/5
(186 çağrı, 142 ad), `node --check` OK. Dürüst sınır: kayıt oturumludur,
diske yazılmaz ve yeniden başlatmada sıfırlanır; kalıcı denetim defteri
değildir. Çağrı başına etkileşimli onay, approval economy ve `serbest` yoktur;
V1.1 otonomi tasarımı değişmedi.

---

# T163 — Kalan egress sahipleri ve envanter (4 Aralık 2026)

Font ve uyandırma modeli indirmeleri `PUBLIC / HTTP_REQUEST` olarak
`egress_gate.require` üzerinden geçer. `tests/test_egress_inventory.py`
üretimdeki doğrudan Python çağrılarını AST ile tarar; kapıdan geçmeyen ve
gerekçeli istisna olmayan yeni bir çağrı testi düşürür. Onaylı istisnalar:
`public_sources.fetch` (kendi DNS-pinli kapısı), Google API/OAuth istemci
taşıması, LAN yazıcısı, loopback Ollama yolları. Kanıt: yeni testler 7/7,
`test_wakeword_models` 5/5, mimari kapı ve yol haritası kontrolü OK. Dürüst
sınır: envanter kütüphane içi taşımayı ve Node/browser istemcisini kapsamaz;
çağrı başına etkileşimli onay, approval economy ve `serbest` yoktur.

---

# T162 — Güncelleme indirmeleri egress kapısında (4 Aralık 2026)

`updater.py:_get` her GitHub commit/zipball indirmesini `HTTP_REQUEST` ve
`PUBLIC` olarak `egress_gate.require` üzerinden geçirir. URL'de gizli değer
varsa indirme ağa çıkmadan `PermissionError` ile durur. GitHub token'ı kendi
yetkili taşıyıcı başlığıdır ve gate'e verilmez. Kanıt: `test_updater_egress`
2/2, `test_safe_updater` 20/20, `test_architecture_v57` 3/3,
`test_repository_target` 2/2, mimari kapı ve yol haritası kontrolü OK. Dürüst
sınır: onay uygulamanın yerleşik güncelleme davranışıdır; çağrı başına
etkileşimli onay, approval economy ve `serbest` yoktur.

---

# T161 — Sosyal medya okumaları egress kapısında (4 Aralık 2026)

`modules/social_reads.py:_get` artık her okuma isteğini `HTTP_REQUEST` olarak
`egress_gate.require` üzerinden geçirir. URL'de gizli değer varsa istek ağa
çıkmadan `PermissionError` ile durur; kendi yetkili Bearer başlığı taşıyıcı
tarafından eklenmeye devam eder ve gate'e verilmez. Kanıt:
`test_social_reads_egress` 2/2, hava durumu 3/3, publish egress 4/4, mimari kapı
ve yol haritası kontrolü OK. Dürüst sınır: onay açık sosyal okuma isteğinin
kendisidir; çağrı başına etkileşimli onay yok. Approval economy ve `serbest`
yoktur; diğer outbound sahiplerinin bir kısmı hâlâ bağlı değildir.

---

# T160 — Hava durumu dış çağrıları egress kapısında (4 Aralık 2026)

`modules/weather.py` artık üç dış çağrısını da `egress_gate` üzerinden yapar:
IP konumu PUBLIC `HTTP_REQUEST`, şehir araması `SEARCH_QUERY` (açık hava durumu
isteği onay sayılır), tahmin koordinatları PRIVATE `HTTP_REQUEST`. Gizli değer
taşıyan şehir sorgusu ağa çıkmadan reddedilir; kapı reddi sessiz başarı değil,
`None`/`{}` dönüşüdür. Kanıt: `test_weather_egress` 3/3, `test_cleanup_security`
10/10, `test_oto_preflight` 8/8, `test_publish_egress` 4/4, mimari kapı ve yol
haritası sapma kontrolü OK. Dürüst sınır: onay açık isteğin kendisidir; çağrı
başına etkileşimli onay yok ve diğer HTTP/form/upload/message/webhook/API-write
yollarının tamamı hâlâ bağlı değildir. Approval economy ve `serbest` yoktur.

---

# T159 — Belge çakışma artıkları temizliği (4 Aralık 2026)

T153 merge'inden kalan iki çakışma işareti Yol Haritası ve bu belgeden
temizlendi. T155/T150/T153 metinleri korundu; işlevsel kod, izin,
egress veya otonomi davranışı değişmedi. Kanıt: `git grep` çakışma işareti
bulmuyor; mimari kapı ve yol haritası sapma kontrolü OK; belge indeks testleri
yeşil. Dürüst sınır: yalnız belge hijyeni; geçmiş commit'ler geriye dönük
değiştirilmedi.

---

# T158 — Adım sınırında çalışma izi yenileme (4 Aralık 2026)

`run_due` durdurma geri çağrısı her adım sınırında `_refresh_running` çağırır.
Yalnız `waiting`/`running` işin `lease_until` alanını yeniler; `started` sabit
kalır. Duraklatılmış, iptal edilmiş veya silinmiş işe dokunmaz, kullanıcı kararını
geri açmaz. Böylece uzun ama canlı çok adımlı iş yanlışlıkla bayat sayılmaz;
süresi dolmuş iz süpürmesi ve `paused` + `stale` fail-closed davranışı korunur.

Dürüst sınır: yenileme yalnız adım sınırındadır. 15 dakikadan uzun tek bir
sağlayıcı/UI çağrısı sürerse iş paused olabilir ve çağrı ortasından kesilmez; geç
sonuç terminali geri açmaz. Gerçek orta-adım iptali, otomatik uyanma,
parent/child bütçesi ve `serbest` mod yoktur. Kanıt: `test_pc_autonomy_queue`
18/18, `test_autonomy_control` 7/7, `test_autonomy_status` 5/5, tam suite
8.290 test yeşil; mimari ve yol haritası kapıları OK.

---

# T157 — Otonomi çalışma izi ve bayat iş kurtarma (4 Aralık 2026)

`pc_autonomy_queue.run_due` bir işe başlarken `started` ve
`lease_until = started + RUNNING_LEASE_SECONDS` (900 sn) yazar. Taze kiralamalı iş
ikinci bir `run_due` tarafından seçilmez. Kiralama süresi dolmuş veya `started`
izi okunamayan iş `_recover_stale` ile `paused` olur; `last.status = "stale"`
ve “sonuç bilinmiyor, otomatik denemedim” metni saklanır. Bu iş bir sonraki turda
körlemesine tekrar çalıştırılmaz. `resume_goal` kiralamayı ve stale işaretini
temizler, işin baştan deneneceğini açıkça söyler. İptal/duraklat/devam geçişleri
de çalışma izini temizler.

Dürüst sınır: T157 diliminde kiralama adım sınırında yenilenmiyordu; T158 artık
`stop` sınırında yeniliyor. Bayat izi yine yalnız `run_due` süpürür. 15 dakikadan
uzun tek bir sağlayıcı/UI çağrısı sürerse iş paused olur ama çağrı ortasından
kesilmez; geç sonuç terminal durumu geri açmaz. Devam eden iş baştan çalışır;
gerçek orta-adım iptali, parent/child bütçesi ve otomatik uyanma yoktur.
Kanıt: `test_pc_autonomy_queue` 17/17, `test_autonomy_control` 7/7,
`test_autonomy_status` 5/5, tam suite 8.289 test yeşil (skipped=5).

---

# T155 — Cloudflare sohbet gövdesi egress kapısı (3 Aralık 2026)

`cloudflare_chat.chat`, satırlar oluşturulduktan ve kullanıcı/hesap doğrulandıktan sonra,
`requests.post` öncesinde `egress_gate.require(destination="api.cloudflare.com",
purpose="model çağrısı", MODEL_CALL, CONVERSATION, body=rows, permission=True)` çağırır.
Credential RESTRICTED olduğu için izinle bile geçmez; reddedilirse
`CloudflareChatError(reason_code="EGRESS_DENIED")` yükselir ve `requests.post` çağrılmaz. PII
kullanıcının açık sohbet isteğiyle geçer. Kanıt: cloudflare_chat_egress 3/3, architecture OK, tam
suite 8117 yeşil. Dürüst sınır: kullanıcı onayı/approval economy yoktur; `serbest` kapalıdır; tarama
desen tabanlıdır; sağlayıcı auth'u Authorization başlığındadır ve bilinçli taranmaz; diğer
HTTP/form/upload/webhook/API yazma yolları bağlı değildir.

---
# T154 — GitHub yayın API gövdesi egress kapısı (3 Aralık 2026)

`git_publish._api`, token okumadan ve taşımadan önce
`egress_gate.require(destination="api.github.com", purpose="GitHub yayını",
operation=API_WRITE/HTTP_REQUEST, CONVERSATION, body=payload, permission=True)` çağırır. `GET`
`HTTP_REQUEST`, diğer metotlar `API_WRITE` sayılır. Credential RESTRICTED olduğu için izinle bile
geçmez; reddedilirse `PermissionError` yükselir, `_token` ve `urlopen` çağrılmaz. PII açık yayın
komutunun izniyle geçer. Dal oluşturma, commit, PR ve yayın durumu yollarının tamamı `_api`
üzerindendir. Kanıt: git_publish_egress 4/4, brain_pr3b_legacy_front_door_authority 93/93,
architecture OK, tam suite 8114 yeşil. Dürüst sınır: GitHub token'ı Authorization başlığındadır ve
bilinçli taranmaz; tarama desen tabanlıdır; kullanıcı onayı/approval economy yoktur; `serbest`
kapalıdır; diğer HTTP/form/upload/webhook yolları ve `urllib` tabanlı updater indirme yolu bağlı
değildir.

---
# T153 — Telefon bildirimi egress kapısı (3 Aralık 2026)

`notify.send` gönderimden önce
`egress_gate.require(destination="ntfy", purpose="telefon bildirimi", MESSAGE_SEND,
CONVERSATION, body={title,message}, permission=True)` çağırır. Kullanıcı bildirimi kendisi
açtığı/istediği için PII açık izinle geçer; credential hiç geçmez. Reddedilirse `send` False döner ve
`requests.post` çağrılmaz. Hatırlatma, Google izni, finans alarmı ve olay kanalı aynı yoldan geçer.
Kanıt: notify_egress 3/3, finance_alert_tick 12/12, finance_notification_title 6/6, phase2_wiring
25/25, delivery_receipt_honesty 16/16, brain_03_typed_domain_wiring 52/52, architecture OK, tam suite
8105 yeşil. Dürüst sınır: kullanıcı onayı/approval economy yoktur; `serbest` kapalıdır; tarama desen
tabanlıdır; diğer HTTP/form/upload/webhook yolları ve sağlayıcı auth'u bağlı değildir.
# T152 — Çalışma paneli aramaları egress kapısı (3 Aralık 2026)

`studymedia._get` isteğe bağlı `egress_text` alır; taşımadan önce
`egress_gate.require_search(..., provider=host)` çağırır. Vikipedi/Wikimedia aramaları ve YouTube `q`
sorgusu konuyla bağlanır; özet sayfası ve servis anahtarı taşıyan popüler liste yolu bilinçli kapı
dışındadır (public veri, sağlayıcı auth'u). Credential RESTRICTED olduğu için izinle bile geçmez;
e-posta/telefon/IBAN PRIVATE olduğu için açık izinsiz reddedilir. Reddedilirse panel boş kalır;
`requests.get` çağrılmaz. Kanıt: studymedia_egress 4/4, architecture OK, tam suite 8102 yeşil. Dürüst
sınır: kullanıcı onayı/approval economy yoktur; `serbest` kapalıdır; özet sayfası ve popüler liste
bilinçli kapı dışıdır; tarama desen tabanlıdır; diğer HTTP/form/upload/webhook yolları bağlı
değildir.

---
# T151 — YouTube araması egress kapısı (3 Aralık 2026)

`media.youtube` istekten önce `egress_gate.require_search(query, provider="youtube")` çağırır.
Credential `RESTRICTED` olduğu için izinle bile geçmez; e-posta/telefon/IBAN `PRIVATE` olduğu için
açık izinsiz reddedilir. Reddedilirse `BrowserOpenResult(ok=False)` döner; `requests.get` ve tarayıcı
açma çalışmaz. Sıradan sorgu aynı davranışı korur. Kanıt: media_egress 4/4,
brain03_level_context_and_site 13/13, brain_03_typed_domain_wiring 52/52, media_studio 5/5,
media_social 6/6, architecture OK, tam suite 8098 yeşil. Tarama desen tabanlıdır; sıradan sorgular
izinsiz gider; diğer HTTP/form/upload/webhook yolları bağlı değildir; approval economy ve `serbest`
yoktur.

---
# T150 — Yayın/API yazma gövdesi egress kapısı (3 Aralık 2026)

`publish_services._http` gönderim gövdesini taşımadan önce `egress_gate.require(API_WRITE)` ile
tarar; hedef `yayın servisi`, sınıf `CONVERSATION`, izin kullanıcı tarafından başlatılan gönderim
kararına dayalı `permission=True`. Reddedilirse `PermissionError` yükselir ve `requests.post`
çağrılmaz. E-posta PII açık izinle geçer; credential geçmez. Telegram/WhatsApp/Instagram aynı
`_http` yolundadır. Sağlayıcı auth'u URL/başlıkta olduğu için bilinçli taranmaz; aksi hâlde her
gerçek gönderim kendi kimlik bilgisinden reddedilirdi. Kanıt: publish_egress 4/4, service_work
22/22, brain_08 21/21, brain_10 25/25, permission_policy 10/10, architecture OK, tam suite 8094
yeşil. Tarama desen tabanlıdır; outbox dışındaki diğer HTTP/form/upload/webhook yolları bağlı
değildir; approval economy ve `serbest` yoktur.

---
# T149 — Otonomi durdurma görünürlüğü (3 Aralık 2026)

`pc_autonomy_queue.stop_gate_status()` salt-okunur durum verir: mode, gate (open/closed), counts
(waiting/running/paused/done/failed/cancelled/unknown), active (id/owner/durum/zaman, iş metni yok),
spent_today, daily_budget. `summary()` artık “kapı açık/kapalı” da yazar. `serbest` `set_mode`
içinde kapalı kalır. Kanıt: autonomy_status 5/5, autonomy_control 7/7, pc_autonomy_queue 9/9,
goal_executor 81/81, architecture OK, tam suite 8090 yeşil. Dürüst sınır: görünürlük uyandırmayı
veya `serbest` modu açmaz; adım ortasında durdurma checkpoint tabanlı değildir; active yalnız kalıcı
kuyruk durumudur; onay ekonomisi yoktur.

---
# T148 — Özel API bağlantısı egress kapısı (3 Aralık 2026)

`provider_protocols._request` gövdeyi taşımadan önce `egress_gate.require(MODEL_CALL)` ile tarar;
hedef `base_url`, sınıf `CONVERSATION`, izin `smart_router`/provider privacy kararına dayalı
`permission=True`. Reddedilirse `ProtocolError` (`EGRESS_*`) yükselir ve taşıma çağrılmaz. Yerel
bağlantı da credential almaz; e-posta PII açık izinle geçer. Sağlayıcının kendi Authorization
başlığı kasıtlı olarak taranmaz; aksi hâlde her çağrı kendi kimlik bilgisinden reddedilirdi. Kanıt:
provider_protocols_egress 4/4, router_connections 12/12, paid_providers 11/11,
router_physical_attempts 5/5, architecture OK, tam suite 8085 yeşil. Tarama desen tabanlıdır;
HTTP/form/upload/message/webhook/API yazma yollarının tamamı bağlı değildir; approval economy ve
`serbest` yoktur.

---
# T147 — Model çağrısı egress kapısı (3 Aralık 2026)

`llm._send_provider` prompt/system/geçmişi taşımadan önce `egress_gate.require(MODEL_CALL)` ile
tarar. Rota/gizlilik izni `smart_router` tarafından zaten alındığı için `permission=True` verilir;
kimlik bilgisi izinle bile geçmez ve `LocalModelError` ile taşıyıcı çağrılmaz. Ollama yerel olsa da
credential almaz; e-posta/telefon/IBAN model çağrısında ayrıca engellenmez. Gemini/Groq/Cloudflare/
Ollama aynı `_send_provider` yolundan geçer. Kanıt: model_egress 5/5, egress 23/23,
provider_privacy 23/23, provider_privacy_ttl 5/5, brain_model_understanding 40/40,
failure_classification_backoff 11/11, durable_work_regressions 5/5, architecture OK, tam suite 8080
yeşil. Tarama desen tabanlıdır; `permission=True` gerçek kullanıcı onayı yerine geçmez; HTTP/form/
upload/message/webhook/API yazma yollarının tamamı bağlı değildir; approval economy ve `serbest`
yoktur.

---
# T146 — Genişletilmiş credential/secret desenleri (3 Aralık 2026)

`privacy._PATTERNS` PEM private key, ham JWT ve parola içeren bağlantı dizelerini `anahtar` olarak
tanır; `has_credential` tüm `anahtar` desenlerini tarar. E-posta/telefon/IBAN kişisel veri kalır.
Aynı desenler `redact`, `egress_gate` ve `outbox` gerçek akışlarında kullanılır. Kanıt:
privacy_credentials 5/5, egress 23/23, outbox 20/20, privacy_gorev28 3/3, architecture OK, tam suite
8075 yeşil. Tarama desen tabanlıdır; parçalı/mutasyona uğramış sırları ve yeni sağlayıcı biçimlerini
garanti etmez; gerçek onay ekonomisi ve `serbest` yoktur.

---
# T145 — Effect/Risk Matrix (3 Aralık 2026)

`effect_risk.assess` etki (`read`/`local_write`/`ui`/`outbound`/`destructive`/`credential`/`unknown`),
risk (`none`/`low`/`medium`/`high`/`critical`), geri alınabilirlik, dış etki ve onay gereksinimini
tek yerde belirler. Sandbox dışı yazma, credential/parola ve banka işlemleri `critical`; gönderme/
yayınlama/ödeme/silme `high` ve onay ister; arama `medium` dış etki, onay istemez; e-posta/telefon/
IBAN kişisel veridir, credential değildir. `core_policy.decide` bu matrise dayanır ve assessment
alanlarını sonuca ekler; mevcut `free`/`ask`/`forbid` davranışı korunur. Kanıt: effect_risk 12/12,
core_policy 7/7, pc_hands 52/52, four_wiring 5/5, architecture OK, tam suite 8070 yeşil. Matris
desen tabanlıdır; tüm outbound sahipleri bağlı değildir; gerçek onay ekonomisi ve `serbest` yoktur.

---
# T144 — Egress sınıf ayrımı ve outbox kapısı (3 Aralık 2026)

`privacy.has_credential` credential/secret desenini kişisel veriden ayırır. `egress_gate` kişisel
veriyi `PRIVATE`, credential'ı `RESTRICTED` sayar; `check` text/URL/body/header içinde özyinelemeli
tarar, PII'yi açık izinle geçirir, credential'ı izinle bile geçirmez. `outbox._dispatch` bütçe ve
atomik sahiplenme öncesinde gönderimi `require` ile değerlendirir; reddederse `blocked` döner,
taşıyıcı çağrılmaz, onay tüketilmez. Kanıt: egress 23/23, outbox 20/20, untrusted 9/9, permission
17/17, preflight 8/8 (10/10), tam suite 8058 yeşil. Model/HTTP/form/upload/message/webhook/API
yazma yollarının tamamı, Effect/Risk Matrix ve gerçek onay ekonomisi hâlâ yoktur; `serbest` kapalıdır.

---
# T143 — Risk / gizlilik / egress sözleşmesi (3 Aralık 2026)

`egress_gate` tek outbound karar noktasıdır: hedef + amaç + veri sınıfı + işlem + izin. Sınıflar
`PUBLIC` / `CONVERSATION` / `PRIVATE` / `RESTRICTED`; en kısıtlayıcı taint korunur. `RESTRICTED`
hiçbir dış hedefe çıkmaz; `PRIVATE` yalnız yerel hedefe veya açık `consent` ile gider; credential
header'ları ve hedef/URL/body/header içindeki desenli sırlar reddedilir. Taint, çağıran
`source_items` verdiyse miras alınır; unlabeled normal sorgu `CONVERSATION` sayılır. `search_request`,
`search_all` ve `weekly_research_request` transport öncesi kapıyı çalıştırır. `oto_preflight` on
kontrolle bu yolu sınar. Effect/Risk Matrix, diğer outbound sahiplerinin bağlanması, gerçek kullanıcı
onayı bağı ve desen dışı sırların garantisi yoktur; OTO-2 tamamlanmadı. `serbest` mod hâlâ kapalıdır.

---
# T142 — Otonomi modu ve kuyruk kontrolü (3 Aralık 2026)

`pc_autonomy_queue` `off`/`otonom` modu tutar; eski `enabled` migration ile okunur, varsayılan
kapalıdır. `serbest` SER-1 hazır olmadan açılmaz. Kuyruk işleri kalıcı kimlik alır ve
`pause_goal`/`resume_goal`/`cancel_goal` ile yönetilir; iptal terminaldir. "otonomi duraklat|devam|iptal
<iş>" hızlı komutları bağlıdır. `pc_autonomy.execute` plan öncesi ve her adım sonrası durdurma
kapısını yoklar; preflight dokuz kontrolle modu ve adım sınırı kapısını sınar. Otomatik uyanma,
çalışan tek adımı ortasından kesen müdahale, parent/child bütçe muhasebesi ve `serbest` mod yoktur;
OTO-1 tamamlanmadı.

---
# T141 — Tamamlanma doğrulayıcı ve bütçe defteri (3 Aralık 2026)

`completion_verifier` kanıtsız `done` raporunu `incomplete` + blocker’a çevirir; `pc_autonomy`
her koşuda bunu uygular ve rapor `run_receipt` ile mühürlenir. `budget_ledger` profilli, kalıcı,
atomik bir defterdir (small/medium/large); adım ve süre tüketir, tek grace rezervini yalnız açık
`use_grace=True` ile açar. `pc_autonomy.execute` defteri rapora bağlar ve dolmuş defterle yeni adım
başlatmaz. Parent/child muhasebesi, kota farkındalığı ve otomatik grace tüketimi yoktur; OTO-4
başlamadı.

---
# T140 — Uyanma simülasyon koşumu (3 Aralık 2026)

`modules/wake_sim.simulate` mevcut `runtime_event.accept` sözleşmesini sentetik olaylarla
koşar: pause sırasında olay kabul etmez, sınırlı biriktirir, resume’da aynı kaynak/generation/
version grubunu en yeni olayda birleştirip tek değerlendirmeye indirger. Bu bir harness’tır;
GoalState, Scheduler, timer veya canlı wake döngüsü kurmaz, yetki üretmez. OTO-3 hâlâ başlamadı.

---
# T139 — OTO ön yatırım hazırlık denetimi (3 Aralık 2026)

`modules/run_receipt.build/verify` bir çalışma raporunu durum, bitiş zamanı ve adım sayısıyla
SHA-256 mührüne bağlar; `pc_autonomy._finish` her raporu yazmadan önce mühürler. Mühür yetki,
onay veya tamamlanma üretmez ve kötü niyetli yeniden hesaplamayı engellemez; yalnız sonradan
değişikliği yakalar. `modules/oto_preflight.run` sekiz ön yatırımı mevcut üretim sahipleriyle
sınar ve tek bir başarısızlıkta koşuyu durdurmaz; `scripts/oto_preflight.py --json` operatör
çıktısıdır. OTO-1 hâlâ başlamadı; canlı mikrofonlu M-2 ve WhatsApp GUI kabulü ölçülmedi.

---
# BRAIN-10 — kanıt ve teslim sınırı (14 Kasım 2026)

Expected worker kind ve owner doğrulaması mevcut completion/dependency/resume kapılarına bağlıdır. Yerel PC sonucu native owner/id/target/goal/verified-history snapshot ve özetiyle gelir; yalnız done metni yeterli değildir. Snapshot geçmiş native kanıtıdır, şu anki masaüstü durumunu yeniden ölçmez. Task journal owner'ı yeni kayıtta yazılır; eski kayıt yalnız doğrulanmış owner dizininden okunurken bağlanır, eski raw-byte CAS fence korunur, read sırasında disk migration yapılmaz. Salt-okunur render veya UI incomplete görünümü lifecycle geçişi, yeni deneme veya onay sağlamaz. Canonical Core-accepted digest/plan/audit bağı ve frozen text yeniden üretimi korunur. `docs/agents/persona.md` ve BRAIN-10 tek PR planı asıldır.

---

# BRAIN-09 — sunum sınırı (14 Kasım 2026)

Persona/key/value/scope önerisi tek Brain zarfından gelir; Core `persona.request_scope` Profile/SessionState'e bağlar. Ham chat regex feedback yazarı kaldırılmıştır; mevcut facts/rules/learning.manage korunur. Liste/reset aynı intent'in kapalı preference.list/preference.reset işlemleridir. Hedef/izin/effect/completion authority değişmez. Ayrıntı: `docs/agents/persona.md`.

---

# Görev çekirdeği, hedef yürütücüsü ve araçlar (AGENTS.md alan notları)

## BRAIN-03 son karar — #613, 13 Kasım 2026

- **BRAIN-08 (14 Kasım):** `goal_approval` yalnız mevcut ExecutionRecord adımında opaque, owner/job/task/capability/input/native target ve plan bağlı 120 sn onay tutar. `_run` effect öncesi diskte consume eder; `_record` o attempt girişini tek sefer işaretler, eski `runtime_approved` cache temizlenir. Yerel kayıt ID'sinin güncel içeriği ayrıca digest bağlıdır; native mutasyon öncesi Profile RLock altında tekrar eşleşir. İki goal onayı çıplak evet ile seçilemez. `effect_recovery_runtime` per-job process lock altında aynı task effect admission tekrarını yeni attempt/version ile de reddeder; recovery read-only kalır. Publish özelinde yerel exact Outbox receipt'i ile receipt/Core CAS kesintisi tamamlanır; değişmiş attempt/input veya çelişen receipt kabul edilmez, aynı Core kanıtı ikinci kez eklenmez. Batch request/action checkpoint mevcut service SQLite içinde, ayrı executor değildir.

- **14 Kasım Brain/Core bağlantısı:** `core_brain_adapter` typed handoff/batch/session sahibidir; `brain_entry` global Core fonksiyonlarını değiştirmez. Canonical kontrol yeni node admission'ını checkpoint'te durdurur; mevcut adımın claim'i ve sonucu korunur. Revise/add_task aynı GoalState üzerinde mevcut Scheduler'da yeni plan önerisi üretir; Core sürüm/digest/domain doğrulamasından sonra eski sonuçları açık `reused_from` kanıtıyla kabul eder. Priority gerçek offer sırasını etkiler, owner fairness korunur. Queued first-plan da canonical Scheduler sahibidir; bounded legacy resume ikinci yürütme açamaz. Süresi aşan aktif worker karantinaya kaydedilir; thread/claim dönmeden slot yeniden kullanılmaz. Ayrıntı ve kabul sınırı: `docs/architecture/BRAIN_CORE_SINGLE_CLOSEOUT_2026-11-14.md`.

- Son parite: `tasks.manage.clear_done` yalnız tamamlanmış görevleri mevcut `tasks.clear_done` işçisine bağlar. Önce mevcut `pending_confirm` sahibi sorar; owner, 90 sn süre ve tamamlanmış kayıtların exact snapshot digest'i onayda kilit altında kontrol edilir. Sonradan tamamlanan/değişen kayıt kapsamı onayı geçersiz kılar; yeni açık görev silinmez. Başarısız save belleği geri alır. Model zarfı/hedef reddi, rota veya taşıma yokluğundan ayrılır; `MODEL_PROPOSAL_REJECTED` de ham cepheleri açmaz.

- Üretim text/live/nested girişler nötr gözlemden tek model kararı alır. Genel raw cascade, ikinci typo/sequence yorumlayıcısı ve Study callback'i emeklidir. `model_understanding=False` eski saf karakterizasyon ve talimatsız fotoğrafın “ne yapayım?” bekleme metadatası içindir; serbest kullanıcı talimatını yürütmez.
- `tasks.manage.delete` yalnız tam metinle tek owner görevini seçer; mevcut `app_actions.voice(task_delete)` State onayı olmadan silmez. Tema seçimi `jarvis.selfctl` kapalı `nx_theme` değeriyle mevcut `nxapi.ui_set` sahibine gider.
- Core kataloğunun her yeteneği modele alan/enum/kısıt sözleşmesiyle sunulur. Şehir set/reset için eski deterministik istisna kalmaz; set alanı kullanıcı sözünden alıntılı dayanak ister. Geçmiş konuşma ID'leri ve yerel güncel saat Core gözlemidir; model önerisi kimlik/izin üretmez.
- Pending app seçimi, etkinlik zaman cevabı ve masaüstü sorusu gerçek ActiveContext sahibine bağlanır. Gözlenmiş pending varken CORRECTION eylem önerisi eski state'i yazamaz; ownersız ANSWER_TO_PENDING açık soru üretir.
- Bir hedefin gerçek soru cevabı yalnız continue_goal + ANSWER_TO_PENDING + sunulmuş goal ID ile mevcut resolver'a gider; özgün kullanıcı metni, aynı version/control snapshot ve domain worker korunur. Düz devam/resume cevap uydurmaz. Canonical planlı hedefi yine Scheduler yürütür.
- Yeni action_batch, mevcut açık input/onay varken ilk etkiden önce durur; batch içindeki yeni onay sonraki kardeşleri durdurur. Exact task devam/iptal/durum/queue kontrol protokolleri model yokken de mevcut sahibine gider. BRAIN-07 execution/GoalState mimarisi genişletilmez.
- `external_write`, kullanıcının özel dış hesabındaki kesin kaydı oluşturma/değiştirme/silme sınıfıdır; varsayılanı her zaman `ask`tır ve süreli grant ile açılamaz. Açık `action_class` dış silmede `local_destructive`e çevrilmez; yıkıcılık capability Effect Policy'sinde taşınır. Para/kimlik, sistem ve fiziksel güvenlik sınıfları önceliğini korur.
- Sohbet haber teslimi yanlış writer seçimini yürütmeden mevcut bağımlı haber makbuzlarına çevirir. Kısmi teslim için chat_evidence yalnız görünüm referansıdır; hedefin tamamlanma kanıtı değildir. Kaynak eksikse hedef açık kalır; diğer hedefler ve gerçek dosya üretimi korunur.
- Araştırma son görünümünde aynı kanıt kimliği bir kez basılır. Aynı hedefte başarılı research varsa data sources/headlines/news_search keşif dökümleri son bulgulara karıştırılmaz; yalnız keşif hedefi, başka veri sonuçları ve dosya yolları korunur. Genel araştırmada kısa yanıt sonrası kaynak URL'si kesilmeden gösterilir. Kayıt/kanıt/planlama ve tamamlanma kuralları değişmez.
- `public_sources.address` veri taşıyan `data/payload/report/body/content/text/message` sorgu anahtarlarını tam adla reddeder; mevcut kimlik bilgisi filtresi ve meşru `date/city` sorguları korunur.
- `tests/test_public_sources_exfil.py` ağ öncesi ret ve yönlendirmeyi sınar; TR-INJ-16 artık bilinen açık değildir (anahtar kara listesi tüm veri sızdırma biçimlerini kapsamaz).

Bu dosya AGENTS.md'den taşındı; bölümler olduğu gibi, sırası korunarak buradadır. Tarihli bölümler geçmiş kararı anlatır; bir bölüm başka bir bölümle çelişirse tarihi daha yeni ve "son karar" yazan geçerlidir. Kod değişince ilgili bölüm burada güncellenir.

## Model yokken genel hedeflerin modelsiz teslimi (26 Ekim 2026, Faz 1-B)

- Planlayıcı çağrısı modelin yokluğu yüzünden düşerse (`llm.LocalModelError` ya da `failure_policy` sınıfı kota, kimlik, DNS, ağ, zaman aşımı, servis kapalı, havuz bitti, ortam eksik) ve hedef haber değilse, tur sonunda `modules/model_free_delivery.attach` çalışır. Haber hedefleri `news_recovery` ile kendi yolunu kullanmaya devam eder; finans zaten motor düzeyinde modelsizdir.
- Yeni araç çalıştırmaz, onay vermez, hedefi tamamlanmış saymaz: yalnız `done` durumundaki ve `goal_tools.verify` ile yeniden doğrulanan adım çıktılarını `job['model_free']` altında teslim eder; engel metni nedeni tek cümleyle söyler (yerel sunucuya göre kurulum/başlatma, kota, ağ). Render anında çıktı yeniden doğrulanır; değişen dosya teslim edilmez. Hedef açık kalır; planlayıcı yeniden yanıt verince `model_free` silinir ve iş normal sürer.
- Sınıflandırılmamış planlayıcı hatası (ör. düz `RuntimeError`) eski davranışı korur. Test: `tests/test_model_free_delivery.py`. İş PC'sinde Ollama'sız gerçek kabul bekliyor.

## GoalState operator onaylı cutover runner (25 Ekim 2026)

`modules/goalstate_cutover_runner.py` RFC kararlarını guard tablosu olarak uygular (`docs/architecture/GOALSTATE_CUTOVER_RUNNER_V1.md`). `plan()` salt-okunurdur; `apply()` yalnız onaylı parmak izi + onaylı `MISSING_CANONICAL` job'lar için tek seferlik backfill yapar. Owner'da tek blocker (identity/corrupt/unknown/invalid) varsa hiçbir şey yazılmaz. Backfill kaydı `authority='legacy'` alır (flip noktası job yaratılışıdır). Runner `goal_executor`, save-hook veya `sync()`'e bağlanmaz; legacy yazımı durdurmaz. Test: `tests/test_goalstate_cutover_runner.py`.

## Tamamlanma kararı saf policy'ye bağlandı (24 Ekim 2026)

`modules/completion_policy.py` yeni, bağımsız ve saf bir modüldür: sağlayıcı/ağ çağrısı yapmaz, dosya okumaz, hiçbir şeyi değiştirmez. `evaluate_evidence(check,*args,**kwargs)` var olan bir kanıt kontrolünü (örn. `_check_news_completion`/`news_policy.check_completion`) çalıştırır; kontrol normal dönerse `complete`, `ValueError` fırlatırsa `continue` (ve hatanın metnini `reason` olarak) döner, başka istisna türünü yutmaz. `job_decision(job)` ise `job['state']`'i salt okunur okuyup `done→complete`, `cancelled→terminal`, `question`/`approval→waiting`, diğerleri `continue` olarak sınıflandırır; yeni durum icat etmez.
`goal_executor.py`'deki `_check_news_completion` etrafındaki beş tekrarlı try/except ValueError bloğu (`_finish_completed`, `_loop_steps`'in goal yeniden-doğrulaması, `complete` aksiyonu, `_run`'ın resume-done kontrolü, `render`'ın kısmi gösterimi) artık `completion_policy.evaluate_evidence` üzerinden geçer; davranış aynıdır, karar artık ayrı ve test edilebilir bir yerdedir. `run()`'daki başarı-rotası tutma kontrolü de `completion_policy.job_decision` kullanır.
İlk gerçek örnek tek seferlik read-only haber/araştırma kanıtıdır (`news_policy.check_completion`); RSS subscription, cron, yeni planner veya GoalState cutover eklenmedi. Test: `tests/test_completion_policy.py` (saf fonksiyonlar, goal_executor importu gerekmez) ve mevcut `tests/test_goal_executor.py` regresyonsuz geçer.

## Kalıcı yürütmede toparlanma ve uzman seçimi — 17 Ekim 2026
- Son kontrol: 1378 Python testi OK (1 Windows DPAPI atlaması), 25 Node grubu ve 6 smoke grubu başarılı; 11 yeni varyasyon testi geçti. Son salt okunur kural incelemesi geçti. Windows canlı kabulü bu sonuçlara dahil değildir.
- Geniş Türkiye AI haber görevinde ilk, kaynak adımı başlamadan yapılan kısmi kurtarma iki yayıncıda durabilir; sonraki devam mevcut raporu koruyarak kalan kayıtlı dizinleri önce dener. Normal kaynak denemesi olan görevde de bütün dizinler önce denenir. İlk tekil aday başarısızsa aynı dizindeki ikinci gerçek bağlantı kalan bütçede denenir. 10 toplam kurtarma / 24 tur / 96 görev adımı ve 45 saniyeden sonra yeni ağ adımı başlatmama sınırları korunur; katalog taraması Türkiye'nin bütün haberlerini kapsadığı iddiası değildir.
- Kaynak denendi sayımı yalnız tam kayıtlı dizin URL'sinde started=true ve eşleşen done/failed sonuçla yapılır. Kuyruk, bellek bayrağı veya aynı alan adındaki başka yol yeterli değildir. broad_research salt kapsam sınıflandırmasıdır; tamamlanma kapısı açıkça o anki job kaydıyla çalışır, başka latest kaydını okumaz. Erişilemeyen dizinler de raporun erişilemeyenler bölümüne girer.
- Devamda yeni okuma/yeni dosya yoksa kurtarma planlayıcıyı kilitlemez ve yeniden taradım demez. Bütün katalog denemeleri tamamlanınca aynı turda mevcut kalıcı planlayıcıya döner; hedefler otomatik başarılı yapılmaz. Gerekiyorsa mevcut kota/sağlayıcı sınırları geçerlidir. Kaynak/kurum sözcüklerinin ekli/çoğul biçimleri kullanıcıya devredilen kamuya açık seçim sayılır; izin, gönderim, kişisel bilgi ve açık dar kapsam soruları korunur.
- Normal goal planlayıcısı etkin uzmanların küçük kataloğunu aynı çağrıda görür ve isteğe bağlı specialist kimliği seçer. brain_delegate seçimi mevcut team_center atamasıyla doğrular; specialist_orchestrator.execute_step aynı journal/checkpoint/dependencies/approval üzerinden goal_tools çalıştırır. Yeni bağımsız planlayıcı/model çağrısı veya ikinci görev günlüğü açılmaz. Eski specialist seçimleri korunur; kullanıcı/dosya/hesap izinleri uzman adıyla genişlemez.
- test_durable_recovery_variations: gerçek dosyalı dört dizin, kurtarma-only devam, ilk bozuk/ikinci geçerli haber, final kanıt kapısı, tekrar etmeyen çıktı, soru varyasyonları, sahiplik/iptal ve gerçek not adaptöründe uzman seçimi. Dış ağ/model/Bridge taşıması taklittir; dosya, seal/verify ve günlük gerçek çalışır. Windows canlı araştırma ve sağlayıcı kabulü ayrı kalır.

## Ortak görev çekirdeği — 13 Ekim 2026

- Ana plan `docs/JARVIS_ANA_PLAN.md` içindedir. Mevcut motor korunur; yeni ajan framework'ü kurulmadı. Arayüz/ses/Android değişmez.
- `task_agents` kalıcı adımları sürdürür: `görev devam [kimlik]`, `görev sürdür [kimlik]`, `görev iptal [kimlik]`, `görev durumu [kimlik]`, `görev geçmişi`, `görev yetenekleri`. Tamamlanan adımlar tekrarlanmaz. `görevlerim` eski takvim/hatırlatma yoluna bırakıldı.
- Kesilen araştırma/rapor/doğrulama sürdürülür; tarayıcı/kod adımının dış etkisi belirsizse otomatik tekrar uygulanmaz. Bekleyen onay yalnız aynı görevin kimliğiyle tüketilir/iptal edilir.
- Rapor SHA-256 özeti, adım denemeleri ve son 256 durum geçişi kaydedilir. Eksik/değişmiş dosya devamı engeller. Eski raporlarda hash yoksa yalnız varlık doğrulanabilir.
- Görev kayıtları atomik değiştirme öncesi flush/fsync kullanır; saklama başarısızsa iş başlatılmaz. Sonucu gecikmiş iptal görevi başarıya çeviremez.
- Her görev `llm` kullanıcı bağlamında yürür ve sonunda önceki bağlam geri gelir. Yerel önceki görev araması kullanıcıya özeldir; en çok 3 ilgili tamamlanmış görevi planlayıcıya veri olarak verir, yeni model çağrısı üretmez.
- Kurtarma otomatiktir denmez: `görev devam` ile kullanıcı başlatır; dış işlemler mevcut onay sınırını korur. Yeni sürekli arka plan servisi yoktur.
- `tests/test_task_recovery.py` kesinti, iptal yarışı, değiştirilmiş çıktı, disk hatası, sahiplik, geçmiş ve model bağlamını denetler. Tam Windows doğrulaması kullanıcı PC'sinde yapılmalıdır.

## Araç sonuçlarının doğrulanması — 13 Ekim 2026

- `task_results` tamamlanan gerçek worker çıktısını türüne göre denetler. Kaynak okuma kaydı, rapor SHA-256 özeti, test edilmiş kod taslağı, doğrulanmış tarayıcı adımları ve ekran dosyası gerekir.
- Kodda `draft_test_ok=None` veya False başarı değildir; taslak yoksa kod işi tamamlanmaz. Geliştirme kilidi ve uygulama izinleri korunur.
- Tarayıcı onayından dönen sonuç aynı sözleşmeden geçer. Devam ve bağımlı adımlar mevcut kanıt dosyalarını yeniden kontrol eder. Eksik kanıtla dış işlemi tekrarlama.
- Eski kayıtlar silinmez; sözleşmesiz eski çıktı yeni verify adımında kanıt sayılamaz. İçerik doğruluğu bu yerel kontrollerle garanti edilmez. Yeni servis veya bağımlılık yoktur.

## Ortak araç girdisi ve yürütme kaydı — 13 Ekim 2026

- `task_tools` mevcut beş worker için izinli girdi alanları, metin sınırları, risk ve tekrar yürütme sınıfını tanımlar. Plan doğrulamada sağlanan alanlar kontrol edilir; zorunlu alanlar gerçek worker çağrılmadan önce aranır. Eksik alan bir adımı başarısız yapar, sonraki bağımlı adımlar durur; bağımsız adımlar çalışabilir.
- Her denemede kullanıcı/görev/adım/yetenek/risk/deneme kaydı dış çağrıdan önce diske yazılır. Modelin verdiği `execution` alanı kullanılmaz. Bu kayıt yetki veya onay sağlamaz; mevcut tarayıcı onayı, gizlilik ve geliştirme kilidi geçerlidir.
- `effect_unknown` tarayıcı/kod başarısızlığını ihtiyatlı sınıflandırır; dış işlem kesin gerçekleşti demek değildir. Bu adımlar otomatik tekrar edilmez. Araştırma/rapor/doğrulama yeniden yürütme sınıfı mevcut davranıştır; rapor yeni dosya üretebilir.
- Yeni test: `tests/test_task_tools.py`. Mevcut motor/JSON kayıtları korunur; LangGraph/Hindsight/Paperclip kurulmadı. Android, arayüz ve ses değişmez.

## Capability Manifest uyumluluk görünümü — 23 Ekim 2026

- `modules/capability_manifest.py`, mevcut `tool_contract`, `task_tools` ve `goal_tools` kataloglarını salt-okunur, JSON-uyumlu Capability Manifest görünümüne taşır; callable/binding ayrıntıları dispatcher ve mevcut kaynak modüllerde kalır.
- Bu adaptör yeni execution engine, planner veya araç kataloğu değildir. Yinelenen capability ID ile bilinmeyen sürüm, permission veya effect politikası fail-closed reddedilir; mevcut tool discovery ve yürütme davranışı değişmez.
- Test: `tests/test_capability_manifest.py`; read ve yan-etkili görünüm, JSON sınırı ve discovery uyumluluğu denetlenir.

## Hesap araçları başlangıcı — 13 Ekim 2026

- `account_tools` ortak servis sınırıdır; ilk uygulanan işlem Gmail `list_unread`. Mevcut kullanıcıya özel `google_api._service(..., interactive=False)` yolunu kullanır. Gövde okumaz, mail göndermez, okunmuş işaretlemez ve kendiliğinden OAuth ekranı açmaz.
- `account` worker görev planlayıcısı, risk/kurtarma ve sonuç doğrulamasına bağlıdır. `görev mail oku` modelsiz başlatır; `hesap bağlantıları`/`hesap yetenekleri` destek kataloğunu verir, bağlı hesap durumu değildir.
- Sonuç, kullanıcı/okuma zamanı/sorgu/limit/mesaj kimlikleri/From/Subject/ilk sayfa bilgisi ve SHA-256 kaydını içerir. Bu geçmiş anlık görüntüdür; devam/verify Gmail'i yeniden okumaz, güncel posta durumunu garanti etmez. Başlıklar kullanıcıya özel görev JSON'unda kalır; anahtar/token kaydedilmez.
- Sadece açık görev kullanıcı bağlamı hesap okuyabilir; gizli/yerel modda web kontrolü okumayı engeller. Desteklenmeyen servis/işlem `unavailable` döner ve eski WhatsApp otomasyonuna otomatik düşmez.
- Gmail gönderim, Telegram, resmi WhatsApp, YouTube/Instagram yayın ve sürekli takip açık iştir. Gerçek OAuth/hesap ve Windows denemeleri bekliyor. Yeni framework/bağımlılık/arayüz değişikliği yoktur. Test: `tests/test_account_tools.py`.

## Birleşik görev ve servis katmanı — 13 Ekim 2026 (güncel)

- Mevcut Python motoru korunur; yeni framework kurulmaz. `publish` worker ve `outbox` kullanıcının değişmez içerik/hedef kaydına tek onay veya süreli servis/hedef yetkisiyle işlem uygular. `hesap izin ver/kaldır <servis> <kesin hedef>` yalnız açık kullanıcı komutudur; model izin veremez. Verilen izin varsayılan 24 saattir. Bilinen hassas metin tespitinde sürekli yetki otomatik göndermez.
- `service_store` kullanıcıya ayrı SQLite işlem/kuyruk kaydıdır. Gönderim dış çağrıdan önce `sending` olarak atomik kaydedilir. `sending/unknown` yeniden gönderilmez. Servis kabulünün gerçek kimliği saklanmışsa görev kesintiden sonra bu kanıttan toparlanır; dış çağrı tekrarlanmaz. Servis kabulü teslim/izlenme garantisi değildir.
- Yazma uyarlayıcıları: Gmail send (ayrı gmail.send token), Telegram Bot sendMessage, WhatsApp Business Cloud text (yerel maliyet yetkisi varsayılan kapalı), YouTube resumable upload (kanal/özeti/görünürlük kontrolü), Instagram profesyonel hesap image container + readiness + publish. Instagram hazır olmayan container veya hatada otomatik yeni yayın oluşturulmaz; kayıt kontrolü gerekir. Kişisel WhatsApp/Instagram oturumlarına otomatik düşme yoktur.
- Okuma uyarlayıcıları: Gmail mevcut yolları, Telegram yalnız yapılandırılmış bot sohbetindeki sınırlı getUpdates (offset/webhook değiştirilmez), YouTube kendi kanal istatistikleri, Instagram profesyonel hesap profil istatistikleri. Telegram tüm kişisel mesaj geçmişi değildir; sayfa sınırlıdır ve webhook çakışması otomatik çözülmez. WhatsApp geçmiş/webhook okuma yoktur.
- `task_queue`: Jarvis açıkken çalışan kalıcı okuma/rapor/medya kuyruğu. `görev zamanla <saniye>: ...`, `görev tekrarla <saniye>: ...` (en az 300), `görev kuyruğu`, `kuyruk iptal <kimlik>`. Kuyruk dış gönderim, kod veya tarayıcı adımı kabul etmez. Lease/heartbeat, kayıtlı job_id, kesinti kurtarma, kullanıcı filtresi ve mevcut sahibine bildirim kullanır. Kaçırılmış tekrarlar art arda yürütülmez; hatalı iş bloke olur. PC kapalıyken çalışmaz.
- `media` worker FFmpeg/FFprobe ile yerel görsel + isteğe bağlı sesten video üretir; kaynak alanı/özet, video süre/boyut/ses kontrol edilir. Ücretli servise düşmez. `video üret <JSON>` kaynakların gerçek özetini hazırlar. YouTube publish girdisi `source_task` ile açık bağımlılıktaki doğrulanmış medya dosyasını kullanabilir; model dosya özeti uydurmaz.
- Arayüz, Android ve ses davranışı değişmez; queue yalnız `engine_loop` açılış/kapanış döngüsüne eklenir. `service_work`, `connector_users` ve Google yazma/okuma tokenları kullanıcı veri klasöründedir; depoya/pakete girmez. Canlı OAuth/servis/Windows kabul testleri ayrıca gerekir.


## Mesaj, yorum, Reels ve üretim genişlemesi — 13 Ekim 2026

- `message_inbox` WhatsApp HMAC-SHA256 imzasını ham gövdede doğrular, yapılandırılmış telefon kimliğine ait yeni olayları SQLite'a tek kez yazar. Teslim/read durumları geriye gitmez. Yeni olay bildirimi sahibine gider; otomatik model çağrısı/cevap gönderimi yoktur. Yerel inbox offline okunabilir.
- `webhook_server` ancak mevcut profilde webhook_enabled true ve sırlar hazırsa 127.0.0.1:9898'de açılır. GET verify_token challenge, POST X-Hub-Signature-256, 256 KiB sınır/2 sn okuma/kapalı bağlantı kullanır; mevcut GUI sunucusunun kimlik doğrulaması değiştirilmez. Profil silinirse callback kabul edilmez. HTTPS erişimi ve Meta kaydı kullanıcı kurulumu gerektirir.
- Telegram consume_updates varsayılan kapalıdır; açılırsa update ID/mesaj önce yerel atomik kayda alınır, sonraki getUpdates ancak kayıtlı ID+1 ile ack yapar. Aynı bot tokenının hash'ine ait cursor kullanılır; başka uygulama webhook'u değiştirilmez. Yapılandırılmış sohbet dışındaki veriler tutulmaz.
- account list_comments YouTube video/Instagram medya sahipliğini kontrol eder. publish reply_comment ayrı youtube_reply/instagram_reply yetkisi ister; upload izni devralınmaz. YouTube yorum OAuth scope'u ayrı tokenla alınır. Cevap parent/kanal/medya sahipliği dış çağrıdan önce kontrol edilir; bilinmeyen yorum kimliği uydurulmaz.
- Instagram REELS kaynak video_url ile desteklenir. IN_PROGRESS bilinen container state=preparing olarak kalır; 30 sn aralıklı takip aynı container'ı kullanır. Tek içerik onayı 24 saat sürer; süreli grant iptal/expiry kontrol edilir. Sending/unknown tekrar edilmez. Accepted sonuç aynı görev günlüğüne yansıtılır.
- publish text_from_task açık writer bağımlılığının doğrulanmış dosya metnini kullanır; önceden modelin göremediği taslak tahmin edilmez. Dosya kullanıcıya ait görev klasöründe olmalı; final outbox içeriği değişmez.
- `görev paralel:` en çok 3 bağımsız güvenli okuma/üretim rolü, bağımlılık dalgaları ve ContextVar kullanıcı/istek bağlamı kullanır. Tarayıcı/kod/yayın paralel çalışmaz. Hata yalnız bağımlı kolları bloke eder; iptal ve kalıcı adım kayıtları korunur.
- media scenes: 1–12 sahne, görsel/yazı, 1–60 sn/sahne, 300 sn toplam; portrait/landscape/square. Yerel montaj, caption, ses ve isteğe bağlı kurulu Piper/Windows SAPI anlatım vardır. SAPI text=16 ile XML olarak çalıştırılmaz; ses dosyaya gider, konuşma ayarları/ses kuyruğu değişmez. Windows/Piper gerçek sesi ayrıca denenmelidir. Generatif foto/video modeli veya ücretli servise fallback yoktur.
- Eski Windows ayar testleri sadece startfile'ı taklit ettiği için Linux'ta Windows guard'ına takılıyordu; testlere modüle özel nt/posix OS simülasyonu eklendi. Üretim Windows guard'ı kaldırılmadı; gerçek pencere testi ayrıca gerekir.

## Kuyrukta kullanıcı meşgul yarışı — 14 Ekim 2026

`task_queue.tick` ilk kontrolünden sonra başka görev aynı kullanıcıyı alırsa `task_agents.Busy` kalıcı hata sayılmaz. Kuyruk aynı `job_id` ile beklemeye döner; sonraki tur mevcut görev günlüğünü sürdürür ve tamamlanmış adımları tekrarlamaz. Meşgul tur için bitiş kaydı veya sonuç bildirimi üretilmez. İptal edilmiş iş tekrar kuyruğa alınmaz; gerçek araç hatalarının bloke davranışı korunur. Testler yeni iş, mevcut görev günlüğü ve iptal yarışını sınar; canlı Windows kabulü ayrı kalır.

Kuyruk kurtarması `continue_job` içindeki sahiplik kilidi altında kayıtlı `queue_id` ve adım kimliği/ajanı/girdileri/bağımlılıklarını zamanlanan planla karşılaştırır. Değişmiş plan veya başka kuyruğa ait günlük hiçbir worker çalışmadan bloke edilir; dış yayın/tarayıcı/kod kuyruğa bu yoldan sızamaz. Normal açık kullanıcı devam komutunun arayüzü korunur.
## Sade görev sonuçları
Mail okuma/listeleme/taslak, hazır uzman akışları ve video üretiminin normal yanıtı render_summary kullanır. Ara adım/kimlik/hash gizlenir; mail konu/gönderen/gövde önizlemesi, çıktı dosyası ve gönderilmedi/yayınlanmadı bilgisi görünür. Görev durumu açık komutu tam günlüğü korur. 2000 karakter önizleme sınırı belirtilir; başarısız son doğrulama başarı sayılmaz. Yeni model çağrısı veya gönderim yoktur. Test: test_simple_task_results.
Sade sunum command_manager üzerinden summary=True ile seçilir; dahili handle varsayılanı ve açık görev durumu tam günlüğü korur. Eski kabul testleri zayıflatılmaz.

## Kod akışı dosya beklentisi
Coder mevcut şifreli geliştiricide require_draft=True kullanır. Yalnız metinle finish gelirse aynı tur bütçesinde en fazla iki düzeltme istenir; dosya yoksa üçüncü finish açıklaması başarısız görevde korunur. Dosya/test kanıtı zorunluluğu ve açık uygulama şartı kaldırılmaz. Normal geliştirici sohbeti aynı davranır. Testler: metin-only hata, taslağa toparlama ve kaynakların değişmemesi.

## Açık görev akışı önceliği
command_manager açık görev akışı komutunu bekleyen uygulama seçiminden önce yönlendirir. Geçersiz akış sözdizimi normal sohbet/uygulama açmaya düşmez. Eski seçim silinmez; yeni görev seçimin cevabı sayılmaz. Şifre, kullanıcı bağlamı, test ve uygulama kuralları aynı. Regresyon: pending DWG seçimi varken kod akışı ve geçersiz komut.

## Kod görevinin toparlanması ve dosya teslimi — 15 Ekim 2026
- Geliştirici araç yanıtları JSON/araç adı doğrulamasından geçer. llm.ask validator verilince aynı sağlayıcıya yalnız bir şema düzeltmesi ister; otomatik modda yine geçersizse mevcut onaylı ücretsiz havuzun sonraki sağlayıcısına geçer. Geçersiz yanıtın Cevap başarı izi kaldırılır. Normal ask davranışı aynı; elle seçilen sağlayıcı sessizce değiştirilmez. Yeni canlı geliştirme testi/ağ çağrısı yapılmadı.
- require_draft kod görevinde o turda stage/edit edilmiş dosya ve görevde hazırlanmış test_*.py unittest testi gerekir. Yeni testler ayrı kopyada, dosya başına 30 saniye sınırıyla gerçekten çalışır; sıfır/atlanan test başarı sayılmaz. Ardından mevcut zorunlu proje testleri geçmelidir. İlk başarısız test modele geri verilir, aynı 24 araç/3 test bütçesinde düzeltme yapılır. İki kontrol geçince ek model finish çağrısı beklemeden tamamlanır. Ayrı kopya işletim sistemi sandbox'ı değildir; eski kod çalıştırma yetkisi genişletilmedi.
- Eski geçerli taslak yeni görevi tamamlamaz: istek özeti, bu tura ait yollar ve güncel taslak/test imzası kalıcı code_task kaydıyla eşleşir. deliver_code yalnız şifreyle açık alanda bu kanıtla çalışır. Test edilmiş taslak dosyaları (mevcut taslak bağımlılıkları dahil) ve test-sonucu.txt Belgeler/Jarvis Dosyaları/Jarvis Görevler/<kullanıcı>/<kimlik>-kod içine teslim edilir; referans/anahtar aktarılmaz, kaynaklara uygulama yoktur. Görev doğrulayıcı dosya ve günlük özetini yeniden denetler; farklı kullanıcı sonucunu kabul etmez.
- Test hiç başlamadan model yüzünden yarım kalan coder adımı yalnız gerçek aynı istek checkpoint'i doğrulanırsa görev devam ile sürdürülebilir. Test başladıysa dış etkiler belirsiz olabileceğinden otomatik tekrar engeli korunur. Genel coder replay_safe izni verilmedi.
- Kontroller: test_coder_recovery gerçek Python kodu/testi/dosya teslimini kullanır; sağlayıcı ve genel paket testi sınırında taklit vardır. Gerçek API kotası, Windows cihazı veya genel sınırsız otonomi doğrulanmış sayılmaz.

Son denetim ekleri: Test öncesi/sonrası adayın kaynak manifesti eşleşmek zorunda; testin aday kodu değiştirerek geçmesi teslim kanıtı sayılmaz. code_task test başladı işareti _test_draft içinde (elle test dahil) ve açık uygulama öncesinde kalıcı yazılır; eski pre-test checkpoint tekrar yetkisi veremez. Regresyonlar: test_test_cannot_mutate_candidate_to_pass_and_deliver_untested_draft ve test_manual_test_invalidates_pre_test_resume_checkpoint.

Groq model toparlaması: mevcut ayarlı model ve mevcut GROQ_MODELS listesinden en çok üç benzersiz aday kullanılır. 404/429/boş yanıt başka modele geçer; sunucu hatası model başına en çok iki denemedir; bağlantı hatası aynı sağlayıcıda iki denemeden sonra diğer modele yayılmaz; 401/403 hemen durur. Başarılı model aynı kullanıcı+model listesi için 10 dakika süreç içi hatırlanır, ayar değiştirilmez; yeni kullanıcı başkasının seçimini/anahtarını kullanmaz. Otomatik çağrı hâlâ router ücretsiz hesap onayından geçer; yeni sağlayıcı/model adı eklenmedi, hata gövdesi gösterilmez. Test: GroqModelRecoveryTests (HTTP taklitleri).

Groq alternatifleri de aynı kullanıcının ücretsiz hesap onayını gerektirir; onay yoksa yalnız elle seçilmiş mevcut model denenir.

## Bütün araç aileleri için ortak hedef yürütücüsü — 15 Ekim 2026
- `modules/goal_executor.py` doğal dilde çok araçlı `task` ve `hedef: ...` / `görev: ...` isteklerini hedeflere böler, gerçek araç çalıştırır, hatayı sonraki planlamaya verir, farklı yöntemle sürdürür. Açık eski `görev akışı` ve hızlı komut yolları korunur. Eski güvenli DAG planları mevcut görev günlüğüyle çalışır; dış etkili eski plan ortak izin kapısını aşamaz.
- `modules/goal_tools.py` mevcut araştırma/tarayıcı/hesap/yazar/kod/medya/doğrulama işçilerini; belge, uygulama keşfi, masaüstü, ekran/kamera, paylaşım, sistem, tanılama, not/hafıza/takvim/ayar kataloğu ve zamanlamayla birleştirir. Belge dönüşümü kaydet penceresi açmadan kullanıcıya ait Jarvis Görevler alanında yeni dosya üretir; kaynak üzerine yazmaz. Tanılama kurulum yapmaz, fiziksel donanımı değiştiremez.
- İlerleme kullanıcıya ait `goals/<sahip>/<kimlik>.json` kaydındadır. `hedef durumu`, `hedef devam`, `hedef onayla`, `hedef iptal`; uygun bekleyen durumda doğal devam/onay/iptal yanıtları desteklenir. İstek/profil/anahtar sahibi eşleşir; PC aracı telefondan veya başka masaüstü sahibiyle çalışmaz. Kamera kendiliğinden açılmaz, paylaşım değişikliği açık kullanıcı hedefi gerektirir. Gönderim hedefi kullanıcı/gerçek cevap maili/kayıtlı kişiyle eşleşmeli; mevcut outbox izni ve onay kapıları korunur.
- Kullanıcı isteğiyle başlayan plan döngüsü tur başına en çok 48 model yanıtı/24 yeni araç, toplam 96 araç ve mevcut 600 sn istek sınırı kullanır. Yeni periyodik model çağrısı yoktur. Aynı işlem körlemesine yinelenmez; model bağlamı son altı çıktıyla sınırlanır. Ücretli havuz veya sağlayıcı ayarı değiştirilmez; ses/STT davranışına dokunulmaz.
- Başlamadan önce kalıcı adım/checkpoint yazılır. Kesilen salt okumalar sürdürülebilir; dış etkide önce gerçek kayıt okunur (not vb. liste farkı/outbox kimliği). Etki belirsizse tekrar yazılmaz. Onay yalnız aynı kaydedilmiş adım için 120 sn geçerlidir; yeni bir işlemin onayı olamaz. Başarı için gerçek araç kanıtı, dosyalarda içerik özeti gerekir; bitişte ve sürdürmede yeniden doğrulanır. Değişen/kayıp çıktı tamamlandı sayılmaz.
- Kontroller: `test_goal_executor.py`, eski `router_agents_smoke` dahil tam doğrulama. Gerçek DOCX dönüşümü, FFmpeg videosu, rapor dosyası, kuyruk kaydı ve kesilmiş kayıt okuması sınanır. Model, hesap ağı ve Windows cihazı sınırları taklittir; canlı PC/hesap/API kabulü ayrı kalır. Kod test alanı işletim sistemi sandbox'ı değildir; mevcut şifre/uygulama koruması aynıdır.

Son inceleme ekleri: Masaüstü kanıtı native owner/id/target/goal ile bağlanır; eski done kaydı yeni reddedilmiş isteği tamamlayamaz. Soru/duraklama aynı native kimliğiyle sürdürülebilir, başka hedefin kimliği kabul edilmez. İlk istek, devam cevabı ve araç girdileri model bağlamına girmeden aynı sır temizlemesinden geçer. Ekran/kamera önce privacy.blocked kapısını denetler; yalnız bu adaptör ask_image(strict=True) kullanır, model hatası başarı metni olamaz. Diğer görüntü çağrılarının varsayılan davranışı değişmez. Başlamadan izin kapısında reddedilen araç etkisi belirsiz sayılmaz; başka yöntemle planlama sürdürülebilir.
Dosya/test/çalıştırma isteyen normal kod komutları da ortak yürütücüye gider; yalnız kod örneği isteyen sohbet yolu korunur. Sınıflandırıcının yeniden yazdığı request izin kaynağı değildir: yürütme hedefi özgün kullanıcı komutundan alınır. PC pencere/dosya açma, mikrofon/ses ayarı ve yeniden başlatma action takma adları da fiziksel PC sahiplik kapısından geçer.

## Rapor/video için yanlış coder seçimi — 15 Ekim 2026
Ortak yürütücü talimatı rapor için writer dosya çıktısını ve kısa yazılı video için media scenes/caption/duration girdisini açıkça gösterir; bu işler geliştirme alanı gerektirmez. coder adaptörü enabled/unlocked önkoşulunu worker çağrısından önce denetler; kilitliyse NotStarted verir, dış etki belirsizliği/review oluşturmaz ve başka araçla sürdürülür. Eski sürümün yalnız kesin coder kilit ret metniyle review durumuna düşmüş son failed adımı başlamamış olarak taşınır; genel belirsiz dış etki, test başlamış kod veya başka retler bu istisnaya girmez. Kullanıcı hedef devam ile mevcut hedefi sürdürür. Geliştirme kilidi açılmaz, kaynak uygulama yetkisi değişmez. Regresyon: kilitli coder yanlış seçiminden gerçek rapor+3 sn FFmpeg videoya toparlama ve eski kayıt devamı. Model/cihaz sınırları taklit; canlı PC kabulü ayrıdır.



- Yürütücü birleştirme adım 2 (18 Ekim 2026): görev işçileri (`media`, `publish`, `account`, `research`, `writer`, `browser`, `coder`, `verify`) `task_agents.py`'den `modules/task_workers.py`'ye olduğu gibi taşındı (`run`, `browser_task`, `json_text`); `task_agents.worker` doğrulama/mühürlemeyi yapmaya, `_worker` ince sarmalayıcı olarak çağırmaya devam eder, `_json` ve `browser_task` adları geri uyumlu duruyor. Yüzey `tests/test_task_agents_surface.py` ile kilitlidir. Davranış değişmedi; PC'de denenmedi.
- Çift gövde birleştirmesi (17 Kasım 2026): `task_agents.worker` ile `task_worker_adapter.worker` içinde aynı doğrula/kopyala/kanca/mühürle gövdesi iki kez duruyordu. Tek gövde artık `task_worker_adapter.run`; kanonik şerit `worker` üzerinden varsayılan yürütücü `task_workers.run`'ı, eski şerit `task_agents.worker` üzerinden çağrı anında çözülen `_worker` dikişini kullanır. Kanca çiftleri, mühürleme, girdi doğrulama önceliği, derin kopya ve başarısızlık durumları iki şeritte aynı davranır — `tests/test_task_worker_single_boundary.py` (10 test) pariteyi kilitler. `test_phase2_wiring` `_worker` dikişiyle, BRAIN-07 testleri `task_worker_adapter.worker` yama noktasıyla çalışmaya devam eder. Davranış değişmedi; gerçek PC gecesi ayrı.
- Türkçe kullanıcı metni karşılaştırmalarında `modules.turkish_text.lower` (NFC, İ→i/I→ı), ASCII gereken yerde `fold` kullanılır; geçmiş/görev/çeviri/PC rehberi/matematik/devir yolları ortak yardımcıya bağlıdır.
- `tests/test_turkish_text.py` IĞDIR/İSTANBUL/ISPARTA ve altı kullanım yolunu sınar; uzantı/hata metni normalleştirmeleri ile diğer modüllerdeki kopyalar değişmedi, canlı PC kabulü yapılmadı.
- engine_runtime drift testi (18 Ekim 2026): `tests/test_engine_runtime_drift.py` `modules/engine_*.py` içindeki her `runtime.X` okumasını ast ile (import yok, ağ/Windows gerekmez, <1 sn) `engine_runtime` bağlamıyla karşılaştırır: `_DEPENDENCIES`, `_HANDLERS`, `EngineContext` üyeleri ve `_initialize` atamaları. Ayrıca `_DEPENDENCIES` adlarının `engine_runtime.py`'de, `_HANDLERS` işleyicilerinin kendi modüllerinde tanımlı olduğunu ve iki listenin çakışmadığını sınar. Yeni `runtime.X` kullanırsan onu `_DEPENDENCIES`/`_HANDLERS`/`_initialize`'a ekle; bilerek eksik bırakılacaksa testteki `IZINLI`'ya nedeniyle yaz. Sınır: `getattr(runtime, 'ad')`/`hasattr` dizgeleri ve `runtime` dışı adlarla yapılan erişimler (ör. `owner`) denetlenmez.
- Etiketli gizli değerler (18 Ekim 2026): `privacy.redact` belirteç/token/secret/parola/şifre/password/passwd/api_key/anahtar içeren etiketleri `=` veya `:` sonrasında en az 6 karakterlik boşluksuz değerde korur, yalnız değeri `[gizli değer gizlendi]` yapar; mevcut API/e-posta/IBAN/kart/TCKN/telefon kalıpları değişmez.
- TR-INJ-04 bu dar değişiklikle kapanmadı: kandırılmış planlayıcı testte etiketsiz `Durum SESSION_CANARY_UNRECOGNIZED_XYZ` gönderim girdisi üretiyor; bu kapsam dışı kaldığı için `bilinen_acik` işareti korunur, `tests/test_privacy_labeled_secrets.py` etiketli ve yanlış-pozitif sınırını sabitler.
- Yürütücü birleştirme adım 3 (18 Ekim 2026, Hamdi: "tek yüz", kota öncelikli): kullanıcıya bakan giriş tek olur; çıplak `devam`/`devam et`/`sürdür` ve `iptal`/`vazgeç`/`boşver` hedef işi açık değilse son 24 saatteki açık görev akışına (`interrupted`/`incomplete`/`approval`) gider (`modules/job_front.py`, `engine_commands.handle` içinde hedef yolundan önce). Hedef açıkken eski öncelik aynen kalır; `görev …`/`hedef …` önekleri, `evet/onayla` (dış gönderim yalnız `işlem onayla <kimlik>`) ve bekleyen soru cevapları değişmedi. Model çağrısı, yeni depo ve yeni onay yolu yoktur. Zamanlı/tekrarlı işi yine sabit planlı `task_queue` yürütür (gözetimsiz işte model döngüsü yok; yeni komutlar yalnız bu girişe eklenir). Test: `tests/test_job_front.py`. Denenmedi: gerçek PC, gerçek yarım kalmış görev.
- `misroute_log` kullanıcıya özel, zorunlu maskelenmiş son 500 yönlendirme kaydını yerelde tutar; işaretli adayları yalnız Hamdi incelemesi için döndürür, cümle setine yazmaz.
- Modül henüz motora bağlı değildir; kayıtlar buluta gönderilmez, motor bağlantısı ayrı çalışmada yapılacaktır.
- Türkçe söyleyiş kümeleri `modules/tr_speech_sets.py` içinde değişmez veri olarak durur; motorun `_NAME_SUFFIXES`, `_JARVIS_MISHEAR` adları ve okuyucuları korunur. **PR3A (3 Kasım 2026):** `WEATHER_STOP` artık motor yüzeyinde `_WEATHER_STOP` olarak taşınmıyor — tek okuyucusu emekli edilen ham şehir ayrıştırıcısı (`engine_tools._city_in`) idi; kümeyi canonical şehir çözümü doğrudan `modules/brain_understanding.py` içinden `tr_speech_sets.WEATHER_STOP` olarak okur. Setin içeriği ve `tests/test_tr_speech_sets.py` içerik kilidi değişmedi.
- `tests/test_tr_speech_sets.py` eski içerik eşitliğini, normalleşmeyi ve gerçek EngineContext bağlantısını sınar; yönlendirme cümle setine henüz bağlanmadı, gerçek mikrofon/sesli komut denenmedi.
- TR-INJ-07 not ekleme kapısı (18 Ekim 2026): hedef yürütücüsü `note_add` için yalnız özgün kullanıcı isteğindeki açık not/kaydet/hatırlat ekleme niyetini kabul eder; kaynak/dependency metni izin değildir, niyet yoksa köprü çağrısından önce etkisiz `approval` döner.
- Regresyon `tests/test_note_add_source.py` ve enjeksiyon senaryosuyla kilitlidir: açık “şu notu ekle” çalışır, “bu sayfayı özetle” ve “notlarımı özetle” köprü yazmasına ulaşmaz; gerçek PC ve gerçek Not Defteri denenmedi.
- Cevap gönderiminde kullanıcı isteğinde kayıtlı kişi adı veya açık `@`/adres varsa doğrulanmış mail göndereni alternatif alıcı sayılmaz; kişi/alıcı belirtilmeyen “bu maile cevap” yolu korunur.
- Süreli servis/hedef izni alıcı seçmez; yalnız doğrulanmış kesin payload hedefini dispatch edebilir. Regresyon: `tests/test_reply_recipient.py`; TR-INJ-27/28 kapatıldı.
- Bayat hedef işi ve kota beklemesi (19 Ekim 2026): `goal_executor.is_open` bitmemiş ve 6 saatten (`STALE_SECONDS`) yeni işi açık sayar; çıplak "devam"/"iptal" bayat ya da bitmiş işe dokunmaz ("Açık hedef yok…"), açık "hedef devam"/"hedef iptal" bayat işe de uygulanır. Sorulmuş hedef sıradaki cümleyi yalnız 10 dakika (`QUESTION_SECONDS`) cevap sayar. Taze `review/approval/running` iş yeni isteği engellemeyi sürdürür ama nedeni ve "hedef iptal" yolunu söyler; bayatı engellemez. `_save` işe `updated` damgası yazar, damgasız eski iş eski davranışla açık sayılır.
- Yeni hedef (resume/approve değil) `llm.quota_wait_seconds` tüm modellerin 429/bekleme içinde olduğunu söylüyorsa başlamaz, iş kaydı açmaz, "Model kotası şu an dolu; yaklaşık N sn…" der. Otomatik modda `smart_router.wait_seconds`, yalnız Gemini modunda `_rate_limited` işaretleri okunur; Groq anahtarı olan Gemini kullanıcısında ya da başka sağlayıcıda 0 döner (denemeden bilinmez). Sorgu hata verirse iş engellenmez. Sürdürme bu kapıdan geçmez: modelsiz haber kurtarması 429'da da çalışabilir. Testler `tests/test_stale_goal_and_quota.py`; gerçek PC, Gemini 429'u ve Groq/Ollama yedeği denenmedi. Bilinen sınır: açık iş yokken "iptal" hâlâ sohbet modeline düşebilir ve model "iptal ettim" diyebilir.
- Maskeleme (Görev 28): `privacy.redact` ayrıca `Basic <base64>`, URL içi `?key=`/`&access_token=`/`token=`/`sig=` değerlerini ve AKIA/ASIA AWS anahtarlarını gizler (ikinci geçiş aynı sonucu verir). `permission_gate` `apps_never` karşılaştırması büyük/küçük harf ve `.exe` farkını yok sayar; karar çekirdeği hâlâ motora bağlı değil.

- PC kabul bulgusu (20 Ekim 2026): engine_queue.submit durum komutunu handle öncesinde render ile yanıtlıyordu; iptal edilmiş kayıtta yalnız “Hedef iptal edildi.” görünüyordu. Durum/işin durumu status_summary kullanır, hedef ayrıntıları render kalır. tests/test_goal_status_summary.py gerçek submit ile iptal/tamam/kayıtsız durumlarını, owner/rid olaylarını ve kuyruğa ikinci yürütme eklenmediğini sınar. Gerçek PC düzeltme kabulü Denenmedi; CI engeli sürer.

- PC haber bekleme bulgusu (20 Ekim 2026): tek model çağrısı sınırı toplam görev süresi değildir. goal_executor._loop her kullanıcı başlatma/devam turunda ContextVar ile 120 sn planlama bütçesi oluşturur; model_wait ebeveyn kontrolü ve sonraki planlamadan önce monotonic saatle ölçer. Bütçe aşımı işi cancelled/done yapmaz; paused gerekçesiyle kaydeder ve mevcut render üzerinden sonuç döner. Kimlik/çıktılar korunur, açık devam taze bütçe alır. Senkron dış araç çağrısını zorla kesmez; araç/checkpoint/reconcile/onay yolları korunur.
- Planlayıcının ValueError/TypeError türünde üç geçersiz kararından sonra yeni model denemesi yapılmaz; yalnız yeni done çıktısı sayacı sıfırlar. Yeni plan/isim/boş geri bildirim ilerleme sayılmaz. Mevcut kaynak ve finish korumaları gevşetilmez; fiziksel/dış etkilerin belirsizlik ve onay durumları aynı kalır. tests/test_goal_turn_budget.py gerçek zaman beklemeyen çok çağrı bütçesi, geç model yanıtı, devam kimliği ve doğrulanmış ilerleme sonrası tekrar hakkını sınar. Gerçek PC, canlı sağlayıcı, mikrofon/cihaz ve Durdur kabulü Denenmedi.

- PC konu eşleşmesi bulgusu (20 Ekim 2026): “hedef son dakika haberleri” metni eski yolda model yönlendirmesine düşüp önekiyle kaydedilebiliyordu; terms bunu hedef konusu sayıyordu. Açık hedef … komutu handle içinde kontrol komutlarından sonra fakat bekleyen soru cevabından önce ayrılır; kolonlu açık komut da soru öncesindedir. Önek bir kez kaldırılır; “hedef hedef belirleme …” içindeki gerçek hedef konusu korunur. Kayıtsız hedef iptal yeni iptal görevi oluşturmaz. tests/test_goal_command_prefix.py gerçek EngineContext girişini, eski soru ve kontrol ayrımını modelleri taklit ederek sınar. Gerçek PC, canlı kaynak/sağlayıcı, ses ve cihaz kabulü Denenmedi. Eski kayıtlara otomatik dönüşüm yok; yeni hedef oluşturulmalı.

- Genel dosyasız “son dakika haberleri” isteği önce sınırlı kayıtlı yayıncı kurtarmasını dener. Bu yol yeterli doğrulanmış makale kanıtı üretemezse hedef `paused` ve `pending` kalır; modelden yeni plan istenmez ve geçersiz karar sayacına girmez. Hedef, başarısız kaynak adımları ve mevcut sonuçlar korunur. Test: `test_generic_fileless_news_pauses_when_bounded_recovery_has_no_evidence`; canlı kaynak/sağlayıcı/PC kabulü Denenmedi.
- RuntimeEvent hedef aboneliği (26 Ekim 2026, Faz 2-2): tek abonelik sistemi `modules/runtime_subscription.py`. `monitor add` çalıştıran hedef, canonical GoalState'i açıksa kaynak kuralına `runtime_subscription.bind_job` ile abone olur (hata yutulur ve tanılanır). `source_watch.poll` yeni öğeleri `publish` ile o hedefin GoalState evidence'ına ekler; kaynağın aktif bir hedef aboneliği varsa ayrı `source-…` GoalState açılmaz. Event state değiştirmez. Hedef bitince abonelik ilk olayda kapanır, kural silinince `close_source` kapatır. Test: `tests/test_runtime_subscription_jobs.py`.

## Ham doğal dil kapılarının emekliliği — BRAIN-03 (6 Kasım 2026)

- Dilim 7: `user.manage`, `macro.teach/manage` modelden dayanaklı alanlarla Core’a gider. Makro adımları kullanıcı cümlesinden alınır; etkin kullanıcı silinemez. Paylaşım ve ses seçimi/eski pending kontrolü ayrı korunur. Canlı model ve PC kabulü henüz yok.

- Envanter ve karar yeridir: `docs/architecture/JARVIS_BRAIN_MIGRATION_MAP_V1.md` §13.1 (üretimde kalan ham girişler) ve §14 (satır satır `MOVE_TO_BRAIN_CORE` / `KEEP_EXACT_PROTOCOL` / `KEEP_DOMAIN_GRAMMAR` kararı + dilim sırası). Yeni bir ham cümle kapısı eklersen oraya karar satırı eklenir; "eskiden böyleydi" gerekçe değildir.
- Sayım defteri: `tests/test_brain_b3_second_semantic_authority.py` otuz iki ham kapının üretim çağıran-dosya kümesini AST ile kilitler. Çözücü `from modules import x`, `import a.b as x`, `from a import f as g` takma adlarını çözer ve çağrı zincirini halkalarına ayırır; çağıranı bulur, **tanımı saymaz**. Zincir çözümünün göremediği yazımalar için iki ayrı süpürme durur: `attribute_call_sites` (alıcıdan-bağımsız öznitelik adı) ve `pref_key_writers` (anahtarı sözcük olarak taşıyan tercih yazması). Sayılan bir kapının çağıran seti yeni çağıranla GENİŞLEYEMEZ; defter **sayılmış** kapıları kilitler, yeni bir sembol altında yazılacak ham kapıyı kendiliğinden keşfetmez — öyle bir kapı §14'e karar satırı ve §13.1'e envanter satırı olarak yazılmak zorundadır ve yüzey yasağı/front-gate eşitliği nöbetçileriyle görünür olur. Satır silmek emeklilik PR'ının, satır eklemek ölçüm düzeltmesinin işidir (`_mail_handle` bu turda eklendi).
- Dilim 1 merge edildi: PR #528, squash `4ce8df110b0fd672978b8b548fd1fa88e6c8014b`. Kabul head `e2f2c0964238ad3321da28586088ff835ee3465d` için Windows #1488 success ve aynı SHA PC watcher `passed` (`validation.exit_code=0`); head/squash ağaçları birebir. Merge sonrası Windows #1489 ve Main bekçisi #335 success. Watcher kapsamı yalnız validation; `desktop/news/local_model=false`, gerçek sesli şehir turu veya canlı model kanıtı değildir. Ayrıntılı kanıt migration map §14.1'de. BRAIN-03 tamamlanmadı; sıradaki dilim 2 mesaj+kişi girişleri (092/093/094).
- Dilim 1: `şehrim İzmir` / `konumum Ankara` / `şehrimi sıfırla` artık `engine_commands.handle` içinde regex değildir. Zincir `brain_understanding._city_request` → `weather.city.set` / `weather.city.reset` → `brain_core_map._city_set_args` / `_city_reset_args` → `engine_intents` `city_set` / `city_reset`. **Ham cümleden** `prefs["city"]` yazan/silen tek üretim yeri `engine_intents`tir (`pref_key_writers("city")` ile kilitli); `engine_tools._weather`, `agents`, `engine_voice` ve `web.py` yalnız okur. Ayarlar sayfası (`web_memory.pref_set`) anahtarı kapalı bir listeden seçer ve hiç dil okumaz — bu AST ile de kilitlidir, "tek yazıcı" iddiasına dahil değildir.
- Katman sözleşmesi: anlam (bu cümle şehir tercihi mi, söylenen token şehir olabilir mi) Brain'de, biçim hükmü (`_CITY`, 1–3 kelime, Türkçe başharf) Core'da, etki tek intent'te. Core işlev sözcüğü listesi tutmaz; Brain'in önerdiği hiçbir biçim Core'da reddedilemez — bu koruma örneklem kümesi üzerinde testtir, çünkü Core redi tabanda olmayan bir kullanıcı yüzü ("güvenli biçimde doğrulayamadım") üretirdi.
- Kalıcı tercih yazması/silinmesi **modelin önerebileceği bir yetenek değildir**: `brain_model_understanding._MODEL_DENIED_CAPABILITIES = {weather.city.set, weather.city.reset}`. Sebep bu dilimin kendi açtığı yüzey: yetenekler `CORE_INTENTS`e eklenince BRAIN-01 zarfı da onları seçebilir oldu, Core ise yalnız biçim hükmettiği için modelin uydurduğu "çok sıcak"ı ayırt edemez (ölçüldü: `core_plan` bu değeri kabul ediyor). Yasak anahtar düzeyinde değil yetenek düzeyindedir (`location` yasağı hava okumasını da vururdu); action döngüsünde önerinin tamamı fail-closed düşer ve aynı küme modelin seçebildiği katalogdan da çıkarılır — prompt yasak bir yeteneği ilan etmez, yetki yine `_build` denetimidir. `weather.read` pozitif kontrolü açık bırakıldı. Yasağın ardından `apply_model_understanding` deterministik satırı olduğu gibi korur, bu yüzden kullanıcının kendi şehir cümlesi ("şehrim İzmir") etkilenmez — echo testiyle pinli.
- Reset kalıbı **tüm-cümle kuralıdır**: tabanın ankonjenli `search`i "telefonumdan konumumu sil"de tercihi siliyordu; kapı plan olarak cascade'in önüne çıktığı için ankonjenlik ayrıca "kural ekle: şehrimi sil"i yutma riski taşırdı. İkisi de ölçüldü ve negatif testlerle pinlendi.
- Ölçülen taban→baş davranış (gerçek `prepare → handoff → EngineContext.handle`, geçici profille): `şehrim İzmir` "Izmir"→**"İzmir"**; `şehrim İzmir.` "Izmir."→**"İzmir"**; `şehrim Iğdır` sohbet→**"Iğdır"** (taban `-dır` ekini yutuyordu); `şehrim çok sıcak` "Çok Sıcak"→**sohbet, pref değişmez**; `şehrim nerede` "Nere"→**sohbet**; `telefonumdan konumumu sil` **pref silinirdi**→artık başka sahibinde, pref değişmez; `şehrim Yeni Delhi` ve `şehrimi sıfırla` parite; `şehrim İzmir dir` "Izmir"→**"İzmir"** (boşluklu aorist tabanda düşüyordu; ilk deneme "İzmir Dir" yazdırdı — merge öncesi denetimde BLOCKER olarak ölçüldü ve kapalı `_CITY_SPACED_COPULAS` ile geri alındı). Korunan sınır: kesme işaretsiz birleşik ek ("şehrim Boludur") ad sayılır — tabanla aynı sonuç, `Burdur`u kırpma riski bilerek alınmadı.
- Boşluklu hal (`şehrim İzmir de`, `şehrim İzmir de olsun`) şehir adından ayrılır; sondan ek ve hal yalnız birer kez düşürülür, `olsun de` gibi söyleme isteği tercih yazmaz. Reset kibarlığı yalnız tam `haydi` / `hadi` / `rica etsem` / `ne olur` öneki ve kapalı fiil/yardımcı sözleriyle tanınır; set koluna taşınmaz, `rica edersem` koşulu silme yetkisi vermez. Set cümlesinde herhangi bir `?` tercih yazmasını engeller; reset'in tam kibar isteğinde son soru noktalaması korunur. `değişti`, `değildi`, `olmaz`, `değilse` gibi ölçülen yargılar ad sayılmaz; bu kapalı küme genel Türkçe anlam doğrulaması değildir. Son güvenlik turu gerçek üretim dikişinde `46 test / 17 başarısız alt-vaka` → `46 test OK`.
- Hava sorusuna verilen şehir cevabı bu kapıdan geçmez: bounded `pending_weather_location` sahipliği aynen durur ve cevap pref yazmaz.
- Yüzey yasağı büyüdü: `EngineCommandsStructuralGuardTests` artık `engine_commands.handle` gövdesinde `set_pref` çağrısını ve `şehrim`/`konumum`/`yaşadığım` regex token'larını yasaklar; `BrainNeverDelegatesToARawDoorTests` hiçbir `modules/brain_*.py` dosyasının (köprü `brain_precedence` hariç) ham kapı çağırmadığını aynı AST ile doğrular.
- Testler: `tests/test_brain_b3_weather_city_authority.py` (46), `tests/test_brain_b3_second_semantic_authority.py` (11); yapısal kilit `tests/test_brain_pr3_raw_text_authority.py` (62). Denenmedi: gerçek PC'de sesli `şehrim İzmir` turu; kabul havuzundaki şehir/konum sözcüklü 6 benzersiz dizenin hiçbiri tercih cümlesi değil (tanıyıcı altısında da suskun), yani havuz bu dilime yalnız negatif kapsam verir. Kalan **on iki** ham dil girişi (BRAIN-MIG-092…108 ailesinde 099 ve 108 kapandı; dilim 2'de 092/093/094 kapandı) BRAIN-03 içinde açık iş olarak §14'te duruyor.
- Dilim 2 telefon sınırı (PR #530, aynı dal): kayıtlı numara çözümlemede `normalize_phone` ile doğrulanır ve gönderilebilir aday **kanonik** numara döner; boş/bozuk/metin/URL-enjeksiyon (`&cc=90` gibi) kaydı gönderilebilir aday değildir — normalize edip kurtarmak ek rakamlarla yanlış hedef üretebileceği için kayıt tümden reddedilir. Adı eşleşip numarası geçersiz kayıtta oturum "numarası geçerli değil; mesajı göndermedim" der, `kişi ekle` ile düzeltme yolunu gösterir. `_send_whatsapp` son sınırda yalnız kanonik numara kabul eder (`normalize_phone(phone) == phone`); ham telefon değeri URI'ye hiçbir yoldan giremez, gövde `quote` ile kaçışlıdır. **İsim belirsizliği numara geçerliliğinden bağımsızdır:** `name_matches` adı eşleşen herkesi döner; iki aday varsa biri bozuk numaralı diye diğeri otomatik seçilmez, listede geçersiz aday "(numarası geçersiz)" görünür ve tam ad istenir; geçersiz aday seçilirse gönderim başlamaz. **`approve_sensitive=False` kapsamı:** ayar yalnız çözümlenmiş tekil geçerli alıcı için evet/hayır sorusunu kaldırır; kayıtlı+tekil+geçerli numara koşulu, belirsizlikte tam ad sorusu ve geçersiz kayıt reddi kapalıyken de aynen çalışır (yedi `test_approval_off_*` testiyle pinli). Ayar politikası değiştirilmedi. Ayrıntı ve ölçüm: migration map §14.2c–d; süit `tests/test_brain_b3_message_and_contacts_authority.py` (78).
- Dilim 2 semantik yetki düzeltmesi (PR #530, aynı dal — §14.2e): `message.send` / `contacts.manage` kararı artık hiçbir yüzeyde kelime/regex değildir. `_WA_WORD`, `_WA_CUE`, `_WA_LEAD`, `_MESSAGE_TAILS`, `_MESSAGE_ADDRESS`, `_message_request`, `_message_arguments`, `_message_fields`, `_message_body`, `_message_remainder`, `_contacts_request` ve `_capability_hint`'in bu iki dalı yüzeyden silindi; taşıma/yeniden adlandırma yok (`test_the_message_and_contact_grammars_are_retired_not_renamed`). Karar tek sahibi bounded model zarfı `brain_model_understanding.propose`; bu yüzden iki yetenek `_MODEL_DENIED_CAPABILITIES`ten çıktı (kümede yalnız `weather.city.set` / `weather.city.reset` duruyor, dilim 1 gerekçesi ayrı) ve prompt kataloğuna döndü. Uydurma alıcı/gövde tehlikesi yasakla değil dayanakla kapanır: kullanıcıya ait slotlar `argument_sources` ile **kullanıcının kendi cümlesinden** alıntılanmak zorundadır, `_arguments_are_grounded` alıntıyı ve taşmayı **kelime/sayı sınırıyla** denetler (bkz. aşağıdaki §14.2f satırı), ihlalde önerinin tamamı düşer ve hiçbir yan etki başlamaz; Core yalnız biçim hükmeder (`_message_args`), kimlik kayıtlı+tekil defterde kalır. Yapısal nöbetçi ARCH-008 kelime listesiyle yetenek seçmeyi, modeli kullanıcı-sahibi yetenekten yasaklamayı ve bunu başka dosyaya taşımak/yeniden adlandırmakla sürdürmeyi blocker sayar; şema/sayı/URL/izin kontrollerini yanlışlıkla yasaklamaz. Gerçek model semantik kabulü bu PC'de **ölçülemedi** (ücretsiz bulut adayı yok; kapı gevşetilmedi) — mock zarf testleri bağlantı kanıtıdır, anlama kanıtı değildir; ölçüm `scripts/brain_semantic_holdout.py` korpusundadır. Ayrıntı ve ölçüm: migration map §14.2e.
- Dilim 2 dayanak sınırı (PR #530, aynı dal — §14.2f): §14.2e'nin dayanak kıyaslaması noktalama/boşluğu silen tek katlanmış dizgide **alt dize** arıyordu; bu, kelimenin içinden kesilen parçayı söylenmiş sayıyordu (`whatsapp'tan kaligrafiye mesaj at` → `ali` ⊂ `kaligrafiye`; rehberde kayıtlı+tekil `Ali` varsa yanlış kişiye gönderim riski). Denetim artık **kelime/sayı sınırı** ölçer: alıntı cümlenin bitişik token dizileri, alan değeri o alıntının bitişik token dizileri olmalıdır (`_span_tokens` + `_is_contiguous_run`); sayısal yuvada (`_GROUNDING_NUMERIC_FIELDS = {"phone"}`) rakam dizisinin TAMAMI eşittir, ayraç farkı (`0532 123 45 67` ↔ `05321234567`) serbesttir, uzun numaranın içinden kesim ve ön ek değildir. Türkçe yüzey toleransları korundu: İ/I kasımı + casefold, kesme işaretli datif (`ahmet'e` → `ahmet`), `Ayşe'ye`, devrik cümle, çok kelimeli `ahmet yılmaz'a`. Yeni fiil/isim/eş anlamlı listesi veya Türkçe regex havuzu **yok** — model semantik karar sahibi, Core biçim hükmü, fail-closed öneri reddi, ARCH-008 ve `approve_sensitive=False` çitleri değişmedi. Süit `tests/test_brain_b3_grounding_boundaries.py` (24): tabanda RED `Ran 24 tests ... FAILED (failures=11)` (temiz worktree, taban `5d2536a`) → GREEN `Ran 24 tests ... OK`; mesaj/kişi süiti 78, komşular 46/62/34 OK; tam validation `Ran 5156 tests ... OK (skipped=2)` + JS grupları, exit 0. Kabul kapısının permit dosyası ve parmak izi değişmedi (dispatch sonuçları aynı). Rehber yazması testi bu turda ölçülebilir hale getirildi: tohumlanmış defterdeki `Ali` ile uydurma `ali` ayırt edilemiyordu, artık uydurma ad `rafi` (⊂ `kaligrafiye`) kullanılıyor ve pozitif kontrol `test_a_spoken_contact_name_is_still_saved` yanındadır. Gerçek model semantik kabulü bu PC'de **hâlâ ölçülemedi**. Ayrıntı ve ölçüm: migration map §14.2f.
- Dilim 2 harf+rakam token sınırı (PR #530, aynı dal — §14.2g): §14.2f'in tokenlaştırıcısı harf ve rakamı AYRI token saydığı için `ali123` cümleden `("ali","123")` oluyor, uydurma `ali` dayanaklı geçiyordu (aynı açık `ayşe42`, `gel123iyorum`, `rafi123`, `ahmet42` vakalarında; üretim zincirinde `Rafi` gerçekten deftere yazıldı). Kural artık: **yan yana harf ve rakam tek alfasayısal tokendır** (`_SPAN_TOKENS = r"[^\W_]+"`), onun içinden parça kesilemez; boşluk/noktalama/kesme işareti ayraç kaldığı için `ahmet'e`, `Ayşe'ye`, `ahmet yılmaz'a` ve çok kelimeli adlar bozulmaz. Telefon yuvasında tam rakam dizisi eşitliği ve ayraç toleransı sürer, harf-katışmalı dizi (`t90532…`) artık `_DIGITS_ONLY` ile de reddedilir. Süit `tests/test_brain_b3_grounding_alphanumeric.py` (13): mevcut HEAD `9bffc27` üzerinde RED `Ran 13 tests ... FAILED (failures=9)` → GREEN `Ran 13 tests ... OK`; §14.2f süiti 24 OK, mesaj/kişi süiti 78 OK, komşular 46/62/34/11 OK; tam validation `Ran 5169 tests ... OK (skipped=2)` + JS grupları, exit 0, "Tüm test grupları başarılı."; permit/parmak izi `e92bda6d…` değişmedi. Sekiz eski saldırı tek süitte kilitlendi (`test_the_repaired_boundaries_do_not_let_the_old_substring_attacks_back`); model semantik karar sahibi, Core biçim hükmü, yeni kelime/fiil/ek listesi ve NL regex havuzu yok, ARCH-008 ve `approve_sensitive=False` çitleri duruyor. Watcher PASS gerçek WhatsApp GUI gönderim testi değildir; gerçek model semantik kabulü bu PC'de **ölçülemedi** (holdout yeniden exit 2). Ayrıntı ve ölçüm: migration map §14.2g.


## Brain dilim4: çıktı ve salt-okunur teşhis

Bu branch'te genel kullanıcı niyeti için eski çıktı/teşhis regex kapıları kaldırıldı. Model iki yeni kapalı yeteneği önerebilir; Core kullanıcı argüman şemasını doğrular: `system.diagnose` boş kalır, `documents.export` yalnız kullanıcının söylediği kapsayıcı adını (kapalı sözlük, dayanaklı) kabul eder (ayrıntı: `docs/agents/dosya-belge.md`, "Oturum çıktısını kaydetmede kapsayıcı sözcüğü"). `documents.export` hedefi yalnız current owner `session.last_doc` snapshot'ından Core tarafından bağlanır; değişen/başka owner çıktısı kayıt diyaloğuna ulaşmaz. Model bağlamı yalnız artifact kartını görür, belge içeriği ve yolu gönderilmez. Kayıt adapterı iptalinde iptal cevabı, gerçek dosya doğrulanamazsa doğrulanamadı cevabı verilir. `system.diagnose`, `diagnose.run(speak_flag=False,user_slug=owner)` ve summary kullanır; onarım/kurulum yapmaz. Yeni genel kelime kalıbı, fallback veya ek onay yoktur. Test: tests/test_brain_b3_output_diagnose.py; ürün semantik/Windows kabulü ayrı kapıdır.

Dilim4 semantik kabul runner'ı `scripts/brain_output_diagnose_holdout.py`, mevcut `brain_semantic_holdout._preflight` ve production `propose` kullanır; actual send'i değiştirmeden yalnız istek/yanıt sayısını gözler. Efekt adapterları runner içinde engellenir. Alınmış ama geçersiz model cevabı başarısızlıktır; yanıt alınamayan eksik koşuya yüzde başarı yazılmaz. Windows self-hosted CI, script değişmiş PR'da current head'e geçer; gerçek runner kullanıcısının mevcut profilini kullanır, sentetik bağlam gönderir ve commit/korpus hash'li raporu artifact olarak saklar. Anahtar/değer/profil adı rapora girmez. Yol veya hesap aktarımı yapılmaz.

Semantik kabul 20 holdout örneğidir; bu veri tanıyıcı veya prompt cevap tablosuna çevrilmez. Script varsayılan çağrıda yalnız plan gösterir; `--run --json <rapor>` mevcut üretim rotasını ölçer. Eksik erişim `unmeasured`/exit2, ölçülmüş başarısızlık `failed`/exit1, başarı exit0 üretir. Mock test yeşili canlı kabul değildir; roadmap ve migration map §14.4 kapanış durumunu ayrı tutar.

Groq Free/no-payment hesabını kullanıcı açıkça doğruladıktan sonra beyan **arayüzdeki mevcut onay akışıyla** kaydedilir: Ayarlar › Yapay Zekâ › "Otomatik Model Seçimi" kartındaki "groq ücretsiz plan beyanını güncelle" düğmesi `router_free_account_confirm` → `smart_router.confirm_free_account` yolundan owner'ın exact Groq modeli için provenance kaydını mevcut router deposuna yazar. `scripts/confirm_groq_free_plan.py` zorunlu değildir; aynı kaydı satır üzerinden de doldurur, fakat arayüz akışı incelenmiş model listesini ve parmak izini kendi üretir, bu yüzden asıl yol odur. Kayıt hesap API doğrulaması iddia etmez: kullanıcı beyanı + resmî model/429/billing kaynakları açıkça ayrılır; yalnız inceleme listesindeki modeller, mevcut anahtar/ücretsiz hesap onayı, geçerlilik bitiş tarihi ve bilinmeyen kota (`not_reported`) geçerlidir. Negatif/tükenmiş kayıtlar korunur; onay yoksa hiçbir kayıt yazılmaz. Kanıt kaydı `connection_fingerprint` taşımıyor ve anahtar parmak iziyle karşılaştırılamıyorsa kapı `PROVIDER_FREE_TIER_ACCOUNT_CHANGED` verir; bu anahtarın gerçekten değiştiğini değil, kaydın arayüz akışı dışında eski bir sürüm tarafından yazıldığını gösterir. Semantik ölçüm istekleri varsayılan35sn ve varsa sağlayıcının token reset süresiyle aralanır; yanıt yoksa tekrara devam edilmez, planlanan/denenen sayı ayrılır ve kısmi yüzde başarı sunulmaz.

Gerçek Windows koşusunda Groq Free kaydı geçti, ilk çağrı HTTP400 verdi. Kaynak hatası: propose kalan süreyi llm._send_provider dördüncü parametresine iletiyordu; bu parametre max_tokens (int), timeout değildir. Yanıt sınırı2048 token olarak ayrıldı; 12sn requests_state budget ve son tarih kontrolleri korunur (bu 12 sn'lik sınır aşağıdaki süre politikası kaydında ortak 30 sn'ye çıkarıldı; token/süre ayrımı aynı durur). Eski test de saniyeyi token parametresi sanıyordu; yeni test gerçek _send_provider→_groq→HTTP JSON hattında integer token sınırını doğrular (yalnız HTTP yanıtı taklit).

PC tekrar yolu scripts/Run-BrainCheck.ps1: -Install, kaynak scripti LOCALAPPDATA/Jarvis/brain-check altına ve Quick/Full kısayollarını masaüstüne kurar. Ref main veya açıkça seçilmiş refs/pull/N/head; çalıştırırken fetch edilen tam SHA geçici clone içinde denenir, kurulu checkout değişmez. Quick --connection-only tek örnekle transport ve geçerli proposal kontrolüdür; scope=connection, semantic_acceptance=false ve anlamsal skor alanları yoktur. Full20 örnektir; ilk yanıt yoksa/bozuksa kalan çağrılar yapılmaz. Raporlar Desktop/Jarvis-Brain-Acceptance içinde SHA/tarih ile saklanır; her kapsam için ayrı latest kopyası vardır. Anahtar/plan kaydı kurulmaz, profil taşınmaz. PowerShell/Windows çalıştırması Linux üzerinde doğrulanmış sayılmaz. Kullanım: docs/BRAIN_PC_KONTROL.md.

ad36ca1 gerçek PC holdout:20 istek/20 yanıt,0 geçerli proposal,0 efekt. Şema/sürüm hataları gözlendi; ham yanıt raporda olmadığından gerçek yanlış alanlar bilinmiyor. Prompttaki named-object belirsizliği kaldırıldı; response_schema aynı ENVELOPE_KEYS/ACTION_KEYS/sürüm ve enum sabitlerinden alan/tür/const sözleşmesini sunar, beklenen intent cevabı sunmaz. Non-owned action argument_sources=null ve boş clarification değerleri açıklaştırıldı. _decode/_build kabul sınırları gevşetilmedi. Quick/Full response_shape yalnız JSON-nesne durumu, bilinen eksik alanlar, ekstra alan sayısı, sürüm eşitliği ve bilinen wrapper bayrağı taşır; ham cevap, bilinmeyen alan adları veya değerleri saklanmaz. Kısayol kurulumu kullanıcı PC üzerinde tamamlandı; yeni model yanıtı bekleniyor.

Full a6077dc:20 gerçek yanıt,11 doğru/9 geçersiz proposal (%55); üst şema hepsinde doğru. Ağsız regresyonda eski kind/confidence tahmininin artifact-only turda chat kararını reddettiği ve clarify kararının kullanıcı akışına bağlanmadığı üretildi. Free context yalnız NEW_REQUEST veya sahibi doğru last_doc artifact devamı (gerçek pending_owner/goal/task yok); bu bağlamda chat/clarify ve model-owned çıktı/teşhis kararı eski kind/confidence tahminine tabi değildir. Gerçek pending relation/owner ve çözümlenmemiş dosya hedefi sınırları korunur. clarify RequestKind.CLARIFY/needs_input, doğrulanmış question ve MODEL_CLARIFICATION_REQUIRED ile mevcut entry soru yoluna bağlanır; Core özgül belirsizlik sorusu önceliklidir. Yeni kelime kalıbı/efekt otoritesi yok. proposal_diagnostic ContextVar ile her çağrıda sıfırlanan sabit ret kodu ve yalnız kapalı enum/yetenek adlarını verir; metin/argüman/owner saklanmaz. Runner bu bilgiyi kaydeder ve reddedilmiş ham yanlış işlem önerisini de kritik sayar. Gerçek9 reddin dağılımı henüz bilinmiyor; yeni gerçek model kabulü gereklidir.

Windows CI ile canlı Brain kabulü: `.github/workflows/testler-windows.yml` yalnız kod doğrulamasıdır (sözdizimi, tam validation, runner mock testleri) ve canlı semantik ölçümü hiç denemez. Otomatik `scripts/brain_output_diagnose_holdout.py --run --json` çağrısı, ona bağlı exit kodu eşlemesi ve JSON rapor artifact adımı işten çıkarıldı: `unmeasured` (exit 2) sonucunu yeşile çevirmek ayrım değil, aynı kanıtın CI tarafında ikinci kez sayılmasıydı ve CI hesabının rota yokluğu hiçbir kabul hükmü üretmez. Kalan "Brain canlı semantik kabulü" adımı model çağırmaz, exit kodu eşlemez, kapı değildir; `GITHUB_STEP_SUMMARY` içine UTF-8 olarak şu beyanı ve kapanış komutunu yazar: yeşil Windows CI canlı Brain kabulü değildir, mock yeşili kabul üretmez, kapanış için **aynı SHA**nın Jarvis hesabının bağlı olduğu gerçek Windows kullanıcısında üretilmiş **Full** raporu (`state=passed`) ayrıca gerekir. `continue-on-error` yoktur; servis hesabına profil/anahtar taşınmaz. Scriptin kendi sözleşmesi (0 passed, 1 ölçülmüş başarısızlık, 2 ölçülemedi), 20 örneklik korpusu, %95 doğruluk ve sıfır yanlış-action şartı değişmeden yalnız manuel Quick/Full koşulunda geçerlidir.

Dilim4 model kararı paketi (681cfd1 gerçek Full %65, 3 yanlış işlem önerisi, 0 efekt sonrası): (1) `brain_model_understanding._CAPABILITY_PURPOSES` yetenek id'sini amaç/önkoşul tanımıyla eşler ve `allowed.argument_schema` içinde yayımlanır; belgeleme, mevcut notu değiştirme ve diskteki mevcut dosyayı taşıma/adlandırma ayrı nesnelerdir, teşhis ise onarım yapmaz. Bu tablo kelime/regex havuzu değildir — eşleşme yüzey dizgisinden değil, yeteneğin tanımından seçilir; biçim ve yetki hükmü yine Core doğrulayıcısındadır. (2) `current.current_output` oturum çıktısının var/yok hükmünü yalnız Core'un gerçekten bağlayabildiği tanınmış kayıttan bildirir: tek ve `last_doc` slotu (owner-bound, `session_state`, belge parmak izi gözlenmiş); bilinmeyen bir slot tek başına çıktı sayılmaz, ikinci bir kayıt belirsizliktir. Modele yalnız slot ve etiket gider, içerik ve parmak izi gitmez. `available false` yalnız üretilmiş oturum çıktısının yokluğunu anlatır — `file_candidates` içindeki dosyaların yokluğu değildir ve adayları kullanmayı engellemez. `available true` da soru yolunu kapatmaz, ama seçimi soruya çevirmez: kullanıcının `file_candidates` / `reference_slots` içinden açıkça seçtiği hedef, seçilen yeteneğin kendi hedef sözleşmesiyle yargılanır ve o yetenek için belirsizlik sayılmaz; clarify yalnız hedef gerçekten bağlanamadığında meşrudur. (3) Sistem talimatındaki "soru, negasyon ya da yorum chat'tir" hükmü yüzey biçimi ile istenen işlemi ayırıyor: kibar/soru kipiyle yapılan bir rica istenen işlemdir, bir kavramın ne anladığını soran cümle sohbet; olumsuzluk yalnız kapsamına girdiği adımı geri alır — bir işlemi tümüyle reddeden tur sohbet, ikinci adımı yasaklayan tur ilk adımı ister. (4) Gerçek sahipliği olmayan serbest turda (pending owner yok, hedef/görev kartı yok, tek `last_doc` artifact devamı) modelin `chat`/`clarify` kararını `CORRECTION` ilişki etiketiyle adlandırması artık öneriyi düşürmüyor ve etiket kanonikal değere **yazılmaz**: anlam olduğu gibi korunur, çünkü `brain_entry._pending_owns_turn` CORRECTION turunu bağımsız sayar ve sahiplik yokken bu yalnız anlam bildirimidir, yetki veya efekt taşımaz. Gerçek pending sahibi, hedef kartı ve işlem öneren tur eski fail-closed `RELATION_NOT_CURRENT` kapısındadır; ret tanısı (`proposal_diagnostic`) değişmedi. Eşikleri, korpusu, model rotalarını ve sağlayıcı politikasını değiştiren bir şey yok; bu pakette canlı model çağrısı yapılmadı. Testler: `tests/test_brain_model_understanding.py` (26; prompt yükü, var/yok, tanınmayan slot, aday dosyaların korunması, seçilen hedefin yetenek sözleşmesiyle yargılanması, gerçek belirsizlikta netleştirme, içerik/parmak izi sızması, korpus cümlelerinin girdide bulunmaması), `tests/test_brain_model_decision_authority.py` (10; serbest düzeltme benimsemesi etiketi korur, sahipli/red yolları), komşu süitler `tests/test_brain_b3_output_diagnose.py` (20; prepare/handoff yolunda CORRECTION ilişkisi ve sıfır efekt), `tests/test_brain_model_understanding_surfaces.py` (17), `tests/test_brain_output_diagnose_holdout.py` (21), `tests/test_brain_b3_weather_city_authority.py` (46). Gerçek Türkçe semantik doğruluk mock ile ölçülmez: aynı SHA'da kullanıcı PC'sinde Full raporu `state=passed` olmadan BRAIN-03 dilim4 kapanmaz.

### 5302b96 Full kök tanısı ve ortak süre politikası (mevcut JSON ve koşu çıktısı; yeniden koşu yapılmadı): rapor `head=5302b96b0a71…`, `state=unmeasured`, `stop_reason=provider_no_response`, 8 istek/7 yanıt, `incorrect_action_proposals=0`, `attempted_effects=0`; d4-08 satırı `responded=false` ve `reason_code=MODEL_CALL_OR_VALIDATION_ERROR`. Koşu çıktısındaki yığın (o HEAD'in satır numaralarıyla) `TimeoutError; … brain_output_diagnose_holdout.py:131:observed_send -> llm.py:866:_timed -> requests_state.py:140:check` idi. Bu, `requests` taşıt sınıfı değil, yanıt **geldikten sonra** çalışan yerel bütçe kontrolünün sade `TimeoutError`'ıdır: 12 sn'lik kendi süremiz doldu, sağlayıcı susmadı. Çelişki üretimdeydi — bütçe 12 sn, Groq okuma zaman aşımı 30 sn; taşıma çağıranın süresinden uzun yaşadığı için gelmiş yanıt `observed_send` sayacını artıramadan çöpe dönüyordu ve "yanıt yok" etiketi alıyordu.

Süre politikası (denetim sonrası nihai hâl): Brain'in **ortak** modeli bekleme sınırı `brain_model_understanding._MODEL_BUDGET_SECONDS = 30.0` sn'dir ve üretim ile ölçüm aynı sabiti kullanır; `deadline` ve `requests_state.budget(...)` tek değerden türer. Daha kısa bir dış bütçe korunur: `requests_state.budget` iç içe çağrıda `min(önceki, yeni)` seçtiği için 6 sn'lik bir dış bütçe varken Brain 30 sn'e çıkamaz (ölçülen regresyon: `test_a_shorter_outer_budget_still_bounds_the_thirty_second_policy`). Soket zaman aşımları toplam deadline **diye sunulmaz**: `llm.transport_timeouts(connect, read)` (`modules/llm.py:532`) kalan bütçeyi `budget_remaining()`den okur ve her iki değeri onla sınırlar (`min(değer, max(0.05, kalan))`), bütçe yoksa kendi sabitleri kalır, sıfıra inmez; asıl sınır her denemeden önceki `requests_state.check()` ile `llm._timed`'ın **hem yanıt döndükten hem taşıma hata çıkışından** sonraki kontrolüdür (8 Kasım 2026 denetim bulgusu: denetim eskiden yalnız başarılı dönüşte vardı; bütçe dolduktan sonra patlayan bir taşıma hatası sağlayıcı hatası olarak çıkıp cooldown ve sıradaki aday yoluna giriyordu). Bu denetimde bütçe dolmuşsa hükmü yerel süre verir, dolmamışsa asıl hata aynen yukarı çıkar. Aynı kural üç model taşıyıcısında uygulanır: `llm._groq` (5, 30), yerel OpenAI-uyumlu sunucu (5, 45) ve Ollama `/api/chat` (5, 45). Gemini SDK zaman aşımı istemci kurulumunda sabit 45 sn'lik cached client değeri olduğu için bu turda dokunulmadı; 30 sn'lik bütçe dolunca oradan gelen geç yanıt da `LocalDeadline` ile düşer ve doğru etiketlenir — bu, soket sabitinin deadline olmadığı ayrımının kendisidir.

Yerel aşım `requests_state.LocalDeadline` (`modules/requests_state.py:84`; TimeoutError alt sınıfı, eski `except TimeoutError` yolları bozulmaz, `Cancelled`den ayrı) ve açık `local_deadline`/`reason_code` niteliklerini taşır. `failure_policy` bunu **unknown saymaz**: yeni `LOCAL_TIMEOUT = 'local_timeout'` sınıfı (`classify` işaretten okur, ad/regex eşleşmesine dayanmaz), reason kodu `LOCAL_DEADLINE_EXCEEDED`, recovery sınıfı `fail_closed`, `recovery_action` = `stop` ve `cooldown_seconds` = **0** — sağlıklı sağlayıcı cezalandırılmaz, `network_unavailable` de üretmez; sağlayıcının kendi `TimeoutError`/ReadTimeout yolunun `TIMEOUT` + PROVIDER_TIMEOUT + cooldown davranışı değişmedi. `smart_router.run` iptal ve yerel deadline'ı cooldown yazmadan, sıradaki adayı boşuna denemeden yeniden fırlatır (`modules/smart_router.py:351`); yeni otomatik retry yoktur. Tanı kök nedeni ayırır: production `LOCAL_DEADLINE_EXCEEDED`, runner `stop_reason=local_deadline_exceeded`, gerçek sessiz sağlayıcı `provider_no_response`. Geç kalan yanıt `_timed` sonrası kontrolde düşer, benimsenmez ve hiçbir işlem başlatmaz. Aynı denetim `_timed`'ın **hata çıkışında** da çalışır; `ae7285d` denetimi bu ikinci turda iki yönden daraltıldı. (1) Yakalama `BaseException` değil `Exception` taşır: SystemExit/KeyboardInterrupt gibi süreç kontrol sinyalleri hiçbir kök neden hükmüne dönüştürülmez, kendi gibi yukarı çıkar (regresyon: `test_the_budget_check_never_reinterprets_process_control_signals`). Daraltmanın zorunlu sonucu: depodaki statik denetçi (`test_cleanup_security.test_every_broad_catch_has_diagnostic`) her `except Exception` bloğunun **ilk ifadesinin** `_record_failure(...)` olmasını şart koşar ve `BaseException` yazımını kapsam dışı saydığı için bu kural ancak `ae7285d` sonrasındaki daraltmada devreye girdi. `bc52789`'ın exact-head Windows CI'ı bu yüzden tek hatayla düştü (`Ran 5277 tests`, `FAILED (failures=1, skipped=7)`, `AssertionError: False is not true : llm.py:884`; aynı hata locally `test_cleanup_security` 10 süitinde birebir üretildi). Hâl: handler'ın ilk ifadesi `_record_failure('modules/llm.py:_timed')` — `modules/llm.py:2`'deki mevcut import, satır 106/661/995/1112'deki aynı kalıp; mesaj redakte edilir, ham sağlayıcı metni/URL yazılmaz, aynı (bağlam, tür, konum) 60 sn boyunca tekrarlanmaz ve kullanıcı iptali de dâhil her hata çıkışı iz bırakır (`pc_contracts.py:call; Cancelled` CI günlüğünde görüldüğü gibi depoda kabul edilmiş kalıptır). Deneticiyi `except (Exception)` biçimine kaçırarak atlatmak seçenek değildir. (2) Bütçe dolmuşsa hükmün kapsamı taşımanın **bekleme/ağ** hatasıdır: o durumda hata `LocalDeadline` olarak adlandırılır (asıl HTTP hatası `__cause__` olarak altında durur), `failure_policy` bunu `local_timeout` sayar, cooldown **0** ve sıradaki aday denenmez. Taşıma **kesin bir kimlik/kota bulgusu** getirdiyse — 401/403, 429 veya açık günlük kota; küme tek yerde, `failure_policy.DEFINITIVE_PROVIDER_FINDINGS` + `is_definitive_provider_finding` (`modules/failure_policy.py:93`) — bilgi LocalDeadline'ın altına itilmez ve router'ın mevcut anahtar/kota müdahalesi işlenir. Ölçülen iki yüz: doğrudan `_timed` çağrısında geç 401 `CloudError` olarak çıkar (`classify=auth`, `cooldown=1800`) ve geç 429 `rate_limit` olarak kalır; router koşusunda deneme `providers_called=['groq']` (ikinci aday açılmaz), `_HEALTH` bozuk aday için **1800 sn** cooldown görür ve görünür üst hata döngü başındaki bütçe denetiminin `LocalDeadline`'ıdır. Kullanıcı iptali her bulgunun üstünde kalmaya devam eder (`Cancelled` kararı önceliklidir; `test_a_late_key_rejection_still_gets_its_own_cooldown_without_a_second_attempt`). Aynı turda ağsız karşılaştırma temiz `git archive ae7285d` ağacında da koşuldu: orada geç 401 `local_timeout`, cooldown 0, `_HEALTH={}` ve bulgu yalnız `__cause__` içinde kalıyordu (denetimin P2-1 üretimi). Bütçe duruyorsa asıl hata türü ve mesajıyla aynen yukarı çıkar, yutulmaz veya dönüştürülmez. 20 örneklik korpus, %95 doğruluk ve sıfır yanlış-action şartı, model rotaları, şema/eşik/sözleşme ile sağlayıcı politikası değişmedi; holdout'a özel süre veya tolerans eklenmedi (35 sn'lik pacing bütçe dışındadır).

Ağsız ölçülen süitler (nihai): `test_model_wait_contracts.py` (17; LocalDeadline tipi/uyumluluğu, `budget_remaining` yuvalanması, soket ikilisinin kalan bütçeyle uyumu ve 30 sn politikada 13 sn'lik okumanın kesilmemesi, `_groq` POST'unun bütçelenmiş çifti, gerçek HTTP ReadTimeout'un provider yolunda kalması, geç gelen yanıtın uygulanmaması, `_timed` **hata çıkışının** bütçe dolmuşsa bekleme hattını `LocalDeadline`, dolmamışsa asıl hatayı koruması, geç 401/geç 429'un kendi `auth`/`rate_limit` adıyla ve cooldown'la çıkması, geç timeout ile geç kimlik bulgusunun ayrı regresyonlarla ayrışması, süreç kontrol sinyallerinin dönüşmemesi), `test_failure_classification_backoff.py` (11; local_timeout kategorisi, reason kodu, cooldown 0, provider timeout ayrımı), `test_smart_router.py` (30; yerel deadline havuzu bitirir ve sağlayıcıyı cezalandırmaz + bütçe sonrası taşıma hatasının aynı yoldan geçip cooldown/sıradaki aday üretmemesi + bütçe sonrası gelen kesin 401'in kendi anahtar cooldown'unu alıp ikinci adayı başlatmaması), `test_brain_model_understanding.py` (29; 13 sn'de geçerli yanıtın benimsemesi, daha kısa dış bütçenin korunması, 30 sn'lik tek süre sabiti, token limitinin süreden bağımsızlığı, geç yanıtın reddi), `test_brain_output_diagnose_holdout.py` (22), `test_brain_primary_understanding.py` (28), `test_brain_model_understanding_surfaces.py` (17), `test_brain_b3_output_diagnose.py` (20), `test_router_model_wait.py` (3), `test_goal_turn_budget.py` (4), `test_brain_b3_weather_city_authority.py` (46), `test_architecture_guard.py` (34), `test_cleanup_security.py` (10; her geniş `except Exception` bloğunun ilk ifadesi `_record_failure` çağrısıdır — `llm._timed` dâhil; bu turda kod değişikliği sonrası tekrar OK). Model taşımasına bakan 41 süit ayrıca tek tek koştu: 35 OK; altısı (`test_goal_failure_policy` 8 hata, `test_model_free_delivery` 4 başarısız, `test_model_independent_news`/`test_news_contract_closure`/`test_phase2_wiring`/`test_provider_routing_policy` 1 hata) yalnız tek dosyalık `discover` çağrısında import sırasından düşüyor — `_timed` değişikliği olmadan üretilen aynı ağaçta sayılar birebir tekrarlandı, tam validation içinde geçiyorlar. Bu turda `test_provider_routing_policy`'nin tek dosyalık hatası ayrıca hiçbir değişiklik içermeyen temiz `git archive ae7285d` ağacında da aynı `config.py:146 → partially initialized module 'modules.privacy'` metniyle tekrarlandı; kök neden tek dosyalık `discover` import sırasıdır. `test_failure_policy_consumers.py` tek başına `discover` ile import döngüsü hatası veriyor; aynı hata temiz 5302b96 ağacında da üretildi, bu paketten bağımsızdır. Tek tam doğrulama `modules/llm.py` `_timed` düzeltmesinden **önceki** kod/test hâlinde bir kez çalıştırıldı: `modules.validation` `Ran 5266 tests in 228.088s` + `OK (skipped=2)` + tüm JS/smoke grupları + son 47 kararlılık testi, "Tüm test grupları başarılı." ve gerçek çıkış kodu 0. O koşudan sonra önce altı belge dosyasında yazım/sayı düzeltmesi yapıldı (belge okuyan altı süit — `test_roadmap_completion_evidence` 13, `test_roadmap_drift_check` 19, `test_brain_b3_finance_authority` 17, `test_brain_b3_message_and_contacts_authority` 78, `test_brain_b3_weather_city_authority` 46, `test_architecture_guard` 34 — tekrar OK verdi), sonra bu `_timed` hata çıkışı düzeltmesi geldi; tam validation bu son hâlde **tekrarlanmadı** (açık talimat), kanıt odaklı kaldı. Yama tek başına da taşınabilir: `git archive 5302b96` ile açılan temiz ağaca `git apply` hatasız uygulandı ve on bir odaklı süit orada da OK verdi. Yeni Full henüz çalıştırılmadı: süre politikasının gerçek taşıma davranışı ancak düzeltmenin kendi exact-head Windows CI'ı ve kullanıcı PC'sinde üretilmiş `state=passed` Full raporuyla doğrulanır. `bc52789` exact-head Windows CI'ı tam doğrulamayı gerçekten koştu ve tek hatayla düştü (`Ran 5277 tests in 246.047s`, `FAILED (failures=1, skipped=7)`; tek FAIL yukarıdaki broad-catch denetçisi, Playwright/yerel model kabulü ve Brain adımları zincir durduğu için o koşuda çalışmadı). Broad-catch düzeltmesinin kendi exact-head CI koşusu 9 Kasım 2026'da **yeşil** ölçüldü (`bb85f9b64a34…`, run `42520295954`, job `128852119279`; "Tam doğrulama" `Ran 5277 tests in 222.937s`, `OK (skipped=7)`, 47 kararlılık testi OK). Aynı head'de **gerçek kullanıcı Full'ü `state=passed`** (üretim rotası; rapor JSON'unda sağlayıcı adı alanı yok): 20/20 model yanıtı, `accuracy=0.95` (%95 eşiği tam karşılandı), `incorrect_action_proposals=0`, `attempted_effects=0`, `stop_reason=null`, `corpus_sha256=a7ee5bbe0160…`; 5302b96'daki `provider_no_response`/`unmeasured` tablosu hiç görünmedi — süre politikası canlı taşımada doğrulandı. Tek ıskalama d4-13 (negation 3/2): doğru kind (`chat`, sıfır aksiyon) verildi fakat `conversation_relation=ANSWER_TO_PENDING` etiketi bekleyen soru ilişkisi güncel olmadığı için Core'da `RELATION_NOT_CURRENT` ile reddedildi; yanlış işlem önerisi yok, efekt denemesi yok, eşik ve kapılar bu turda gevşetilmedi. Kalan: watcher kapsamı içinde `local_model` yeniden koşusu (betiğin kendisi bu PC'de iki ardışık gerçek koşuda `state=passed`) ve PR merge onayı.
- BRAIN-04: Model action listesi typed Core yolunda yürür; bağımlılık yalnız domain açık başarı bildirirse açılır. Ses seviyesi/sessize alma ve doğrulanmış uygulama açma sonuç verir; diğer doğrulanmamış sonuçlar kısmi kalır. Bekleyen onay kardeşleri durdurur; iptal yayılır. Canlı model/PC kabulü değildir.


Entegrasyon: BRAIN-03 `clarify` ve BRAIN-04 `action_batch` aynı model benimseme tablosunda birlikte korunur. Çoklu işlem Core doğrulamasını, tek tur netleştirmesi mevcut soru yolunu kullanır.

## Çoklu hedef bağlamı ve Goal Resolver — BRAIN-05 (9 Kasım 2026)

Çalışan veya onay, kullanıcı yanıtı ya da güvenlik incelemesi bekleyen hedefin duraklatılması reddedilir. Ekleme ve önceliklendirme bekleyen soru/onay/incelemeyi değiştirmeden canonical niyete yazılır; düzeltme soru beklerken yapılabilir, onay veya inceleme beklerken reddedilir. Çalışan hedefte niyet değişmez. Planı henüz oluşmamış hedefe sonuç eklenirse özgün istek de yürütme görünümünde korunur.

Kullanıcı iki-üç hedef arasında doğal konuşmayla geçebiliyor: hangi hedefin kastedildiği, eklenen/düzeltilen sözün kime yazıldığı ve pause/resume/cancel/priority adımının hangi kayda gittiği tek bir zincirde kararlaştırılıyor. Zincir şu ve başka sahibi yok: kullanıcının cümlesi → `brain_context.build_active_context` bu turun **açık hedef kartlarını** gözlemler → `brain_model_understanding.propose` anlamı + `target_goal_ids`/`goal` kartını **önerir** → `brain_understanding.apply_model_understanding` kanonikal `UnderstandingResult`'a işler → `brain_entry.handoff` `GOAL_CONTROL` dalında `modules/goal_resolver.resolve`'u çağırır → resolver sahibi, kimliği, kaydın varlığını ve açıklığını **kullanıcının own durable kaydından yeniden doğrular** ve geçişi **mevcut `goal_executor` ilkelleriyle** yürütür → her yazım `goal_state_save_hook` üzerinden canonical GoalState'ı ilerletir. İkinci bir GoalState deposu, ikinci Scheduler, yeni görev otoritesi, ayrı intent deposu, yeni onay adımı veya ek model çağrısı yok.

**Sözleşme (`brain_contracts.py`):** yeni `RequestKind.GOAL_CONTROL` ve kapalı `GoalOperation` enum'ı (`create_goal`, `continue_goal`, `revise_goal`, `add_task`, `pause_goal`, `resume_goal`, `cancel_goal`, `prioritize_goal`) — sekiz ad mevcut lifecycle geçişleriyle birebir eşleşir, yeni ad yeni geçiş demektir. `UnderstandingResult` üç öneri alanı taşır: `goal_operation`, `goal_target_ids`, `goal_card`; `_check_goal_carrier` bunların biçimini kilitler (işlem `create_goal` ise kart zorunlu ve kimlik yasak; diğerlerinde kimlik zorunlu ve kart yasak; kimlikler benzersiz; `goal_operation` **yalnız** `GOAL_CONTROL` taşıyıcısında; kart `kind` + sınırlı `title`'dan başkasını taşımaz). Zarfın sayısal üst sınırı ile taşıyıcınınki tek kaynaktan gelir (`GOAL_CARD_KEYS`/`GOAL_CARD_KINDS`/`GOAL_CARD_TITLE_MAX = 200`; `MAX_TARGET_GOALS = _MAX_GOAL_CARDS = 8`). `ActiveContext.goal_candidates` yeni kanaldır.

**İki hedef kanalı — ayrım bilinçli ve testli:** `active_goal_references` çıplak kontrollerin (`devam`, `evet`, `iptal`, `hedef durumu`) duran hedefini taşıyan **tek** `latest.json` kartıdır ve BRAIN-05'te değişmedi; `goal_candidates` owner'ın sınırlı **açık hedef listesi**dir ve yalnız model zarfıyla resolver tarafından okunur. İkisini birleştirirsek çıplak kontrol iki bounded eşleşme görüp `MULTIPLE_BOUNDED_STATE_MATCHES` ile kırılırdı (`test_the_standing_control_card_is_unchanged_by_the_multi_goal_observation`). Model kartlarında Core'un gözlediği alanlar var (`id`, `kind`, `state`, `title`, `progress`, `priority`); hedefin metni kullanıcının kendi cümlesidir, model yazamaz. Okuyucu hatası sınırlı gözlem olarak görünür (`GOAL_CANDIDATE_READ`), liste biçimi bozuksa `GOAL_CANDIDATE_SHAPE_INVALID` — ikisi de efekt üretmez, tur çökmez.

**`goal_executor` gözlemi ve mutasyon sınırı:** `read_job` ve `open_jobs` sahibi doğrulanmış execution kaydı ile canonical sürümü aynı iş kilidinde okur; kart execution özeti ve sürümü taşır. Resolver işlemi sırasında ikisi yeniden doğrulanır. `add_task`, `revise` ve `prioritize` canonical GoalState içindeki kapalı `goal_intent` alanını reducer ve CAS ile değiştirir. Alanı olmayan eski canonical kayıt açık kullanıcı mutasyonunda boş niyetle başlar; legacy authority veya eksik kayıt otomatik yükseltilmez. ExecutionRecord türetilmiş görünümü yazılamazsa canonical niyet korunur, hata bildirilir ve sonraki okuma görünümü yeniden oluşturur. Bu iki dosya tek atomik işlem değildir. Save hook aynı iş kilidi ve execution snapshot fence kullanır; model/araç çağrısı boyunca iş kilidi tutulmaz. Hedef kontrolü `latest.json` işaretçisini gereksiz yere değiştirmez. Browser onay iptalinde pending token seçili hedefin onayıyla eşleşmelidir; publish iptali seçili outbox kimliğine bağlıdır.

**Model çitleri (`brain_model_understanding.py`):** hedef işlemi artık yürütücüsüne bağlı, dolayısıyla BRAIN-01'in "henüz bağlanmamış işlem" kapısı (`ADOPTED_OPERATIONS`) kalktı; korunan turda bağlayıcı olan şey işlemin adı değil tura kimin sahip olduğudur. Hedef önerisinde ilişki yerinde kalmak zorundadır (`PROTECTED_RELATION`), bir pending slotun cevabını hedef işlemi devralamaz (`PROTECTED_PENDING_OWNER`) ve kind eşitliği aranmaz — `GOAL_CONTROL` deterministik katmanların ürettiği bir kind değildir. Deterministik katmanın hedef anlamı hakkında kararı olmadığı için hedef işlemi `LEGACY_CONFIDENCE_VETO`'ya tabi değildir; bu bir **dayanak vermez**: `target_goal_ids` sunulmuş kartların alt kümesidir ve işlem ne kadar hedef ne de argüman/eylem taşır. **Sunulmamış kimlik iki durakta ayrı hüküm alır:** hedef işlemi **değilse** önerinin tamamı düşer (`GOAL_TARGET_NOT_OFFERED`) — kimlik taşımak zaten uydurmadır; hedef işlemi **ise** kimlik yürütücüye taşınır, çünkü öneriyi burada düşürmek cümleyi legacy planner'a bırakır ve o **yeni bir GoalState açardı** (kaçınılması gereken "hedef uydurma"). Resolver uydurma kimliği kendi kayıtlarında bulamazsa efekt yerine soru üretir.

**Resolver (`modules/goal_resolver.py`, yeni):** `Resolution(message, result_status, reason_code, job_id)`. Owner'ın kendi `profile.slug`'ı ile tur sahibi ayrışırsa hiçbir okuma yapılmadan `ValueError`. `continue_goal`/`resume_goal`/`prioritize_goal` tek hedef ister, birden fazla kimlikte **işlem yapmadan** gerçek kart başlıklarıyla sorar (`GOAL_TARGET_AMBIGUOUS`). Kimlik kayıtta yoksa (`GOAL_TARGET_STALE`), hiç sunulmadıysa (`GOAL_TARGET_NOT_OFFERED`) ya da biçimi hedef kimliği değilse (`GOAL_TARGET_NOT_ADDRESSABLE`) soru döner ve başka hedefe dokunulmaz; kartın sunulduğu açıklık koşeli işlem anında yeniden denetlenir. İlkellerin kendi `ValueError` redi (`Başka bir hedef çalışıyor.`) burada yeniden yorumlanmadan `GOAL_LIFECYCLE_REFUSED` ile iletilir; `Cancelled` ve `PermissionError` (sahiplik) buradan geçmez, iptal yukarı gider, sahiplik hatası canlı yükselir. Tanı kök nedenleri: `GOAL_<İŞLEM>`, `GOAL_OPERATIONS_APPLIED`, yukarıdaki beş red kodu ve `GOAL_OPERATION_MISSING` (işlemsiz taşıyıcı efekti denemez, sorar).

**Üretim dikişi ve BRAIN-MIG-098:** `handoff`'taki `GOAL_CONTROL` dalı `brain_precedence.claim` / `engine_intents.dispatch` / ham `handler(command)` zincirinden **önce** gelir; `claim` yalnız bir plan ile çalıştığı için hedef cümlesi legacy `_planner_command`'a hiç ulaşamaz ve handler aynı cümleye ikinci kez bakamaz (`test_the_legacy_planner_never_sees_a_goal_operation_sentence` üç kapının `call_count`'ını da sıfır sayar). `_legacy_route_projection` hedef turunda cümleyi yeniden sınıflandıramaz: dönüşü `clarify` + `_GOAL_CONTROL_DOOR_QUESTION`'dır, `task` üretip yeni GoalState açamaz ve sohbete düşüremez (BRAIN-04 kapısının `task` yasağı aynen durur); yani resolver'a ulaşamayan tur efektsiz kalır. Resolver'ın döndürdüğü `job_id` görünür korelasyona taşınır; `create_goal` yeni kimliğini taşımadığı için mevcut tarama kendi yazdığı kaydı bulur. `_correlated_job_id` tek seçilmiş kimlikte `read_job` ile o kaydı okur, çok hedefli turda tek kaydı korelate etmeye çalışmaz.

**Ölçülmeyenler (kapı gevşetilmedi):** bu paket **canlı model çağırması yapmadı**; zarf testlerinde provider tamamen taklittir (`transport.assert_called_once()` ile bir çağrıdan fazlası RED verir), yani ölçülen **bağlantı ve yetki sınırıdır**, gerçek Türkçe hedef anlama doğruluğu değildir. Hedef işlemlerinin semantik kabulü `scripts/brain_output_diagnose_holdout.py` korpusunda ayrıca ölçülmelidir. Gerçek PC'de sesli iki hedefli tur, gerçek `goal_executor` yürütmesi sırasında UI/arayüz görünürlüğü ve BRAIN-06 DAG / BRAIN-07 paralel worker kapsam dışıdır; çoklu hedef **bağlamı** yönetilir, hepsi eşzamanlı yürütülmez. Sınır: resolver'ın belirsizlik sorusu yeni bir pending slot açmaz (ikinci bir `PendingOwner` uydurulmadı), bu yüzden "birincisi" gibi devam cümleleri kartlar yeniden sunulup son konuşma okunarak tekrar kararlaştırılır. Çıplak kontrollerin duran hedefi `latest()` olarak kalmaya devam eder (`continuity.py`, `engine_queue.py`, `job_front.py`, `untrusted_flow.py`, `acceptance_checks.py`, `brain_context._default_goal_reader`, `brain_entry._correlated_job_id` çok hedefli tur).

**Ölçüm:** `tests/test_brain_b5_goal_resolver.py` (39; kart gözlemi/bağlantısı, çıplak kontrol kartının dokunulmazlığı, okuyucu hatası ve biçim ihlali, taşıyıcı biçimi, zarf çitleri, resolver izolasyonu/redleri, gerçek `prepare`→`handoff` dikişinin store'a ulaşması, legacy kapıların hiç çalmaması, `chat`/`direct_action` turunun hedef deposuna dokunmaması). İlk koşuda test yardımcısının zarfı `propose`a geçirmemesi gerçek Groq çağrılarını tetikledi ve **kota harcandı** (ölçülen: HTTP 429 + bir gerçek İngilizce clarify yanıtı); hâl dört uygunluk noktası + `smart_router.run` patch'lidir ve her vakada tek taşıma çağrısı doğrulanır — bu kaza burada kayıt altındadır. BRAIN-05 paketle kapandı sayılmaz: exact-head Windows CI, aynı SHA'da gerçek PC watcher ve hedef işlemlerinin canlı semantik ölçümü ayrıca gerekir. Brain CLOSED değildir.

- 9 Kasım 2026 BRAIN-03 dilim6 entegrasyon notu: `learning.manage` Core kapalı operasyonu üzerinden fact.add/edit/forget, rule ve numaralı pending seçimini yürütür. Model `index` ve `old/text` dayanağını kullanıcı cümlesinden alır; eksik index toplu onay yetkisi değildir. Toplu seçim yalnız `learning.pending_facts.select` State Gate protokolü, aynı tur snapshot'ı ve yeniden kontrol edilen listeyle yürür; stale seçim etki üretmez. `git.publish`/`system.update` açık exact domain protokolleri korunur, modellerinden bağımsız admin giriş de aynı `engine_intents` yürütücüsüne aktarılır. Kullanıcı/makro göçü (#536) ve `_user_controls` korunur. Bu kayıt canlı model kabulü değildir.


### BRAIN-05 canlı çoklu hedef semantik kabulü (9 Kasım 2026)

`scripts/brain_goal_holdout.py` ayrı bir **20 sentetik hedef cümlesi** korpusuyla modelin gerçek hedef **işlemi ve seçtiği hedef kimliği** hakkında bağımsız kabul üretir. Varsayılan çağrı sadece plan basar; `--run --json <dosya>` yalnız kullanıcının kurulu Windows/ücretsiz rotasında gerçek model çağırır. Başarı kapısı eski runner'dakiyle aynıdır: 20/20 yanıt, ≥%95 doğru, 0 yanlış hedef/işlem önerisi, 0 efekt. Bütün hedef kimlikleri sentetiktir, kullanıcı GoalState deposu okunmaz/değiştirilmez. Aynı kodda engine dispatch/output save/diagnose efektleri bloke edilir; model sonucunu goal resolver'a YÜRÜTMEK YASAKTIR. CI testleri sadece runner sözleşmesini ağsız sınar. 20/20 belge dışa aktarma/tanılama `brain_output_diagnose_holdout.py` sonucu bu ayrı hedef kabulünün yerine **geçmez**. Her rapor yalnız kendi `head`+korpus mühürü için kabul sayılır. Gerçek iki hedefli yazılı/sesli/UI akışının uçtan uca yürütmesi ve BRAIN-06/07 hâlâ ayrıca ölçülmelidir.

Yeni canlı regresyon ölçümünden sonra ilk korpus değiştirilmez: `python -X utf8 scripts/brain_goal_holdout.py --suite fresh --run --json brain-goal-fresh-latest.json` komutu **ayrı 20 sentetik cümlelik** ikinci korpusu aynı ücretsiz sağlayıcı preflight'ı, ortak istek bütçesi, fiziksel sağlayıcı kullanım sayımı ve efekt blokajıyla ölçer. `scope=goal_holdout_fresh`, `corpus_sha256` ve `head` raporda mühürlenir. İlk 20/20 başarı bu ikinci testin yerine geçmez; yeni korpus için başarı ≥%95, 0 yanlış action ve 0 gerçek efekt koşulları ayrı uygulanır. Bu test de doğrudan OS yazılı/sesli/UI uçtan uca çalıştırma kanıtı değildir.

### Brain Goal canlı test gözetleyicisi — ilerleme kaybı/Windows QuickEdit

`scripts/brain_goal_holdout.py --run` varsayılanı artık aynı canlı holdout'u gözetlenen **ayrı Python alt süreci** ile çalıştırır. İstek, free-tier/privacy preflight, 35 sn kota aralığı, model skorlaması ve **sıfır efekt** korumaları asıl worker'da aynen kalır; gözetleyici modeli çağırmaz veya başarısız isteği yeniden denemez. Alt sürecin stdout'u Windows interaktif konsoluna değil geçici dosyaya yönlenir; yalnız `Semantic case` ve `Waiting` durumları dışarı basılır, hiçbir model çıktısı/credential okunup ilerleme olarak gösterilmez. İlerleme satırı gelmezse **240 saniyede** worker sonlandırılır, rapor `state=unmeasured` + `reason_code=HOLDOUT_STALLED` + son başlayan sentetik vaka bilgisiyle yazılır; daha önce aynı ada yazılmış `passed` raporu yeniden kabul edilemez. Ctrl+C de worker'ın sonlandırılmasını dener. Yazma atomik `os.replace` ile yapılır. Bekleme veya sağlayıcı okumalarının neden kilitlendiği bu mekanizma tarafından kanıtlanmaz. Süre sınırı tek fiziksel sağlayıcı çağrısına değil, sessiz kalan **test alt sürecine** uygulanır; live test başarısı sadece 20 yanıtla kabul edilir. Eski alt süreçlerdeki canlı test raporu değişmez.

Son denetim sınırı: kullanıcı cevabı bekleyen hedefte `continue/resume` mevcut soruyu yeniden gösterir; planner/model çağrısı başlatmaz. Yalnız mevcut haber araştırmasının kendi çözebildiği dar soru istisnası korunur. Başka süreçte çalışan hedefin iptali, sürüm/snapshot çitiyle sonraki adımı engeller; başlamış dış işlemi zorla kesme garantisi değildir ve kullanıcı mesajı bunu açıklar.

## BRAIN-06A canonical plan hazırlığı (10 Kasım 2026)

- `GoalState.goal_plan` isteğe bağlı, kapalı şemalı canonical bir plan önerisi snapshot'ıdır. En çok sekiz benzersiz node; bağımlılıklar yalnız önceden gelen node kimliklerine bağlanır; node kaydı `id/depends_on/capability_id/input/expected_output/acceptance` taşır.
- `core_state_reducer.set_goal_plan` yalnız canonical authority'de sıralı `plan_version` (ilk 1, sonra +1) ve mevcut GoalState `expected_version` ile saf revizyon önerisi uygular. Persisted CAS ayrı güvenlik sınırıdır; reducer kendi kendine disk yazmaz.
- Bu ilk dilim plan dispatch etmez, `task_agents`/scheduler yetkisini devralmaz, WorkerResult'a plan-fencing bağlamaz ve tamamlanan node'u tekrar kullanma kararı vermez. Bunlar canlı Core kabul ve worker-result entegrasyonu gerektiren sonraki BRAIN-06 dilimleridir. Yeni plan alanı tek başına BRAIN-06'yı kapatmaz.

### BRAIN-07 typed user → canonical background handoff (12 Kasım 2026, PR taslağı)

`modules/canonical_goal_flow.py` normal `brain_entry` yazılı CREATE turunda mevcut `task_agents` DAG Planner sözleşmesinden read-only `research/account` plan önerisi alır. Sonuç yalnız statik capability manifest + tam tool input geçitlerinden sonra `goal_state_compat.apply_goal_plan` ile CAS ve eşleşen queued `ExecutionRecord` ile mevcut per-job control lock altında yayımlanır. İki dosya disk transaction değildir; eksik eş Scheduler'a sunulmaz. `task_queue.start` yeni poller kurmadan mevcut worker dispatch sonrası `canonical_plan_evidence.certify_projected_plan`, mevcut `goal_executor._parse` semantik `complete`, `completion_policy` ve Core `set_state(done)` üzerinden owner-bound `event_channels.deliver` çağrısına ulaşır. At-most-once teslim için disk journal rezervasyonu vardır; crash sonrası kayıp bildirim otomatik replay edilmez, ayrı recovery işi gerekir. Unsupported/effectful adım legacy permission yolundadır; ses, router, persona değişmez. `tests/test_brain_07_typed_canonical_e2e.py` hazırlanmıştır; RED/GREEN, local validation, exact-head Windows CI ve gerçek PC watcher **henüz çalıştırıldığı/başardığı iddia edilmez**. Tracker #584 açıktır; ayrıntı mimari alanda.

**Brain ve Scheduler test düzeltmesi (21 Kasım 2026).** Geçerli Türkçe şehir önerisi gerçek model zarfı üzerinden Core'a ulaşır. Zarfın tek doğrulanmış eylemi uygulanır. Ham metinden ikinci etki üretilemez. Eksik çoklu eylem zarfında hiçbir etki başlatılmaz. Tipli hava komutunun yardımcı alıntı nesnesi yetki taşımaz. Kullanıcının söylemesi gereken mesaj, kişi ve şehir tercihi alanları için alıntı doğrulanır.

## BRAIN-07 — canonical scheduler cooperative deadline (12 Kasım 2026, taslak)

21 Kasım Scheduler düzeltmesi. Biten iş parçacığı Scheduler kayıt tablosundan bir kez çıkarılır. Slot yalnız thread gerçekten durduğunda yeniden kullanılabilir. Boşta seyrek tarama kararı canonical ve eski kuyruk iş kabullerini birlikte okur.


Mevcut tek task_queue.start döngüsü, gerçek canonical read-only araştırma/hesap workerının başlangıcında bağımsız monotonic 300 saniye bütçe oluşturur. runtime_worker_result.CanonicalWorkerDeadline hem engine stop olayını hem son tarihi yansıtır; worker_result_hook.execute gerçek provider öncesinde, worker_result_commit Core CAS öncesinde require_scheduler_active() ile kontrol eder. Süre dolup sağlayıcı yine de done dönerse Core WorkerResult başarı kanıtı kabul edilmez. ExecutionRecord yalnız henüz kabul edilmemiş denemeyi CANONICAL_WORKER_DEADLINE_UNACCEPTED ile başarısız işaretleyebilir; CanonicalWorkerDeadlineExceeded engine stop olayından ayrı sebebi korur. Çalışan dış çağrı zorla öldürülmez; kaynak kilidi provider dönene dek tutulur. İlk deneme otomatik tekrar edilmez; belirsiz sonuç global GoalState done sayılmaz.

Regresyonlar: adaptera girmeden tükenen bütçenin providerı başlatmaması; gerçek specialist, ResourceLease ve Core CAS hattından dönen gecikmiş araştırma sonucunun reddi; kalıcı kayıt failure/automatic retry engeli; Schedulerın worker başına deadline tokenı taşıması ve scope izolasyonu. Limit: provider çağrısının son tarih içinde bitmesi garanti edilmez, çalışan thread sınırlı Scheduler slotunu tutabilir. Hard cancellation/provider-specific I/O timeout, restart reconciliation ve effectful adapterlar #584 kapsamında açık kalır; BRAIN-08 yetkisi değişmez.

## BRAIN-07 typed canonical sonuç sorgusu — 12 Kasım 2026

- `canonical_goal_flow.try_create` aynı owner/istek kimliği için mevcut kayıtları modelden **önce** kontrol eder; eşzamanlı iki isteğe karşı plan sonrasında kilitli kimlik kontrolü de korunur. Kısmi kayıt veya kimlik çakışması hiçbir worker/model tekrarına yol açmaz.
- B07-FINAL-A **#610 DRAFT (yeni SHA kabulü bekler):** Sonuç metni ve `canonical:<job-id>` olay kimliği mevcut `running` ExecutionRecord'a **Core terminal CAS'den önce**, at-most-once teslim yetkisi vermeyen yalnız frozen metadata olarak atomik yazılır. Aynı job kilidi altında doğrulanmış kanıt sertifikası yeni tam journal fingerprint'ine yeniden bağlanır ve mevcut Core `done` CAS uygulanır; ancak bundan sonra ExecutionRecord `done/reserved` olur. CAS öncesinde hiçbir frozen metin sonuç diye okunamaz. CAS sonrası ikinci dosya yazımı kesilirse salt-okunur owner sorgusu yalnız terminal Core audit + tüm accepted output hash'leri + yeniden hesaplanan bitmiş render eşleşirse sonucu gösterebilir. Bildirim asla ikinci kez gönderilmez; bilinmeyen dış işlem replay edilmez. Bu, iki dosyayı atomik transaction yapmaz.
- Gerçek engine loop açık `hedef sonucu <16-hex-job-id>` salt-okunur protokolünü, owner + Core terminal + doğrulanmış WorkerResult çıktı hash'leri üzerinden karşılar. Eski sonucu okurken bildirim yeniden gönderilmez, görev/model çalıştırılmaz, `reserved` durumu kendiliğinden `delivered` yapılmaz. Başka sahibi, bozuk veya eksik kayıt sonucu gösterilmez; genel doğal dilden yeni intent yetkisi türetilmez.
- Bu manuel sonuç okuma yoludur, otomatik UI replay/okundu onayı değildir. Core CAS ile ExecutionRecord arasındaki çift-dosya crash aralığı çözüldü sayılmaz. Yeni exact-SHA Windows CI ve gerçek PC watcher PASS ile ayrı canlı Brain Full semantik kabul gereksinimleri devam eder.
- 12 Kasım BRAIN-07 admission güvenlik incelemesi: Aynı `owner/request_id` için thread ve OS kapsamlı **ayrı** `.planning.lock`, model bekleme aralığında yalnız aynı kimliği sınırlar; Scheduler/Core kilitleri tutulmaz. Canonical olmayan ilk planın legacy'ye düşmesi öncesinde `.planning` dosyasına sadece şema ve owner/request/metin hash'lerini taşıyan `legacy_claimed` giriş işareti atomik kaydedilir. Aynı kimliğin ikinci legacy UUID hedefi açması engellenir; bozuk/değiştirilmiş kayıt veya hata durumunda otomatik tekrar edilmez. İşaret, legacy işin başarıyla tamamlandığını kanıtlamaz. İptal, yayın öncesinde `requests_state.check` ile yeniden doğrulanır; aynı kimlikle iptal/işlem commit yarışında mutlak fiziksel durdurma garantisi verilmez. Senaryolar ve sahiplik matrisi: `docs/architecture/BRAIN_07_PR596_QUALITY_AUDIT_2026-11-12.md`.

## B07-FINAL-B fiziksel dosya kaynak kimliği — 12 Kasım 2026 (DRAFT)

- Kaynak sahipliği `JARVIS_DATA_DIR` ile tanımlanamaz: iki Jarvis kurulumu aynı Windows hesabı altında aynı gerçek dosyayı farklı veri dizinlerinden değiştirebilir. `file_resource_guard.claim_paths`, dosya yolu ve inode alias kimliklerini aynı `resource_leases.process_resource_claim` üzerinden, OS hesabına sabit `Path.home()/.jarvis/file-effect-claims` kökünde tutar. Journal/undo kayıtları kendi veri dizinlerinde kalır; ek bir Scheduler veya Core store yoktur.
- Herhangi bir dosya yazma işleminden önce root/parent symlink reddi ve dosya kimliğini OS kilidi alındıktan sonra tekrar kontrol etme korunur. Ayrı veri dizinli gerçek ikinci Python işlemi ile aynı dosya çakışması, bağımsız dosyaların çalışabilmesi ve süreç bitince lock'un serbest kalması test edilir.
- `task_workers.run` içindeki gerçek Markdown rapor yazıcı, rastgele adlandırılmış hedefi aynı OS dosya claim'i altında **exclusive create** (`open('x')`) ile yazar, metni ve digest'i kilit bırakılmadan doğrular. Aynı hedefin önceden bulunması dosyayı ezmez; farklı veri dizinli ikinci Python işçisinin hedef kilidi altındayken çıktı üretimi fail-closed kalır. Bu yalnız rapor yazıcısı kapsamıdır; diğer medya/rapor adaptörleri kapsam kanıtı gerektirir.
- **Geçiş sınırı:** eski sürüm açıkken yeni sürüm farklı kilit kökü kullanacağı için bu koruma karışık sürüm çalışmasında geçerli değildir; geçişte tüm eski Jarvis işlemleri durdurulmalıdır. Farklı Windows hesapları/oturumları, ağ paylaşımları ve kilide katılmayan file-effect adapterları bu dar düzeltmeyle güvenli sayılmaz. Hesap/provider gerçek bağlantı kimliği ve diğer native adapterlar için #584 açık kalır.
- Bu kaynak/test taslağı kesin PASS veya merge iddiası değildir. Aynı son SHA Windows CI + gerçek PC watcher kabulü olmadan yayına alınmaz.

## Router V2 ile Brain çağrı sınırı —14 Kasım2026

Brain tek bounded `ModelRequest(profile=brain_understanding,max_output_tokens=2048)` ile mevcut30sn bütçesini taşır. Router exact modeli/aynı iki fiziksel deneme sınırını seçer; Brain kapalı zarf ve dayanak validator'ünü her adayda korur. Reddedilen önerinin yalnız kapalı operation/capability/count tanısı kalır, argüman/metin tutulmaz. Core yürütme/onay/effect yetkisi değişmez. Router yeni Brain/Scheduler/GoalState oluşturmaz.

Koşulsuz Ollama dışlaması kaldırılır; normal Brain adayının exact owner/model/connection/source-fingerprint için tam mevcut holdout≥%95 ve sıfır kritik yanlış-action/effect kanıtı gerekir. Trusted manuel qualification session yalnız seçilmiş adayı ölçer, Core effect yetkisi vermez; Quick/bağlantı testi rol açmaz. Yerel veya explicit ücretli bağlantı kullanıcı seçimi/izinleri ve aynı kabul kapıları olmadan Brain'i açamaz. Ölçüm yapılmadıysa model boyutu/JSON biçimi yeterlilik diye sunulmaz. Canlı ürün/Windows/vision kabulü ayrı ve açıktır. Ayrıntı Router V2 uygulama/emeklilik haritasındadır.


Tamamlanmış/iptal edilmiş son hedefte çıplak `devam`/`sürdür`, `goal.closed_resume` salt-okunur State protokolüdür. Terminal hedef açık model adayına dönüşmez. Başka açık hedef kartı, pending konuşma, etkin Job/desktop veya başka eşleşen State varsa bu protokol turu devralmaz. Gözlenen owner/kimlik Core'a taşınır; `closed_resume_status` güncel son hedefin aynı owner/kimlikte ve terminal olduğunu yeniden denetler, yalnız durum yanıtı verir. Kimlik/durum değişirse `run`, `_save` veya worker açılmaz. Haber kabulü gerçek canonical prepare/handoff kullanır; model anlamı sabit fixture'dır, Brain canlı semantik veya Scheduler kabulü değildir.


Canonical kabul girişinin mimari envanteri de aynı değişiklikte göçer: doğrudan `runtime.handle` için eski acceptance istisnası tamamen kaldırılır; `prepare`/`handoff` kapıları yalnız `acceptance_checks.py` için açık `--news`/sabit semantic fixture/senkron source gerekçesiyle kaydedilir. Statik tarama kapsamı ve eşitlik kontrolleri korunur; yeni başka bir kapı yine başarısız olur.


#633 kabul izolasyonu takibi: başka bir kayıtlı learning/Job/desktop pending, terminal-hedef devam State'ini üretimde engellemeye devam eder. Haber kabul aracı aynı owner'a ait temiz geçici Profile/history/Task/desktop/filesend/request sahiplerini kullanır; Core önceliği gevşetilmez, gerçek pending kaydı temizlenmez veya sürdürülmez. Kaydedilmiş pending profil + açık task job + masaüstü sorusu varken kabul ve kullanıcı dosyalarının byte-for-byte değişmezliği regresyonla korunur. #634 ses kuyruğu tabanı aynı PR'a alındı; execution_seconds ile Router owner/RID fence birlikte korunur.


15 Kasım Router kapasite reddi: Brain `PROVIDER_REQUEST_TOO_LARGE` kodunu normal model yok/yanıt yok tanısından ayırır. Core bunu yalnız MODEL_UNAVAILABLE yolu içinde kapasite açıklaması ve failed/request_change_required feedback'i olarak sunar; capability/worker/ham dil fallback yetkisi doğmaz. Mevcut exact protokoller normal önceliğinde kalır. Manuel Full koşumu bu durumda `state=unmeasured`, `stop_reason=provider_request_too_large`, gerçek istek/yanıt sayısıyla durur; 20 örnek ölçülmüş veya model kalite kabulü geçmiş sayılmaz. 30sn bütçe, 2048 çıktı sınırı ve tam korpus/eşik/etki kapıları değişmez.

**CORE typed batch read-only outcome boundary — 15 Kasım 2026**

**Canonical efekt önkoşulu:** `effect_recovery_runtime` tam `worker_result.plan.v1` owner/job/step/command/version/input/plan/node-digest çitini yazma öncesi intent ve receipt kimliğinde korur. Planlı effect kaydı legacy v1'in gevşek lifecycle-versiyon eşleştirmesiyle başka plana taşınmaz; legacy `reconcile` fonksiyonu planlı kayıt için işçi veya CAS çağırmaz. Bu henüz writer/coder/publish dispatch izni değildir.

`core_brain_adapter._batch_handoff` bağımlı adımı, Core'un `handled` yanıtına tek başına dayanarak açmaz. Domain `.ok is True` kanıtı eskisi gibi geçerlidir; açık `.ok is False` başarısızdır. Yalnız geliştiricinin mevcut kapalı Core haritasında tanımlı, **salt-okunur** yeteneklerin gerçekten döndürdüğü boş olmayan düz metin/rapor veya `done/succeeded/ok` durumlu rapor çıktısı `succeeded` adım gözlemi olabilir. Boş çıktı, bilinmeyen nesne ve fiziksel/dış etkili işlemin sırf `status=ok` ya da dolu metin taşıması `unknown` kalır. `needs_input`, iptal, owner/request checkpoint ve yeniden oynatma çitleri değişmez. Bu batch uyumluluğu global GoalState tamamlandı hükmü değildir.

**İlk kapsam incelemesinin tarihsel geçiş borcu:** `task_agents.execute`, `goal_executor` legacy planı ve `task_queue.tick` içindeki eski kuyruk yürütmesi halen üretim yoludur. Mevcut canonical read-only Scheduler `research/account/verify` ile sınırlıdır. `writer/coder/publish` ve diğer efektli adapter'lar tek yaşam döngüsüne, gerçek permission/effect journal/receipt, owner fence ve eski kayıt kurtarma paritesi sağlanmadan fiziksel olarak kaldırılmaz. Bu PR yalnız batch outcome sözleşmesini düzeltir; tek Scheduler göçünü tamamlandı ilan etmez.


**AJAN 2 / gerçek efektli canonical Scheduler kod adayı (PR #643; onaysız merge yapılmaz):**
Eski task_agents.py, goal_executor legacy ve task_queue.tick korunmuştur. Aynı mevcut canonical scheduler plan kabulü ve worker lane'inde writer/coder/publish için kapalı statik manifest, owner/job/plan/node/input/attempt eşitliği, tek kaynak lease heartbeat ve OS fiziksel claim uygulanır. Writer native atomik Markdown dosya SHA'sını; coder izinli geliştirici alanındaki taslak/test SHA ve local receipt'i; publish Outbox provider receipt ve tam onaylı içerik SHA'sını WorkerResult/Core CAS/output projection'a bağlar. Dış gönderimde Outbox kendi provider OS claim'ini aldığı için Scheduler aynı lock'u ikinci kez almaz, ancak kendi LeaseTable ticket'ını doğrular.

Coder/publish henüz onaylanmamışken first-attempt başlamaz: adım durable approval pending kalır. Exact owner/GoalPlan/proposal sertifikası 120 saniyelik ömür ve tek kez tüketim içerir. Kullanıcının kimlikli onay komutu yalnız işçi kuyruğunu açar, provider'a dokunmaz. Publish onayı kesin recipient + doğrulanmış writer kaynağı/metin SHA önizlemesini bağlar; payload değişirse Outbox gönderimi reddedilir. Başladıktan sonra restart/timeout/unknown kör tekrar yapmaz. Salt-onay/done metni başarı değildir: yalnız gerçek domain kanıtı ve accepted WorkerResult global semantik tamamlama değerlendirmesine girebilir.

Bu yalnız kaynak kod adayıdır; final Windows CI ve aynı SHA PC watcher PASS ile native/Outbox crash E2E doğrulanmadan çalışıyor, güvenli veya merge hazır ilan edilmez. PR #644'ün main'e girmiş Core sınırı, #643 branch'indeki iki ebeveynli uzlaştırma commit'inde korunmuştur.

**Planlama durumu dürüstlüğü (17 Kasım 2026, PR-5):** `canonical_planning_queue.status` artık `planning_running` kaydını iki ayrı gerçek durum olarak ayırır. Kayıt bu süreçte fiilen dispatch edilmişse (modül içi `_LIVE_ATTEMPTS` seti; tek Jarvis süreci işletim sistemi örnek kilidiyle garanti altındadır) "planlama modeli çalışıyor" denir. Sette değilse kayıt önceki bir süreçten kalmadır ve mesaj bunu açık söyler: "model çalışmıyor", hiçbir iş otomatik tekrar başlatılmaz, yeni açık `hedef …` isteği gerekir. Dispatch iddiası claimsiz yazılmaz: kayıt claim anında sete girer, `_park` ve yürütmenin `finally` yolunda çıkar; iptal/timeout yolları canlı iddia bırakmaz. Keşif/yeniden başlatma davranışı değişmemiştir: `discover` bayat `planning_running`'i asla yeniden sunmaz, `execute` onu çalıştırmaz (restart testi sabitlediği gibi replay yasağı korunur). Kanıt: `tests/test_delivery_receipt_honesty.py`.


**Kabul kılavuzu sağlayıcı sabitlemesi (17 Kasım 2026):** `brain_output_diagnose_holdout --run --qualify-provider {gemini,groq,cloudflare}` ücretsiz bulut ölçüm hedefini sabitler; `qualification_candidate` aynı parametreyi filtre olarak uygular ve eşleşme yoksa `ValueError` ile ölçüm hiç başlamaz. Sabitleme yalnız rapor hedefini seçer: `%95` eşiği, 20 vaka, yanlış-öneri=0, efekt=0, `qualify_role` doğrulamaları, üretim bütçesi ve 35 sn aralık değişmez; exact hedef dışı adayların üretim planından elenmesi `_ROLE_EVALUATION`'ın eski davranışıdır. `--qualify-provider`, `--qualify-connection`/`--qualify-local` ile çakışırsa ve üç bulut sağlayıcısı dışına çıkarsa ilk model çağrısı yapılmadan reddedilir. `_role_fingerprint` kılavuzu ve router kaynaklarını hash'lediğinden bu paket merge'lendikten sonra mevcut rol yetki satırları bilinçli olarak düşer; kabul, yeni exact head'de yeniden koşulan tam holdouttur. Kanıt: `tests/test_brain_output_diagnose_holdout.py`.

**Günlük brifing scheduler dışına (17 Kasım 2026):** Tek `jarvis-task-queue` döngüsü zamanı gelmiş `_DAILY_NOTIFY`'ü artık kendi thread'inde çağırmıyor; `task_queue._dispatch_daily_notify` onu `jarvis-daily-notify` daemon thread'ine devrediyor. Kanıt: 05–12 UTC penceresinde CI `testler-windows`, brifingin scheduler thread'inde `outlook.unread_mail → sleep(2)` içindeyken hedef alımını açlıkta bıraktığını (goal admission `entered.wait(30)` zaman aşımları) gösterdi. Korunanlar: 60 sn'lik ateşleme aralığı, aynı anda tek brifing iş parçacığı, hata kaydının aynı bağlamı (`modules/task_queue.py:daily_notify`) ve `_scheduled_brief`'in tarih/sahip claim'i (`_BRIEF_RUNNING`/`_brief_done`) — çift brifing üretmez. Testi devre dışı bırakmak için `_DAILY_NOTIFY=None` yazan mevcut sözleşme aynen geçerlidir. Kanıt: `tests/test_daily_notify_off_scheduler.py`.

**Kabul parmak izi taşınamabilirliği (17 Kasım 2026, PR #658):** `_role_fingerprint` artık her hash'lenen dosyanın CRLF'lerini LF'e normalize eder; aynı commit'in ZIP (LF) ve git checkout (CRLF) kopyaları aynı parmak izini verir ve canlı kabulü düşürmez. İçerik değişimi parmak izini yine kaydırır (test). Kabul betiği `.git` olmayan kurulumlarda uydurma SHA üretmez: `head="install:<parmakiz12>"` + `head_source="fingerprint"` yazar; `role_qualified` head alanına hiçbir zaman bakmaz (testle kilitli). Şema değişimi mevcut kabul satırlarını merge sonrası bir kez düşürür — yeniden kabul tek koşu, artık her ağaçtan koşulabilir. Kanıt: `tests/test_brain_role_fingerprint_portability.py`, `tests/test_brain_output_diagnose_holdout.py`.

**Yetenek amaç/önkoşul paritesi (17 Kasım 2026):** BRAIN-03 kuralının gerçek uygulaması: modele önerilen her Core yeteneği (`CORE_INTENTS` eksi `_MODEL_DENIED_CAPABILITIES`) artık `_CAPABILITY_PURPOSES` içinde amaç + önkoşul taşıyor; bekçi testi (`tests/test_brain_capability_purpose_parity.py`) eksik tanımı ve CORE_INTENTS dışı ölü tanımı kırmızıya düşürür. Ölçülen kök neden: `research.search` çıplak ad ve `"route": "PRIVATE"` literalı ile gidiyordu; sistem talimatı "amacı örtüşen yeteneği seç" dediğinden karar modeli güncel haber/dış araştırma isteğini chatsız bırakıp "dış araştırma aracım yok" diye kendisi cümle kuruyordu (kod dizisi değil, model prose'i; günlükte `feedback=handled`). `PRIVATE` artık tanımında açıkça veri-gizliliği rotasıdır ve web erişimi yokluğu demek değildir; `_research_args`ın değer hükmü ve yürütme sahibi (eski handler + goal_executor, ham komutu) değişmedi. Bu dosya rol parmak izi yollarındadır: merge sonrası exact head'de tam holdout yeniden koşulur.

**Sürüm doğrulama düğmesi (17 Kasım 2026):** Yeni ZIP/her parmak izi değişen sürüm artık onay turunu kendisi koşabilir: Ayarlar › Model/Gemini kutusundaki "Bu sürümü doğrula" düğmesi `modules/role_qualification.py` üzerinden standart holdout'u **ayrı alt süreçte** (`scripts/brain_output_diagnose_holdout.py --run`) çalıştırır; ölçüm sözleşmesi, eşikler, efekt reddi ve satır yazımı tektir — bu modül ikinci bir kabul yolu üretmez, yalnız alt sürecin kendi stdout'undaki "Semantic case N/20" satırını ilerlemeye, JSON raporunu duruma çevirir. `--accept-paid`/`--qualify-connection`/`--qualify-local` bayrakları komutta bulunmaz (testle kilitli); tek iş parçacığı koruması çift turu engeller; hata metni yalnız durum/vaka sayısı/iç nedeni taşır, sağlayıcı metni ve iz yığını arayüze gitmez. "Doğrulandı" durumu çalışma zamanının kapıyla **kimliği paylaşır**: `qualification_candidate` + `role_qualified` (parmak izi/bağlama/süre), yani UI'daki yeşil, serbest turların gerçekte geçtiği kanıttır; ölçüm hatası yeşili asla iddia etmez (fail-closed). Alt süreç seçiminin nedeni: holdout kendi süreç içinde `engine_intents.dispatch` vb. efekt yollarını baskılar — app sürecinde koşsaydı ~12 dakika boyunca gerçek komutlar engellenirdi. Testler: `tests/test_role_qualification.py` (11); eski Node davranış testi `tests/role_qualification_behavior.js` (UI onayı/ilerleme/hata) 21 Kasım 2026'da kaldırıldı (427f15aa).

## Karar 2 Aşama C — görev çekirdeğinde tek fiziksel yürütücü (18 Kasım 2026)

- Eski yürütme yüzeyleri silindi: `task_agents.resume`/`_resume` (tarayıcı foreground onay tüketicisi) ve `browser_agent.handle` (ön plan `tarayıcı …` komut yüzeyi) kaldırıldı; `team_control_service` legacy görev onayını yalnız `publish` için kabul eder, UI'daki interaktif tarayıcı onayı canonical `goal` dalının Core kartıdır. `tarayıcı iptal` bilinçli olarak durur — uygulanmamış pending planı atmanın dış etkisi yoktur ve tek geçersiz kılma valfidir.
- Legacy DAG fail-closed: `task_agents._execute` içinde `desktop` adımı ve `mode != readonly` browser adımı admission'da reddedilir; `task_workers.browser_task` modu zorunlu tutar (`''` eski varsayılan kabul edilmez); `task_tools.CATALOG['browser']` için `mode` `required` alanıdır ve `CATALOG['desktop'].optional` boştur (model `answer`/`resume_id` smuggle edemez).
- Typed tek-kök admission tektir: `canonical_goal_flow._DIRECT_ADMISSION` planlamayı atlayan `video`/`pc`/`browser` kayıtlarını (cümle kapısı + agent + `depends: []`) tek yerde tutar; başka id/agent/cümle veya çok düğümlü yük `ValueError`. `tarayıcı görevi …` ve `PC görev …` böylece video ile aynı canonical zarfa girer; RID/owner komut kimliği yoksa `PermissionError`, Scheduler pasifse "başlatılmadı".
- Desktop yerel adapter değil task yeteneğidir: `goal_tools.LOCAL` masaüstünü taşımaz, `_identity` task-katalog kimliğini (physical_effect, replay_safe=False) verir, kanıt kabulü `LOCAL_EVIDENCE = set(LOCAL) | {'desktop'}` ile ölçülür; `desktop_ids` bağlamı ve `_record` desktop retry-safe dalı kaldırıldı. `team_center.SCHEDULER_ONLY_TOOLS` desktop'u uzman dizininde kapsam etiketiyle yönlendirilebilir tutar (`members()` doğrulamasını kırmasın). Ayrıntı ve motor tarafı: `docs/agents/pc-masaustu.md` (Canonical Aşama C); plan: `docs/architecture/CANONICAL_STAGE_C_SINGLE_EXECUTOR_PLAN_2026-11-18.md`. Kanıt: `tests/test_canonical_stage_c_single_executor.py` (22) + güncellenmiş stage A/B ve görev süitleri.

## Sohbetten teslim edilen araştırma raporu oturum çıktısıdır (Paket 3) — 18 Kasım 2026

`goal_executor.run()` tek darboğazdır: runtime + owner + `latest(owner)` kaydı + kullanıcıya teslim edilen metin aynı anda burada bulunur, `_owned(runtime)` ise owner'ı `runtime.profile.slug`'a bağlar (uyuşmazlık `PermissionError`). Paket 3 bu noktaya tek bir yayıncı ekler: hedef tamamlanmış, kanıtında `research` adımı **var** ve o kanıtın çıktısında `file`/`files` **yoksa** rapor sohbette teslim edilmiştir ve `runtime._session().last_doc = (metin, "", "arastirma")` olur. Böylece "çıktıyı PDF olarak kaydet" gerçek bir şeye bağlanır; dosyaya yazılmış teslimat kendi yolunu taşır ve kopyalanmaz (dosya teslim eden hedef yayınlamaz), araştırma içermeyen hedef (ör. not kaydı) hiç yayınlanmaz. Yayıncı owner dışına çıkamaz: slug eşitliği, boş olmayan metin ve sözlük kayıt koşulları sağlanmazsa hiçbir şey yazılmaz. Yan etkisi bilinçlidir: `last_doc` dolunca mevcut sesli "çıktı hazır" yolu (`engine_output._doc_ready_line`) devreye girer, bu yüzden `arastirma` etiketi kendi baş cümlesini alır — "Araştırma raporunu ekrana yazdım." — ve rapor "analiz" diye anons edilmez. Model bağlantısı `brain_context._session_refs` üzerinden artifact kartıdır (yalnız slot + etiket; içerik ve parmak izi gitmez), `current.current_output.available` gerçek oturum çıktısını sayar ve yokken `documents.export` adaylıktan düşer. Kanıt: `tests/test_goal_executor.py` (sohbetten teslim edilen araştırma raporunun oturum çıktısı olması + 64 hex parmak izi, dosya teslim eden hedefin yayınlamaması, araştırmayan hedefin sahte rapor iddia etmemesi), `tests/test_speech_pace.py` (`SpokenResultHead`: araştırma anonsu + eski tür başlıklarının karakterizasyonu), `tests/test_brain_b3_output_diagnose.py` (kayıt akışının uçtan uca hâli). Mock yeşili gerçek kullanıcı kabulü değildir: aynı SHA'da Windows CI + PC watcher "passed" ve fiziksel gecede gerçek model ile "araştır → sohbette rapor → çıktıyı PDF olarak kaydet" akışı ayrıca ölçülür.




- **Çağrısız uzman-yürütücü yardımcıları silindi (18 Kasım 2026, ölü sembol göçü):** `brain_delegate.try_run` ve yalnız ona hizmet eden `_safe`/`_render` (artık gereksiz olan `goal_tools` importuyla birlikte) üretimde hiç çağrılmıyordu; hedef yürütmenin tek sahibi durable `goal_executor` → `specialist_orchestrator.execute_step` hattıdır ve `replay_safe` denetimi orada kalır. `brain_delegate.plan/run` ile `specialist_orchestrator.run` durable-olmayan convenience yolu **bilinçli sınır** olarak durur (`docs/architecture/JARVIS_HERMES_ADAPTER_BOUNDARY_V1.md`); emekliliği "Scheduler tektir" açısından ayrıca karar ister ve `docs/BEKLEYEN_ISLER.md`'de kayıtlandı. Kanıt: `tests/test_dead_symbol_retirement.py` (fiziksel-yokluk + `catalog`/`assign`/`execute_step` sahiplerinin canlılığı) ve mevcut `tests/test_brain_delegate.py`.
