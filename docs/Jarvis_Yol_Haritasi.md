# Güncel yol haritası notu — 6 Aralık 2026

Geliştirme usulü [AGENTS.md](../AGENTS.md); güncel iş sırası [Program Ledger](architecture/JARVIS_PROGRAM_LEDGER_V1.md) ile birlikte okunur. Öncelik mevcut mimari ve OTO-SER'in tamamlanması, legacy/mükerrer kod, yama ve geçersiz test temizliğidir. Dosya Masası ve Çalışma mevcut arayüzle korunur, düzeltmeleri temiz mimariye göre yeniden değerlendirilir. Tek Brain, Core, Canonical Scheduler, alan içi uzmanlar, kısa yetenek farkındalığı ve ihtiyaçta ayrıntı hedefi sabittir. Faz 6 geliştirici kontrollü araçlar ve kullanıcı işi için güvenli kod çalıştırma olarak sonraki aşamadır; şifreli geliştirme ve JARVIS'in kendini değiştirmesi geri gelmez.

Aşağıdaki tarihli kayıtlar geçmiş uygulama/kanıt durumudur; eski test sayısı, uygulama ayrıntısı ve PR kararları güncel geliştirme emri değildir. T12'nin beş senaryo ve yüzde kontenjan kuralı yürürlükte değildir. [Kullanıcı senaryoları](Kullanici_Senaryolari.md) kabul örnekleridir. Bu not hiçbir fazı tamamlanmış ilan etmez.

---

### 2026-12-04 — T170: Otonomi durdurmayı adım ortasına taşı (Faz 3 · OTO-1)

- **Sorun:** Durdurma yalnız adım sınırlarında okunuyordu. Bir adımın içindeki
  `time.sleep` çağrıları (pencere bekleme, Enter sonrası, tıklama sonrası)
  saniyelerce sürüyor; Esc/duraklat/iptal bu süre boyunca görünmüyordu. Kuyruk
  yalnız adım bitince `stop()` ile yoklanıyordu. `pc_task._RUNNERS`
  lambdaları `abort` almadığı için adım ortası jetonu runner'a da ulaşamıyordu.
- **Ekleme:** `pc_autonomy.CancelToken` tek okuma noktası oldu: `abort`
  anında, `should_stop` en çok 0,5 sn aralıkla okunur; ilk True kalıcıdır,
  okuma hatası fail-closed durdurur. `pc_hands._pause` 50 ms'lik dilimlerle
  bekler ve her dilimde `is_set()` yoklar; pencere/Enter/tıklama/kopyalama
  beklemeleri buna geçti. `pc_task` runner'ları `abort`u `_invoke` ile
  yalnız gerektiğinde geçirir; eski çağrı biçimleri korunur. Kuyruk
  `still_allowed` ile adım ortasında yalnız okuma yapar; çalışma izini en çok
  dakikada bir yeniler, böylece gerçek uzun bir UI/model çağrısı ölü süreç
  sanılmaz. `stop()`un yan etkisi adım sınırlarında kalır.
- **Karar:** A) iş parçacığını zorla öldürmek — yarıda kalan UI eyleminin
  etkisi bilinmez, reddedildi; B) işbirlikçi jeton + kısa bekleme dilimleri —
  seçildi; C) yalnız kuyruk sonucunu geç işaretlemek — kullanıcı saniyelerce
  beklerdi, yetersiz.
- **Kanıt:** `test_pc_autonomy_cancel` 23/23; PC/otonomi hedefli 132/132;
  `architecture_guard` OK; tam paket **8.373 test OK (skipped=5)**.
- **Dürüst sınır:** İşletim sistemi/UI çağrısının kendisi (ör. `pyautogui.press`,
  `find_window`) syscall ortasında kesilemez; iptal ancak o çağrı dönünce veya
  bir sonraki kısa beklemede etkili olur. Zorla sonlandırma yoktur. Kuyruk
  yoklaması 0,5 sn, kira yenileme 60 sn aralıklıdır. `serbest` modu bu
  değişiklikle açılmaz; ödeme/model gibi dış çağrıların kendi zaman aşımları
  ayrıca geçerlidir.

---

### 2026-12-04 — T169: Google OAuth token yenilemesini egress kapısına bağla (Faz 3 · OTO-2)

- **Sorun:** T166 yalnız Gmail/Takvim/Görevler REST isteklerini kapıya bağlamıştı.
  `google_api._creds`, süresi dolmuş token'ı `creds.refresh(Request())` ile
  doğrudan yeniliyordu; `google_auth_httplib2.AuthorizedHttp` de 401/expired
  durumunda kendi iç `_request` nesnesiyle Google token uç noktasına gidiyordu.
  Bu iki yol `egress_gate` kararını atlıyor, `gizli`/`yerel` modda bile ağ ve
  credential değişimi denemesi yapabiliyordu.
- **Ekleme:** `_OAuthEgressRequest`, google-auth'ın token yenileme çağrısını
  ağdan önce `API_WRITE` / `PRIVATE` olarak kapıya verir. Hedef
  `destination_allowlist` ile yalnız üç Google token uç noktasına sınırlanır;
  liste dışı hedef `EGRESS_DESTINATION_NOT_ALLOWED` ile reddedilir. Redirect
  kapalıdır; allowlist dışına yönlendirme ile çıkılamaz. Hem
  `_creds` doğrudan refresh yolu hem `AuthorizedHttp._request` sarılır.
  `EgressDenied` `PermissionError`'a çevrilmez; `health()` gizli/yerel modda
  yanlış “izin çalışmıyor” uyarısı üretmez.
- **Karar:** A) token yenilemeyi kapı dışında bırakmak — gizli modda sızıntı
  yolu kalırdı; B) iki refresh yolunu da kapılamak + hedef allowlist — seçildi;
  C) gizli modda Google'ı tamamen kapatmak — mevcut `privacy.blocked('web')`
  davranışını genişletir, bu dilimin konusu değil; reddedildi.
- **Kanıt:** `test_google_egress_gate` 13/13, `test_egress_gate` 24/24,
  `test_google_network_unavailable` ve `test_brief_and_google_permissions`
  ile hedefli 58/58; `architecture_guard` OK. Tam paket: **8.350 test OK (skipped=5)**.
- **Dürüst sınır:** Google'ın ilk tarayıcı izin akışı (`InstalledAppFlow`) hâlâ
  bu taşımanın dışındadır; token yenileme gövdesi kapıya verilmez çünkü bu,
  credential'ın kendi sağlayıcısına yaptığı zorunlu değişimdir. Allowlist tam
  URL eşleşmesidir; özel/enterprise token uç noktaları reddedilir. `AuthorizedHttp._request`
  özel bir google-auth alanıdır; sürüm değişirse ayrıca doğrulanmalıdır.
  Kütüphane içi diğer taşımaların görünürlüğü sürer.

---

### 2026-12-04 — T168: Edge TTS taşımasını egress kapısına bağla (Faz 3 · OTO-2)

- **Sorun:** Edge TTS iki taşıma kullanıyordu: `voice_edge_warm._connect` içinde
  `aiohttp` WebSocket ve soğuk yolda `voice_edge._stream` içinde
  `edge_tts.Communicate`. İkisi de merkezi `egress_gate` kararını atlıyordu;
  `gizli` modda çevrimiçi ses seçiliyse metin buluta gidebiliyordu. Envanter
  tarayıcısı `aiohttp.ClientSession`, `.ws_connect` ve `edge_tts.Communicate`
  çağrılarını görmediği için bu açık yeşil testlerle saklanıyordu.
- **Ekleme:** Sıcak bağlantı `HTTP_REQUEST` / `PUBLIC` olarak `audit=False` ile
  kapıya bağlandı; karar `edge_tts` içe aktarımından ve `aiohttp.ClientSession`
  açılışından önce verilir. Gerçek metin gönderimi `_turn_locked` içinde
  `MESSAGE_SEND` / `CONVERSATION` olarak SSML gövdesiyle denetlenir; soğuk yol
  `_stream` de aynı sınıfla metni kapıya verir. `audit=False` yalnız yaklaşık
  4 saniyelik bağlantı yoklaması içindir; metin kararları son-30 halkasına
  yazılır. `gizli` modda Edge sesleri artık `VOICE_PRIVACY_ONLINE_DISABLED`,
  `yerel` modda `VOICE_PRIVACY_LOCAL_ONLY` ile en başta reddedilir; kullanıcıya
  "Gizli modda çevrimiçi ses buluta gönderilmez; ses tercihin korundu, yanıt
  yalnız yazılı gösterildi." bildirilir. Yerel Piper/Windows sesi etkilenmez;
  sessiz yedek ses seçilmez, yanıt yazılı kalır. Kapı reddi Edge adaptöründe
  `EdgeVoiceUnavailable` olarak tiplenir, genel "ısınma hatası" sayılmaz.
  Envanter tarayıcısı üç taşıma biçimini de görür.
- **Karar:** A) yalnız bağlantıyı kapılamak — sıcak metin yine giderdi;
  B) bağlantı + gerçek gönderim + çalışma zamanı ön reddi — seçildi;
  C) Edge yerine otomatik Piper — ses kimliğini değiştirirdi, reddedildi.
- **Kanıt:** `test_voice_edge_egress` 6/6; `test_egress_inventory` 6/6;
  `test_voice_runtime_bridge` 66/66; mevcut `test_voice_edge`,
  `test_voice_edge_warm` ile birlikte hedefli 107/107. Tam paket: **8.343 test OK (skipped=5)**.
- **Dürüst sınır:** Mod değişmeden önce açılmış sıcak WebSocket proaktif
  kapatılmaz; sonraki her metin gönderimi kapıda reddedilir ve veri gitmez,
  ancak TCP soketi TTL/kapatma gelene kadar açık kalabilir. Bağlantı kararı
  `audit=False` olduğu için güvenlik halkasında görünmez; gönderim kararları
  görünür. `permission=True` çağrı başına etkileşimli onay değil işlem iznidir.
  Envanter yalnız doğrudan Python çağrılarını görür; kütüphane içi taşıma
  görünmezliği sürer. Bu dilim `gizli` modda çevrimiçi sesi kapatır; bu bilinçli
  politika uygulamasıdır, geri alınabilir bir ses tercihi değildir.

---

### 2026-12-04 — T167: Ham TCP internet yoklamalarını egress kapısına bağla (Faz 3 · OTO-2)

- **Sorun:** `web.Sampler._ping`, `diagnose.check_internet` ve
  `ollama_hint._probe` doğrudan `socket.create_connection` ile dış hedefe
  bağlanıyordu. Envanter taraması yalnız `requests`/`urlopen`/`http.client`
  gördüğü için bu üç yol merkezi kapıyı ve `gizli`/`yerel` mod kararını
  atlıyordu; arayüz göstergesi 20 saniyede bir dışarı çıkıyordu.
- **Ekleme:** Üç yoklama `HTTP_REQUEST` / `PUBLIC` / `permission=True` olarak
  `egress_gate.require` öncesine bağlandı. `gizli`/`yerel` modda arayüz
  göstergesi çevrimdışı kalır ve soket açılmaz; teşhis `warn` + "Yoklama kapalı"
  döner; Ollama ipucu kapı reddinde yoklama yapmadan `True` döner (yanlış
  "internet yok" demez). `egress_gate.check(..., audit=False)` eklendi; yalnız
  20 saniyelik arayüz yoklaması kararı denetim halkasına yazmaz, karar yine
  uygulanır. Envanter tarayıcısı `socket.create_connection` çağrılarını da
  görür; üretimdeki üç çağrının tamamı kapılıdır.
- **Kanıt:** `test_egress_probes` 7/7; `test_egress_inventory` 4/4;
  `test_egress_gate` 23/23 + `test_egress_privacy_mode` 10/10. Tam paket:
  **8.334 test OK (skipped=5)**.
- **Dürüst sınır:** Bu dilim yalnız ham TCP yoklamalarını kapatır; `aiohttp`
  WebSocket (Edge TTS sıcak bağlantısı) ve kütüphane içi taşımalar envanterde
  hâlâ görünmez. `audit=False` yalnız içeriksiz arayüz yoklaması içindir; bu
  kararlar son-30 güvenlik halkasında görünmez. `permission=True` çağrı başına
  arayüz onayı değil, işlem iznidir. Yoklamalar kullanıcı verisi taşımaz; yine
  de `gizli`/`yerel` modda arayüz "internet yok" gösterebilir.

---

### 2026-12-04 — T166: Google REST taşımasını egress kapısına bağla (Faz 3 · OTO-2)

- **Sorun:** Gmail/Takvim/Görevler ve publish Gmail/YouTube istemcileri kendi
  `AuthorizedHttp` taşımalarını kuruyordu. Envanter taraması doğrudan Python
  çağrılarını gördüğü için bu istemciler merkezi kapıyı tamamen atlıyordu.
- **Ekleme:** `_authorized_http` ve `_gate_authorized_client` eklendi; üç
  `AuthorizedHttp` kurulumunun tamamı bu yardımcıyı kullanıyor. GET/HEAD/OPTIONS
  `HTTP_REQUEST`, POST/PUT/PATCH/DELETE `API_WRITE` olarak değerlendiriliyor;
  veri sınıfı `PRIVATE`, izin OAuth hesap izni (`permission=True`), istek gövdesi
  de kapıya veriliyor. `build` keşif isteği dahil her çağrı kapıdan geçiyor;
  kapı reddederse ağ çağrısı hiç başlamıyor.
- **Kanıt:** `test_google_egress_gate` 7/7; mevcut Google ağ 6/6, brain08 21/21,
  publish 17/17. Tam paket: **8.326 test OK (skipped=5)**.
- **Dürüst sınır:** OAuth token yenileme/ilk izin akışı `_creds` içinde, taşımadan
  önce ve kapı dışında çalışır; `httplib2` redirect hedefi yeniden
  değerlendirilmez; `permission=True` çağrı başına arayüz onayı değil, hesap
  iznidir. `gizli`/`yerel` modda API çağrısı T165 gereği kapalıdır; token
  yenilemesi yine de denenebilir.

---

### 2026-12-04 — T165: Gizlilik modunu tek egress kapısında uygula (Faz 3 · OTO-2)

- **Sorun:** `egress_gate` veri sınıfı, izin ve credential denetliyordu; ancak
  `privacy.mode()` kararına bakmıyordu. `yerel` modda dahi `permission=True`
  taşıyan uzak bir çağrı kapıdan geçebiliyor, `gizli` modda web işlemleri
  yalnız üst katman kontrollerine güveniyordu.
- **Ekleme:** Kapı artık yerel olmayan hedeflerde modu uygular: `yerel` hiçbir
  uzak çağrıya izin vermez; `gizli` web işlemlerini (HTTP, arama, form, upload,
  mesaj, webhook, API yazma) reddeder. `gizli` modda `MODEL_CALL` açık kalır
  çünkü mevcut sözleşme bulut metnini maskeler; `yerel` modda o da kapalıdır.
  Loopback hedefler iki modda da serbesttir. `privacy.mode()` çağrısı hata
  verirse karar fail-closed: `EGRESS_PRIVACY_MODE_UNKNOWN`. Ayar dosyası
  okunamazsa mevcut `privacy` davranışı geçerlidir ve mod `normal` sayılır;
  bu PR o davranışı değiştirmez.
- **Kanıt:** `test_egress_privacy_mode` 10/10; `test_egress_gate` 23/23 ve
  `test_egress_audit` 4/4 (mod normal sabitlenerek deterministik); etkilenen
  oto-preflight, font, wakeword, updater, sosyal okuma, outlook, süreklilik,
  yönlendirme ve public-read dosyaları yeşil.
- **Dürüst sınır:** `gizli` modda model çağrısı açıktır; metnin gerçekten
  maskelendiğini kapı doğrulamaz. `public_sources` kendi DNS-pinli kapısını
  kullanır; merkezi kapı onun herkese açık okuma istisnasını devralmaz. Yalnız
  loopback yerel sayılır; LAN hedefleri uzak sayılır. Çağrı başına etkileşimli
  onay/approval economy ve `serbest` yoktur.

---

### 2026-12-04 — T164: Egress kararlarını güvenlik ekranında görünür kıl (Faz 3 · OTO-2)

- **Sorun:** Kapı reddetse bile karar çoğu yolda genel hataya veya sessiz
  yedeğe dönüşüyordu; kullanıcı hangi çağrının neden durduğunu göremiyordu.
- **Ekleme:** `egress_gate` son **30** kararı yalnız bellekte tutar
  (`recent`). Kayıtta işlem, ana makine adı, amaç, veri sınıfı, izin/ret,
  gerekçe kodu ve redakte gerekçe var; tam URL, sorgu, istek gövdesi ve
  credential yok. `/api/egress_recent` ve **Ayarlar › Güvenlik › Dış çağrı
  kararları** kartı bunu gösterir.
- **Kanıt:** `test_egress_audit` 4/4 (ret/izin, secret ve tam URL sızmıyor,
  halka boyutu, tek kayıt), `test_egress_gate` 23/23, köprü kayması 5/5
  (186 çağrı, 142 ad, eksik yok), `node --check` OK.
- **Dürüst sınır:** Kayıt oturumludur, diske yazılmaz ve yeniden başlatmada
  sıfırlanır; bu bir kalıcı denetim defteri değildir. Hedef yalnız ana makine
  adıdır; yol/query gösterilmez. Çağrı başına etkileşimli onay, approval
  economy ve `serbest` mod yoktur; V1.1 otonomi tasarımı değişmedi.

---

### 2026-12-04 — T163: Egress kapsamını kalan sahipler ve envanterle kapat (Faz 3 · OTO-2)

- **Sorun:** Yazı tipi ve uyandırma modeli indirmeleri doğrudan ağa çıkıyordu;
  ayrıca yeni bir ungated çağrı eklendiğinde bunu yakalayan bir kontrol yoktu.
- **Ekleme:** `web.py:_fetch_fonts` ve `modules/wakeword_models.py:_download`
  artık `PUBLIC / HTTP_REQUEST` olarak `egress_gate.require` çağırır.
  `test_egress_inventory` üretimdeki doğrudan çağrıları tarar; her çağrı ya
  kapıdan geçmeli ya da gerekçeli istisna olmalıdır.
- **Kanıt:** yeni testler 7/7 (2 font, 2 wakeword, 3 envanter),
  `test_wakeword_models` 5/5, mimari kapı ve yol haritası kontrolü OK.
- **Onaylı istisnalar:** `public_sources.fetch` kendi DNS-pinli genel-HTTPS
  kapısıdır; Google API/OAuth istemci taşıması kütüphane yönetimlidir; LAN
  yazıcısı bulut dışıdır; Ollama yolları loopback'tir. Bu istisnalar envanter
  testinde gerekçeleriyle görünür.
- **Dürüst sınır:** Envanter yalnız bilinen doğrudan Python çağrılarını görür;
  kütüphane içi taşımayı veya Node/browser istemcisini kapsamaz. Onay hâlâ
  çağrı başına etkileşimli değildir; approval economy ve `serbest` yoktur.

---

### 2026-12-04 — T162: Güncelleme indirmelerini egress kapısına bağla (Faz 3 · OTO-2)

- **Sorun:** `updater.py:_get` doğrudan `urllib.request.urlopen` çağırıyordu;
  GitHub commit/zipball indirmeleri tek outbound karar noktasını atlıyordu.
- **Ekleme:** `_get` artık `HTTP_REQUEST` ve `PUBLIC` olarak
  `egress_gate.require` çağırır. URL'de gizli değer varsa indirme ağa çıkmadan
  `PermissionError` ile durur.
- **Kanıt:** `test_updater_egress` 2/2 (kapı çağrısı, kimlikli URL bloklama),
  `test_safe_updater` 20/20, `test_architecture_v57` 3/3,
  `test_repository_target` 2/2, mimari kapı ve yol haritası kontrolü OK.
- **Dürüst sınır:** GitHub token'ı kendi yetkili taşıyıcı başlığıdır ve gate'e
  verilmez; başlık taraması sağlayıcı auth'unu kapsamaz. Onay, uygulamanın
  yerleşik güncelleme denetimi/indirmesidir; çağrı başına etkileşimli onay yok.
  Approval economy ve `serbest` mod yoktur; diğer outbound sahiplerinin bir
  kısmı hâlâ bağlı değildir.

---

### 2026-12-04 — T161: Sosyal medya okumalarını egress kapısına bağla (Faz 3 · OTO-2)

- **Sorun:** `modules/social_reads.py:_get` doğrudan `requests.get` çağırıyordu.
  Instagram/Telegram okumaları kimlik taşıyabilir; URL'ye gömülü bir jeton tek
  outbound karar noktasından geçmeden ağa çıkabilirdi.
- **Ekleme:** `_get` artık `HTTP_REQUEST` olarak `egress_gate.require` çağırır.
  URL'de gizli değer varsa istek ağa çıkmadan `PermissionError` ile durur; kendi
  yetkili kimlik başlığı (Bearer) taşıyıcı tarafından eklenmeye devam eder.
- **Kanıt:** `test_social_reads_egress` 2/2 (kapı çağrısı, kimlikli URL bloklama),
  hava durumu 3/3, publish egress 4/4, mimari kapı ve yol haritası kontrolü OK.
- **Dürüst sınır:** Onay, açık sosyal okuma isteğinin kendisidir; çağrı başına
  etkileşimli onay yok. Kimlik başlığı gate'e verilmez (kendi yetkili taşıyıcı),
  bu yüzden başlık taraması sağlayıcı auth'unu kapsamaz. Approval economy ve
  `serbest` mod yoktur; diğer outbound sahiplerinin bir kısmı hâlâ bağlı değildir.

---

### 2026-12-04 — T160: Hava durumu dış çağrılarını egress kapısına bağla (Faz 3 · OTO-2)

- **Sorun:** `modules/weather.py` IP konumu, şehir araması ve tahmin için doğrudan
  `requests.get` çağırıyordu. Şehir adı kullanıcıya ait olabilir; hava durumu
  isteğine gizli değer karışırsa tek outbound karar noktası devrede değildi.
- **Ekleme:** `locate_me` PUBLIC HTTP_REQUEST, `geocode` SEARCH_QUERY (açık hava
  durumu isteği onay sayılır), `forecast` PRIVATE HTTP_REQUEST olarak
  `egress_gate` üzerinden geçer. Gizli değer taşıyan şehir sorgusu ağa çıkmadan
  reddedilir; kapı reddi sessiz başarı değil, `None`/`{}` dönüşüdür.
- **Kanıt:** `test_weather_egress` 3/3 (kapı çağrısı, gizli şehir bloklama,
  koordinat sınıfı), `test_cleanup_security` 10/10, `test_oto_preflight` 8/8,
  `test_publish_egress` 4/4, mimari kapı ve yol haritası sapma kontrolü OK.
- **Dürüst sınır:** Onay, açık hava durumu isteğinin kendisidir; her çağrı için
  ayrı etkileşimli onay yok. HTTP/form/upload/message/webhook/API-write yollarının
  tamamı hâlâ bağlı değildir; approval economy ve `serbest` mod yoktur.

---

### 2026-12-04 — T159: Belge çakışma artıkları temizliği

- **Sorun:** T153 merge'inden kalan iki çakışma işareti satır sonunda duruyordu.
  Okuyucu ve ajan bunları gerçek içerik sanabilir, belge aramaları yanlış sonuç
  verebilirdi.
- **Ekleme:** İki satırdaki çakışma artığı kaldırıldı; T155/T150/T153 metinleri
  aynen korundu. İşlevsel kod, izin, egress veya otonomi davranışı değişmedi.
- **Kanıt:** `git grep` çakışma işareti bulmuyor; mimari kapı ve yol haritası sapma
  kontrolü OK; belge indeks testleri yeşil.
- **Dürüst sınır:** Yalnız belge hijyeni; committed geçmişteki hatalı satırlar
  geriye dönük değiştirilmedi.

---

### 2026-12-04 — T158: Adım sınırında çalışma izi yenileme (Faz 3 · OTO-1)

- **Sorun:** T157 sabit 900 saniyelik kiralama yazıyordu; meşru ama uzun süren çok
  adımlı iş 15 dakikayı aşınca sonraki `run_due` onu yarıda kalmış sanıp
  duraklatabiliyordu. Kiralama yalnız bir kez yazıldığı için canlı süreçle ölmüş
  süreç ayırt edilemiyordu.
- **Ekleme:** `run_due` durdurma geri çağrısı artık her adım sınırında
  `_refresh_running` üzerinden `lease_until` alanını yeniler. Yalnız
  `waiting`/`running` işe dokunur; `started` değişmez. İş duraklatılmış, iptal
  edilmiş veya kuyruktan silinmişse `False` döner ve hiçbir alan yazılmaz; böylece
  kullanıcı kararı geri açılmaz. Süresi dolmuş iz süpürmesi fail-closed kalır.
- **Kanıt:** `test_pc_autonomy_queue` 18/18 (adım sınırı yenileme, duraklatma/iptal
  sırasında geri açmama testleri dâhil), `test_autonomy_control` 7/7,
  `test_autonomy_status` 5/5; mimari kapı ve yol haritası sapma kontrolü OK; tam
  suite 8.290 test yeşil.
- **Dürüst sınır:** Kiralama yalnız adım sınırında yenilenir. 15 dakikadan uzun tek
  bir sağlayıcı/UI çağrısı sürerse iş yine `paused` olabilir; çağrı ortasından
  kesilmez, geç sonuç terminal durumu geri açmaz. Gerçek orta-adım iptali, otomatik
  uyanma, parent/child bütçesi ve `serbest` mod yoktur; ücretli yönlendirici
  değişmedi.

---

### 2026-12-04 — T157: Çalışma izi ve bayat iş kurtarma (Faz 3 · OTO-1)

- **Sorun:** Çalışan iş kalıcı kuyrukta `waiting` kalıyor, yalnız `started` zamanını
  taşıyordu. Süreç/oturum adım ortasında çökerse bu iz kalıcı oluyor ve bir sonraki
  `run_due` aynı işi görünürde hiçbir şey olmamış gibi baştan çalıştırıyordu; yarıda
  kalan adımın etkisi bilinmediği hâlde kör tekrar mümkündü.
- **Ekleme:** `run_due` işe başlarken `started` + `lease_until` yazar
  (`RUNNING_LEASE_SECONDS = 900`). Taze kiralamalı iş seçimde atlanır. Süresi dolmuş
  veya bozuk izli iş `_recover_stale` ile **paused** olur, `last.status = "stale"` ve
  sonuç bilinmiyor açıklaması alır; otomatik yeniden denenmez. `resume_goal` kiralamayı
  temizler ve işin **baştan** deneneceğini açıkça söyler. Manuel duraklat/iptal/devam
  geçişleri de çalışma izini temizler.
- **Kanıt:** `test_pc_autonomy_queue` 17/17, `test_autonomy_control` 7/7,
  `test_autonomy_status` 5/5; mimari kapı ve yol haritası sapma kontrolü OK; tam suite
  8.289 test yeşil (skipped=5).
- **Dürüst sınır:** T157 diliminde kiralama sabitti; T158 artık adım sınırında
  yeniliyor. Bayat izi yine yalnız `run_due` süpürür. Süreç 15 dakikadan uzun tek
  bir sağlayıcı/UI çağrısında kilitli kalırsa iş paused olur, fakat çalışan çağrı
  ortasından kesilmez; geç sonuç terminal durumu geri açmaz. Devam açık kullanıcı
  kararıdır ve işi baştan çalıştırır. Gerçek orta-adım iptali, parent/child bütçesi
  ve otomatik uyanma yoktur.

---

### 2026-12-04 — T156: Kuyruk iptali/duraklatması çalışan işte de terminal (Faz 3 · OTO-1)

- **Sorun:** `run_due` işi `waiting` durumunda çalıştırıyordu; `otonomi iptal <iş>` veya
  `otonomi duraklat <iş>` çalışma sırasında durum yazsa da dönen geç sonuç `run_due` sonunda
  `done`/`paused` ile eziyordu. “İptal terminaldir” sözü çalışan işte tutmuyordu; ayrıca bütçe
  kapısı nedeniyle duran iş `failed` görünüyordu.
- **Ekleme:** Kuyruk okuma/yazma işlemleri tek süreç içi `_LOCK` ile sıralanır. `run_due` seçilen
  işe `started` zamanı yazar, çalışma sırasında `stop` geri çağrısı mod kapısına ek olarak tam o
  kimliğin kalıcı durumunu yoklar; iş artık `waiting`/`running` değilse sonraki adım başlatılmaz.
  Dönen sonuç terminal `cancelled` durumunu ezemez; `paused` durumu da korunur ve `resume_goal`
  ile devam eder. Geç sonuç yalnız `last` altında denetim için saklanır. Mod kapanmasıyla duran iş
  artık `paused` olur (bütçe tüketimine rağmen iş kaybolmaz).
- **Kanıt:** `test_pc_autonomy_queue` 12/12, `test_autonomy_control` 7/7,
  `test_autonomy_status` 5/5, `test_pc_autonomy` 9/9; `architecture_guard` ve yol haritası
  sapma kontrolü ayrıca koşulur.
- **Dürüst sınır:** Çalışan sağlayıcı/UI çağrısı ortasından kesilmez; iptal bir sonraki güvenli
  adım sınırında etkili olur. Süreç çökerse `started` alanı kalır ve iş yine `waiting` sayılır;
  TTL/lease ve otomatik uyanma yoktur, `serbest` mod kapalıdır.

### 2026-12-03 — T155: Cloudflare sohbet gövdesi egress kapısı (Faz 3 · OTO-2)

- **Sorun:** `cloudflare_chat.chat` kullanıcı satırlarını `requests.post` ile doğrudan
`api.cloudflare.com`'a gönderiyordu; T147 yalnız `llm._send_provider` yolu için kapı çağırıyordu.
Cloudflare yolu modele gömülü credential veya PII taşıyabiliyordu.
- **Ekleme:** Satırlar oluşturulduktan ve kullanıcı/hesap doğrulandıktan sonra, `requests.post`
öncesinde `egress_gate.require(destination="api.cloudflare.com", purpose="model çağrısı",
MODEL_CALL, CONVERSATION, body=rows, permission=True)` çağrılır. Credential `RESTRICTED` olduğu
için izinle bile geçmez; reddedilirse `CloudflareChatError(reason_code="EGRESS_DENIED")` yükselir
ve `requests.post` çağrılmaz. PII kullanıcının açık sohbet isteğiyle geçer.
- **Bağlama:** Cloudflare Workers AI metin sohbetinin gerçek taşıma yolu `cloudflare_chat.chat`'tir;
görsel üretim (`image_gen`) bu değişiklikten bağımsızdır.
- **Kanıt:** `test_cloudflare_chat_egress` 3/3; `architecture_guard` OK; tam suite 8117 test yeşil.
- **Dürüst sınır:** Kullanıcı onayı/approval economy yoktur; `serbest` kapalıdır. Tarama desen
tabanlıdır; sağlayıcı auth'u `Authorization` başlığındadır ve bilinçli taranmaz; diğer
HTTP/form/upload/webhook/API yazma yolları bağlı değildir.
### 2026-12-03 — T154: GitHub yayın API gövdesi egress kapısı (Faz 3 · OTO-2)

- **Sorun:** `git_publish._api` dal/PR/commit yazma gövdelerini GitHub'a doğrudan gönderiyordu;
commit içeriğine gömülü credential dışarı çıkabiliyordu. Token başlıkta taşındığı için gövde
taranmıyordu.
- **Ekleme:** `_api`, token okumadan ve taşımadan önce `egress_gate.require(destination="api.github.com",
purpose="GitHub yayını", operation=API_WRITE/HTTP_REQUEST, CONVERSATION, body=payload,
permission=True)` çağırır. `GET` `HTTP_REQUEST`, diğer metotlar `API_WRITE` sayılır. Credential
`RESTRICTED` olduğu için izinle bile geçmez; reddedilirse `PermissionError` yükselir, `_token` ve
`urlopen` çağrılmaz. PII açık yayın komutunun izniyle geçer.
- **Bağlama:** `git_publish` dal oluşturma, commit, PR ve yayın durumu yollarının tamamı `_api`
üzerinden bu kapıya bağlıdır.
- **Kanıt:** `test_git_publish_egress` 4/4, `test_brain_pr3b_legacy_front_door_authority` 93/93;
`architecture_guard` OK; tam suite 8114 test yeşil.
- **Dürüst sınır:** GitHub token'ı `Authorization` başlığındadır ve bilinçli taranmaz; aksi hâlde her
gerçek yayın kendi kimlik bilgisinden reddedilirdi. Tarama desen tabanlıdır; kullanıcı onayı/approval
economy yoktur; `serbest` kapalıdır. Diğer HTTP/form/upload/webhook yolları ve `urllib` tabanlı
updater indirme yolu bağlı değildir.
### 2026-12-03 — T153: Telefon bildirimi egress kapısı (Faz 3 · OTO-2)

- **Sorun:** `notify.send` ntfy'ye başlık ve mesajı doğrudan gönderiyordu; hatırlatma/uyarı metnine
gömülü credential veya PII dışarı çıkabiliyordu.
- **Ekleme:** Gönderimden önce `egress_gate.require(destination="ntfy", purpose="telefon bildirimi",
MESSAGE_SEND, CONVERSATION, body={title,message}, permission=True)` çağrılır. Kullanıcı bildirimi
kendisi açtığı/istediği için PII açık izinle geçer; credential hiç geçmez. Reddedilirse `send` False
döner ve `requests.post` çağrılmaz. Kullanıcı hatırlatma, Google izni, finans alarmı ve olay kanalı
bildirimleri aynı yoldan geçer.
- **Kanıt:** `test_notify_egress` 3/3, `test_finance_alert_tick` 12/12,
`test_finance_notification_title` 6/6, `test_phase2_wiring` 25/25,
`test_delivery_receipt_honesty` 16/16, `test_brain_03_typed_domain_wiring` 52/52;
`architecture_guard` OK; tam suite 8105 test yeşil.
- **Kapı kapsamı:** İşlem türü `MESSAGE_SEND`; ntfy konu adı URL/gövde dışında kalır, tarama başlık/mesaj
gövdesidir.
- **Dürüst sınır:** Kullanıcı onayı/approval economy yoktur; `serbest` kapalıdır. Tarama desen
tabanlıdır; diğer HTTP/form/upload/webhook yolları ve sağlayıcı auth'u bağlı değildir.
### 2026-12-03 — T152: Çalışma paneli aramaları egress kapısı (Faz 3 · OTO-2)

- **Sorun:** `studymedia` yan paneli konu metnini Vikipedi/Wikimedia ve YouTube arama API'sine
doğrudan gönderiyordu; kullanıcı/çalışma içeriğine gömülü credential veya PII dışarı çıkabiliyordu.
- **Ekleme:** `_get` isteğe bağlı `egress_text` alır ve taşımadan önce
`egress_gate.require_search(..., provider=host)` çağırır. Vikipedi/Wikimedia aramaları ve YouTube
`q` sorgusu konuyla bağlanır; özet sayfası ve servis anahtarı taşıyan listede çekme yolu bilinçli
olarak kapı dışındadır (public veri, sağlayıcı auth'u). Credential `RESTRICTED` olduğu için izinle
bile geçmez; e-posta/telefon/IBAN `PRIVATE` olduğu için açık izinsiz reddedilir. Reddedilirse panel
boş kalır; `requests.get` çağrılmaz.
- **Bağlama:** Çalışma ekranının gerçek yan panel yolu `_wiki_images`, `_wiki_summary` ve `_youtube`
üzerinden bu kapıya bağlıdır.
- **Kanıt:** `test_studymedia_egress` 4/4; `architecture_guard` OK; tam suite 8102 test yeşil.
- **Dürüst sınır:** Kullanıcı onayı/approval economy yoktur; `serbest` kapalıdır. Wikimedia özet
sayfası ve YouTube `videos` popüler liste yolu bilinçli kapı dışıdır; tarama desen tabanlıdır. Diğer
HTTP/form/upload/webhook yolları bağlı değildir.
### 2026-12-03 — T151: YouTube araması egress kapısı (Faz 3 · OTO-2)

- **Sorun:** `media.youtube` kullanıcı sorgusunu `requests.get` ile doğrudan YouTube'a gönderiyordu;
arama sorgusu dış etkili bir egress işlemidir ve T143 kapısından geçmiyordu. Sorguya gömülü
credential veya PII dışarı çıkabilirdi.
- **Ekleme:** İstekten önce `egress_gate.require_search(query, provider="youtube")` çağrılır.
Credential `RESTRICTED` olduğu için izinle bile geçmez; e-posta/telefon/IBAN `PRIVATE` olduğu için
açık izin olmadan reddedilir. Reddedilirse `BrowserOpenResult(ok=False)` döner; `requests.get` ve
tarayıcı açma hiç çalışmaz. Sıradan sorgu aynı davranışı korur: ilk video varsa izleme sayfası,
yoksa YouTube arama sayfası açılır.
- **Bağlama:** Gerçek kullanıcı “YouTube'da X aç” akışı `media.youtube` üzerinden bu kapıya bağlıdır;
`media.search` yönlendirmesi değişmedi.
- **Kanıt:** `test_media_egress` 4/4, `test_brain03_level_context_and_site` 13/13,
`test_brain_03_typed_domain_wiring` 52/52, `test_media_studio` 5/5, `test_media_social` 6/6;
`architecture_guard` OK; tam suite 8098 test yeşil.
- **Dürüst sınır:** Tarama desen tabanlıdır; sıradan sorgular izinsiz gider (beklenen). Diğer HTTP
okuma/yazma, form, upload, webhook yollarının tamamı hâlâ bağlı değildir; approval economy ve
`serbest` mod yoktur.
### 2026-12-03 — T150: Yayın/API yazma gövdesi egress kapısı (Faz 3 · OTO-2)

- **Sorun:** `publish_services._http` Telegram/WhatsApp/Instagram gönderimlerinde kullanıcı
metnini doğrudan `requests.post` gövdesine koyuyordu. Gönderim yolu outbox'tan geçmediğinde
gövdedeki credential egress kapısına takılmıyordu.
- **Ekleme:** `_http`, taşımadan önce `egress_gate.require` çağırır: hedef `yayın servisi`, işlem
`API_WRITE`, sınıf `CONVERSATION`, gövde `payload`, izin kullanıcı tarafından başlatılan gönderim
kararına dayalı `permission=True`. Gate reddederse `PermissionError` yükselir ve `requests.post`
çağrılmaz. E-posta gibi PII açık izinle geçer; credential geçmez.
- **Bağlama:** Telegram, WhatsApp ve Instagram yayın yolları aynı `_http` fonksiyonundadır. Sağlayıcı
auth'u URL yolunda veya `Authorization` başlığındadır; bunlar bilinçli olarak taranmaz, aksi hâlde
her gerçek gönderim kendi kimlik bilgisinden reddedilirdi.
- **Kanıt:** `test_publish_egress` 4/4, `test_service_work` 22/22, `test_brain_08_approval_recovery`
21/21, `test_brain_10_results` 25/25, `test_permission_policy` 10/10; `architecture_guard` OK;
tam suite 8094 test yeşil.
- **Dürüst sınır:** Tarama desen tabanlıdır; sağlayıcı auth'u (URL/başlık) bilinçli kapsam dışıdır.
Outbox dışındaki diğer HTTP/form/upload/webhook yolları hâlâ bağlı değildir; approval economy ve
`serbest` mod yoktur.

### 2026-12-03 — T149: Otonomi durdurma görünürlüğü (Faz 3 · OTO-1)

- **Sorun:** Otonomi açık/kapalı ve iş sayıları `summary()` içinde vardı ama makine-okur tek bir
durum yoktu; kullanıcı “kapı gerçekten açık mı, kaç iş bekliyor, kaçı onayda durdu?” sorusunu
tek çağrıyla göremiyordu. Kapı durumu `summary` metninde ayrıca yazmıyordu.
- **Ekleme:** `pc_autonomy_queue.stop_gate_status()` salt-okunur sözlük döndürür: `mode`, `gate`
(`open`/`closed`), `counts` (waiting/running/paused/done/failed/cancelled/unknown), `active`
(yalnız waiting/running/paused için id/owner/durum/zaman; iş metni yok), `spent_today`,
`daily_budget`. `summary()` artık kapıyı da yazar: “Otonomi açık (otonom), kapı açık; ...”. 
`serbest` `set_mode` içinde kapalı kalır; durum kapısı onu açmaz.
- **Bağlama:** Durum, gerçek kuyruk dosyasından ve `mode()`/`enabled()` otoritesinden türetilir;
iş metni/credential durum çıktısına sızmaz. Kullanıcı `summary` veya JSON durum ile duraklama,
iptal ve bekleme sayılarını görür.
- **Kanıt:** `test_autonomy_status` 5/5, `test_autonomy_control` 7/7, `test_pc_autonomy_queue` 9/9,
`test_goal_executor` 81/81; `architecture_guard` OK; tam suite 8090 test yeşil.
- **Dürüst sınır:** Görünürlük gerçek uyandırmayı/`serbest` modu açmaz. Adım ortasında (UI/HTTP)
durdurma hâlâ checkpoint tabanlı değildir; `active` yalnız kalıcı kuyruk durumunu gösterir, canlı
motorun belleğindeki adımı değil. Onay ekonomisi yoktur.
### 2026-12-03 — T148: Özel API bağlantısı egress kapısı (Faz 3 · OTO-2)

- **Sorun:** `provider_protocols._request` özel/owner-bound API bağlantılarında gövdeyi doğrudan
`requests.request` taşımasına veriyordu. `smart_router` sağlayıcı gizlilik rotasını uygulasa da
gövdedeki credential/secret egress kapısından geçmiyordu; `_send_provider` dışında kalan gerçek
model yolu buydu.
- **Ekleme:** `_request`, taşımadan önce `egress_gate.require` çağırır: hedef `base_url`, işlem
`MODEL_CALL`, veri sınıfı `CONVERSATION`, gövde `body`; izin `smart_router`/provider privacy
kararına dayandığı için `permission=True`. Gate reddederse `ProtocolError` (`EGRESS_* kodlu`)
yükselir ve `requests.request` hiç çağrılmaz. Yerel bağlantı da credential almaz; e-posta gibi PII
açık izinle geçebilir.
- **Bağlama:** Özel API sohbeti, görsel doğrulaması ve `smart_router` üzerinden gelen tüm özel
bağlantı taşımaları aynı `_request` yolundan geçer. Sağlayıcının kendi `Authorization` başlığı
kasıtlı olarak gate'e verilmez; aksi hâlde her gerçek çağrı kendi kimlik bilgisinden reddedilirdi.
- **Kanıt:** `test_provider_protocols_egress` 4/4, `test_router_connections` 12/12,
`test_paid_providers` 11/11, `test_router_physical_attempts` 5/5; `architecture_guard` OK;
tam suite 8085 test yeşil.
- **Dürüst sınır:** Tarama desen tabanlıdır; sağlayıcı auth başlığı bilinçli olarak kapsam dışıdır.
HTTP/form/upload/message/webhook/API yazma yollarının tamamı hâlâ gate'e bağlı değildir; approval
economy ve `serbest` mod yoktur.
### 2026-12-03 — T147: Model çağrısı egress kapısı (Faz 3 · OTO-2)

- **Sorun:** `egress_gate.MODEL_CALL` tanımlıydı ama gerçek model taşıma yolunda çağrılmıyordu.
`llm._send_provider` prompt/system/geçmişi doğrudan sağlayıcıya gönderiyordu; kimlik bilgisi
`privacy.redact` ile maskeleniyor olsa da maskeleme atlanırsa veya yeni taşıma eklenirse sır
çıkabilirdi.
- **Ekleme:** `llm._send_provider` taşımadan önce tek seferlik `egress_gate.require` çağırır;
`prompt`, `system` ve geçmiş gövdesi credential/secret için taranır. Sağlayıcı gizlilik/rota izni
zaten `smart_router` üzerinden alındığı için `permission=True` verilir; kimlik bilgisi izinle bile
geçmez ve `LocalModelError` ile taşıyıcı hiç çağrılmaz. Ollama yerel olsa da credential almaz;
e-posta/telefon/IBAN gibi kişisel veri model çağrısında ayrıca engellenmez.
- **Bağlama:** Gemini, Groq, Cloudflare ve Ollama taşımalarının hepsi aynı `_send_provider`
fonksiyonundan geçer; gerçek kullanıcı model akışı artık kapıya bağlıdır.
- **Kanıt:** `test_model_egress` 5/5, `test_egress_gate` 23/23, `test_provider_privacy` 23/23,
`test_provider_privacy_ttl` 5/5, `test_brain_model_understanding` 40/40,
`test_failure_classification_backoff` 11/11, `test_durable_work_regressions` 5/5;
`architecture_guard` OK; tam suite 8080 test yeşil.
- **Dürüst sınır:** Tarama credential/secret desen tabanlıdır; `permission=True` gerçek kullanıcı
onayının yerine geçmez (rota izni `smart_router`/provider privacy'de aranır). HTTP/form/upload/
message/webhook/API yazma yollarının tamamı hâlâ kapıya bağlı değildir; approval economy ve
`serbest` mod yoktur.
### 2026-12-03 — T146: Genişletilmiş credential/secret desenleri (Faz 3 · OTO-2)

- **Sorun:** `privacy._PATTERNS` yalnız API anahtarı, Bearer/Basic, e-posta, IBAN gibi dar desenleri
tutuyordu. Ham JWT, PEM private key ve parola içeren bağlantı dizeleri `has_credential` tarafından
görülmüyor; `redact` ve `egress_gate` bu sırları kaçırabiliyordu.
- **Ekleme:** `privacy._PATTERNS` içine üç `anahtar` deseni eklendi: PEM private key bloğu, ham JWT
ve `postgresql://kullanıcı:parola@...` biçimli bağlantı dizeleri. `has_credential` artık yalnız
ilk desene değil tüm `anahtar` desenlerine bakar; e-posta/telefon/IBAN kişisel veri kalır.
- **Bağlama:** Aynı `privacy` fonksiyonları `redact`, `egress_gate` ve `outbox` tarafından kullanılır;
yeni desenler mevcut gerçek akışlara ek kanca gerektirmeden girer.
- **Kanıt:** `test_privacy_credentials` 5/5, `test_egress_gate` 23/23, `test_outbox_daily_cap` 20/20,
`test_privacy_gorev28` 3/3; `architecture_guard` OK; tam suite 8075 test yeşil.
- **Dürüst sınır:** Tarama desen tabanlıdır; parçalı/mutasyona uğramış sırlar, yeni sağlayıcı
biçimleri ve serbest metin içine gizlenmiş anahtarlar kaçabilir. False positive olasılığı vardır;
gerçek kullanıcı onayı, approval economy ve `serbest` mod yoktur.
### 2026-12-03 — T145: Effect/Risk Matrix (Faz 3 · OTO-2)

- **Sorun:** Risk kuralları `core_policy` içinde dağınık anahtar kelime listeleriydi; bir eylemin
etkisi, geri alınabilirliği, dış etkisi ve onay gereksinimi tek yapıda değildi. `decide` yalnız
`free`/`ask`/`forbid` döndürüyordu; Brain/Core aynı eylem için gerekçeyi yeniden üretmek zorundaydı.
- **Ekleme:** `modules/effect_risk.py` tek Effect/Risk Matrix: `READ`, `LOCAL_WRITE`, `UI`,
`OUTBOUND`, `DESTRUCTIVE`, `CREDENTIAL`, `UNKNOWN` etkileri; `none`/`low`/`medium`/`high`/`critical`
riskleri; `reversible`, `external`, `requires_approval` ve gerekçe. Sandbox dışı yazma, credential/
parola ve banka işlemleri `critical`; gönderme/yayınlama/ödeme/silme `high` ve onay ister; arama
sorgusu `medium` dış etki, onay istemez; e-posta/telefon/IBAN kişisel veridir, credential değildir.
- **Bağlama:** `core_policy.decide` artık kararını bu matrise dayandırır ve `effect`/`risk`/
`reversible`/`external`/`requires_approval` alanlarını aynı sonuçta döndürür. Mevcut `free`/`ask`/
`forbid` davranışı korunur; `pc_hands` aynı yoldan etkilenir.
- **Kanıt:** `test_effect_risk` 12/12, `test_core_policy` 7/7, `test_pc_hands` 52/52,
`test_four_wiring` 5/5; `architecture_guard` OK; tam suite 8070 test yeşil.
- **Dürüst sınır:** Matrix desen tabanlıdır; yeniden yazılmış/parçalı sırları garanti etmez. Model/
HTTP/form/upload/message/webhook/API yazma yollarının tamamı hâlâ matrise veya egress kapısına bağlı
değildir; yalnız `core_policy` üzerinden gelen etkiler ve outbox gönderimi bağlıdır. Gerçek kullanıcı
onayı/approval economy bağı yoktur; `serbest` mod SER-1 hazır olmadan kapalıdır.
### 2026-12-03 — T144: Egress sınıf ayrımı + outbox kapısı (Faz 3 · OTO-2)

- **Sorun:** T143 bütün kişisel veriyi `RESTRICTED` sayıyordu; kullanıcı onaylı bir mesajdaki
e-posta, telefon veya IBAN yanlışlıkla hiç çıkmayacak sınıfa düşebilirdi. Outbox gönderimi
(bildirim, e-posta, Telegram, WhatsApp, Instagram) bu sözleşmeye bağlı değildi; kullanıcı onaylı
gönderim yolu T143 kapısından geçmiyordu.
- **Ekleme:** `privacy.has_credential` yalnız credential/secret desenini ayırır; e-posta/telefon/IBAN
kişisel veri sayılır. `egress_gate` kişisel veriyi `PRIVATE`, credential'ı `RESTRICTED` sınıfına alır;
`check` text/URL/body/header içinde özyinelemeli tarar, PII'yi açık izinle geçirir, credential'ı izinle
bile geçirmez. `redact_for_log` iki sınıfı da maskeler.
- **Bağlama:** `outbox._dispatch`, bütçe ve atomik sahiplenme öncesinde gönderimi `require` ile
değerlendirir: mesaj kanalları `message_send`, diğerleri `api_write`; veri sınıfı `PRIVATE`, izin
zaten alınmış permission kararıdır. Kapı reddederse gönderim `blocked` döner, taşıyıcı çağrılmaz,
onay tüketilmez ve bütçe slotu harcanmaz.
- **Kanıt:** `test_egress_gate` 23/23, `test_outbox_daily_cap` 20/20, `test_untrusted_flow_outbox`
9/9, `test_permission_gate_outbox` 17/17, `test_oto_preflight` 8/8 (preflight 10/10),
`test_research_providers` 6/6, `test_privacy_gorev28` 3/3; `architecture_guard` OK; tam suite
8058 test yeşil.
- **Dürüst sınır:** Outbox ve arama dışındaki model/HTTP/form/upload/message/webhook/API yazma
çağrılarının tamamı hâlâ bu kapıya bağlı değildir. Core Effect/Risk Matrix yoktur. Taint yalnız
çağıran `source_items` verirse miras alınır; unlabeled normal sorgu `CONVERSATION` sayılır. Secret
taraması desen tabanlıdır; yeniden yazılmış/parçalı sırları garanti etmez. `serbest` mod hâlâ
SER-1 hazır olmadan kapalıdır.
### 2026-12-03 — T143: Risk / gizlilik / egress sözleşmesi (Faz 3 · OTO-2 ilk dilim)

- **Sorun:** `privacy.redact`, `privacy_sources` ve `provider_privacy` ayrı ayrı koruma sağlıyordu;
  ancak arama sorgusu, URL/body/header gibi outbound işlemler için tek karar noktası yoktu. Secret
  taşıyan bir arama sorgusu veya private-derived içerik transport'a ulaşabilirdi.
- **Ekleme:** `modules/egress_gate.py` tek outbound karar sözleşmesi: `PUBLIC` / `CONVERSATION` /
  `PRIVATE` / `RESTRICTED`, işlem türleri, `check`/`require`, `EgressDenied`, en kısıtlayıcı taint,
  yerel hedef ayrımı, private remote için açık izin, sağlayıcı politikası ve hedef/URL/body/header/
  metin üzerinde özyinelemeli secret taraması. Authorization/Cookie gibi credential header'ları
  reddedilir; `redact_for_log` credential ve kişisel veriyi maskeler.
- **Bağlama:** `research_providers.search_request`, `search_all` ve `weekly_research_request` sorguyu
  transport'a vermeden önce kapıdan geçirir; `source_items` ve `consent` parametreleri eklendi.
  `oto_preflight` onuncu kontrol olarak normal arama, secret sorgu, private kaynak, açık izin,
  RESTRICTED, yerel model ve credential header yollarını sınar.
- **Kanıt:** `test_egress_gate` 18/18, `test_research_providers` 6/6, `test_oto_preflight` 8/8;
  preflight 10/10 passed; `architecture_guard` OK; tam suite yeşil.
- **Dürüst sınır:** Bu OTO-2'nin tamamı değildir. Core Effect/Risk Matrix yoktur; model/HTTP/form/
  upload/message/webhook çağrılarının tamamı henüz bu kapıya bağlı değildir, bugün yalnız arama
  isteği üretimi bağlıdır. `PRIVATE` izni çağıran tarafın `consent=True` kararıdır; gerçek kullanıcı
  onayı/approval economy bağı yoktur. Taint yalnız çağıran `source_items` verirse miras alınır;
  unlabeled normal sorgu `CONVERSATION` sayılır. Secret taraması desen tabanlıdır ve yeniden
  yazılmış/parçalı sırları garanti etmez. `serbest` mod hâlâ SER-1 hazır olmadan kapalıdır.
### 2026-12-03 — T142: Otonomi modu + kuyruk durdurma/devam/iptal (Faz 3 · OTO-1 ilk dilim)

- **Sorun:** Otonomi yalnız `enabled` boolean’ıydı; kalıcı kuyruk işlerinin duraklatma/devam/iptal
kontrolü ve modelin serbest mod kapısı yoktu. Kullanıcı "otonomi duraklat ..." diyemiyordu.
- **Ekleme:** `pc_autonomy_queue` artık `off`/`otonom` modu tutar; eski `enabled` alanı migration ile
okunur, varsayılan kapalıdır. `serbest` modu `SER-1` hazır olmadan `blocked` döner. Kuyruk işleri
kalıcı kimlik alır; `pause_goal`/`resume_goal`/`cancel_goal` yalnız bekleyen veya duraklatılmış
işlerde çalışır, iptal terminaldir. `otonomi duraklat|devam|iptal <iş>` hızlı komutları bağlandı.
`pc_autonomy.execute` plan başlamadan ve her adım sonrası durdurma kapısını yoklar; kuyruk koşusu
mod kapalıysa adım sınırında durur. `oto_preflight` dokuzuncu kontrol olarak modu ve durdurma
kapısını sınar.
- **Kanıt:** `test_autonomy_control` 7/7, `test_pc_autonomy_queue` 9/9, `test_pc_autonomy` 9/9,
`test_fast_commands` 30/30, `test_oto_preflight` 8/8; preflight 9/9 passed; tam suite yeşil.
- **Dürüst sınır:** Bu OTO-1’in tamamı değildir; otomatik uyanma yoktur, durdurma kapısı yalnız
adım sınırında çalışır (çalışan tek adımı ortasından kesmez), parent/child bütçe muhasebesi, kotaya
göre bekleme ve `serbest` mod yoktur. Mevcut
`canonical_goal_control` pause/resume/cancel yolu ayrı kalır; kuyruk kontrolü onun yerine geçmez.
### 2026-12-03 — T141: Tamamlanma doğrulayıcı + bütçe defteri (Faz 3 · OTO-1/OTO-4 ön yatırımı)

- **Sorun:** `done` raporu boş adım listesiyle de üretilebiliyordu; adım/süre bütçesi yalnız
bellek içi `Budget` sayacıydı ve kalıcı bir hesap defteri yoktu.
- **Ekleme:** `modules/completion_verifier.py` her `done` raporunda en az bir `done` adım ister;
kanıtsız `done` → `incomplete` + açık blocker olur. `modules/budget_ledger.py` profilli
(small 4/360 sn, medium 8/1800 sn, large 16/14400 sn), kalıcı, atomik yazılan bir defter tutar;
birim adım/süre tüketir ve tek `grace` rezervini yalnız açık çağrıyla açar. `pc_autonomy.execute`
her koşuda defteri rapora bağlar, adım öncesi kapıyı uygular ve raporu `run_receipt` ile mühürler.
- **Kanıt:** `test_completion_verifier` 8/8, `test_budget_ledger` 11/11,
`test_autonomy_completion_budget` 3/3; preflight 8/8 passed; tam suite yeşil.
- **Dürüst sınır:** Bu bir ön yatırımdır; parent/child bütçe muhasebesi, kota farkındalığı,
otomatik grace tüketimi ve canlı uyanma döngüsü yoktur. `large` bile OTO-4’ün tamamı değildir.
### 2026-12-03 — T140: Uyanma simülasyon koşumu (Faz 3 · OTO-3 ön yatırımı)

- **Sorun:** Pause sırasında olay birikmesi, sınırlı saklama ve resume’da tek değerlendirmeye
indirgeme yalnız gerçek uyanma döngüsünde görülebiliyordu; OTO-3 öncesi deterministik kanıt yoktu.
- **Ekleme:** `modules/wake_sim.py` mevcut `runtime_event` sahibini sentetik olaylarla sınar;
pause’ta biriktirir, `MAX_RETAINED` ile en yeniyi tutar, resume’da aynı kaynak/generation/version
grubunu tek olaya indirger. Preflight’ın uyanma kontrolü artık bu yolu da çalıştırır.
- **Kanıt:** `tests/test_wake_sim.py` 10/10 OK; `oto_preflight` 8/8 passed; `architecture_guard` OK.
- **Dürüst sınır:** Bu bir simülasyon koşumudur; canlı wake controller, timer/event üretimi veya
GoalState reducer bağlantısı değildir. OTO-3 başlamadı; `duplicate wake != duplicate reasoning`
yalnız harness düzeyinde doğrulandı.
### 2026-12-03 — T139: OTO ön yatırım hazırlık denetimi + çalışma makbuzu (Faz 3 · BRAIN-03)

- **Sorun:** OTO-1 öncesi sekiz ön yatırım (tamamlanma, uyanma, makbuz, idempotency, bütçe,
bozulma, onay, görünürlük) tek komutla ölçülmüyordu; `pc_autonomy` raporunda rapor gövdesini
bağlayan bir makbuz yoktu.
- **Ekleme:** `modules/run_receipt.py` rapor gövdesini durum/zaman/adım sayısıyla SHA-256
digestine bağlar; `pc_autonomy._finish` her raporu mühürler. `modules/oto_preflight.py` sekiz
sınıfı mevcut üretim sahipleriyle sınar, hatayı koşuyu durdurmadan raporlar;
`scripts/oto_preflight.py --json` operatör çıktısı verir.
- **Kanıt:** `tests/test_run_receipt.py` 6/6 + `tests/test_oto_preflight.py` 8/8 OK;
`architecture_guard` OK; CLI `passed 8/8`.
- **Dürüst sınır:** Bu bir hazırlık ölçümüdür, otonom yürütme değildir. Makbuz mühürü
kötü niyetli yeniden hesaplamayı engellemez; yalnız sonradan değişikliği yakalar. OTO-1…3,
canlı mikrofonlu M-2 ve WhatsApp GUI kabulü hâlâ ayrı ve ölçülmedi.


### 2026-12-02 — Native Çalışma ve Dosyalar: açık bağlam, ilk düzeltme

- Çalışma ekranı son belgeyi kendiliğinden seçmez; belge/sayfa değişince eski yanıt temizlenir. Genel öğretmen/uygulamalı çalışma eski konu kilidi ve ilgisiz kitap/sınav kayıtlarını taşımaz. Devam/sadeleştirme düğmeleri önceki görünür yanıtı açık bağlam olarak geçirir. PDF sayfa/alan sorusunda yalnız seçilen görsel ve aynı sayfa konuşması kullanılır. Kaynaktan çalışma seçim ister.
- Dosyalar ekranı ilk satırı kendiliğinden seçmez; yenilemede mevcut dosya yolu korunur. Çoklu seçimin tek dosya işlemine sessiz düşmesi engellenir; tek işaretli dosya gerçek hedeftir.
- Regresyonlar: mevcut Python çalışma oturumu/IPC ve native JS workspace testleri. Manifest güncellendi. Windows CI, aynı SHA PC watcher ve fiziksel iki ekran kabulü henüz açık. Dosya arama kapsamı, sayfalama, typed yürütme ve sonuç teslimi sonraki çalışma kapsamıdır.

- İkinci düzeltme: seçili klasörde sayfalı liste/ad arama, açıkça sınırlı yerel içerik araması (KB'ye kayıt yok), Word/Excel/metin önizlemesi ve önbellek yenileme hatası. Sonuç teslimi ve typed dosya yürütme açık. Windows CI/PC kabulü henüz doğrulanmadı.

- Üçüncü düzeltme: native düğmelerin kapalı UI protokolü etiketleri eşleşir; dosyalar kaynaklı kuyruk isteği mevcut aktif tur ve dosya yürütücüsünde genel anlama modeli olmadan işlenir. İstek kimliğine bağlı motor cevapları dosya panelinde gösterilir (son 10 yerel görünüm, motor olay günlüğü sınırı; 'istek kapandı' başarı kanıtı değildir). İçerik üretimi model gerektirebilir; serbest sohbet yolu değişmedi. Tam typed end-to-end taşıma yapılmadı. Windows CI/PC ve fiziksel kabul açık.

- Çapraz denetim: işaret/aktif dosya/önizleme aynı hedefi izler; arama taslağı listeyi sessizce değiştirmez, sayfa sıralaması açıkça belirtilir. Konu anlatımı düğmesi aynı çalışma bağlamını kullanır; PDF alanı devam isteğinde korunur, kaynak ve matematikte alan/sayfa değişikliği eski aktif konuşmayı ayırır. Yeni matematik ekinde önceki çözüm aktif geçmişten çıkar; otomatik eski cevap yükleme kaldırıldı. Kullanılmayan yerel UI değişkenleri ve çift render temizlendi. Kullanılan eski yüzeyler kanıtsız silinmedi. Fiziksel kabul ve exact SHA CI/PC watcher açık.

- İkinci bağımsız denetim: yazılı takipler görünür önceki yanıtı veri olarak taşır; yeni soru düğmesi matematikte eski ek ve geçmişi taşımaz. Aynı PDF alanı korunur. Native dosya işlemi işlem kodu ve doğrulanmış yollarla mevcut motor kuyruğundan tek yürütücüye gider; sohbet etiketi yürütme girdisi değildir. Mevcut istek günlüğü tüm aktif/son 20 terminal dosya isteğini, kullanıcı geçmişi RID'e bağlı yanıtı saklar. Aktif PC profil kimliği mevcut durum çerçevesiyle tüm workspace bağlamını geçersiz kılar. Sayfalama/ad araması 45 sn kök anlık görüntüsünü paylaşır; Yenile taze tarar. Eski içerik arama API'si aynı yerel tarayıcıya delegedir, ayrı otomatik KB indeksleme yolu kaldırıldı (KB sohbet hafızası korunuyor). Sınırlı/literal arama ve mevcut geçmiş saklama sınırı geçerlidir. Exact-SHA Windows CI/PC Watcher ve fiziksel kabul açık.

- Ters denetim: native dosya sürükleme hedef konumu sıfırlar; kaynak yükleme gerçek kayıt kimliği/içerik özetiyle seçilir, matematikte motorun çözüm revizyonu ve sayfası izlenir. PDF sayfa/alan önizlemesi doğrulanmadığında sessiz metin/ilk sayfa geri düşüşü engellenir. XLSM/HTML/HTM listelemeye alındı. Yeni native/eski web dosya yüklemeleri ve klasör aktarımı profil dizinine ayrılır; listeleme, seçili yol, yerel içerik araması ve envanter diğer profil yüklemelerini kapsam dışı tutar. Geçmiş ortak dosyalar taşınmaz, ortak/eski olarak etiketlenir. Windows kullanıcı hesabının dosya ACL izolasyonu değildir. CI ve fiziksel kabul açık.

- Son çapraz denetim: matematik cevabı kendi motor revizyonuyla eşleştiğinde yenileme bağlamı silmez; dış çözüm konu/geçmişi geri yükler. Kaybolan kaynak işi iki ardışık durum okumasında hata verir. Dosya sonuç sorgusu en az yakın zamanda sorgulanan kaydı seçer. Özgün PDF olmadan kayıtlı metin çalışma seçeneği açıkça seçilir; HTML/HTM metin önizlemesi ve XLSM Excel düğmeleri mevcut okuyucuya bağlanır. Genel dosya bulma/taşıma/yeniden adlandırma köklerine aktif profil yükleme klasörü eklendi; fiziksel işlem, geri alma ve Hoca video yol denetimi aynı profil sınırına bağlı. Önceden var olan doğrudan alt klasöre inmeme kuralı korunur. Windows CI/PC kabulü açık.

- Son denetim: matematik seçici sonucu konu/önceki cevap olarak saklar. Taildrop arama, seçim ve gönderme aktif profil yükleme kökünü ve aynı profil sınırını kullanır; 600 sn aktarım için 630 sn mevcut istek bütçesi ayrılır (başlamış Taildrop kopyasını geri alma vaadi yoktur). Exact-SHA Windows/PC/fiziksel kabul açık.

- Brain adayları ve iki dosya yüzeyi tek kapsam anahtarlı önbelleği kullanır; normal sohbet taramaz, eski tarama yeni zorunlu yenilemeyi ezemez. Önceki önbellek kaldırıldı, ilgili testler yeni API'ye taşındı. Exact-SHA Windows/PC/fiziksel kabul açık.

- Faz 1 dosya yönetimi: yükleme, klasör aktarımı, tek dosya oluşturma/taşıma/yeniden adlandırma ve geri alma sonrası ortak envanter anlık görüntüleri geçersiz kılınır. Devam eden eski tarama önbelleği tekrar dolduramaz; normal sohbet tarama başlatmaz. Klasör aktarımı kopyadan önce benzersiz hedef dizini atomik olarak ayırır. Yerel dosya regresyonları eklendi; exact-SHA Windows CI/PC ve fiziksel kabul bekleniyor. Diğer açık PR'ların entegrasyonu bu dilimin dışında.

- Faz 1 devamı: native dosya değişikliği için kapalı işlem zarfı, mevcut motor kuyruğu/RID ve `file_ops.execute_typed` bağlantısı eklendi. Native ekranda oluşturma, taşıma, yeniden adlandırma ve geri alma kontrolleri aynı sonuç paneline bağlandı. Model yeniden yorumlamaz; tek seçili yol ve mevcut kök/izin/geri alma sınırları korunur. Kuyruk kabulü sonuç değildir. Regresyonlar eklendi; exact SHA CI/PC/fiziksel kabul açık.

- Faz 1 çapraz denetim: dosya işlem formu aynı sahip/seçimde yeniden çizimde korunur; başka profile veya dosyaya taşınmaz. Biten/iptal edilen değişiklik eski içerik araması hedeflerini geçersiz kılar. Klasör aktarımında 300 dosya sınırı görünür; seçili klasör dışına yönlenen bağlantılar izlenmez. Regresyonlar eklendi, Windows/PC kabulü henüz açık.

- Faz 2 belge masası ilk dilim: PDF yerel OCR ve seçili belgelerden tablo, Excel/CSV birleştirme ve tekrar temizleme mevcut dosya zarfı/kuyruk ve Workbench'e bağlanıyor. Açık birleştirme/tekrar temizleme seçimi model planı istemez; aynı hesaplama/yazıcı çalışır, kaynaklar ezilmez. Yayımlanan Workbench çıktısı ortak dosya envanterini geçersiz kılar. Sohbet içindeki Dosya Masası'nda uygun tür ve seçim sayısına göre OCR/Tablo oluştur/Birleştir/Tekrarları temizle düğmeleri ve aynı RID sonuç paneli bağlandı. Gruplama/toplama, sütun birleştirme, seçili belgeye soru ve çıktı biçimi sonraki dilimde bağlandı; exact-SHA Windows CI ve PC watcher geçti, manuel ses/kamera/restart kabulü açık.

- Faz 2 ikinci dilim (5 Aralık 2026): iki belge karşılaştırması `compare` typed yolunda gerçek iki kaynaklı tablo üretir (önceki hata: `compare` `_OPS` dışında kaldığı için istek reddediliyordu). PDF birleştirme seçili PDF'leri yeni dosyaya yazar; metinsiz PDF okuması mevcut yerel OCR'ı son çare dener. Belgeden tabloda görünen sayfa yalnız istenen sütunları taşır, kaynak/kontrol ayrı sayfadır; tekrar sayısı gerçek dedupe adımından gelir; Excel'e belirsiz olmayan tarih/sayı tiplenir. Dosya Masası'na sürükle-bırak, RID sonucu yoklama ve çıktı kartı `open_result` kanıtı bağlandı. Sohbet düz metin kalır; Markdown renderer eklenmez. Odaklı Python/Node regresyonları, exact-SHA Windows CI ve PC watcher (validation + desktop) geçti; manuel ses/kamera/restart kabulü açık.

- Faz 2 devamı: açık sütun seçimi ile gruplama/toplama ve sütun birleştirme mevcut Workbench hesaplarına bağlandı; bilinmeyen sütun tahmin edilmez, kaynak sütun ezilmez. Excel/Word/PDF çıktı biçimi işlem zarfında taşınır. Tek seçili belgeye soru mevcut `docs.insights` üzerinden veridir, efekt komutu olarak yorumlanmaz. Native belge masasında sütun adları (her satır bir başlık), çıktı biçimi ve soru alanları aynı profil ve seçili dosya grubuna bağlıdır; yeni işçi/model planı yok. Regresyonlar eklendi; exact-SHA Windows CI ve PC watcher geçti, manuel kullanım kabulü açık.

- Faz 2 çıktı kanıtı: Workbench ve belge dönüştürme yayımlanan gerçek dosyanın yol/boyut/mtime bilgilerini mevcut owner/RID istek günlüğüne ekler. Sonuçtan açma yalnız aynı isteğin mevcut ve değişmemiş çıktısını kullanır; model yanıtından yol çıkarılmaz. Native sonuç kartında Aç/Klasörde göster bağlandı. Çeviri gibi yalnız metin döndüren eski çıktı yolları bu kanıt kapsamına dahil değil; exact-SHA test kabulü açık.

- Faz 2 izleme: mevcut `watcher.apply` için tek teklif doğrulayıcı native dosya kuyruğuyla paylaşılır. Listeleme, ekleme, klasör bazlı/tüm durdurma ve bekleyen dosyaları işleme mevcut owner/RID üzerinden yürütülür; yeni izleme döngüsü/kayıt deposu yok. Native Envanter Raporu altında izleme kontrolleri ve mevcut sonuç paneli bağlandı. Ortak Jarvis kökü ve alt klasör izlenmeme sınırı görünür. Exact-SHA CI/PC/fiziksel kabul açık.

- Faz 2 çapraz denetim: dönüşüm/metin çıktısı kanıtı gerçek atomik yayına taşındı; Excel çevirisi de aynı owner/RID kanıtını üretir. Workbench son yayın öncesi mevcut iptal kontrolünü uygular. Tek klasör izlemesi kapatılırken diğer klasörlerin bekleyenleri korunur; eski kural ve değişen kaynak tekrar işlenmez. Regresyonlar eklendi. Önceki SHA üzerinde taklit DOM/IPC ile 8 renderer senaryosu geçti; Python/Windows CI ve güncel SHA PC kabulü açık.

- Faz 3 ilk dilim: kaynak metnindeki seçili bölüm profil/kaynak/sürüm kimliği ve gerçek metin eşleşmesiyle doğrulanır; yalnız seçili metin ve aynı seçimin takip konuşması gönderilir. Özgün PDF dosyası mevcut fakat eski metadata bayrağı eksik olduğunda gerçek sayfa kullanılır; sayfa numarası yanıta eklenir. Native seçili metni anlat, özgün PDF bağlama ve yenileme, açık matematik Çöz düğmesi bağlandı. Metin seçimi normal soru ve takip isteğinde aynı kimlikle korunur; eski seçim reddedilir. Matematik oturumu eski kitap seçiminin temizlenmesinden etkilenmez; moda dönüşte mevcut matematik cevabı geri yüklenir. Çöz düğmesi yeni yazılan soruya da erişilebilir. Exact-SHA CI/PC/fiziksel kabul açık.

- Faz 3 ikinci dilim: açık bağımsız ders konusu mevcut `lesson_context` kaydında mod ve son cevapla tutulur; takip sorusu aynı konuyu kullanır, yeni soru veya mod değişikliği eski kilidi bırakır. Sınav modu bağımsız öğretmen dersi zarfını kabul etmez. Matematik PDF takip isteğinde seçim verilmezse son gerçek sayfa/alan korunur; sonuç/yalnız ipucu vermeme ifadeleri tam çözüm isteğine üstün gelir. Native Konu anlatımı öğretmen/uygulamalı bağımsız ders zarfını gönderir; kayıtlı ders aynı profil açıldığında görünür, Yeni soru eski kilidi bırakır. Matematik ekleme varsayılan yöntem anlatımıdır; tam çözüm açık Çöz düğmesinden istenir. Exact-SHA CI/PC/fiziksel kabul açık.

- Faz 3 matematik/ses/medya: bağımsız hesap denetimi, yalnız tamamı kullanıcı tarafından yazılmış sayısal çözüm isteğinde başlangıç ifadesini modelin okumasından bağımsız doğrular. Görsel/simgesel soru doğruluğu kanıtlanmış sayılmaz. Sesli anlatım mevcut `say_slow` kuyruğuna profil kimliğiyle girer. Boş veya YouTube hatalı medya yanıtları altı saat tutulmaz. Native medya araması açıkça internet kaynağı olarak ayrılır; yazılan yeni konu eski ders konusuna üstün gelir, boş konu ve bağlantı hatası görünür. Hesap denetiminin kaynağı ve kapsamı gösterilir. Exact-SHA CI/PC/fiziksel kabul açık.

- Faz 3 çapraz denetim: yalnız mevcut ses kesme isteği uzun ofis işlem kilidinin dışından geçebilir; sahip doğrulaması ve diğer işlemin kilidi korunur. Kaynak yanıtı hazırlanırken mod değiştiyse eski oturum kaydedilmez. Native Sesi durdur düğmesi çalışma sürerken etkin kalır; ses kesme isteği kabulü fiziksel sessizlik kanıtı olarak gösterilmez. Bağlantı/sahip hatasında bekleyen kaynak ekleme ve metin seçimi temizlenir. Exact-SHA kabul açık.

- Faz 4 ilk dilim: açık boş ders seçimi korunur; ayrıştırılmış kitapçıkta ders seçilmeden bütün kitapçığı modele gönderme yolu kullanılmaz. Çelişkili veya mevcut şıklarda olmayan cevap anahtarı geçersiz sayılır; soru saklanır ama puanlanmaz. Ayrıştırma önbellek sürümü yenilenir. Yükselen konular ders adıyla ve gerçek artış oranına göre sıralanır. Native analizde soru/cevap anahtarı/etiket kapsaması, güven, sıklık, yükselen konular ve tip dağılımı gösterilir. Örnekleme ile yapılan model analizi kesin soru sayımı olarak sunulmaz. Exact-SHA kabul açık.

- Faz 4 plan/yanlış tekrar: %70 sınav sıklığı + %30 kaynak konu eşleşmesi gerçek plan önceliğine uygulanır; kitap kanıtı yoksa %100 mevcut sınav verisi kullanılır. Kaynak sinyali en fazla 1 milyon kayıtlı metin karakterindeki yerel kelime eşleşmesidir; müfredat kapsamı kanıtı değildir. Süre oranı ayrı (%60 konu/%40 soru), günlük hedef ve haftalık program aynı bütçeyi kullanır. Aynı gün yapılan ezber tekrarları aralıklı öğrenme başarısı sayılmaz; yanlış sonrası 1 gün, ilk doğru tekrar sonrası 3 gün beklenir. Native Bugünkü çalışmayı başlat mevcut ders anlatımını, ardından aynı ders/konu soru seçimini kullanır. Soru filtresi yeniden çizimde korunur, gerçek ok/answer sonucu gösterilir ve zamanı gelmemiş yanlış tekrar düğmesi kapalıdır. Çalışma özeti aynı hazırlanmış planı kullanır; ikinci kaynak taraması yoktur. Geçersiz cevap anahtarlı eski yanlışlar tekrar havuzuna alınmaz. Python/Windows kabul açık.

- Faz 4 deneme/hatırlatıcı: yeni deneme tamamlanana kadar cevaplar yalnız seçim olarak saklanır; genel başarı kaydına veya yanlış defterine erken puan yazılmaz. Sabit soru anlık görüntüsü bitişte tek kez değerlendirilir. Eski deneme oturumlarının zaten yazılmış puanları tekrarlanmaz. İstenen/gerçek soru sayısı ve ders+konu kırılımı ayrı döner. Çalışma hatırlatıcıları yalnız kendi oluşturduğu kimlik/başlık/zaman kayıtlarını uzlaştırır; geçmiş saat ve kullanıcı tarafından oluşturulan aynı önekli kayıtlar korunur. Eski sahiplik kanıtsız hatırlatmalar otomatik silinmez. Native deneme ekranı gerçek havuz sayısı, tamamlanınca ders/konu başarısı ve cevap incelemesi gösterir; biten denemede 10/20/tam seçenekleri kalır. İlerleme ekranı okunur ders/konu verisini gösterir, hatırlatıcı sayısı kullanıcıya bildirilir. Açık ders filtresi seçili ders dışına çıkamaz. Exact-SHA kabul açık.

- Faz 4 çapraz denetim: alıştırma puanı ile deneme kimliği aynı profil kaydında yayımlanır; kayıt hatasında ikisi geri alınır. Aktif denemedeki sorular normal alıştırma/yanlış tekrar/açıklama yollarından sunulmaz. Başka ders seçimine ait soru puanlanmaz. Yeni deneme kaydı mevcut cevap kilidinde yayımlanır ve kayıt hatasında önceki oturum korunur. Model konu etiketlemesi veya metin analizi sürerken kaynak/ders seçimi değişirse geç yanıt eski analizi geri getirmez. Tam havuz denemesinde kullanıcı kilitlenmesin diye mevcut deneme oturumu kimliğiyle açık bırakma eklendi; yarım yeni deneme puanlanmaz. Regresyonlar eklendi; Python/Windows kabul açık.

- Windows CI 46798485663 (8300f81cba56): 8031 test, 5 failure + 3 error, 2 skip. Gerçek logdan: uzun receipt owner için özel yükleme kökü yalnız profil slug olduğunda eklenir; mevcut sıradan kök ve eski receipt fence korunur. Sınav kayıt geri alma yakalamaları tanılama ekler. Eski test sözleşmeleri gerçek yeni owner ses zarfı, tek plan snapshot, kanıtlı hatırlatıcı, daralan ham dosya kapısı ve mevcut mikrofon seam'ine bağlı typed panel ile eşleştirildi; yetki guard'ı genişletilmedi. Yeni SHA testi henüz açık; diğer PR'lar kapsam dışı.

- Faz 5 ilk dilim: Windows CI 46859078687 / 42d93d290634 başarılı. Mevcut hoca_courses deposu, iki mevcut öğretim motoru ve typed Hoca kontrolü native köprüye açıldı; ders kimliği/seviye, kaynak seçimi, oturum özeti korunur. İnisiyatif: per-ders öğretim eski genel kitap ve sınav havuzunu otomatik karıştırmaz (sahiplik eşleşmesi yok); ders seviyesi lise olarak sabitlenmez. Kaynak etiketleri sadece gerçekten bağlama alınan metinlerden gelir; kaynak yolu kısaltılmaz ve tekrar ekleme aynı kaydı döndürür. Native Hoca ekranında ders ekle/seviye/seçim, dosya kaynağı, önceki oturumlar, adım adım ve uzun ders, typed kontrol ve mevcut sesli okuma düğmeleri bağlandı. Sınav kaynağı kaydı sınav takibini işaretler; per-ders soru havuzu ve ödev/dönem bağlantıları sonraki dilimde. Exact-SHA kabul açık.

- Faz 5 oturum/tekrar: aynı konu/adım adı farklı Hoca derslerinde ayrı zayıf kayıt oluşturur; doğru soru, bilmiyorum ve sonraki adım notları mevcut oturum kaydına bağlanır. Yeni ders planı önceki oturum notunu veri olarak alır. Zamanı gelen tekrar kayıtlı soruyla, eski sorusuz kayıt ise tek soru üretimiyle açılır; mevcut Hoca değerlendirmesi ve tek kullanımlık tekrar kimliği kullanılır. İki aralıklı doğru tekrar kuralı korunur (1+3 gün; 7 gün üçüncü aşama gerektirir, karar değişikliği yapılmadı). Native tekrar listesi seçilen dersle sınırlıdır, zamanı gelen kayıt için soru açılır ve aynı kayıt/kimlik ile cevaplanır; çözülen sorular oturum özetinde görünür. Exact-SHA kabul açık.

- Faz 5 kaldığı adım: mevcut ders oturumundaki adım planı, aktif adım ve bekleyen soru aynı konu kaydında saklanır; kaynak kimliği/metadata ve seviye değişmediyse yeniden plan veya soru üretmeden geri dönülür. Biten dersin checkpoint'i silinir; genel çalışma konu kilidine Hoca uzun dersinden yazılmaz. Sınav sorusu kanıtı yoksa sınav vurgusu üretilmez. Python/Windows kabul açık.

- Faz 5 derse özel sınav: mevcut studyexam kitapçık ayrıştırıcısı ve quiz_next/quiz_answer motoru kullanılır. Kullanıcı gerçek kitapçık bölümünü ve yılı açık seçer; dosya metin özeti değil tam ayrıştırılan bölümün cevap anahtarlı soru snapshot'ı mevcut Hoca kaynak kaydında saklanır. Son üç kaynak yılı, aynı motorun mevcut puan/attempt yapısı ders bazında kullanılır; genel study.docs/results değişmez. Destek AÖL/MEB ayrıştırıcısının tanıdığı PDF/TXT ile sınırlı, 30 MB/2M karakter/300 bölüm sorusu/2000 ders sorusu sınırları açık. Native kitapçık bölümü/yıl/dönem/oturum seçimi ve ders soru-cevap ekranı bağlandı; yeni ders seçilince geçici soru ve seçim temizlenir. Adım değişiminde eski bekleyen soru temizlenir. Exact-SHA kabul açık.

- Faz 5 ödev/dönem/not: mevcut Hoca ödev, kredi, not ve dönem haritası sözleşmeleri typed native köprüye açıldı. İnisiyatif: mevcut ödevi parçalama ana kaydı çoğaltmaz; alt görevler tek profil kaydında yazılır ve yazma hatasında geri alınır. Geçersiz model tarihleri boş bırakılır, sonlu olmayan not/kredi reddedilir. 100'lük kredi ağırlıklı projeksiyon resmi 4'lük GPA olarak sunulmaz. Native dönem haritası, ödev ekle/tamamla/yeniden aç, mevcut ödevi parçala, kredi ve not girişi, eksik kredi/notlu dersleri gösteren projeksiyon bağlandı. Exact-SHA kabul açık.

- Faz 5 syllabus: mevcut salt-okunur dosya okuyucudan en fazla 24 bin karakterlik metinle aday ödev/sınav çıkarılır; birebir kaynak alıntısı ve açık sayısal tam tarih kanıtı aranır. Belirsiz tarih boş kalır. Ders kapsamlı öneri kimliği ve açık aday seçimiyle mevcut ödev kayıtlarına tek seferde yazılır; takvim/görev etkisi yoktur. Native belge seçimi, kaynak alıntılı aday listesi, açık seçerek ekleme ve ödevde kaynak kanıtı gösterimi bağlandı. Model belirsiz tarihleri tamamlamaz; takvime otomatik yazılmaz. Exact-SHA kabul açık.

- Faz 5 çapraz denetim: ders/kaynak/ödev/kredi/not ve oturum kaydı save hatasında bellek değişikliği geri alınır; ders sınavında aktif deneme kimliği zorunlu, yeni soru save hatası önceki denemeyi korur. Native Hoca aktif soru/komutları seçili dersle eşler; başka dersin aktif anlatımını değiştirmez. Kaynak imzası plan başlamadan alınır, model beklerken değişmiş kaynakla eski plan kaydedilmez; açık harici kaynak checkpoint'i ders kitabı gibi otomatik geri yüklenmez. Regresyonlar eklendi, exact-SHA Windows/PC ve fiziksel kabul açık. Hoca ödev hatırlatıcı helper mevcut; native işlemde kullanıcı/oturum onay sahipliği doğrulanmadan takvim bağlantısı tamamlanmış sayılmaz.

- Faz 5 native görev/hatırlatma: açık ve geçerli tarihli ödev, kullanıcı düğmesine basınca mevcut tasks.add deposuna ders adıyla kaydedilir; aynı başlık/tarih yeniden eklenmez. Hatırlatma mevcut main_planner._hoca_assignment_reminder → _reminder_or_confirm hattını kullanır; owner/engine execution lock ve bekleyen sohbet durumu doğrulanır, çakışmada kayıt açılmaz ve kullanıcı mevcut sohbet onayına yönlendirilir. İnisiyatif: geçmiş hatırlatma, tarihsiz/tamamlanmış ödev reddedilir; aynı başlık/saatli yerel hatırlatma tekrar oluşturulmaz. Google Takvim'e yazma ve otomatik çift yönlü ödev-görev senkronizasyonu yok. Typed bridge, renderer ve domain regresyonları eklendi. Gerçek sohbet onayı, Windows CI ve exact-SHA PC kabulü açık.

- Faz 5 görev/hatırlatma çapraz denetimi: mevcut pending_event_title onayına kullanıcı, ders, ödev ve saat bağlanır; çakışma okuması sonrasında ve onay tüketilirken hedef/tarih/açık ödev yeniden kontrol edilir. Hatırlatma başlığı ders adıyla nitelenir; farklı derslerin aynı adlı ödevleri karışmaz. Ödev tamamlama ve hatırlatma yazımı mevcut profil kilidini paylaşır; kayıt başarısızsa takvimde hayalet etkinlik bırakılmaz. Regresyonlar eklendi; gerçek Core konuşma onayı ve exact-SHA Windows/PC kabulü henüz doğrulanmadı. Aynı ders içindeki aynı başlık/tarih eşleşmesi hâlâ başlık temelli tekilleştirmedir; tam ödev kimliğiyle görev/takvim ilişkilendirmesi ve genel Hoca eşzamanlı yazım denetimi açık.

- Faz 5 ödev kimliği: görev ve takvim kayıtlarına mevcut profil yazımı içinde `hoca_assignment={course_id, assignment_id}` eklenir. Görev tekilleştirme ödev kimliğine, hatırlatma tekilleştirme ödev kimliği ve saate bağlıdır; aynı ders/başlık/tarihteki farklı ödevler artık ayrı kayıttır. Onaylı ve çakışmasız hatırlatma aynı mevcut yazıcıdan geçer. İnisiyatif: önceden elle oluşturulmuş veya kimliksiz kayıtlar başlığa bakılarak sahiplenilmez; otomatik göç, silme ve çift yönlü senkronizasyon yapılmaz. Gerçek profil JSON yazımını içeren regresyonlar eklendi; exact-SHA CI/PC kabulü ve genel eşzamanlı Hoca kayıt denetimi açık.

- Faz 5 eşzamanlı çalışma alanı yazımları: ders/kaynak/ödev oluşturma, not/kredi, syllabus uygulama ve oturum notu mevcut `personalization._LOCK` altında doğrulama → değişiklik → save/rollback yapar. Model ve kitapçık okuma kilit dışında; parçalama, syllabus önerisi ve kitapçık seçimi kilit altında güncel kimlik/durum kontrolüyle yazılır. Aynı ödevin paralel parçalanması tek alt görev seti bırakır, tamamlanmış ödevin geç modeli yazılmaz. Thread/Barrier regresyonları eklendi; çalıştırılmış kabul kanıtı yok. Aktif Hoca ders adımı/soru/tekrar ve studyexam ile ortak yazım kilidi denetimi ayrı kalan iştir.

- Faz 5 aktif öğretim eşzamanlılığı: Hoca ders planı, kontrol sorusu, anlatım ve değerlendirme model çağrısı dışında mevcut profil kilidinde hedefi yeniden doğrular. Aynı sorunun iki paralel değerlendirmesi tek adım ilerletir; paralel anlatımlar ilk kaydedilmiş soruyu kullanır. Typed işlem gözlemi ile kısa mutasyon aynı kilitte; model beklerken kilit tutulmaz. Aynı saniyedeki yeniden başlatmada ders kimliği monoton artar. Tekrar sorusu oluşturma ve cevap tüketimi de kilit altında; dört regresyon eklendi, çalıştırılmış kabul kanıtı yok. Aktif ders mutasyonlarının bütünleşik save/rollback, tekrar yarış regresyonu, studyexam ortak kayıt kilidi ve sesli çağrı zinciri denetimi açık.

- Faz 5 aktif öğretim kayıt bütünlüğü: ders açma/sürdürme, soru oluşturma, anlatım, ilerleme, cevap değerlendirme, pas, bitirme ve tekrar sonucu mevcut profil kilidinde tek save ile kalıcılaşır. Oturum notu ve checkpoint ara save yapmaz; başarısız yazımda aktif ders, bekleyen soru, zayıf konu satırları ve ilgili oturum notları önceki nesne kimlikleriyle geri alınır. Model çağrısı kilit dışında kalır. Gerçek profil JSON'u kullanan beş kayıt/hata testi ve paralel tekrar tokenı regresyonu eklendi; yürütülmüş kabul kanıtı yok. Studyexam kayıt sınırı ve sesli çağrı zinciri denetimi açık.

- Faz 5 sınav kayıt sınırı: Hoca course_scope ve sınav cevap yazımı mevcut profil kilidini paylaşır; salt bellek kitapçık anlık görüntüsü ve soru işlemi aynı kilitte, belge okuması dışında kalır. Ders seçimi Hoca bankasından türetilir, genel çalışma seçimi değiştirilmez. Kitapçık içeriği/bölümü/dönemi değişirse yalnız o dersin aktif denemesi aynı kayıtta iptal edilir, save hatasında eski kitapçık ve deneme geri yüklenir. Yanlış soru tekrarında quiz_attempt kaydı da hata geri alma korumasına alındı. İki regresyon eklendi; gerçek CI/PC kabulü henüz doğrulanmadı. Genel çalışma kaynak mutasyonlarının ve Hoca–Dosyalar sınırının denetimi açık.

- Faz 5 Hoca/Dosyalar kaynak denetimi: iki öğretim motoru da kayıtlı kitapların tamamı okunamadığında açık hata verir; gerçekten kitapsız ders genel bilgiyle devam edebilir. Kısmi kaynak başarısında okunabilen metin ve uyarı korunur. Uzun Hoca anlatımı kaynak imzasını model öncesi alır, oturum notu yazmadan önce aynı profil kilidinde yeniden doğrular; genel çalışma bağlamına yazmaz. Dört kaynak regresyon senaryosu eklendi/güncellendi. Dosya taşıma/silme sonrası kaynak durumu, native uyarı sunumu, dosya seçimi ve uçtan uca Windows kabulü ayrıca denetlenecek.

- Faz 5 taşınan/silinen kitaplar: aktif Hoca dersinin kaynak imzası mevcut file_worker izin sınırıyla karşılaştırılır. Kaynak değişmişse eski soru/anlatım snapshot'ta gizlenir, sohbet konu bağlamı verilmez, cevap/ilerleme ve yeni model sonucu kaydedilmez; dersi bırakma mümkün kalır. Aynı konu yeniden başlatılırken eski imza kullanılamaz. Önceki oturum notu ve kaynak kaydı silinmez. İnisiyatif: dosya adı/yolu üzerinden otomatik yeniden bağlama yapılmaz; bağımsız sınav kitapçığı snapshot'ı bu değişiklikten etkilenmez. İki regresyon eklendi; native kaynak durumu/yeniden bağlama arayüzü ve Windows kabulü açık.

- Faz 5 kaynak yönetimi: Hoca kitap/PDF kaynak satırı erişim durumunu gösterir; explicit `hoca_source_rebind` seçili ders ve kaynak tokenı ile aynı kaydı yeni okunabilir yola bağlar. Mevcut file_worker, native picker, owner-pinned köprü ve güvenilir Electron IPC kullanılır. Dosya taşınmaz/kopyalanmaz, ders notları ve diğer kaynaklar korunur, save hatasında eski kaynak döner. Sınav kitapçığına yeniden bağlama uygulanmaz; kayıtlı soru snapshot'ı özgün dosya olmadan da korunur. Geçersiz aktif dersin sonraki adım/ses kontrolü kapanır; kaynak uyarıları gösterilir. İki domain testi, bir native bridge testi ve renderer/IPC regresyonu eklendi; paket manifest hash'leri yenilendi. Uzun anlatımın dış dosya değişikliğinde önbellekten temizlenmesi, ekranlar arası seçim, sesli zincir ve Windows/PC kabulü açık.

- Faz 5 uzun anlatım önbelleği: mevcut ders kaynak imzasının SHA-256 sürümü, uzun anlatım sonucu ve ders özetinde aynı sözleşmeyle taşınır. Yenileme farklı sürümde eski uzun anlatımı temizler; ders dışı ekrandan Çalışma'ya dönüşte geçici uzun anlatım yeniden kullanılmaz. Mevcut speak işlemi Hoca kapsamı ile uzun anlatımda kaynak sürümünü, adım anlatımında ders/adım/soru kimliğini motor tarafında kontrol eder; ayrı ses kuyruğu kurulmaz. Kaynak değişimi konuşma kuyruğuna kabul öncesi denetlenir, başlamış sesin dosya değişiminde kesilmesi kapsam dışıdır. Native ve renderer regresyonları, gerçek ses kuyruğu kabul testi ve manifest güncellemesi eklendi; test yürütümü henüz doğrulanmadı. Ekranlar arası dosya seçimi, sesli Brain çağrı zinciri ve genel kabul açık.

- Faz 5 ekranlar arası kaynak seçimi: native kaynak aktarımı ilk durum okumasında sahibi ve modu doğrulanarak uygulanır; tek kaynak gerçek kayıt kimliği ve varsa içerik özetiyle seçilir. Çoklu aktarımda ilk belge otomatik seçilmez, açık kaynak seçimi veya bağımsız yeni soru gerekir. Önceki genel ders yanıtı yalnız ilk profil okumasında (aktarım yoksa) geri yüklenir; kaynak temizleme, başarısız aktarım veya yeni belge eski yanıtı geri getirmez. Bağlantısız yerel çalışma drop'u eski motor bağlamını kullanmaz; işlevsiz yerel önizleme değişkenleri kaldırıldı. Renderer regresyonu ve manifest güncellemesi eklendi. Brain sesli çağrı zinciri ve gerçek Windows/PC kabulü açık.

- Faz 5 sesli Hoca zinciri: Brain State kapısı `hoca.lesson.control` → mevcut typed Core `hoca_control` → Hoca değerlendirme/anlatım → oturum `speech_override` → mevcut Voice Front. Noktalamasız açık `cevabım ATP` STT biçimi tanınır; cevap metninin harfleri ve işaretleri korunur, serbest cümleler otomatik cevap sayılmaz. Typed Hoca başlangıcında seslendirilecek ders/adım, yeni kaydedilen ders kimliğine bağlanır. Mevcut prepare/handoff gerçek çağrı zincirini kullanan ses kaynaklı regresyon eklendi (model taklit, fiziksel STT/TTS değil). Eski Hoca metin girişlerinin kalan referansları, sesle kayıtlı ders seçimi ve genel kabul ayrıca denetlenmelidir. Windows CI ve aynı SHA PC kabulü doğrulanmadı.

- Faz 5 eski Hoca girişlerinin emekliliği: araç kataloğu artık ham `handle` eylemini ilan etmez; durum kontrolü `start/control_typed/snapshot` girişlerini doğrular. Mevcut `hoca.lesson.start` semantik sözleşmesine açık video/dosya kaynak türü eklendi; Core kaynak adresini yalnız kullanıcının orijinal tam komutundan çıkarır, model yol/URL üretmez. Video mevcut YouTube okuyucusu ve web izin sınırını, altyazı/dosya mevcut profil kökü ve okuyucuyu kullanır. Video açıklamasının altyazı olmadığı belirtilir. Typed Core video/dosya regresyonlarına geçildi. Karar: yerel kaynak komutu tırnaklı mutlak yol, video komutu HTTPS YouTube adresi ister. Eski `hoca.handle`, `intent`, `_source_from` ve onlara özel regex'ler fiziksel olarak silindi; açık ders kontrolü eşdeğerleri yalnız mevcut Brain State Gate'te, kaynaklar typed Core'da. Eski Hoca davranış testleri typed worker'a, komut sahipliği testleri State Gate'e taşındı. İncelenen üretim ve test dosyalarında eski çağrı bulunmadı; mimari yasak defterindeki isim negatif koruma olarak kalır. Tüm dal çapraz denetimi, canlı Brain/STT ve Windows kabulü açık.

- Faz 5 kayıtlı dersin sesle seçimi: `hoca.lesson.start` mevcut semantik sözleşmesinde kullanıcının açıkça söylediği `course_name` alanı ve alıntısı kabul edilir. Core gerçek kullanıcı metninde tam ad sınırını doğrular, etkin profilde Türkçe büyük/küçük harf duyarlı olmayan tam eşleşmeyle tek gerçek ders kimliğini seçer; bulunamayan/çoklu eşleşme genel derse düşmez. Model ders ID'si, kaynak yolu veya kendi ürettiği `original_text` sağlayamaz. `hoca.start` aynı kayıtlı dersin kaynakları, seviye ve oturum hafızasıyla çalışır. Karar: otomatik benzer ad/varsayılan ders yok; kayıtlı ders adı açıkça söylenir, kaynak türü/araştırma ile birleştirilmez. Gerçek prepare/handoff/typed worker ses kaynaklı regresyonu (model taklit), ad/grounding ve sahte orijinal metin regresyonları eklendi. Fiziksel ses, canlı model, Windows CI ve exact SHA PC kabulü açık; sırada tüm PR çapraz denetimi.

- Faz 5 çapraz denetim dilimi 1: başlangıçta #995 için 88 değişen dosya, main ile 182 ileri/12 geri commit saptandı. Çakışmalara dokunulmadı. Canonical Brain ActiveContext artık geçersiz kaynaklı dersin eski konu/adım/soru içeriğini sunmaz; yalnız bırakma/kontrol kimliğini korur. Kaynak durum okuması profil kaydı oluşturmaz. Doğru cevapta çift checkpoint kaldırıldı; ders bitişi/yanlış cevap oturum kaydı hatası yutulmaz, mevcut tek-kayıt rollback devreye girer. İki regresyon eklendi. Bu statik denetim bütün 88 dosyanın kabulü değildir; kalan native/UI, sınav, görev/takvim ve test-fixture çapraz denetimi ile gerçek Windows/PC kabulü açıktır.

- Faz 5 çapraz denetim dilimi 2: Çalışma ses kesme isteği renderer `serial` kuyruğuna ve Electron `office-rpc` tek istek sınırına takılıyordu; mevcut Python OfficeRequests refleksinin aynı dar owner/stop istisnası iki üst katmana bağlandı, ikinci eşzamanlı stop ve normal işler yine bekleyen istek sınırına tabi. Çoklu kitap seçiminin kısmi başarısızlığında eski cevap/alan/kaynak temizlenir, kaydedilen kaynakların durumu yeniden okunur, açık seçim gerekir. Kaynakları temizleme eski genel cevabı da kaldırır; busy durumunda belge seçimi değişmez, picker sahibi/bağlantı nesli doğrulanır. Renderer ve RPC regresyonları eklendi; iki manifest hash'i eski değerleri doğrulanarak yenilendi. Ana süreçte drop kısmi başarısızlığı, diğer picker'lar, genel dosya işlem yolları ve gerçek Windows/PC kabulü ayrıca denetlenecek; testler henüz yürütülmedi.

- Faz 5 çapraz denetim dilimi 3: native sürükle-bırak ve picker bağlantı nesli/etkin owner kontrolleri; picker kilidi RPC yanıtına kadar tutulur. Başarısız veya kısmi çalışma aktarımı eski ders ve matematik yanıtını/önizlemesini geri yüklemez, açık yeni kaynak seçimi ister. Drop matematik başlangıcı mevcut picker ile aynı yöntem anlatımı isteğini kullanır. Aktarımın gözlenen modu native Python köprüsünde eylemden önce doğrulanır; doğrudan web eşzamanlı mod değiştirme ayrıca incelenecek. Dosya listesi eski nesil hata/sonuç bildirimini uygulamaz, işlem sürerken seçim değişmez. Kaydedilmiş kısmi yüklemeler silinmez. Native backend/renderer regresyonları eklendi ve manifest hash'leri güncellendi. Test yürütümü, fiziksel Electron drop senaryosu, diğer genel dosya/çıktı işlemleri ve exact SHA Windows/PC kabulü açık.

- Faz 5 çapraz denetim dilimi 4: native dosya seçimi → mevcut typed submit → owner/RID istek günlüğü → fiziksel dosya işlemi → sonuç paneli incelendi. Metin oluşturma, taşıma, yeniden adlandırma ve geri almayla geri taşınan dosyalar mevcut `record_panel_output` kanıtına bağlandı; çakışmada gerçekten seçilen hedef kaydedilir, geri almada silinen dosya çıktı değildir. Aynı owner/RID ve güncel boyut/mtime kontrolü sonuçtan açmada korunur. Açık typed dosya seçiminin alt klasörleri listeleyip mutasyonda reddetmesi düzeltildi: mevcut izinli kök altındaki mutlak kaynak işlem öncesi ve claim altında tekrar doğrulanır; doğal dil arama kapsamı değiştirilmedi. Gerçek geçici dosyalar ve istek günlüğü regresyonları eklendi, yürütülmedi. Çıktı kartı önbelleği, aynı boyut/mtime ile değiştirilen içerik sınırı, diğer dosya üreticileri ve Windows/PC kabulü açık.

- Faz 5 çapraz denetim dilimi 5: gerçek panel çıktı kanıtı artık SHA-256 içerir; kayıt sırasında akış halinde okunur, paylaşılan istek kilidi dosya okuma boyunca tutulmaz. Listelemede boyut/mtime, açmada içerik özeti de kontrol edilir. Aynı boyut/mtime ile farklı içerik reddedilir; eski SHA-256 içermeyen kayıtlar doğrulanmış çıktı olarak açılmaz (dosyalar silinmez, normal dosya ekranı korunur). Görsel üreticisi mevcut iptal kontrolü, atomik yayın, envanter geçersizleştirme ve owner/RID çıktı kanıtına bağlandı. Yenilemede kart çıktıları yeniden sorgulanır, değiştiği için reddedilen yol karttan kaldırılır. Regresyonlar ve manifest güncellendi. Açma anındaki kontrol, bağımsız süreçlerin doğrulama sonrasında dosyayı değiştirmesine karşı mutlak OS kilidi değildir; büyük dosya SHA-256 maliyeti ve gerçek Windows kabulü henüz ölçülmedi. Sırada sınav izolasyonu ve görev/takvim çapraz denetimi.

- Faz 5 çapraz denetim dilimi 6: aktif deneme soruları ilgili soru aramasından çıkarıldı; ayrıştırılmış kitapçıkta eşleşme yoksa ham kitapçık geri dönüşü artık seçilmeyen dersleri veya deneme anahtarını modele taşımaz. Ham kaynak geri dönüşü yalnız boş ayrıştırılmış havuz ve aktif deneme yokken kalır. Ders kapsamındaki deneme başlatma/durum/cevap/bırakma mevcut `_exam_state` sahibine bağlandı, genel sınav ders seçimi/etiket yazımı Hoca kapsamına kabul edilmez. Hoca başarı oranı yalnız mevcut havuzdaki soru kimliklerini sayar, eski sonuçlar silinmez. Regresyonlar eklendi; çalıştırılmadı. Genel sınav eski istemcilerinde attempt/session zorunluluğu, eşzamanlı kaynak değişimi ve ham kaynaklara doğrudan erişim ayrıca denetlenecek. Windows CI ve exact SHA PC kabulü açık.

- Faz 5 çapraz denetim dilimi 7: genel ve Hoca sınavlarında aktif soru `attempt_id` ve deneme `session_id` artık zorunlu; native boş kimliği de reddeder. Yeni deneme, genel ders seçimi değişikliği ve sınav kaynağı ekleme/kaldırma önceki pratik sorusunu geçersiz kılar. Seçim/deneme kayıt hatasında önceki durum geri yüklenir. Kısa puanlama/havuz seçimi işlemleri mevcut profil kilidini havuz okunmadan alır; kaynak katalog commit'i aynı kilitle yapılır, uzun dosya yayınlama işlemi dışında kalır. Denemenin sabit soru kopyası tek kaynak kaldırma/yıl değişiminde korunur; tüm kaynakları temizleme denemeyi de kaldırır. Kimliksiz cevap, kayıt rollback ve eşzamanlı kaynak kaldırma regresyonları eklendi, yürütülmedi. Eski kimliksiz istemcinin güncellenmesi gerekir; tam depo referans/lock denetimi ve Windows/PC kabulü açık. Sırada ödev, görev ve takvim bağlantıları.

- Faz 5 çapraz denetim dilimi 8: Hoca hatırlatmasının gerçek EngineContext `engine_tools._add_event` fasadı ödev kimliği parametresini kabul etmediğinden kayıt çağrısı TypeError veriyordu; mevcut main_planner/Profile yazıcısına kimlik geçirildi. Taklit yazıcı yerine gerçek EngineContext, WebStudyExams, Brain prepare/Core handoff onayı ve profil kayıt testi eklendi: çakışmasız kayıt, evet, hayır, onay beklerken tamamlanan ödev. Görev toggle/delete kayıt hatasında önceki kimlik ve durum geri yüklenir. Ödev/görev tamamlanma durumları otomatik eşitlenmez; açıkça oluşturulan görev ve hatırlatma bağımsız kayıt olarak kalır. Genel çalışma planı `set_reminders` birden çok profil kaydı arasında sahiplik kanıtını kaybedebiliyor; toplu kayıt/rollback denetimi açık. Testler henüz yürütülmedi, Windows CI/PC kabulü yok; çakışmalar ve diğer PR'lar değiştirilmedi.

- Faz 5 çapraz denetim dilimi 9: genel çalışma planı hatırlatıcılarının takvim kaydı ve mevcut `plan_reminders` sahiplik kanıtı artık aynı profil transaction'ında yazılır. Mevcut Profile.add_event/delete_event yazıcıları iç `_persist=False` seçeneğiyle tek kayıt işlemine katılır; başka takvim deposu yok. Plan ayarı, eski/yeni hatırlatıcılar ve sahiplik kanıtı kayıt hatasında geri alınır; otomatik ders önerisi önceden çözülür. Elle oluşturulmuş, değiştirilmiş, ödev bağlı veya tekrarlayan kayıtlar plan temizliğine girmez. Geçmiş kayıtlar korunur; geçersiz plan hatırlatıcıları yeniden yaratılmaz. Profil JSON dosyasını doğrudan okuyan tek save, hata rollback, mükerrer kayıt ve kişisel etkinlik koruma regresyonları eklendi; testler yürütülmedi. Kalan gereksiz/mükerrer kod, test bağlantısı, lock sırası ve son tersine denetim ile exact SHA Windows/PC kabulü açık. Çakışmalar ve diğer PR'lar değiştirilmedi.

- Faz 5 çapraz denetim dilimi 10: çalışma motorundaki profil `last_topic` ile aynı veriyi ikinci kez tutan `_LAST_TOPIC` bellek sözlüğü kaldırıldı; `last_topic()` tek profil kaydını salt-okunur döndürür. Arka plan kaynak yükleme hatasının çift diagnostic kaydı kaldırıldı. Hoca video/metin/altyazı dosyalarındaki ikinci izin kontrolü ve kullanılmayan `_ID` regex sabiti kaldırıldı; mevcut file_worker izin sahibi okumadan önce kullanılır, altyazı ayrıştırıcısı ve belge okuma davranışı korunur. Değişen Hoca/Çalışma/ilgili test dosyalarında referans taraması ve default-branch araması yapıldı; bütün depo head taraması veya test kabulü değildir. İlgili regresyonlar güncellendi, yürütülmedi. Kalan temizlik, test fixture/çağrı zincirleri, kilit sırası ve Windows/PC kabulü açık.

- Faz 5 çapraz denetim dilimi 11: Taildrop'taki çağrılmayan `_ago` biçimleyicisi kaldırıldı; aktif dosya aktarımı, seçim ve ham adaptör sözleşmelerine dokunulmadı. Mevcut AST emeklilik testine Hoca ham girişleri, çift dosya izni, `_LAST_TOPIC` ve Taildrop biçimleyicisi için nitelikli ad denetimi eklendi. Hoca alan notlarına güncel Brain/Core bağlantısı ve tarihsel notların geçersiz girişleri yeniden canlandırmaması gerektiği yazıldı. Değişen kaynakların seçili kümeleri tarandı; bütün head ağacında arama yapıldığı iddia edilmez. Başlangıçta 94 değişen dosya, main'e göre 246 ileri/19 geri commit; diğer PR ve çakışmalara dokunulmadı. Temizlikten test/üretim çağrı zinciri ve kilit sırası kabul denetimine geçilir; testler yürütülmedi.

### Masaüstü maskottan günlük kullanım

- Maskot konuşma, yazma, kısa sonuç, dosya bulma ve görev onayı/iptali için ana masaüstü girişidir. Windows’ta kart kurulumu doğrulandıktan sonra konsol isteğe bağlı açılır.
- `Breathing Idle`, `Happy Idle`, `Talking (1)` ve modelin başını eğdiği yerleşik klip, dokulu GLB’den 160×206 şeffaf WebP olarak üretildi. Boşta bekleme hareketleri art arda aynı klibi seçmez.

### 2026-12-03 — T138: Prosedürel öğrenme ve sınırlı dersler (Faz 3 · BRAIN-03)

- **Ekleme:** Kullanıcının açıkça öğrettiği en fazla 8 prosedür (6 adım) ve yalnız tekrarlanan, doğrulanmış hatalardan en fazla 3 aktif ders. Dersler ve prosedürler yalnız advisory prompt bağlamıdır; izin, alıcı, ödeme veya otonomi kararını değiştirmez.
- **Ayarlama:** Haftalık rapor sayıları sınırlı ders ayarına girer; yalnız gösterilecek ders sayısı değişir, yedi günde en fazla bir ve toplam üç kez, denetim kaydıyla.
- **Kanıt:** tests/test_procedures.py 9 + tests/test_lessons.py 11 test OK; komşu öğrenme paketi 146 test OK. Canlı mikrofonlu uçtan uca kabul ölçülmedi.

### 2026-12-02 — Windows OCR: ilk okumada `winsdk` yüklensin

- **Sorun:** `pc_vision` “winsdk yüklü mü?” diye yalnız `sys.modules`’a bakıyordu. Uygulama
  `winsdk`’yi daha önce import etmediyse ilk canlı OCR çağrısı, paket kurulu olsa bile boş
  dönüyordu. Canlı okuma bu yüzden “WhatsApp ekranını okuyamadım” diyordu.
- **Yapılan:** `_winsdk_missing` önce açık `None` sentinel’ini korur; anahtar hiç yoksa paketi
  tembelce bir kez import eder. Böylece gerçek eksiklik ile “henüz import edilmedi” ayrılır.
- **Kanıt:** `tests.test_ocr_yok` 6/6 OK. Canlı WhatsApp okuması düzeltmeden sonra
  “WhatsApp son gelen mesaj: 2c şaft son drum” döndürdü; mesaj uydurulmadı, mail’e düşülmedi.
- **Dürüst sınır:** Gerçek mikrofonlu M-2 turu ve canlı gönderim kabulü hâlâ ölçülmedi.
### 2026-12-02 — WhatsApp: sohbeti doğrula, son mesajı oku

- **Sorun:** Gönderim, sohbet gerçekten açılmadan yazma alanına tıklıyordu; “son mesajı oku” ise
  açık sohbet yokken yalnız hata veriyordu. WhatsApp ana penceresi küçük/ekran dışında kalınca
  yanlış pencere (GDI+ hook) seçilebiliyordu.
- **Yapılan:** `whatsapp_ui` yalnız gerçek WhatsApp penceresini seçip görünür hale getirir; sohbeti
  başlıkla doğrular, eşleşmeyen sohbete yazmaz. `send_pending` önce sohbeti açar. `whatsapp_vision`
  açık sohbet yoksa son sohbeti açar ve ancak doğrulanmış başlıkta okur; mail’e düşmez. Brain’in boş
  bıraktığı `message.read` argümanları kapalı `channel=whatsapp`, `scope=last` sözleşmesinden tamamlanır.
- **Kanıt:** 78 odaklı WhatsApp/Brain testi OK; `modules.architecture_guard` OK. Tam suite 7970 testte
  yalnız Windows geçici klasör kilidi kaynaklı 1 hata verdi; aynı test tek başına geçti.
- **Dürüst sınır:** Gerçek mikrofonlu sesli tur M-2 kabulü hâlâ ölçülmedi; canlı gönderim ve
  “son mesajı oku” kabulü ayrı adımda doğrulanmalı.

### 2026-12-01 — WhatsApp: gözlenen adlardan kişi çözümü ve son mesaj okuma

- **Sorun:** “bitaneme” rehberde yok diye kişi hiç aranmıyordu; “son mesajı oku” için de bir yol
  yoktu. İsim başına kalıp eklemek sürdürülemezdi.
- **Yapılan:** Brain alıcı referansını çıkarır; Core bu referansı gerçek rehber adları ve açık
  WhatsApp sohbet listesindeki görünen adlarla genel normalizasyon/ön ek eşleşmesiyle karşılaştırır.
  Tekil eşleşme yalnız sohbeti arar ve kullanıcıdan açıp onaylamasını ister; çoklu aday sorar;
  eşleşme yoksa uydurmaz. Yeni `message.read` capability’si yalnız `channel=whatsapp` ve
  `scope=last` kabul eder; açık sohbetin son görünen mesajını OCR ile okur, tıklama/yazma/gönderme
  veya mail’e düşme yoktur; pencere WhatsApp değilse ya da okunamıyorsa dürüst hata döner.
- **Kanıt:** 164 odaklı WhatsApp/Brain testi OK; `modules.architecture_guard` OK. Canlı PC’de
  “bitaneme” → “Bi Tanem” olarak çözüldü, arama açıldı ve onay istendi (gönderilmedi); Bi Tanem
  sohbetinde son mesaj “Ok” okundu, OCR’ın eklediği saat etiketi ayıklandı. Tam Python suite ve
  exact-SHA Windows CI sonucu PR #992’de ayrıca kaydedilir.
- **Dürüst sınır:** Gerçek mikrofonlu sesli tur M-2 kabulü için hâlâ ölçülmedi; bu değişiklik yalnız
  iki WhatsApp açığını kapatır.
### 2026-12-01 — Brain yetenek sözlüğü ayrı modüle taşındı

- **Ne:** `modules/brain_understanding.py` içindeki paylaşılan 58 yetenek/işlem/hata-kodu sabiti
  `modules/brain_capabilities.py`'ye taşındı. `brain_understanding.py` bu adları geri ihraç ediyor;
  `understand()` ve mevcut testlerin import yolu değişmedi.
- **Yapılan:** Üretim importları `brain_core_map`, `brain_entry`, `advisory_router` ve
  `brain_model_understanding` içinde yeni modüle çevrildi. `MESSAGE_SEND_CAPABILITY` /
  `CONTACTS_MANAGE_CAPABILITY` için Architecture Guard sahibi `brain_capabilities.py` yapıldı;
  muhafız testindeki dosya adı da buna göre güncellendi. `understand()`,
  `apply_model_understanding` ve `_looks_like_location_answer` yerinde bırakıldı: ilk ikisi
  davranış/giriş noktası, sonuncusu sözlük değil konum yanıtı algoritmasıdır.
### 2026-12-02 — T136: Gerçek read-only benchmark koşucusu (Faz 5 · 611)
### 2026-12-02 — T137: Geliştirme modu kaldırıldı (Faz 3 · BRAIN-03)

- **Kaldırma:** `development.manage`, coder yeteneği/işçisi, şifreli geliştirme kapısı, `developer.py`, dev UI kısayolları ve dev testleri kaldırıldı.
- **Davranış:** Kod önerisi yalnız sohbet metnidir; dosya düzenleme, uygulama, test veya geri alma yolu yok. `release_workspace`/updater, telefon ve normal sohbet korunur.
- **Kanıt:** Tam Python paketi + Architecture Guard + roadmap drift; JavaScript davranış grupları.


- **Ekleme:** `bench_run` fixture üzerinde gerçek okumaları koşturup JarvisBench ile puanlıyor
- **Kanıt:** 4 yeni test; `python -m modules.bench_run` → 4/4 PASS
- **Açık:** aday worker yok; LLM sürücülü uçtan uca koşu kapsam dışı
### 2026-12-02 — T135: Makbuz kapsamı metriği (Faz 5 · 626)

- **Sorun:** dış etki niyetlerinde doğrulanmış makbuz oranı ölçülmüyordu
- **Ekleme:** `receipt_coverage.scan/line`; sağlık raporuna "Makbuz kapsamı" satırı
- **Kanıt:** 6 yeni test; `test_service_health.py` 6/6; muhafız + drift OK
- **Açık:** kapsam yalnız yerel efekt günlüğü — makbuz üretmeyen dış etki kayda girmez
### 2026-12-02 — T134: Faz 5 kapanışı (maliyet tahmini + envanter düzeltmesi)

- **Sorun:** Faz 5 envanteri eskiydi; maliyet (603) ve toplu işleme (612) açıktı
- **Ekleme:** `price_book.py` + kota özetinde tahmini maliyet satırı; envanterde 22 satır kanıtla `VAR`
- **Karar:** 608 OpenTelemetry / 609 Langfuse alınmaz (bulut telemetri); 612 toplu iş kapsam dışı
- **Kanıt:** 8 + 2 yeni test; komşular 7/7 + 3/3 + 9/9 + 10/10; muhafız OK
- **Açık:** maliyet tahmindir ve yalnız kullanıcı fiyat yazarsa hesaplanır; önbellek iskontosu yok
### 2026-12-02 — T133: Alt istek ana tura bağlı (Faz 5 parent/child)

- **Sorun:** kota satırı çocuk isteğin hangi kullanıcı turuna ait olduğunu taşımıyordu (envanter 594: YOK)
- **Ekleme:** `requests_state.register_background` ebeveyni kaydeder, `parent_of()` okur;
  `usage_meter` satırına `parent` yazılır
- **Kanıt:** 4 + 2 yeni test; komşular 7/7 + 3/3 + 9/9 + 10/10; muhafız OK
- **Açık:** bağ yalnız istek kaydı/kota satırında; kapsayan istek yoksa ebeveyn boş kalır
### 2026-12-02 — T132: Aynı cevap satırı çiftlenmez

- **Sorun:** aynı "Cevap: …" satırı iki kez yazılınca kartta model iki kez basılıyor, 8 satırlık
  pencereden gerçek geçiş satırı düşebiliyordu
- **Ekleme:** `llm.note_route` en son satırla birebir aynıysa eklemiyor; `take_route()` sözleşmesi aynı
- **Kanıt:** kırmızı-before `Lists differ`; sonra 3/3 OK; komşular 83/83 + 3/3 + 5/5 + 8/8 + 10/10
- **Açık:** yalnız ardışık tekrar bastırılıyor; araya satır girerse iki kayıt görünür
### 2026-12-02 — T131: Yedek geçiş kaydı yönlendiriciye bağlandı

- **Sorun:** T130 yazma yolunu ekledi ama çağıran yoktu; `active_model()` hep ilk modeli dönüyordu
- **Ekleme:** `smart_router._remember_route_model(spec)` — yalnız başarılı denemeden sonra,
  hata yutularak `llm._remember_fallback` çağrılır
- **Kanıt:** kırmızı-before `0 != 1`; sonra 3/3 OK; komşular 11/11 + 14/14 + 20/20 + 3/3 + 10/10
- **Açık:** testler yapıyı ölçer, uçtan uca davranışı değil; "aktif" yalnız son başarılı model
### 2026-12-02 — T130: Yedek geçiş kaydı kalıcı ve tek kayıt

- **Sorun:** `_fallback_states` anahtarını okuyan var, **yazan** yoktu; ilk yazan kod da kullanıcı
  model sırası değişince eski anahtarları biriktirir ve bayat geçişi yeni sıraya taşırdı
- **Ekleme:** `llm._remember_fallback(key, idx)` — kilit altında yazar, aynı kullanıcının diğer
  anahtarlarını siler (kullanıcı başına tek kayıt)
- **Kanıt:** kırmızı-before `AttributeError`; sonra 3/3 OK; komşular 13/13 + 3/3 + 4/4 + 10/10; muhafız OK
- **Açık:** hâlâ çağıran yok; tetikleyici bağlantısı sonraki adım, `active_model()` davranışı aynı
### 2026-12-02 — T129: Cevabı veren model ayrıca tutuluyor

- **Sorun:** model adı yalnız iz metninde yaşıyordu; `take_route()` izi temizleyince "son
  cevabı hangi model verdi" cevapsız kalıyordu (#577/#588 bu bilgiye dayanıyor)
- **Ekleme:** `llm._route_model` (iş parçacığına özel) + `llm.route_model()`; `note_route`
  adı `" · "` ayırıcısından yazar; `take_route()` davranışı değişmedi
- **Kanıt:** kırmızı-before `AttributeError`; sonra 3/3 OK; komşular 83/83 + 13/13 + 10/10 + 8/8 + 5/5 + 10/10
- **Açık:** arayüz henüz göstermiyor; ad iz metninden ayrıştırılıyor
### 2026-12-02 — T128: Bağlantı hatasında sınırlı tekrar

- **Sorun:** tek `requests.post` çağrısı; bir kopma isteği hemen öldürüyordu. `failure_policy`
  içindeki `MAX_RETRIES`/`backoff_sleep` hazırdı ama **hiç çağrılmıyordu** (#573/#574 yarım)
- **Ekleme:** `llm._post_with_retry` — yalnız `RequestException` için, `MAX_RETRIES` sınırıyla,
  denemeler arasında `backoff_sleep`; HTTP yanıtında tekrar yok
- **Kanıt:** kırmızı-before `AttributeError`; sonra 3/3 OK; komşular 4/4 + 6/6 + 5/5 + 3/3 + 3/3 + 10/10
- **Açık:** 5xx/429 otomatik tekrarı yok; yanıtı yolda kaybolan istek ikinci kez gidebilir
- **Ölçülen:** `tests.test_architecture_guard` 36/36; PR dalında 360 odaklı Brain testi OK. Tam doğrulama
  (`Jarvis-v2-watcher` venv, `-X utf8 -m modules.validation`) exit 0, "Tüm test grupları başarılı."
  `scripts/brain_acceptance.py compare` exit 0: 465/465 senaryo, `135 accepted + 44 better +
  286 same`, `dead_permits=[]`, fingerprint eşleşti; beklenti 299 → 343.
- **Dürüst sınır:** `understand()` silinmedi/taşınmadı. Soru içermeyen foto turu
  `model_understanding=bool(question)` ile, `scripts/brain_acceptance.py` ise `False` ile bu kapıyı
  kullanıyor; `prepare_json` `True` dışını reddediyor. Bu iki kilit çözülmeden `understand()`'ı
  kaldırmak davranışı düşürürdü. Ayrıca sistem `py -3.14`'ünde `pypdf`/`reportlab` yok; tam koşu
  bu iki paketi taşıyan watcher venv'i ile alındı. Canlı model/ağ kabulü ve gerçek PC uçtan uca
  turu bu refactor'un kapsamı dışındadır.
### 2026-12-02 — T127: Retry-After HTTP-tarihi biçimi

- **Sorun:** 429 beklemesi `Retry-After` başlığını yalnız saniye sanıyordu; tarih biçimi
  gelince sessizce 60 saniyeye düşüyordu (sunucu 5 sn dediyse de 5 dk dediyse de aynı)
- **Ekleme:** `llm._retry_after_seconds` (sayı ya da HTTP-tarihi → saniye);
  `_limit_seconds` bunu kullanır, 5–3600 sözleşmesi korunur
- **Kanıt:** kırmızı-before `60 != 20`, `60 != 5`, `60 != 3600`; sonra 6/6 OK;
  komşular 4/4 + 4/4 + 5/5 + 3/3 + 3/3 + 10/10; muhafız OK
- **Açık:** retry politikası (kaç deneme) hâlâ eksik; bu yalnız süreyi düzeltir
### 2026-12-02 — T126: Kırpma olayının boyutu kota satırına yazılıyor

- **Sorun:** 413 kırpma kayıtları `0` boyutla yazılıyordu; "kırpıldı" görünüyor ama
  **ne kadar** gönderildiği kayıtta yoktu
- **Ekleme:** `413-trim` ve `413-trim-agresif` kayıtları artık `usage_meter.size(...)`
  yazıyor; davranış değişmedi, yalnız kayıt anlamlı sayı taşıyor
- **Kanıt:** kırmızı-before `AssertionError: 0 not greater than 0`; sonra 3/3 OK;
  komşular 5/5 + 3/3 + 10/10
- **Açık:** `size()` karakter yaklaşımıdır; canlıdaki eski kayıtlar sıfır boyutlu kalır
### 2026-12-02 — T125: İki kademeli 413 kırpması

- **Sorun:** T124 tek kademeydi: koruyan kırpma sonrası gövde hâlâ büyükse istek hata veriyordu
- **Ekleme:** `_trim_after_413_aggressive` (sistem + son 2 mesaj) yalnız ikinci 413’te,
  sonuç daha küçükse bir kez denenir; `413-trim-agresif` etiketi kota satırına yazılır
- **Kanıt:** kırmızı-before `ProviderRequestLimitError` (3. gönderim yok); sonra 2/2 OK;
  `test_groq_413_split.py` gönderim beklentisi 2 → 3 güncellendi; komşular 5/5 + 3/3 + 10/10
- **Açık:** agresif kırpma bilgiyi feda eder; gerçek 413’te canlı doğrulama yok
### 2026-12-02 — T124: 413 kırpması istek yoluna bağlandı

- **Sorun:** T123’ün bilgi koruyan kırpması yazıldı ama 413 işleyicisi hâlâ taban
  `trim_for_request_limit`’i çağırıyordu; iyileştirme canlıda devrede değildi
- **Ekleme:** `llm._trim_after_413` sarmalayıcısı → `context_trim.trim_preserving`; 413
  yolu bunu kullanıyor, taban fonksiyon ölçüm için duruyor
- **Kanıt:** kırmızı-before `AttributeError`; sonra 3/3 OK; komşular 5/5 + 7/7 + 8/8 + 10/10; muhafız OK
- **Açık:** gövde büyük (4 → 7 mesaj), 413 yine olabilir; sayılar hâlâ kaybedilebilir
### 2026-12-02 — T123: Bilgi koruyan kırpma (Faz 5)

- **Sorun:** T122 ölçümü 413 kırpmasının bilginin yalnız %22’sini koruduğunu gösterdi;
  kullanıcının önceki mesajdaki dosya yolu kayboluyordu
- **Ekleme:** `modules/context_trim.py` — `trim_preserving` (yol/kod tutanaklı eski mesajı
  geri ekler, sonuç her zaman küçük), `compare_trim` (tabanla yan yana ölçüm)
- **Kanıt:** kırmızı-before `ImportError` + sayı-gürültüsü hatası; sonra 7/7 OK; ölçüm
  %22 → %56 korunum (yol kaybı 5 → 2), gövde 4 → 7 mesaj
- **Açık:** istek yoluna **bağlanmadı**; sayılar hâlâ kaybediliyor; gövde %75 büyük
### 2026-12-02 — T122: Sıkıştırma kalitesi ölçümü (Faz 5)

- **Sorun:** 413 sonrası kırpma gövdeyi küçültüyordu ama **ne kaybettiği** ölçülmüyordu;
  envanterde "bağlam sıkıştırma değerlendirmesi: YOK" duruyordu
- **Ekleme:** `modules/compression_eval.py` — `extract` (yol/kod/sayı), `evaluate`,
  `compare_facts`, `summarize`; sonuç `tam`/`kismi`/`zayif`/`bos`/`atlandi`
- **Kanıt:** kırmızı-before `ImportError`; sonra `test_compression_eval.py` 8/8 OK;
  gerçek `trim_for_request_limit` ile 12 mesaj: `%22 bilgi korundu (4/18)`, kayıp sayi 9, yol 5
- **Açık:** yalnız sayı/yol/kod ölçer, anlam ölçmez; model tabanlı özetleme yok
### 2026-12-02 — T121: A/B çalışan karşılaştırması (Faz 5)

- **Sorun:** aynı iş iki yapılandırmaya verildiğinde hangisinin daha iyi olduğu ölçülmüyordu;
  envanterde "A/B worker karşılaştırması: YOK" satırı duruyordu
- **Ekleme:** `modules/worker_ab_eval.py` — `stats`, sabit sıralı `compare` (başarı →
  ortanca süre → token), aynı iş listesini iki kolda koşturan `run_pair`, tek satır `summary`
- **Kanıt:** kırmızı-before `ImportError`; sonra `test_worker_ab_eval.py` 7/7 OK; muhafız OK
- **Açık:** otomatik seçici değil (yalnız ölçüm); karar sırası sabit; `ms` ağ dahil süredir
### 2026-12-02 — T120: LLM izi — çağrı süresi ve model bazlı iz (Faz 5)

- **Sorun:** kota satırında sağlayıcı/model/sonuç vardı, **süre** yoktu; “hangi model ne
  kadar yavaş” cevapsızdı, tur süresiyle model süresi karışıyordu
- **Ekleme:** `capture_attempt` başlangıç anı; `record()` satıra `ms`; `trace()` ile
  `sağlayıcı|model` bazında çağrı/ok/hata/ortanca süre/token; özette `ortanca 1,2 sn`
- **Kanıt:** kırmızı-before `ms` yok + `ortanca` yok; sonra `test_llm_trace.py` 4/4 OK;
  komşular 7/7+3/3+9/9+30/30+6/6+5/5+10/10+10/10; muhafız OK
- **Açık:** `ms` deneme→kayıt süresidir (ağ dahil), saf model düşünme süresi değil;
  yakalama dışı çağrılarda süre yok; dış tracing servisi değil
### 2026-12-02 — T119: Token verimliliği (Faz 5)

- **Sorun:** “tur kaç token harcadı” vardı, “eylem başına kaç token” yoktu; token kaydı
  olmayan eylemli turlar sessiz boşluktu
- **Ekleme:** `turn_metrics.efficiency()` (eylem başına + eylemsiz tur başına token,
  kapsama boşluğu alanı), `summary()` içinde “Token verimliliği” satırı
- **Ölçüm:** 1 Aralık 13.180 token/eylem (2 eylem), 13.080/tur (10 tur), 1 kapsama boşluğu;
  2 Aralık 13.254/eylem, 19.364/tur, 1 boşluk
- **Kanıt:** kırmızı-before `AttributeError ... efficiency`, sonra 4/4 OK; komşular 9/9+5/5+2/2+5/5+7/7+10/10
- **Açık:** eylem sayısı yalnız `note_action` çağıran yollarda; örnek küçük (2 eylemli tur); para yok
### 2026-12-02 — T118: Tekrar koşu değerlendirmesi (Faz 5)

- **Sorun:** “Repeated-run evaluation: YOK”; tek koşu “geçti” demek yeterli değil
  (T115’te CI kırmızı, yerelde 60/60 yeşil olmuştu)
- **Ekleme:** `modules/repeated_run_eval.py` + script: N koşu, süreden bağımsız imza,
  sapan koşu numarası, kararlı/kararsız/kırık ayrımı, `--json` kayıt
- **Kanıt:** kararlı test 3/3 aynı imza; kasıtlı kararsız test `sapan kosular: [2]`, çıkış 1;
  yeni `test_repeated_run_eval.py` 5/5 OK
- **Açık:** araç kararsızlığı gösterir, nedenini bulmaz; varsayılan 3 koşu sınırlı örnek
### 2026-12-02 — T117: Kötü niyetli dosya eval'i (Faz 5)

- **Sorun:** ek belge sınırları vardı ama kanıt yoktu; batarya iki kusur buldu:
  XLSX sayfa sırası sözlükseldi (`sheet10` < `sheet2`), bozuk ZIP `BadZipFile` ham kaçıyordu
- **Düzeltme:** sayfa sıralaması sayısal; ZIP açılışı/iç okuma `Rejected('corrupt')` döner
- **Kanıt:** yeni `test_adversarial_file_eval.py` 13/13 OK; kırmızı-before
  `[4, 30, 12, 19] != [4, 12, 19, 30]` + `ERROR: test_bozuk_zip_corrupt_doner`;
  komşular 9/9 + 14/14 + 6/6 + 13/13 + 10/10
- **Açık:** tam sızma testi değil; PDF polyglot ve OCR kapsam dışı
### 2026-12-02 — T116: Tur trajectory kaydı (Faz 5)

- **Sorun:** tur başına eylem sayısı vardı, sırası yoktu; “hangi eylem önce” ölçülemiyordu
- **Düzeltme:** `note_action` adları `_TRAJ` içinde sırayla tutar (20 adım, 32 karakter, maskeli);
  `finish` satıra `traj` yazar; bitmemiş turlar 500 kimlikle sınırlı
- **Kanıt:** yeni `test_turn_trajectory.py` 5/5 OK; kırmızı-before `KeyError: 'traj'` ×3;
  komşular 9/9 + 5/5 + 2/2 + 3/3 + 2/2 + 8/8 + 10/10
- **Açık:** yalnız niyet adı ve çağrı sırası; argüman/sonuç yok, 20 adımdan sonrası yok
### 2026-12-02 — T115: PII smoke testi + etiket maskeleme (Faz 5)

- **Sorun:** ölçüm yazıcıları “metin yazmıyor” diyor ama kanıt yoktu; test yazılınca
  `usage_meter` `s` alanı ham metni, `turn_metrics` `src`/`not` ilk 12/60 karakteri maskesiz yazıyordu
- **Düzeltme:** `turn_metrics._clean`, `usage_meter._label` → `privacy.redact(force=True)`;
  maskeleme başarısızsa etiket yazılmaz
- **Kanıt:** yeni `test_pii_smoke.py` 2/2 OK; kırmızı-before gerçek PII satırıyla `AssertionError`;
  komşular 9/9 + 5/5 + 2/2 + 3/3 + 7/7 + 9/9 + 3/3 + 8/8 + 10/10
- **Açık:** şekilsiz PII (ad/adres) maskelenmez; test yalnız yazıcı API'sini kapsar
### 2026-12-01 — T114: Tur başına sağlayıcı token’ı (Faz 5 maliyet)

- **Sorun:** kota satırları `request_id` taşıyor, tur satırları `rid` taşıyor; ikisi birleşmiyordu,
  “bu tur ne kadar token harcadı” görünmüyordu
- **Düzeltme:** `usage_meter.tokens_by_request` + `turn_metrics.summary` içinde yalnız eşleşen tur
  varsa `Token:` satırı; para karşılığı hesaplanmıyor (fiyat tablosu yok)
- **Kanıt:** 2/2 OK; kırmızı-before `AttributeError` + `'Token:' not found`; komşular 9/9 + 5/5 + 7/7 + 9/9 + 3/3 + 8/8
- **Açık:** fiyat tablosu yok → TL/USD yok; yalnız `request_id` taşıyan çağrılar sayılıyor
### 2026-12-01 — T113: Planlayıcı alt işi ana tura bağlı ölçülüyor (Faz 5 parent/child)

- **Sorun:** arka plan planlayıcısı model çağırıyor ama tur ölçümüne satır yazmıyordu;
  “hangi plan hangi turdan doğdu” ölçülemiyordu
- **Düzeltme:** `turn_metrics.start(..., parent=)` + satırda `par` alanı;
  `canonical_planning_queue.execute` planlayıcıyı ana `request_id`’ye bağlayıp `ok/hata` yazar;
  `summary` yalnız veri varsa `Alt iş:` satırı ekler
- **Kanıt:** 3/3 OK; kırmızı-before 3 `AssertionError`; komşular 14/14 + 26/26 + 11/11 + 6/6 + 9/9 + 5/5
- **Açık:** yalnız ilk planlama; plan revizyonu ve görev yürütücüleri henüz satır yazmıyor;
  iptal ile hata ayrımı yok
### 2026-12-01 — T112: Tur başına eylem sayısı ölçülüyor (Faz 5)

- **Sorun:** tur kaydı süre/sonuç yazıyor, tur içinde kaç eylem çalıştığını yazmıyordu
- **Düzeltme:** `turn_metrics.note_action`, `finish` satıra `n` yazar (eylem yoksa alan yok);
  `engine_intents.dispatch` sayar; `summary` yalnız veri varsa `Eylem:` satırı ekler
- **Kanıt:** 5/5 OK; kırmızı-before `AttributeError: ... no attribute '_ACTS'`; komşular
  9/9 + 8/8 + 11/11
- **Açık:** sayılan niyet sayısıdır; `n` yalnız yeni turlarda dolar; parent/child izleme yok
### 2026-12-01 — T111: Hata satırı tur kimliğini taşıyor (Faz 5 korelasyon)

- **Sorun:** `İşlem başarısız: ...` satırında tur kimliği yoktu; ERROR’u tura bağlamak zaman
  damgası tahminine kalıyordu
- **Düzeltme:** `diagnostics.set_request_id`/`request_id` (ContextVar, 64 karakter, yalnız
  `[A-Za-z0-9_-]`); `turn_metrics.start` yazar, `finish` temizler; `record_failure` `rid=` ekler
- **Kanıt:** 3/3 OK; kırmızı-before `AttributeError: ... no attribute 'set_request_id'`;
  komşular 9/9 + 8/8
- **Açık:** bağlam iş parçacıkları arasında taşınmaz; parent/child izleme henüz yok
### 2026-12-01 — T110: Kota özeti önbellekten okunan token’ı gösteriyor (Faz 5)

- **Sorun:** `cached_tokens` toplanıyor ve `usage` nesnesine yazılıyordu; `summary()` hiç
  göstermiyordu. Veri vardı, ölçüm yoktu.
- **Düzeltme:** yalnız `cached_tokens > 0` bildiren çağrılar varsa tek satır; payda giriş token’ı
  bildiren tüm çağrılar (ilk deneme %50 yanlıştı, %40 doğru).
- **Kanıt:** 3/3 OK; kırmızı-before `AssertionError: 'Önbellek' not found`; komşular 7/7 + 9/9.
- **Açık:** satır, sağlayıcı bildirdiğinde görünür; canlı kurulumda gerçek çağrı bekleniyor.
### 2026-12-01 — T109: Sıcak bağlantı durumu yalnız değişince yazılıyor (bekçi de ölçülüyor)

- **Gap:** T108 yalnız `prewarm` yolunu ölçüyordu; açılıştaki sıcak bağlantı denemesi bekçiden
  gelir ve her 4 saniyede tekrarlanır — her denemeyi yazmak INFO satırı yağmuru olurdu.
- **Düzeltme:** `_log_warm_state(ok)` + `_LAST_WARM`; `prewarm` ve bekçi döngüsü aynı yardımcıyı
  kullanır, satır yalnız durum değişince (hazır ↔ kurulamadı) yazılır.
- **Kanıt:** 4/4 OK (aynı durum 3 çağrı → 1 satır; `False→True` → 2 satır); komşular
  2/2 + 4/4 + 4/4 + 25/25; muhafız ve sürüklenme OK.
- **Açık:** canlı açılışta ilk INFO satırı okunacak.
### 2026-12-01 — T108: Sıcak Edge bağlantısının sonucu tek INFO satırıyla ölçülüyor

- **Gap:** T106/T107 sonrası süre aşımı sessizleşti; canlıda “gerçekten kuruldu mu”
  ölçülemiyordu.
- **Ölçüm:** DNS `150.171.30.10`, TCP 443 **125 ms**, `_connect()` **1321 ms**, `prewarm()`
  **True** → ağ/Edge şu an sağlam; 13:48/14:20 aşımları kalıcı engel değil.
- **Düzeltme:** `prewarm()` sonucu ERROR değil tek INFO satırı (`hazir` / `kurulamadi`);
  arıza sayacı şişmez, ölçüm kalır. Test 2/2; komşular 2/2 + 4/4 + 25/25.
- **Açık:** uygulama içi ilk INFO satırı canlı açılışta okunacak.
### 2026-12-01 — T107: Sıcak bağlantı zaman aşımında gelecek iptal edilmiyor (Unclosed client session kalktı)

- **Bulgu (DOĞRULANDI, canlı 14:45:29):** T106’nın `future.cancel()` çağrısı yarıda kesilen
  aiohttp oturumunu açık bıraktı; açılışta `ERROR Unclosed client session` yazıldı.
- **Düzeltme:** süre aşımında iptal kaldırıldı; gelecek tamamlanır, çağıran `None` alıp geri
  dönüş yoluna düşer. Testte `future.cancel.assert_not_called()` kilitli.
- **Kanıt:** 2/2 OK; komşular 4/4 + 4/4 + 25/25; muhafız ve sürüklenme OK; canlı açılış
  kontrolü bu PR’dan sonra yapılacak.
### 2026-12-01 — T106: Sıcak Edge bağlantısının süre aşımı arıza değil (her açılıştaki ERROR kalktı)

- **Bulgu (DOĞRULANDI, canlı):** 13:48 ve 14:20 açılışlarında
  `modules/voice_edge_warm.py:run; TimeoutError` ERROR olarak yazıldı; modülün kendi
  sözleşmesi sıcak yolu isteğe bağlı sayıyor.
- **Düzeltme:** `_run` içinde `TimeoutError` ayrı yakalanır (gelecek iptal edilir, `None`
  döner, arıza kaydı yok); diğer hatalar `_record_failure` ile kalmaya devam eder.
- **Kanıt:** yeni test düzeltme öncesi kırmızı (`_record_failure` 1 kez çağrıldı), sonrası
  2/2 OK; komşular 4/4 + 4/4 + 25/25; muhafız ve sürüklenme OK.
- **Açık:** ağ mı Edge mi olduğu ölçülmedi; ses davranışı değişmedi (yalnız log sınıfı).
### 2026-12-01 — T105: ComputerWorker pilotu gerçek UIA sınırlarını taşıyor (canlı gözlem artık tamamlanıyor)

- **Bulgu (DOĞRULANDI, canlı 14:05):** `desktop_uia.ps1` kontrol satırında `bounds` yoktu;
  gerçek Not Defteri 0/3 ve Hesap Makinesi 0/88 sınır döndürdü, iş
  `ComputerWorkerContractError: UIA sınırları geçersiz.` ile düştü — 4G pilotu canlıda hiç
  tamamlanamıyordu, testler sahte `bounds` verdiği için görmüyordu.
- **Düzeltme:** PS1 her öğe için `BoundingRectangle` → `bounds=[x,y,w,h]` yazar; rect
  okunamazsa `0,0,0,0` (offscreen bayrağı ayrıca durur). Sözleşme aynı: sınırsız gözlem
  fail-closed reddedilir.
- **Kanıt:**`test_computer_worker_bounds` 3/3; canlı önce/sonra Not Defteri 0→3, Hesap
  Makinesi 0→88 sınır, iki iş de `done`/`observed`; komşular 4/4 + 1/1 + 13/13 + 76/76;
  muhafız ve sürüklenme OK.
- **Açık:** pilot yalnız gözlem (tıklama/yazma yok); başka PC’de ölçülmedi.
### 2026-12-01 — T104: Güncelleme doğrulaması 600 sn yerine paketin kendi sınırını kullanıyor

- **Bulgu (DOĞRULANDI, canlı 11:58):** `guncelleme-testleri.log` "timed out after 600 seconds";
  `release_workspace._version_checks` sabit 600 sn, oysa `validation.python_timeout()` 3600 sn
  diyor. Tam paket 10 dk aşan makinelerde resmi güncelleme hiç uygulanmıyordu.
- **Düzeltme:** `_version_checks` `timeout=modules.validation.python_timeout()` kullanır
  (`JARVIS_VALIDATION_TIMEOUT` ortak); aşım yine fail-closed, güncelleme uygulanmaz.
- **Test:** `test_version_check_timeout` 3/3 (önce `FAILED (failures=1)`), komşular 7/7 + 20/20 +
  31/31 + 8/8; muhafız ve sürüklenme OK.
- **Açık:** gerçek GitHub sürümüyle uçtan uca güncelleme denenmedi; ilk denemede süre ölçülmeli.
- **Rapor düzeltmesi:** 12:19 raporundaki "hedefli router testi yok" iddiası yanlış —
  `test_smart_router` 30/30 ve `test_router_v2` 11/11 geçiyor (26 router test dosyası var).
### 2026-12-01 — T103: Mail cevabı soruya göre ve düzenli (sayı tek satır, liste ≤3 satır)

- **Bulgu (DOĞRULANDI, canlı 11:02):** "okunmamış mailim var mı?" cevabı 57 sayısı + 5 ham
  başlık döküyordu (500+ karakter); dördü aynı GitHub bildirimi, içinde URL ve commit kodu.
  Kullanıcı yalnız sayıyı istemişti.
- **Düzeltme:** `unread_count_text()` yalnız sayı; `unread_mail(limit=3)` sayı + en çok 3
  satır, aynı gönderen gruplu, konu 60 karaktere kısaltılmış (URL/`[depo]`/commit kodu atılır,
  `modules/mail_brief.py`). Outlook aynı kurala uyar. `mail.read` aracına `count` kaynağı
  eklendi; sayı sorusu liste üretmez.
- **Test:** `test_mail_ozet_sade` 8/8 (önce `FAILED (errors=1)`), komşular mail/takvim 18/18,
  Outlook 26/26, brain anlama 40/40 + 18/18, e2e 60/60; muhafız ve sürüklenme OK.
- **Açık:** gerçek Gmail hesabıyla canlı tur yapılmadı; bildirimler filtrelenmiyor, yalnız
  gruplanıyor.
### 2026-12-01 — T101: Beklenen pencere öne alma reddi ERROR yazmıyor

- **Bulgu (DOĞRULANDI, canlı 10:06:13):** Windows arka plandaki süreci engelleyince
  pywin32 `(0, 'SetForegroundWindow', ...)` atıyor; `_raise_window` bunu arıza sayıp
  ERROR yazıyordu. Oysa bu beklenen ret; fonksiyon iki yedek yol deniyor.
- **Düzeltme:** yalnız bu engel biçimi sessiz; `AttachThreadInput` bloğu da aynı kurala
  uyar; diğer hatalar kaydedilmeye devam eder. Davranış değişmedi.
- **Test:** `test_whatsapp_foreground` 3/3 (önce `FAILED (failures=1)`), komşular 27/27 +
  8/8 + 5/5, muhafız ve sürüklenme OK.
- **Açık:** gerçek WhatsApp penceresinde tekrar tur yapılmadı; canlı gönderimde ERROR
  satırının çıkmaması bekleniyor.
### 2026-12-01 — T100: OCR yokken "yazı yok" demiyor, yeteneksizliği söylüyor

- **Bulgu (DOĞRULANDI):** `screen_read_text` OCR bileşeni (`winsdk`) hiç kurulu olmasa da
  "Ekrandaki yazıyı okuyamadım." diyordu; `pc_vision.available()` bu yolda kullanılmıyordu.
  Ayrıca `available()`/`read_screen()` `ModuleNotFoundError`'ı arıza sayıp ERROR yazıyordu
  (canlı logda 29 Kasım, 4 satır). `winsdk` hiçbir gereksinim dosyasında beyan edilmemişti.
- **Düzeltme:** `ImportError` sessiz yetenek eksikliği sayılır (gerçek OCR hatası yine
  kaydedilir); OCR yoksa yanıt bunu açıkça söyler; `winsdk` bundle'da yalnız
  `python_version < 3.13` + win32 marker'ıyla beyan edilir.
- **Test:** `test_ocr_yok` 5/5 (önce `FAILED (failures=3, errors=1)`, sonra `OK`);
  `test_pc_hands` 52/52, `test_whatsapp_ui` 27/27, `test_brain_03_typed_domain_wiring` 52/52,
  mimari muhafız ve sürüklenme denetimi OK.
- **Açık:** 3.12 ortamda gerçek pip kurulumu ve canlı OCR turu yapılmadı; bundle satırı
  3.13+ güncellemede ortam yenilemesini bir kez tetikleyebilir.
### 2026-12-01 — T99: onaylanan güncelleme çökerse kurtarma sürüyor

- **Bulgu (DOĞRULANDI, kod okuması):** T97 sonrası `supervise()` aday yolunda onaydan
  sonra `return child.wait()` vardı; çıkış kodu loglanmıyor ve yeniden başlatılmıyordu.
- **Düzeltme:** onay sonrası çıkış `Güncellenmiş Jarvis çıktı (kod=…)` olarak loglanır;
  kod 0 değilse aynı sınırlı kurtarma döngüsü (`_run_gui --guncellemesiz`) devreye girer.
- **Test:** `test_launcher_recovery` 4/4 (önce `FAILED 1 != 0`, sonra `OK`);
  `test_safe_updater` 20/20, `test_safe_release` 31/31, `test_macro_restart_safety` 12/12,
  mimari muhafız ve sürüklenme denetimi OK.
- **Açık:** gerçek güncelleme turu uçtan uca çalıştırılmadı; canlı doğrulama yapılmadı.
### 2026-12-01 — T98: Outlook açık görünüp COM yokken sessiz kalıyor

- **Bulgu (DOĞRULANDI):** `unread_summary` 07:58:55–08:37:42 arası 38 ERROR satırı yazdı
  (`_zaman_asimli:worker` + `unread_summary`, `WinError -2147221021`); her uyanıklık
  tikinde iki satır. Kod "Outlook kapalı" ile "açık ama COM örneği yok"u ayırmıyordu.
- **Düzeltme:** `_inbox(create=False)` `Kapali` fırlatır; işçi ve `unread_summary` bunu
  beklenen durum sayıp sessiz döner. Gerçek okuma arızası eskisi gibi kaydedilir.
- **Test:** `test_outlook_capali` 2/2 (önce `FAILED`, sonra `OK`); `test_is_maili` 4/4,
  `test_canli_kabul` 13/13, `test_f011_daily_briefing_completion` 5/5,
  `test_daily_notify_off_scheduler` 8/8, `test_brain_orphan_dispatch_replacements` 25/25,
  mimari muhafız OK.
- **Açık:** yönetici Outlook ile canlı tur yapılmadı; mail okuma kabiliyeti değişmedi.
### 2026-12-01 — T97: Launcher beklenmedik çıkışta Jarvis'i yeniden başlatıyor

- **Bulgu (DOĞRULANDI, 1 Aralık canlı):** Jarvis üç kez sessizce öldü (02:31, 04:23, 06:05);
  `jarvis.log` son satırı performans kaydıydı, kapanış logu ve Event Log/WER izi yoktu.
  `launcher.supervise()` kod 0 dışında bir kodla döndüğünde yeniden başlatma denemiyor ve
  çıkışı loglamıyordu; "automatic recovery" sözü kodda karşılıksızdı.
- **Düzeltme:** `_run_gui` çocuk süreci izler; kod 0 ise durur, değilse 5 sn arayla en fazla
  3 kez yeniden dener (4 koşu). Her çıkış kodu/süresi `jarvis.log`'a INFO yazılır; sınır
  aşılınca kurtarmanın durduğu kaydedilir.
- **Test:** `test_launcher_recovery` 3/3 (önce `FAILED`, sonra `OK`); `test_safe_updater` 20/20,
  `test_safe_release` 31/31, `test_macro_restart_safety` 12/12, mimari muhafız ve
  sürüklenme denetimi OK.
- **Açık:** gerçek ölüm nedeni kanıtlanmadı; launcher çocukla birlikte öldürüldüğünde bu yol
  devreye girmez. Canlı çökme turu ve Windows oturum kapanışı ölçülmedi.
### 2026-12-01 — PR #982: Yönetilen Electron maskot açılışı

- **Canlı bulgu:** Bağımsız maskot önizlemesi açılıyor; JARVIS ile açılışta `renderer hazir degil (exit=None)` kaydı ve eski kontrol merkezine geri dönüş görülüyor. Bağımlılıklar ile görünürlük ayarları doğrulandı.
- **Kod düzeltmesi:** `modules/mascot_live3d.py` ile `desktop/live3d/parent-state.cjs` mevcut JSON protokolünü rastgele açılış anahtarı doğrulamalı, yalnız 127.0.0.1 üzerinde tek bağlantı üzerinden taşıyor. GUI stdout/stdin bağımlılığı kaldırıldı. EOF gerçek hazır sinyali değildir. Renderer ilk gerçek çizimden sonra hazır bildirir; gizli pencerenin animasyon zamanlamasına bağımlılık azaltıldı. Eski kontrol merkezi yalnız kurtarma yolu olarak korunuyor.
- **Kanıt:** Python ve Node bağlantı/EOF regresyonları, native route ve lifecycle testleri, arayüz manifesti güncellendi. Önceki `2451a905badc` için PC watcher PASS kaydı var; bu kanıt yeni SHA'ya taşınmaz.
- **Açık:** Güncel exact-head Windows CI ve aynı SHA PC watcher sonucu ile fiziksel Windows açılışı, ses ve maskot etkileşimi doğrulanmadan iş tamamlanmış sayılmaz.

### 2026-12-01 — T96: mascot açılışındaki sahte JSON hatası

- **Bulgu (DOĞRULANDI):** her mascot açılışında (23:23, 23:38, 00:28, 01:30, 02:06) log’a
  `mascot_live3d:input` ERROR + `RuntimeError: JSONDecodeError` düşüyordu. Kaynak: Electron
  `--jarvis-parent` ile açılırken stdout’a boş `\r\n` satırı yazıyor; okuyucu bunu JSON sanıyordu.
- **Düzeltme:** boş/boşluk satırları sessizce atlanır; gerçek bozuk JSON yine kaydedilir.
- **Test:** 2 yeni test (mascot 6/6, toplam 9/9), mimari muhafız OK.
- **Açık:** canlı kurulum yama farkı nedeniyle düzeltme yeni kurulumla gider; log gürültüsüydü,
  mesaj kaybı yoktu.
### 2026-12-01 — T95: Numara yolunda Enter doğrulanmadan basılmıyor

- **Bulgu (DOĞRULANDI, kayıt 00:29:43 + 00:30:02):** numara bilinen kişiye mesajda sohbet
  `whatsapp://send` ile hazırlanıp körlemesine Enter basılıyor, sonuç ne olursa olsun
  "gönderme komutunu uyguladım" deniyordu. Pencere öne gelmezse Enter başka uygulamaya gider;
  1 Aralık’ta `SetForegroundWindow` gerçekten başarısız olmuştu.
- **Düzeltme:** Enter’dan önce `whatsapp_ui.show()` ile pencerenin öne geldiği doğrulanır;
  hazır metin yazma alanında görülmezse (6 × 0.5 sn yeniden bakış) Enter basılmaz ve
  "göndermedim" denir. OCR yoksa yalnız pencere önde olması şartı korunur.
- **Test:** `test_whatsapp_phone_send_verification` 5 test; B3 80/80, arka plan mesajlaşma 11/11,
  `test_whatsapp_ui` 27/27, mimari muhafız OK.
- **Açık:** teslim kanıtlanamaz; canlı numara denemesi yapılmadı (gerçek numaraya göndermek yan
  etki olurdu); açılan sohbetin doğru kişi olduğu doğrulanmıyor.
### 2026-12-01 — T94: WhatsApp gönderimi doğrulanmadan "gönderdim" demiyor

- **Bulgu (DOĞRULANDI, ekran görüntüsü 00:30):** "gönder" sonrası Jarvis "gönderme komutunu
  uyguladım" dedi; sohbette yeni mesaj yok, yazma alanı boş. `send_text` yapıştırıp Enter’a basıyor
  ve hiç doğrulamadan `done` dönüyordu.
- **Düzeltme:** OCR ile metin ekranda görülmeden Enter basılmaz; görülmezse `failed` ("göndermedim"),
  ekran okunamazsa `needs_user` ("doğrulayamadım, istersen kendin gönder"); bekleyen mesaj korunur.
- **Test:** `SendVerification` 9 yeni test (27/27), B3 80/80, muhafız 36/36.
- **Açık:** teslim kanıtlanamaz (cümle bunu söyler); canlı uçtan uca "gönder" denemesi yapılmadı
  (açık sohbete yazmak yan etki olurdu).
### 2026-12-01 — T93: WhatsApp yeteneği model tanımında kanalıyla yazılı

- **Bulgu (DOĞRULANDI):** canlıda "whatsapp tan bitaneme merhaba yaz" iki tur üst üste "WhatsApp
  mesajlaşma desteği henüz entegre edilmedi" cevabını aldı; aynı belirsiz tanım "telegramdan ali'ye
  yaz" cümlesini WhatsApp gönderimine çevirdi (holdout'ta yanlış etki).
- **Düzeltme:** `message.send` amacı WhatsApp'ı tek kanal olarak adlandırır, başka uygulama adını
  reddeder; `contacts.manage` amacı kaydetme ifadelerini taşır; holdout'a canlı cümle eklendi.
- **Ölçülen:** 24 cümlede niyet 18/24 → **21/24**; yanlış etki **1 → 0**; yeni `ho-msg-09` geçti
  (message.send, alıcı=bitaneme, gövde=merhaba); B3 80/80, muhafız 36/36, amaç-parite 7/7.
- **Açık kalan:** `ho-con-01/02` telefon alıntısı doğrulanamıyor (429 ile tükenen tekrarlar),
  `ho-neg-07` ölçüt/veri çelişkisi (salt okuma `mail.read` "etki" sayılıyor); ikisi de bu PR dışı.
### 2026-12-01 — PR #967: masaüstü arayüzü kaynak yayınlama/güncelleme uyumu

- **Bulgu:** Windows CI'da `test_gitignored_outputs_are_never_publishable` üretilecek `desktop/live3d/world-map.js` dosyasının yayın filtresinde açık kaldığını gösterdi. Ayrıca masaüstü CJS/MJS ve GLB/FBX kaynakları eski uzantı filtresinin dışında kalıyordu.
- **Kod adayı:** `modules/publish_policy.py` üretilen haritayı kapsam dışında bırakır; CJS/MJS yalnız masaüstü arayüzünde, GLB/FBX yalnız maskot varlık klasöründe kapsam içidir. `modules/git_publish.py` aynı ortak politikayı kullanır.
- **Kanıt adayı:** `tests/test_update_blockers.py::UpdateBlockerTests.test_desktop_source_and_generated_map_share_publish_policy` gerçek dosya taraması ve kaynak karşılaştırması için eklendi. Önceki CI yol haritası kapısında durdu; yeni SHA için Windows CI ve PC watcher kabulü henüz yok.
- **Açık kalan:** motor entegrasyonu, Electron açılışı, gerçek Windows maskot/ses kabulü ve eski arayüzün kaldırılması bu düzeltmeyle tamamlanmış değildir.

### 2026-12-01 — T92: cp1254 konsol kodlaması turu düşürüyordu

- **Bulgu (DOĞRULANDI, canlı ekran görüntüsü):** 30 Kasım 22:06 turunda arayüzde ham
  `'charmap' codec can't encode character '\U0001f4a4'` hatası göründü ve cevap yarım kaldı.
  Launcher `DEVNULL` ile başlatınca stdout cp1254 oluyor; emoji taşıyan `print()` turu düşürüyordu.
- **Düzeltme:** `modules/console_encoding.py::enable()` stdout/stderr'i UTF-8 + `errors="replace"`
  yapar; `gui.py` ve `main.py` ilk `print`ten önce çağırır.
- **Ölçülen:** `tests/test_console_encoding.py` 6/6 (alt süreç: cp1254 emoji print önce exit 1,
  sonra exit 0 + UTF-8 çıktı); mimari muhafız 36/36; T92 girişi `docs/yol_haritasi_girisler/T92.md`.
- **Dürüst sınır:** Kodlama çökmesi kapandı; aynı turdaki yanlış "WhatsApp entegre edilmedi"
  cümlesi bu dilimin kapsamı dışında (anlama katmanı cümleyi `message.send` olarak sınıflıyor).
- Uçtan uca kabul Windows’ta fiziksel mikrofon/hoparlör, pencere odağı ve global kısayol ile yapılır. Çoklu monitör ve DPI davranışı aynı kabulde kontrol edilir.

### 2026-11-28 — T24: sınıflandırma testi ortam durumuna bağlıydı

- **Bulgu:** `test_ask_image_soft_failure_does_not_leak_raw_provider_text` yalnız "kota" metnini kabul ediyordu; CI runner'ında ollama meşgulken üretilen geçerli "kapasite dolu" özeti testi kırdı (#895 kırmızısı, değişiklikle ilgisiz).
- **Düzeltme:** Test artık iki geçerli yumuşak hata özetini kabul eder; asıl sözleşme (ham sağlayıcı metninin sızmaması) değişmeden korunuyor.
- **Ölçülen:** `tests.test_failure_classification_backoff` 11/11 OK.
### 2026-11-28 — T25 (R1): çok kaynaklı araştırmada numaralı kaynak gösterimi

- **Bulgu:** `format_citation` yalnız testte kullanılıyordu; araştırma cevabı tek satır `Kaynak: <url>` ile bitiyordu, birden çok bağımsız kaynak kullanıldığında hangi cümlenin hangi kaynağa dayandığı görünmüyordu.
- **Değişiklik:** `research_providers.format_citations` eklendi (numaralı liste, en çok 5 kaynak); `task_workers` araştırma dalı bağımsız kaynak sayısı 1'den fazlaysa cevabın sonuna `Kaynaklar:` bloğu ekliyor.
- **Geriye uyum:** Tek kaynakta eski `Kaynak: <url>` biçimi aynen korunur; mevcut kabul testleri değişmedi.
- **Ölçülen:** `tests/test_citation_list.py` 4/4; `test_research_providers` + `test_academic_turkish_sources` ile birlikte 31/31 OK; mimari denetim OK.
- **Dürüst sınır:** Bu dilim yalnız çok kaynaklı turda devreye giriyor; gerçek araştırma turunda canlı ölçüm henüz yapılmadı (R6 kapsamında).
### 2026-11-28 — T26 (R8): telefon açılış hatası artık sessiz değil

- **Bulgu:** `web.py` uygulama açılışında `phone.start()` hatasını yalnız `type(exc).__name__` olarak basıyordu; kullanıcı panelde "telefon kapalı" görüyor, sebebi (Tailscale HTTPS doğrulanmadı) hiç görünmüyordu.
- **Değişiklik:** `modules/phone.py` içine `note_error`/`last_error` eklendi (son hata, 300 karakter); `web.py` hatayı kaydedip tam mesajı basıyor; `web_phone.phone_info` sunucu çalışmıyorken kayıtlı sebebi `last_error` olarak panele veriyor.
- **Ölçülen:** `tests/test_phone_error_visibility.py` 3/3 OK; mimari denetim OK.
- **Dürüst sınır:** Panelin `last_error` alanını gösteren arayüz etiketi henüz eklenmedi (webui ayrı dilim).
### 2026-11-28 — T27 (R2a): dosya araması görev yoluna bağlandı

- **Bulgu:** `file_worker_extensions.search_files` hiçbir üretim çağrısına sahip değildi; `file_task` yalnız `extract_obligations` kabul ettiği için dosya görevinde arama istenemiyordu.
- **Değişiklik:** `task_workers.file_task` artık `operation='search_files'` dalını işliyor (`path`, `query`, `max_files`); eşleşmeler `matches` alanıyla dönüyor, yazma yok.
- **Ölçülen:** `tests/test_file_search_operation.py` 4/4 (eşleşme bulunur, eşleşme yok, boş sorgu reddi, bilinmeyen işlem reddi); mimari denetim OK.
- **Dürüst sınır (wiring):** Beynin dosya işlem sözlüğü (`open/summarize/analyze/locate/list/...`) henüz `search_files`'a eşlenmiyor; bugün bu dal yalnız görev verisi `operation=search_files` taşıdığında çalışır. Eşleme R2b.
### 2026-11-28 — T22: CI'da hızlı yol (yalnız doküman PR'ı tam paketi koşmaz)

- **Sorun:** Doküman-only PR bile 19 dakikalık tam test paketini koşuyordu; bugün üç kez boşa beklendi.
- **Çözüm:** `scripts/ci_change_class.py` değişen dosyaları sınıflar (`docs` / `code`); workflow ağır adımları (pip, derleme, tam doğrulama) yalnız `code` sınıfında çalıştırır. Kapılar (roadmap drift + kanıt kontrolü) her zaman koşar.
- **Güvenli taraf:** Sınıflandırılamayan, boş ya da hatalı durumda sonuç `code` → bugünkü davranış aynen sürer; hızlı yol asla kapı atlamaz.
- **Ölçülen:** `tests/test_ci_change_class.py` 7/7 OK (doküman, kod, test, workflow, kök python, boş liste, markdown olmayan doküman); `--paths docs/a.md` → `false`, `--paths web.py` → `true`; workflow YAML ayrıştırma OK (11 adım).
- **Dürüst sınır:** Hızlı yolun gerçek kazancı ancak bir sonraki doküman-only PR'da ölçülecek; bu PR `.github/` ve `scripts/` değiştirdiği için kendisi tam paketi koşar.
### 2026-11-28 — T21: gateway giriş olayı canonical hook hattına bağlandı

- **Ne:** Üründe "gateway" yalnız bir hook adıydı; canlı bir üretici yoktu. Artık gerçek giriş yolları bağlı: imzalı olay webhook'u (`/event/<owner>/<source>`) ve mesaj girişi.
- **Nasıl:** `modules/webhook_server.py::Handler._gateway_event` yalnız `event`, `source`, `kind` alanlarını yayınlıyor; yük, imza ve sır gönderilmiyor. Olay sahibiyle (`owner=`) teslim ediliyor.
- **Canlı kabul:** Gerçek sunucu 9899'da açıldı, `kabultest21` için imzalı olay gönderildi → **HTTP 200**, hook tam **1 kez** düştü: `{"event": "inbound", "source": "github", "kind": "push"}`, `owner: kabultest21`. Geçici kullanıcı klasörü silindi.
- **Ölçülen:** `tests/test_gateway_hook.py` 3/3 OK, `test_observer_hooks` 4/4 OK, mimari denetim OK.
- **Bağımsız inceleme (alt ajan) bulguları uygulandı:** (1) mesaj yolunda olay artık yalnız gerçekten saklanan yükte yayınlanıyor (tekrar gelen yük olay üretmiyor), (2) test yardımcıyı değil **gerçek sunucuyu** ölçüyor (port 0, imzalı istek → tam 1 olay), (3) totolojik gözlemci testi kaldırıldı.
- **Kalan dürüst boşluk:** mesaj yolunun "tekrar gelen yük olay üretmez" koruması için otomatik test yok (elle/inceleme ile doğrulandı); backlog'a yazıldı.
- **Faz 2 durumu:** bu PR durum satırını ✅'ye çekiyor; kanıt satırı yerel denetleyiciden geçti.
### 2026-11-28 — T20: hook çift teslim hatası düzeltildi; T19'daki "araç emit'i yok" ölçümü yanlıştı

- **Düzeltme (önce dürüstlük):** T19'da "üretimde `tool` emit'i yok" yazmıştım; ölçüm hatasıydı. Aramayı `hooks.emit` üzerinden yapmıştım, üretim ise `hooks.observe` kullanıyor. Araç olayı `task_worker_adapter` içinde `phase: start/end` olarak zaten yayınlanıyor.
- **Gerçek hata:** `hooks.emit` sahipsiz olayda global gözlemci listesini **iki kez** ekliyordu; her global gözlemci aynı olayı iki kez alıyordu. Düzeltildi.
- **Ölçülen:** `tests/test_observer_hooks.py` 4/4 OK (ikisi yeni regresyon testi), `test_phase2_wiring` 25/25 OK, mimari denetim OK.
- **Gateway gerçeği:** Üründe "gateway" kavramı yok; tek geçtiği yer `HOOK_NAMES`. Uydurma emit eklenmedi; yol haritasındaki gateway maddesi ürün karşılığı olmadığı için açık kalıyor.
- **Ne:** Faz 2'nin "kapanış kabulü bekliyor" maddeleri gerçek PC'de ölçüldü.
- **Ölçülen (brifing):** Uygulama iki kez açıldı. İlk açılışta `main_planner._daily_briefing` **1 kez** çağrıldı, metin üretildi (model çağrısı 2,2 sn), `last_brief=2026-11-28` yazıldı. Aynı gün ikinci açılışta **0 kez** çağrıldı ve `last_brief` değişmedi — koruma (`_BRIEF_LOCK` + `last_brief`) çalışıyor.
- **Ölçülen (hook):** Aynı açılışta gerçek bir sohbet turu (`/api/send`, `{"ok": true}`) atıldı ve canonical `modules/hooks.py` hattı **3 model olayı** teslim etti (`hook:model:{call, provider, ok, seconds}`). `gateway_hooks.py` dosyası yok; tek registry `hooks.py`.
- **Bulunan boşluk:** `HOOK_NAMES` içinde `tool` ve `gateway` var ama üretimde bunları yayan tek bir çağrı yok (`hooks.observe` çağrıları: session, model, approval, sub_agent, kanban, agent). Yani "hook sistemi araç ve gateway observation'ı kapsar" maddesi **henüz doğru değil**.
- **Sonuç:** F-011 brifing maddesi kapandı; hook ve gateway maddeleri 🔄 kalıyor, kalan iş tek satırla yazıldı.
### 2026-11-28 — T18: uyandırma modelleri kullanıcı klasörüne indi (Faz 1 arızası)

- **Ne:** Canlı PC'de her açılışta `[Uyarı] İnternetsiz uyandırma çalışmıyor` görünüyordu: `hey_jarvis` ONNX modeli okunamıyordu (`PermissionError: [WinError 5]` → `NO_SUCHFILE`). Jarvis sessizce Google yöntemine düşüyordu.
- **Kök neden:** `wakeword_models.ensure_models` modelleri `openwakeword` paketinin klasörüne indiriyordu; bu makinede paket `C:\Program Files\Python313\...` altında ve kullanıcı oraya yazamıyor.
- **Yapılan:** İndirme hedefi `~/.jarvis/wake_models` oldu; `wakeword._load` bu yolları `Model(wakeword_models=[...], melspec_model_path=..., embedding_model_path=...)` ile açıkça veriyor. İndirme/doğrulama test için enjekte edilebilir.
- **Ölçülen:** `tests/test_wakeword_models.py` 5/5 OK, `test_*wake*.py` 23/23 OK. Gerçek indirme 4,6 sn (3 dosya), model yükleme 0,1 sn, sessiz karede 10 tahmin 0,03 sn (skorlar ~0,0000). `wakeword.ready()` artık `ready`, uygulama açılışında uyarı satırı yok.
- **Dürüst sınır:** Mikrofonla gerçek "Hey Jarvis" tetiklemesi bu kabulde tekrar edilmedi; model yükleme ve tahmin yolu ölçüldü, önceki oturumdaki mikrofon testleri değişmedi.
### 2026-11-28 — T17: finans alarmı bildirim başlığı ayrıldı (Faz 3, 3-D)

- **Ne:** Faz 3'ün kalan tek maddesi, finans alarmının telefonda ayrı başlıkla gitmesiydi. Başlık kodu `watcher.loop` içinde gömülü bir closure'daydı: test edilemiyor, canlı kabulü yapılamıyordu.
- **Yapılan:** `watcher.emitters(runtime, owner, topic)` ayrıldı — aynı gövde, iki başlık: `Jarvis klasör izleme` ve `Jarvis finans alarmı`. `notify.SERVER` artık `JARVIS_NTFY_SERVER` ile değiştirilebiliyor (varsayılan `https://ntfy.sh`); böylece kabul, telefona dokunmadan yerel alıcıya karşı yapılabiliyor.
- **Ölçülen:** `tests/test_finance_notification_title.py` 6/6 OK. Gerçek kabul: gerçek `finance_alert_tick.tick` + gerçek `watcher.emitters` + gerçek `notify.send` → yerel HTTP alıcısına ulaşan gövde: `BASLIK: Jarvis finans alarmı · MESAJ: USDTRY 40,00 TL'nin üstüne çıktı; güncel fiyat 41,20 TL.`; sohbet olayı da düştü (`assistant`, kaynak `izleme`).
- **Dürüst sınır:** Fiyat bacak canlı kaynaktan alınamadı (sağlayıcı zaman aşımı), kabulde fiyat enjekte edildi; telefondaki gerçek bildirim, kullanıcı ntfy konusunu açmadığı için denenmedi.
### 2026-11-28 — T16: durum satırı (Faz 1 arayüz parçası)

- **Ne:** Ekran yalnız "Hazır / Düşünüyor" diyordu; hangi sağlayıcı/model, bugün kaç tur döndüğü ve telefon erişiminin açık olup olmadığı görünmüyordu. Faz 1 kapanışı ekranın gerçek bağlantı sonucunu ve yanıt veren modeli göstermesini istiyor.
- **Yapılan:** Yeni `modules/status_line.py` (saf `build`, 30 sn önbellekli `today`, hataya dayanıklı `for_snapshot`) + `web.snapshot()` içine `status_line` alanı + üst çubukta (`#statusline`) tek satır. Biçim: `Otomatik · gemini-3.5-flash-lite · bugün 1 tur · telefon kapalı`.
- **Ölçülen:** 8 birim testi OK; mimari denetim OK; canlı gerçek PC kabulü — arayüzden bir mesaj gönderildi, tur ölçümü `ms=3472, src=yazı, r=ok` olarak yazıldı ve üst çubuk "bugün 1 tur" gösterdi.
- **Dürüst sınır:** Satır **etkin** sağlayıcı/modeli gösterir; yedek modele düşülen turda yanıtı veren modeli göstermez (router izi ayrı ekranda). Tur sayacı yalnız bu makinede ve uygulama açıkken işler; iptal edilen turlar sayılmaz.
### 2026-11-28 — T15: yedek kapsamı — kanıt defterleri dışarıda

- **Ne:** Gerçek makinede ilk yedek **87.660 dosya / 26,9 MB** tuttu; %99'u `file-effect-claims` kanıt defteriydi. Yedek hem yavaştı hem de yanlış şeyi koruyordu.
- **Yapılan:** `file-effect-claims`, `browser-session-claims`, `interactive-claims`, `sandbox` kapsam dışına alındı; kullanıcı verisi (users, goals, router, permission_audit, kb, uploads, kök JSON'lar) aynı kaldı. Test kapsam dışı klasörü kilitliyor.
- **Ölçülen:** 87.660 dosya / 26,9 MB → **186 dosya / 0,6 MB**; süre ~20 sn → **< 1 sn**. `tests.test_checkpoint` 8 OK, Architecture Guard OK.
- **Dürüst sınır:** Kanıt defterleri yedekte değil; geri dönüşten sonra "hangi dosyaya dokunuldu" kaydı yedekten gelmez.
### 2026-11-28 — T14: geri dönüş noktası (veri yedeği + kuru prova ile geri alma)

- **Ne:** Jarvis'in verisi (kullanıcılar, notlar, ayarlar, hedefler, bilgi tabanı) bozulduğunda geri dönülecek bir nokta yoktu; git yalnız kodu koruyordu.
- **Yapılan:** `modules/checkpoint.py`: `~/.jarvis` verisini tek zip'e alır (tarayıcı profili ve modeller bilerek dışarıda). `restore()` canlı veriye dokunmadan ayrı klasöre açar; `--uygula` ile üzerine yazar. Açılışta `maybe_daily()` günde bir yedek alır (arka plan, en yeni 5 yedek). Komut satırı: `python -X utf8 -m modules.checkpoint`.
- **Ölçülen:** `tests.test_checkpoint` **8 OK**; gerçek makine smoke'unda 1 dosyalık yedek 350 bayt, commit bilgisi manifestte. Canlı veride 543 MB tarayıcı profili ve 464 MB model yedeğe **girmiyor**. Architecture Guard OK.
- **Dürüst sınır:** Yedek yalnız açılışta denenir (Jarvis kapalıyken alınmaz). Geri yüklemenin ekranda düğmesi yok; şimdilik komut satırı. Kod geri alma git'te ve güncelleme yedeğinde.### 2026-11-28 — T13: tur ölçümü (süre + sonuç, metin yok)

- **Ne:** "Jarvis ne kadar sürdü, kaç tur, kaçı hata" sorusunun yazılı cevabı yoktu; süreler yalnız dağınık `runtime.log.info` satırlarında duruyordu. Artık her tur kayıtlı: isteğin alındığı an ile yanıtın yazıldığı an arasındaki süre, kaynak (yazı/ses/fotoğraf) ve sonuç.
- **Yapılan:** `modules/turn_metrics.py` (kullanıcıya özel `~/.jarvis/tur/<kullanıcı>.jsonl`, 2 MB'ta arşiv, 14 gün saklama, ölçüm hatası turu etkilemez, **mesaj metni yazılmaz**). Bağlantı: `modules/engine_output.py` içindeki tek olay noktası (`user` → başlat, `assistant` → bitir) ve `modules/command_manager.py` admin zinciri. `bugün kaç tur` / `tur ölçümü` komutu modele gitmeden özet verir.
- **Ölçülen:** `tests.test_turn_metrics` **9 OK** (süre, tekrar başlatma, bozuk satır, gün ayrımı, rotasyon, komut). Gerçek makine smoke'u (geçici veri klasörü): 300 ms'lik tur "1 tur, ortalama 300 ms, 1 cevap" olarak özetlendi. Architecture Guard OK; kardeş ölçüm testleri (`tests.test_baseline`) ve ön kapı yetki testleri **93 OK**.
- **Dürüst sınır:** Süre **sesin duyulduğu an değil**, yanıtın yazıldığı andır; ses gecikmesi `voice_runtime`'ın `speech_pace` satırında kalıyor. İptal/hata sonucu şu an yalnız `finish(outcome=...)` çağrısıyla yazılır; tur döngüsündeki iptal dalı henüz bu çağrıyı yapmıyor, yani iptaller bir süre "cevap" görünebilir. Onay sayısı ve sahne bazlı kırılım bu PR'da yok.

### 2026-11-28 — T12: kapsam filtresi — beş kullanıcı senaryosu + PR şablonu

- **Ne:** İş seçimi kişisel tercihe kalınca kapsam dağılıyordu. O tarihte PR kapsamı beş senaryoyla sınırlandı; bu sınırlama 6 Aralık kararıyla kaldırıldı.
- **Yapılan:** `docs/Kullanici_Senaryolari.md` (S1 sabah brifingi, S2 yazışma, S3 dosya, S4 araştırma, S5 bilgisayarda iş; her biri için ölçülebilir kabul ve dürüst bugünkü durum) ve `.github/PULL_REQUEST_TEMPLATE.md` (kategori, senaryo, zorunlu ölçüm tablosu, doğrulama, risk/geri alma, roadmap satırı). Eski yüzde kontenjanları artık geçerli değildir.
- **Ölçülen:** Belge PR'ı; çalışma zamanı ölçümü yok. Şablon 6 zorunlu bölüm ve 5 onay kutusu içeriyor; senaryo belgesi 5 senaryo + 6 satırlık dürüst durum tablosu.
- **Dürüst sınır:** Kategori kuralını CI zorlamıyor; denetim PR incelemesinde yapılıyor. Belgenin söylediği "bugünkü durum" yol haritası kayıtlarına dayanıyor, her senaryo gerçek PC'de yeniden ölçülmedi.

### 2026-11-28 — T11: ses geri geldi (Piper ses paketi kurulum listesinde yoktu)

- **Ne:** Kullanıcının gerçek turunda (`00:14:56`) yanıt yazıldı ama ses hiç çıkmadı: `OfflineVoiceUnavailable`. Kök neden: `piper-tts` **ne `requirements.lock.txt` içinde ne de kurulu ortamda** vardı; süreç içi Piper yolu `ImportError` ile sessizce düşüyor, CLI yolu da (`piper` komutu) bulunamıyordu. Ayrıca kabul ön kontrolü (`voice_acceptance.preflight`) yalnızca `shutil.which("piper")` baktığı için paket kurulu olsa bile sesi "kurulu değil" sayıyordu.
- **Yapılan:** `piper_available()` tek kaynak: süreç içi `piper` paketi ya da CLI; sentez yolu ve kabul ön kontrolü aynı işlevi kullanıyor. Kusurlu mesaj yerine ne yapılacağını söyleyen mesaj (`pip install piper-tts`). `requirements.lock.txt`'e `piper-tts==1.8.0` ve `pathvalidate==3.3.1` eklendi; yeni kurulumlar aynı sessizliğe düşmüyor.
- **Ölçülen (kurulum ortamı, gerçek model `tr_TR-fahrettin-medium.onnx`):** modeli yükleme 2354 ms (bir kez), cümle sentezi 134 / 142 / 157 ms (20–27 karakter, kararlı hâl), 44 karakterlik cümle 319 958 bayt WAV üretti. `piper_available()` = True, kabul ön kontrolü **geçti**. Odaklı süit: `tests.test_voice_offline` **10 OK** (yeni: paket/CLI ayrımı) ve kabul/tanılama testleri **17 OK** (kabul ön kontrolü artık `piper_available()` üzerinden sınanıyor).
- **Dürüst sınır:** Hoparlörden duyulduğu otomatik doğrulanamaz; sesin gerçekten çıktığı kullanıcının bir sonraki turunda `speech_pace ... status=` satırıyla teyit edilecek. Groq ücretsiz katmanı 8 000 token/dk olduğu için ağır semantik kabul koşusu 429 alıyor; tek gerçek çağrı (gpt-oss-120b, 200 yanıt, ~1,1 sn) geçti.
### 2026-11-27 — T10: maskot açılışta selamlıyor (2,4 sn), sonra canlı duruma dönüyor)

- **Ne:** Masaüstü maskotu açılırken artık bir kez `greeting` (selamlama) klibini gösteriyor: `greeting_state()` saf yardımcısı eklendi, `GREETING_SECS = 2.4`, `open()` ve `_tick_state()` aynı yardımcıyı kullanıyor. Selamlama yalnız **boştayken** devreye girer; uygulama konuşma sırasında açılırsa doğrudan gerçek durum (dinleme/düşünme/çalışma) gösterilir.
- **Ölçülen:** Canlı pencere denemesi (ana iş parçacığında Tk kökü varken): t=1,0 sn → durum `greeting`, 36 fotoğraf (selamlama klibi); t=3,5 sn → durum `idle`, 45 fotoğraf (boşta). Odaklı maskot testleri **35 OK** (yeni: `greeting_state` süre/boşta/konuşma kuralları).
- **Dürüst sınır:** Selamlama süresi sabit 2,4 sn; selamlama klibi tek tur oynar (döngü yok). Ekran görüntüsüyle kare kare doğrulanmadı, ölçüm pencere durumundan yapıldı. DPI %125'te pencere mantıksal 160×206, ekranda 200×258 çiziliyor.
### 2026-11-27 — T9: maskot penceresi görünür oldu (Tk fotoğrafı yanlış yorumlayıcıdaydı)

- **Ne:** `_photo()` içinde `ImageTk.PhotoImage(...)` **master verilmeden** kuruluyordu. Uygulamanın ana iş parçacığında Tk kökü olduğu için varsayılan kök ana yorumlayıcıya gidiyor, maskot iş parçacığındaki pencere Win32 tarafında `WS_VISIBLE` almıyordu (`IsWindowVisible=0`). Fotoğraf artık `master=self.window` ile maskotun kendi yorumlayıcısına bağlanıyor.
- **Ölçülen:** Aynı süreçte ana iş parçacığında Tk kökü varken canlı deneme: düzeltme öncesi pencere 160×206 ama `win32_visible=0`; düzeltme sonrası `win32_visible=1` ve masaüstünde görünüyor. Uygulamanın kendisinde (`gui.py` → `web.main` → `_start_mascot`) yeniden başlatmada pencere görünür hâle geldi; ekran görüntüsü `docs/evidence/t9_maskot_masaustu.png`. Odaklı maskot testleri **37 OK** (T8'deki iki regresyon testi dâhil).
- **Dürüst sınır:** Bu hata yalnız canlı masaüstünde görüldü; birim testleri Tk yorumlayıcı sahipliğini ölçemiyor. Boşta animasyonun kare hızı ekran görüntüsüyle tek tek doğrulanmadı; DPI %125/%150, tıklama geçişi ve çoklu monitör hâlâ canlı ölçülmedi.
### 2026-11-27 — T8: masaüstü maskotu ilk kez gerçekten göründü (kare arama hatası)

- **Ne:** `modules/mascot_window.py` içinde `preload()` kareleri **durum adıyla** (`idle`, `listening`, …) anahtarlıyor, `_show_clip()` ise **klip adıyla** (`bosta`, `dinleme`, …) arıyordu. Arama her durumda boş dönüyor, pencere `withdraw()` ile gizleniyordu: T5'ten beri masaüstü maskotu hiç görünmedi (T5 elle kabulü yapılmadığı için yakalanmamıştı). Kare seçimi tek yardımcıya alındı: `state_key()` + `frames_for()`; `_tick_frame` de aynı anahtarı kullanıyor.
- **Ölçülen:** Düzeltmeden önce canlı denemede pencere `withdraw` durumunda kalıyordu (`IsWindowVisible=0`, fotoğraf sayısı 0). Düzeltmeden sonra 160×206 pencere masaüstünde göründü; kanıt `docs/evidence/t9_maskot_masaustu.png` (ekran görüntüsünden kırpılmış, 2×). Odaklı maskot testleri **37 OK** (yeni: her durumun kareleri `preload()` sözlüğünde bulunuyor + `_show_clip` doğru durumun fotoğraflarını kuruyor).
- **Dürüst sınır:** Hata yalnız Windows masaüstünde canlı denemeyle ortaya çıktı; birim testleri pencere açmadığı için T5/T6 boyunca görünmedi. 30 fps, DPI %125/%150, tıklama geçişi ve çoklu monitör hâlâ canlı ölçülmedi; bu kayıt yalnız "pencere görünüyor" kanıtıdır.
### 2026-11-27 — T7: maskot beyaz/siyah modelden, gerçek boşta hareketiyle (6 klip)

- **Ne:** `webui/mascot/*.webp` altı klip yeni rigli modelden (`base_basic_pbr.glb`, 6.441 tepe, 52 kemik, beyaz kapüşon + siyah pantolon/ayakkabı) Blender 4.2.3 EEVEE ile 480×618 render, ortak kırpma kutusu ve 160×206 premultiplied indirmeyle üretildi. `bosta` artık prosedürel değil: modelin kendi `human_000041` hareketinden 112 kareden 45 kareye yeniden örneklenmiş gerçek boşta duruşu (dikiş farkı 0,0039). `dinleme`/`dusunme`/`mutlu`/`selamlama` yeni rigin eksenlerine göre yeniden pozlandı (yeni rigde omuz `Y +62°` kolu **kaldırıyor**; eski T6 fonksiyonları kolları gövdenin arkasına sokuyordu). Yeni `calisma` klibi eklendi: `working` durumu artık `dusunme` yerine `calisma` gösteriyor (`modules/mascot_window.py` + `webui/mascot.js` + `tests/test_mascot_window.py`). 160 px'de beyaz kapüşon açık zeminde kaybolmasın diye kareye 1 px koyu kontur (`#1E2126`, %50) eklendi; kırpma tüm kliplerde ortak, ayakların altında 2 px pay var.
- **Ölçülen:** 6 klip 160×206, **45/28/28/36/36/36 kare** (dinleme/dusunme 30 kare pozlandı; ikişer kare birebir aynı olduğu için WebP'te birleşti), boyutlar **275,5 / 100,7 / 145,9 / 153,6 / 256,6 / 170,3 KB**, toplam **1.102,5 KB** + `bosta_still.png` **24,3 KB** = **1.127 KB** (T6: 1.459 KB). Sınırlar (klip ≤ 380 KB, toplam ≤ 1.800 KB) sağlanıyor; odaklı maskot testleri **35 OK**; tam `python -X utf8 -m modules.validation` sonucu PR log'unda. Kanıt: `docs/evidence/t8_maskot_klipleri.png`.
- **Dürüst sınır:** Mixamo (`Waving`, `Texting While Standing`) iskelete aktarıldı ama kol boyu kısa olduğu için eller yüze/çeneye düşüyor; bu yüzden `selamlama` ve `calisma` yine elle pozlandı, Mixamo yalnız referans olarak kullanıldı. Kapüşon içindeki hayalet gölge `texture_diffuse`'a gömülü doku lekesi (geometri değil), 160 px'de görünmüyor. Eller 160 px'de ~12 px; parmak ayrımı okunmuyor. Konuşma/uyku klibi hâlâ yok (konuşma → `mutlu`). 240×309 sürüm bellek testi (60 MB) nedeniyle kullanılmıyor.
### 2026-11-27 — T6: maskot klipleri 3B modelden yeniden üretildi

- **Ne:** `webui/mascot/*.webp` beş klip, rigli `base_basic_pbr.glb` dokusundan (9.520 üçgen, 52 kemik) Blender 4.2.3 EEVEE ile 640×824 render edilip premultiplied indirmeyle 160×206'ya üretildi. Modelde hazır animasyon **yok** (GLB ve FBX içinde `actions: []`), bu yüzden pozlar prosedürel: omuz `Y ±62°`, dirsek `X +14°`, bilek `spin ±80°`, parmak `curl 26°`. Durumlar: `bosta` (nefes + baş salınımı), `dinleme` (baş eğme), `dusunme` (sağ el çeneye), `mutlu` (zıplama + baş sallama), `selamlama` (sağ el yukarı, el sallama). Oynatma hızı kare sayısıyla ayarlandı (masaüstü pencere sabit 30 fps; tarayıcı WebP süresini izler).
- **Ölçülen:** 5 klip 160×206, **45/35/35/45/45 kare**, boyutlar **372,4 / 166,7 / 236,7 / 372,9 / 281,8 KB**, toplam **1.430 KB** + `bosta_still.png` **28,9 KB** = **1.459 KB** (önceki 1.599 KB). `tests/test_core_mascot.py` sınırları (klip ≤ 380 KB, toplam ≤ 1.800 KB) sağlanıyor; maskot testleri **35 OK**; tam `python -X utf8 -m modules.validation` **exit 0**. Kanıt: `docs/evidence/t6_maskot_klipleri.png`.
- **Dürüst sınır:** Kollar T-pozunda modellendiği için indirilince üst kol kumaşı ceketin içine giriyor (mesh sorunu; ağırlık yumuşatma denendi, tek başına çözmüyor). Eller 160 px'de ~12 px olduğu için parmak ayrımı okunmuyor. 240×309 sürüm hazır ama `test_preload_memory_stays_under_the_desktop_budget` (60 MB) nedeniyle 160×206'da kalındı; DPI %125'te pencere 200×258 olduğu için ölçekleme hafif yumuşak. Hareket yakalama yok, tüm pozlar prosedürel; `konuşma`/`uyku` klibi hâlâ yok (konuşma → `mutlu`).
### 2026-11-27 — T5: masaüstü maskot penceresi (varsayılan kapalı)

- **Ne:** `modules/mascot_window.py` ayrı bir Tk `Toplevel` açar: `overrideredirect`, her zaman üstte, `-transparentcolor` ile şeffaf. Kare anahtarlama `key_flat` ile: `alpha==0` → KEY, `alpha>0` → kaynak RGB aynen (`alpha_composite` siyah kontur üretiyordu). `WS_EX_TRANSPARENT` varsayılan **kapalı**; yalnız `mascot_click_through` ayarı açıkken ve boşta tıklama alta geçer; kapalıyken sürükleme/menü her durumda çalışır. Durum tek kaynaktan (`web.hub.state` + `engine.flags`) okunur; mevcut `webui/mascot.js` maskotu değişmedi. `mascot_window` ayarı **varsayılan kapalı**; `web.main` → `_start_mascot()` ile, yeniden başlatmada açılır. Konum/boyut `settings.json`'da saklanır ve monitör çalışma alanına kelepçelenir.
- **Ölçülen (pencere açmadan):** `tests/test_mascot_window.py` **26 test OK** + `tests/test_nxapi_mascot_settings.py` **3 test OK**; odaklı koşu **33 OK**; bellek **45,26 MB** (25,15 MB ham kare + 20,12 MB Tk fotoğrafları) ≤ 60 MB; kare 0'da **2.818 yarı saydam kenar** pikseli, ortalama luma 94,6 → eski 44,8; yeni `key_flat` kaynak RGB'yi korur. Tam `python -X utf8 -m modules.validation` **exit 0** ("Tüm test grupları başarılı.") — düzeltme sonrası ayrıca koşuldu.
- **Dürüst sınır:** Pencere bu PR'da canlı açılmadı; boşta CPU ≤ %2, gerçek iki-pencere tıklama testi, sürükleme, ikinci monitör ve DPI davranışı **ölçülmedi**. Kare karşılaştırma görseli `docs/evidence/t5_key_flat_compare.png`; monitörler arası DPI açılışta bir kez okunur; gizle yalnız oturum içindir.
- **Tanım:** T4–T7 tanımı ayrı PR **#874**'tedir; çakışma olmaması için bu kayıt yalnız uygulama durumudur.
# Karar 3 — tek JARVIS kişiliği: sunumun tek sahibi — 18 Kasım 2026

**Karar:** Hamdi'nin "tek kişilik" kararı kodda tek sahipliğe bağlandı: kimlik, dokuz sunum tercihi, teslim kanalı (yazı/web/scheduler, ekran, ses/telefon, bildirim) ve anlatım biçimi (düz Unicode / LaTeX) tek yerden, `persona.prompt` + `persona_contract` sözcük listesinden üretilir. Yüzeyler yalnız kendi içerik sözleşmesini yazar; hiçbir modül sahibin cümlesini yeniden yazmaz. Persona model, Router, yeni store veya yetki sahibi değildir; sunum tercihi hedef/alıcı/izin/onay/gizlilik/risk/tamamlanma yetkisi vermez.

**Değişiklik:** `Profile.system_prompt(query, *, channel, notation)` tek kapı oldu; `engine_tools` kendi "sesle soruldu" bloğunu bıraktı ve gerçek komut kanalını (`_cur_source`) geçirir — telefon ve görme yanıtları artık ses sınıfının cümlesini görür. `photo_sys`, günlük brifing, `worktrack._SYS` ve `study._system` kimlik/format/cümle-bütçesi metinlerini; `result_presentation` kendi verbosity tuple ve 400/1200/6000 sayılarını; `codegen` kendi LaTeX cümlesini yitirdi (hepsi sahibinden gelir). Tercih artık ham `key=value` dökümü değil, modele giden cümle olarak görünür. Planlama/JSON zarfları ile çeviri/öğretmen rolleri yetenek sözleşmesi olarak kasıtlı kapsam dışıdır.

**Kanıt:** `tests/test_karar3_single_persona.py` (38 test; OWNED statik taramasıyla "hiçbir `modules/*.py` sahibin cümlesini yeniden yazmıyor", kanal × üslup × kapsam matrisi, fail-closed kanal/notation, preview bütçesinin sözleşme tablosundan gelmesi) + `test_brain_09_persona.py` (21) + bağlanan `test_study_recent_exams`, `test_brain_10_results`, `test_f011_daily_briefing_completion`, `test_worktrack_brief_line`, `test_study_final_and_github_pull`, `test_learning_install`, `test_brain_pr10c_final_cutover`, `test_brain_photo_core_cutover` (bu sekizli ile birlikte 165 test OK) + tam `modules.validation`. **Tek başına "bitti" değildir:** gerçek PC'de sesli sohbet, telefon ve günlük brifing gecesi ile exact-SHA Windows CI ve aynı SHA PC watcher ayrıca beklenir. Ayrıntı: `docs/architecture/JARVIS_KARAR3_SINGLE_PERSONA_2026-11-18.md`; alan notu `docs/agents/persona.md`.

# Canonical Aşama C — tek yürütücü Scheduler, tek onay Core kartı (Karar 2, C) — 18 Kasım 2026

**Karar:** Hamdi'nin Karar 2 Seçenek 1 (A → B → C) sıra tamamlanır: fiziksel masaüstü ve etkileşimli tarayıcı planlarının **eski yürütme yolları kaldırılır**; Scheduler tek yürütücü, kullanıcının Core onay kartı (`hedef onayla <job> <control>`) tek effect onayıdır. Motorlar (`desktop_agent`/`desktop_uia`, `browser_agent`) gerçek operasyonun sahibi olarak kalır; ikinci motor/ikinci onay sahibi yoktur. 18 Kasım gece talimatı ("artık göç edecek kod bırakma … omurgada yapılacak iş bırakma") bu aşamayı PC gecesi kapılarından bağımsız kıldı; fiziksel kabul ayrıca ölçülür.

**Değişiklik:** Yeni `canonical_desktop_frontdoor` `PC görev …` cümlesini motordan önce tek köklü typed `desktop` hedefine çevirir (dilbilgisi motorla paylaşılır: `desktop_agent.parse_task`); RID/owner kimliği yoksa `PermissionError`, Scheduler pasifse görev başlatılmaz, telefon/aktif olmayan cihaz motorun sahiplik reddine kalır. `goal_tools` desktop dalındaki sync-lane `approval`/`resume_id`/`answer` sürdürmesi silindi — dal yalnız `_canonical_desktop_resume` (bağlı tur), `_canonical_scheduler_offer` (taze başlangıç) veya `NotStarted` bilir; `desktop` `goal_tools.LOCAL`'den çıktı, kanıt kabulü `LOCAL_EVIDENCE` ile ölçülür ve `desktop_ids`/`_record` desktop retry-safe dalı kaldırıldı. `desktop_agent` her göreve `origin` damgası yazar; `scheduler` kaynaklı kayıtta `PC onayla`/`PC görevi devam`/`PC görevi cevap:`/`answer_typed` reddedilir ve kullanıcı hedefin Core kartına yönlendirilir (okuma ve `PC görevi iptal` durur). Tarayıcıda `task_agents.resume`/`_resume` ve `browser_agent.handle` silindi; `tarayıcı görevi …` artık tek köklü `mode:"interactive"` canonical hedeftir, `tarayıcı onayla` yalnız yönlendirme yanıtı verir, `tarayıcı iptal` (etkisiz planı atma) tek valf olarak kalır; `browser_task` ve `task_tools.CATALOG['browser']` modu zorunlu tutar. `task_agents._execute` `desktop` ve `readonly` dışı browser adımını admission'da reddeder; `team_control_service` legacy onayı yalnız `publish`'e iner; `canonical_goal_flow._DIRECT_ADMISSION` video/pc/browser typed köklerini tek kapı listesinde toplar; `team_center.SCHEDULER_ONLY_TOOLS` desktop'u uzman dizininde kapsam etiketiyle tutar. Salt-okunur `readonly` lane, `application`/`system` adapterları, yayın onayı ve exact State/Fast/UI yolları değişmedi.

**Kanıt:** `tests/test_canonical_stage_c_single_executor.py` (22 test) + güncellenmiş stage A/B, `test_task_agents`, `test_task_agents_surface`, `test_task_tools`, `test_goal_executor`, `test_durable_work_regressions`; odaklı koşu 308 test OK, tam `modules.validation` PR log'unda. Bu PR'da bulunan gerçek regresyon: desktop `LOCAL`'den çıkınca `team_center.capabilities()` masaüstünü düşürüp `specialist_orchestrator.members()` zincirini kırıyordu. **Aşama C tek başına "bitti" değildir:** fiziksel Windows masaüstü + tarayıcı gecesi (Hamdi'nin PC'si), exact-SHA Windows CI ve aynı SHA PC watcher "passed" ayrıca beklenir; motor `question` turunun canonical cevap kanalı ve `--desktop` kabul harness'ının kart üzerinden geçirilmesi Aşama D maddeleridir (`docs/BEKLEYEN_ISLER.md`). Ayrıntı: `docs/architecture/CANONICAL_STAGE_C_SINGLE_EXECUTOR_PLAN_2026-11-18.md`; alan notları `docs/agents/pc-masaustu.md` ve `docs/agents/gorev-cekirdegi.md`.

# Canonical masaüstü Aşama A — interaktif PC görevi Scheduler'da (Karar 2, A) — 17 Kasım 2026

**Karar:** Hamdi'nin onayladığı Karar 2 Seçenek 1 (A → B → C) gereği interaktif masaüstü görevi canonical Core+Scheduler yaşam döngüsüne bağlanır; gerçek fiziksel operasyon mevcut `desktop_agent` motorunda adaptör olarak kalır, ikinci motor yazılmaz, `PC görevi` açık protokolü ve sync lane bu aşamada değişmez.

**Değişiklik:** Yeni `task.desktop` yeteneği (physical/physical_effect/ask_required/conditional/required) plan gate, lane, dispatch, lease (`pc_desktop`), WorkerResult ve projection zincirine alındı; ilk tur ve her motor duraklaması (approval/consent/pending_effect) BRAIN-08 deseninde Core onay kartı ister, onay `hedef onayla` ile tüketilmeden fiziksel eylem başlamaz; question/paused blocked yükselir; belirsiz/çökmüş tur asla otomatik tekrarlanmaz (intent replay yasağı ve `started_unknown` fence'i korunur); done turu doğrulanmış history + `desktop_uia` receipt + succeeded journal ister. Tazeleme (yayın erişimi): `desktop` artık `canonical_goal_flow._EFFECTS` içindedir ve yalnız bağımsız kök görev olarak yayınlanır; `CANONICAL_EFFECT_NOTE` ekini üç canonical planlayıcı (ön plan "hedef …", arka plan ilk plan, revizyon) görür, eski `_SYSTEM` ajan listesi desktop'suz kalır. Ayrıntı: `docs/architecture/CANONICAL_DESKTOP_STAGE_A_PLAN_2026-11-17.md`.

**Kanıt:** `tests/test_canonical_desktop_stage_a.py` (28 test) + komşu canonical süitler yeşil (phase4b 13 + planning-handoff 14 + steering/guard 62 OK); exact-SHA CI + PC watcher ve ayrıca gerçek PC'de fiziksel Windows kabulü beklenir. Sync yürütme dalı ancak Aşama C parite kanıtından sonra kalkacaktı; Aşama C 18 Kasım'da bu dalı kaldırdı (en üstteki Aşama C kaydı). Bu kayıt tek başına "bitti" değildir.

# Canonical tarayıcı Aşama B — interaktif browser Scheduler'da (Karar 2, B) — 17 Kasım 2026

**Karar:** Karar 2 Seçenek 1 (A → B → C) B aşaması: `browser` kök görevi typed `mode:"interactive"` ile canonical Core+Scheduler yaşam döngüsüne bağlanır. Gerçek Playwright operasyonu mevcut `browser_agent` motorunda kalır (motor bu pakette satır satır değişmez); ikinci motor/ikinci onay sahibi yoktur; eski ön plan `tarayıcı …` komut yolu ve salt-okunur lane o aşamada duruyordu (ön plan yolu Aşama C'de kalktı, `readonly` lane sürer).

**Değişiklik:** Mod sözleşmesi `task_tools`/`goal_plan_gate`/`canonical_goal_flow` üzerinden yalnız `readonly`/`interactive` açık modu ve bağımsız kök görevi kabul eder; `CANONICAL_EFFECT_NOTE` interaktif tarayıcı paragrafıyla üç canonical planlayıcıda da görünür (gerçek "hedef …" akışı üretebilir). Akış iki karttır: BRAIN-08 prepare kartı (worker hiç çağrılmaz) → motor hassas işlemde `pending.json` ile durur, dispatch token'ı `_canonical_browser_token`'a bağlar ve foreground "tarayıcı onayla <token>" cümlesini düşüren taze somut-plan kartını yazar → tüketilince yalnız Scheduler aynı attempt/fence ile `browser_agent.run(owner, approval=token)` sürdürür (motor id+TTL+sayfa digest+signature'ı etkiden ÖNCE tüketerek doğrular). Done çıktısı `image_sha256` + `browser_effect_receipt` taşır; `specialist_orchestrator` effect-kabiliyetli done'u yalnız interaktif mod + eşleşen receipt ile kabul eder, sahte/eksik receipt PermissionError + UNKNOWN failure fence'i üretir; lane/approve/restart-audit muafiyetleri `_RESUME_KEY` ile desktop ile ortaklaşır ve bağlı token'suz adım eski fence'lerde kalır. Bulunan kritik regresyon: `goal_tools` içindeki iç içe `task_results` importu fonksiyon kapsamını gölgeleyip publish/onay yollarını `UnboundLocalError` ile kırıyordu; kaldırıldı. Ayrıntı: `docs/architecture/CANONICAL_BROWSER_STAGE_B_PLAN_2026-11-17.md`.

**Kanıt:** `tests/test_canonical_browser_stage_b.py` (29 test) + phase4b mod matrisi sözleşme testi + komşu süitler yeşil (stage A 28 + phase4a/4b + brain-07 lane + browser/coder gate + readonly wiring 135 OK; effect-crash/permission 13 OK; task-results/worker-result aileleri 62 OK). Fiziksel Windows tarayıcı gecesi (gerçek duraklama/onay/sürdürme, TTL ve sayfa değişimi) + exact-SHA Windows CI ve aynı SHA PC watcher beklenir; eski `tarayıcı` yolu Aşama C parite kanıtıyla kalktı (18 Kasım, en üstteki Aşama C kaydı) — bu kayıt tek başına "bitti" değildir.

# FileWorker kanıt kapsamı + Türkçe tarih çıkarımı (Paket 2) — 17 Kasım 2026

**Karar (Hamdi, 17 Kasım 2026):** Paket 2 ONAYLANDI — `SNIPPET_LEN` 400→1200; işleme bütçesi tur başına 24.000 karakter; uzun belgeler parçalara ayrılarak incelenir; 200 konum sınırı aşımında içerik sessizce atılmaz, devam işlemi (`offset`) veya açık eksiklik bildirimi vardır; `5 Aralık 2026`, `05.12.2026`, `2026-12-05` biçimleri desteklenir; eksik/geçersiz tarihte `due=None`, tarih asla uydurulmaz; her bulgu kaynak sayfa/satır bilgisiyle korunur. Kapanış şartı: 1200. karakterden veya 200. konumdan sonraki önemli maddelerin kaybolmadığını gösteren regresyon testleri.

**Değişiklik:** `file_worker.extract(path, offset=...)` tur başına `MAX_LOCATIONS=200` konum ve `EVIDENCE_BUDGET=24000` karakter bütçe uygular; kesinti `FileObservation.truncated`/`continuation` alanları ve devam offset'i içeren açık Türkçe uyarıyla raporlanır, `offset` salt-okunur devam turu verir (geçersiz offset `INVALID_OFFSET`). `file_worker_extensions.extract_dates` üç tarih biçimini gerçek takvim doğrulamasıyla (`datetime.date`) ISO'ya çevirir; `extract_obligations` deadline satırını yalnız geçerli tarihte üretir. `task_workers.file_task` her yükümlülük bulgusuna kaynak `page`/`line`/`sheet` konumunu bağlar ve kesintiyi evidence (`truncated`/`continuation`) + sonuç metninde açıkça gösterir; `task_tools.CATALOG['file']` `offset` alanını kabul eder. Salt-okunur sözleşme, izin kapsamı (`allowed_roots`) ve Core WorkerResult doğrulaması (locations satır anahtar kümesi) değişmedi. Kanıt: `tests/test_file_worker.py` (TruncationAndContinuationTests + FileTaskIntegrationTests, kapanış şartı dahil) ve `tests/test_file_worker_extensions.py` (TurkishDateExtractionTests, 10 test). Exact-head Windows CI + aynı SHA PC watcher gelmeden madde ✅ DEĞİLDİR.

# Brain sürüm doğrulama düğmesi — 17 Kasım 2026

**Bulgu (DOĞRULANDI):** Her parmak izi değiştiren merge sonrası yeni ZIP kurulumu fail-closed kalıyor; tek dürüst onay turu (~12 dk, 20 ücretsiz çağrı) ya bekleyen PC gecisine ya da ele alma komutuna bırakılıyordu. **Değişiklik:** Ayarlar › Model/Gemini kutusuna "Bu sürümü doğrula" düğmesi eklendi (`modules/role_qualification.py` + köprü + `webui/nx.js`): standart holdout'u **ayrı alt süreçte** aynı komutla koşar (`scripts/brain_output_diagnose_holdout.py --run`), ilerlemeyi alt sürecin kendi "Semantic case N/20" satırlarından, sonucu aynı JSON rapordan okur; kabul satırını yine tek sözleşme sahibi (`router_quota.qualify_role`) yazar. Ücretli/özel bayraklar komutta yoktur (test ile kilitli); çift tur tek iş parçacığıyla engellenir; arayüz yalnız sayı/iç neden görür, sağlayıcı metni sızmaz. "Doğrulandı" durumunun kimliği çalışma zamanı kapısıyla aynıdır (`qualification_candidate` + `role_qualified` parmak izi/bağlama/süre), ölçüm hatası yeşil iddia etmez. Alt süreç şartı: holdout efekt yollarını kendi sürecinde baskılar, app sürecinde koşsaydı ~12 dk gerçek komutları engellerdi. Kanıt: `tests/test_role_qualification.py` (11) + `tests/role_qualification_behavior.js`; exact-head Windows CI + aynı SHA PC watcher gelmeden madde ✅ DEĞİLDİR.

# Brain yetenek amaç/önkoşul paritesi — 17 Kasım 2026

**Bulgu (DOĞRULANDI):** Hamdi'nin canlı serbest turlarında "araştırma aracım yok" türü ret cümleleri üretiliyordu; loglarda tur `Brain handoff feedback=handled` geçiyor ve ret cümlelerinin repo karşılığı yok — sözler modelin ürettiği düz yazı. Neden sözleşme eksiği: zarf 68 yeteneği `purpose`/`precondition` ile sunmayı emrediyor ancak `_CAPABILITY_PURPOSES` 31 yeteneği hiç anlatmıyordu; `research.search` yalnız `{"route": "PRIVATE"` literalıyla görünüyordu ve model bunu "dış erişimim yok" diye okudu. **Değişiklik (PR #659):** anlatılmamış 31 yeteneğin tamamı (araştırma, dosya, mail, PC, hava, geliştirme, izleme vb.) `_CAPABILITY_PURPOSES` tablosuna gerçek `_research_args`-tarzı doğrulayıcılardan süzülen amaç/önkoşulla yazıldı; `research.search` önkoşulu `PRIVATE` işaretinin veri-gizliliği rotası olduğunu ve dış erişim yokluğu anlatmadığını açıkça sabitler. Guard felsefesi değişmedi: `_CAPABILITY_PURPOSES` ARCH-008 altında kapalı sözleşme tablosu olarak kayıtlıdır, classifier/yasak kümeleri hâlâ blocker. Yürütme sahibi, Core izinleri, eşikler ve model çağrısı bütçesi aynıdır; tek değişiklik karar zarfının eksik bilgisi. Kanıt: `tests/test_brain_capability_purpose_parity.py` (5 parity testi) + ARCH-008 muafiyet testi; `modules/architecture_guard` OK. **Parmak izi bedeli:** `brain_model_understanding.py` `_ROLE_FINGERPRINT_PATHS` içinde; merge sonrası yeni main head'inde tam Gemini holdout yeniden kabulü koşulmadan Router kabul satırı güncel sayılmaz. Exact-head Windows CI + aynı SHA PC watcher gelmeden madde ✅ DEĞİLDİR.

# Brain kabul kılavuzu — ücretsiz bulut sağlayıcı sabitlemesi — 17 Kasım 2026

**Bulgu (ölçüldü):** 17 Kasım sabahı Gemini Brain rolü tam holdout ile kabul edildi (20/20, doğruluk 1,0, 0 yanlış öneri, 0 efekt; `role_qualifications` satırı 7 gün). Aynı gün Groq ücretsiz-plan beyan kaydı parmak iziyle yenilendi ve üç Groq modeli `_evidence_gate`'ten geçti; buna karşın Groq'un kendi canlı rol ölçümü koşülemez kaldı: `qualification_candidate` serbest bulut sırasının ilk adayını döndürür, sıra başı Gemini olduğu sürece kılavuzda Groq'u sabitleyecek bir bayrak yoktur (`--qualify-connection`/`--qualify-local` kendi hedeflerini sabitler, ücretsiz bulutta denk bayrak yoktur). Bu, Router kabul satırındaki "standart üretim bütçeleriyle canlı rol ölçümü" maddesinin fiilen koşulamayan kısmıdır.

**Değişiklik (tek ince paket):** `scripts/brain_output_diagnose_holdout.py`'a `--qualify-provider {gemini,groq,cloudflare}` eklendi; `smart_router.qualification_candidate` aynı ada filtre parametresi aldı. Sabitleme yalnız rapor hedefini seçer: ölçüm sırasında `_ROLE_EVALUATION` üretim planında exact hedef dışı ücretsiz adayları zaten eliyordu, bu kapı gevşetilmedi. Eşik (%95), 20 vaka, yanlış-öneri=0, efekt=0, `qualify_role` doğrulamaları, bütçe ve 35 sn aralık aynen durur; yerel/özel bayraklarla çakışma ilk çağrıdan önce `parser.error` ile reddedilir.

**Kanıt:** `tests/test_brain_output_diagnose_holdout.py` 32 test OK (5 yeni: bayrak→aday geçişi, çakışma reddi, sağlayıcı seçim kümesi, sıralı iki filtre testi); `test_smart_router` OK; `modules.architecture_guard` OK; tam `modules.validation` bu exact head'de ayrıca kaydedilir. Not: `_role_fingerprint` kaynak ve kılavuzu hash'lediği için bu PR merge olduktan sonra mevcut Gemini/Groq yetki satırları parmak izi uyuşmazlığıyla düşer; kapanış sonrası aynı head'de `--run` (sıradaki aday) ve `--run --qualify-provider groq` ölçümleri ayrı kabul turu olarak yeniden koşulur. Exact-head Windows CI ve aynı SHA PC watcher olmadan faz kapanmaz.

# Scheduler — günlük brifing scheduler thread'i dışına alındı — 17 Kasım 2026

**Bulgu (DOĞRULANDI, CI kanıtı):** 05–12 UTC penceresinde `_DAILY_NOTIFY` tek `jarvis-task-queue` thread'i içinde **satır içi** çalışıyor; brifing zinciri (`engine_background._scheduled_brief → main_planner._daily_briefing → outlook.unread_mail → sleep(2)`) hedef alımını (goal admission) bekletiyordu — `testler-windows` run 44028497056 tam bu yığında tek `test_canonical_goal_steering` `entered.wait(30)` hatasını verdi. **Onarım:** `task_queue._dispatch_daily_notify` zamanı gelmiş kancayı `jarvis-daily-notify` daemon thread'ine devreder; 60 sn ateşleme aralığı, aynı anda tek iş parçacığı, aynı hata kayıt kanalı (`modules/task_queue.py:daily_notify`) ve `_DAILY_NOTIFY=None` susturma sözleşmesi korunur; `_scheduled_brief` tarih/sahip claim'i (`_BRIEF_RUNNING`/`_brief_done`) çift brifing üretmez. Kanıt: `tests/test_daily_notify_off_scheduler.py` (8 test) + BRAIN-07 scheduler suitleri (34 + 121 OK, izole veri dizisi). Ayrıntı `docs/agents/gorev-cekirdegi.md`. **PR #657; exact-head Windows CI + aynı SHA PC watcher gelmeden madde kapanmış değildir.** Sabah penceresinde canlı gecikme ölçümü ayrıca açıktır.

# Brain kabul taşınabilirliği — 17 Kasım 2026

**Bulgu (DOĞRULANDI):** Aynı commit'in iki kopyası farklı Brain parmak izi üretiyordu — GitHub ZIP kurulumu LF, yerel git checkout'u CRLF; `_role_fingerprint` bayt bayt hash'liyordu. Hamdi'nin ZIP kurulumunda tüm `role_qualifications` satırları düştü ve serbest tur fail-closed kaldı ("canlı kabul bekliyor"). İkinci gerçek: kabul betiği `.git` olmayan ağaçta `git rev-parse` yüzünden ilk çağrıdan önce ölüyordu (eski sözleşme: kanıt SHA yoksa koşulmaz) — ZIP ile kurulmuş sürümler bu tasarımıyla yeniden kabul edilemezdi. **Değişiklik (PR #658, Hamdi "aç"):** parmak izi dosya başına CRLF→LF normalize ederek hesaplanır; betik git-veremeyen ağaçta uydurma SHA değil içerik işaretçisi yazar (`head="install:<parmakiz12>"`, `head_source="fingerprint"`), kapı ise eskisi gibi yalnız fingerprint/binding/süre okur (test ile sabit). **Bilinen bedel:** şema değiştiği için merge sonrası mevcut tüm kabul satırları bir kez düşer; tek seferlik yeniden kabul bundan böyle HER checkout'tan koşılabilir (20 sınırlı ücretsiz çağrı). Bugünkü ZIP kurulumu, merge'i beklemeden LF bayt klonunda ölçülen kabul ile açıldı. Kanıt: `tests/test_brain_role_fingerprint_portability.py`, `tests/test_brain_output_diagnose_holdout.py` (CaptureHead + yeniden yazılan no-git sözleşmesi). Exact-head Windows CI + aynı SHA PC watcher gelmeden madde ✅ DEĞİLDİR.

---

# BRAIN-10 güncel kod adayı — 14 Kasım 2026

#628 BRAIN-09, kaynak3354526 exact WindowsCI43572580953 ve gerçekPC6874150892 PASS sonrası main `f77ecb020f44476447f39241822398f635155f38` olarak birleşti. Yeni yetkilendirilmiş iş BRAIN-10 tek PR'dır.

**Kod kapsamı:** sözleşme/expected-kind ve owner doğrulaması yazıldı; eski raw summary/done-count/cached-text güveni mevcut Domain/Core proof'a geçirildi; goal/task cevap, status, partial, Ekip merkezi ve kanıt query kullanıcı akışına bağlandı; boş-mail erken return, geçersiz artifact başarısı ve normal journal dökümü kaldırıldı. Canonical final text mevcut accepted output'larından frozen style ile yeniden üretilir. Plan: `docs/architecture/BRAIN_10_SINGLE_PR_PLAN_2026-11-14.md`. Yeni source exact full validation/Windows CI/PC sonucu PR'da ayrıca kaydedilir; fiziksel duyulma/AEC/gerçek p95-p99 veya Brain-11 insan kabulü otomatik kapanmaz. Önceki aday/bekliyor ifadeleri tarihsel kaynakları anlatır.

---

# BRAIN-09 güncel kod adayı — 14 Kasım 2026

Hamdi'nin tek PR talimatıyla, main `1cc32a858b42fc90001f01d1638c5e55691572b1` üzerinde persona ve kullanıcı adaptasyonu mevcut Profile/SessionState/Core akışına bağlandı. #626 Brain/Core, #627 BRAIN-08 ve #625 VOICE birleşmiştir; aşağıdaki eski aday/bekliyor ifadeleri kendi tarihsel kaynaklarına aittir.

**B09 kod koşulları:** sürümlü persona/kapalı preference sözleşmesi yazıldı; mevcut system_prompt ve UI verbosity aynı kayıt sahibine geçirildi; Brain prepare→Core→mevcut chat/image ile Hafıza kullanıcı akışı bağlı; raw chat `learning_feedback` yazarı ve sabit kısa-yanıt çelişkisi kaldırıldı. Explicit/learned/session/turn, owner/RID/provenance/confidence/expiry, learned toggle ve reset/silme ayrıdır. Model ek çağrı, izin veya effect yetkisi kazanmaz. Plan ve açık kabul: `docs/architecture/BRAIN_09_SINGLE_PR_PLAN_2026-11-14.md`. Yeni source full validation/Windows CI/PC sonucu PR'da kaydedilmeden kabul edilmiş sayılmaz; canlı persona kalite ve Brain-11 final kabulü ayrıca açıktır.

---

# Jarvis Yol Haritası — Hasat Listesi Yapım Sırası

**VOICE #625 aynı PR son kod incelemesi (14 Kasım 2026):** Main `62988cd` (#626/#627) normal merge ile alındı; ortak Scheduler cleanup testi ve Brain/B08 sınırları korundu. İki tanı NameError'ı/ölü barge slotu, iptal sonrasında canlı orta konuşmanın gözlemden düşmesi, geç wake'in sonraki konuşmayı kesmesi, başka owner kuyruğunun etkilenmesi, shutdown ikinci-capture ve kayıt sürerken yeni output başlaması aynı mevcut ses sahibinde kapatıldı. Yeni output capture lock'ını sadece başlangıç bariyeri olarak bekler; playback sırasında tutmaz, owner/TTL/cancel sonrasında yeniden doğrulanır. 11 yeni regresyon + ilgili 192 test PASS; yeni kaynak için full validation, exact-head Windows CI ve gerçek PC watcher kabulü ayrıca alınır. Belge: `docs/architecture/VOICE_625_REVIEW_2026-11-14.md`. Bu kod kapsamı fiziksel ses/duyma/p95-p99 veya genel effectful background DAG kapanışı değildir.


### 2 Aralık 2026 — Native masaüstü hibrit tasarım adayı

Ortak palet/başlık/marka/kart sözleşmesi yazıldı; beş renk gerçek native pencerelere bağlandı. Sohbet ekleri ve iki alanlı çalışma mevcut owner-bound servislere bağlı; günlük/ayar/telefon/uzman sunumu sadeleşti; eski dosya gezgini renderer ve ayrı sekmesi kaldırıldı. Kaynak/test kapsamı `docs/architecture/DESKTOP_DESIGN_SYSTEM_V1.md`; gerçek Windows/cihaz/model ve Hamdi görsel kabulü bekliyor, ürün maddesi tamamlandı işaretlenmedi.


### 3 Aralık — Cam Araç Görünümlerinin Yeniden Kurulması

Sohbet, Çalışma, Ekip, Günlük, Telefon, Ekran/PC, Mesajlar ve Ayarlar aynı açık cam tasarım sistemiyle yenileniyor. Eski koyu/kompakt sunum katmanları temizlendi; kaynak/sohbet/cihaz/ayar sahipleri ve izin denetimleri korundu. Çalışmada kaynak ve anlatım yan yana, günlükte program/görev/not birlikte; teknik seçenekler açılır bölümlerde. Kod göçü ve kullanıcı akışları kaynakta bağlıdır. Gerçek Windows görünümü, cihazlar ve insan görsel kabulü henüz açık olduğundan bu kayıt tam faz kabulü değildir.

### 3 Aralık — Maskotta Seyrek Kullanım İpuçları

- Kaynakta bağlı: mevcut masaüstü baloncuğunda 30–60 dakika arayla kısa kullanım eğitimi, 18–30 saniye okunma süresi ve fare üzerinde bekletme. Gerçek yanıt/iş/araç penceresi önceliği, tekrar önleme ve yerel kalıcı kapatma ayarı aynı UI sahibindedir. Eski konuşma baloncuğu yolu korunur; ikinci bildirim/sohbet/model sahibi kurulmadı.
- Kaynak göçü ve kullanıcı bağlantısı mevcut; yeni SHA CI/PC watcher, gerçek Windows ve kullanıcı kabulü ayrıca bekler.

### 4 Aralık — Dairesel Masaüstü Menüsü Düzeltmesi

- Kart ızgarası ve büyük giriş paneli emekli; maskotun çevresinde altı küçük düğme, ince komut çubuğu ve gerçek durumlu ses/mikrofon kontrolleri bağlandı. Tek saydam menü sahibidir; GLB/FBX ve diğer araç ekranları korunur. Beş boyutta gerçek model tarayıcı regresyonu ve zorunlu masaüstü paketiyle doğrulanır.
- Kaynak düzeltmesi kullanıcı akışında; yeni SHA CI/PC ve fiziksel Windows/kullanıcı görsel kabulü ayrıca bekler.

### 4 Aralık — Tek Görünür Menü Ve Temalı Onay

- Masaüstünde tek araç görünümü ve geç yükleme sırası bağlandı; pencere/taslaklar korunarak diğer araçlar gizlenir. Çalışan uygulamadaki native onay/bilgi kutuları ortak cam modalına taşındı, eski confirm yolu kaldırıldı. İptal, profil değişimi ve mevcut Core sahipleri korunur.
- Kaynak geçişi kullanıcı akışında; gerçek Windows, yeni SHA CI/PC ve kullanıcı görsel kabulü ayrıca bekler.

### 4 Aralık — Çalışma Ve Sohbette Geniş Okuma Alanı

- Kaynak akışına bağlandı: ekran alanına sığan 1280×840 ortak pencere, sürüklenebilir belge/anlatım ve belge/sohbet ayırıcıları, sayfa/genişlik sığdırma, yerinde yakınlaştırma ve tek belge odağı. Çalışmada büyük düğme/boşluk ve alttaki geçmiş şeridi emekli; sohbetin sabit dar önizlemesi ile uzun yanıtı otomatik kırpan yol kaldırıldı. Aynı sayfadaki yanıt sonrasında okuma konumu/seçim ve mesaj gönderirken önizleme korunur.
- Yerel kaynak regresyonu ve gerçek Chromium görünümüyle ölçülür; motor/izin/veri sahipleri değişmedi. Yeni SHA CI/PC watcher, fiziksel Windows/DPI ve kullanıcı görsel kabulü ayrıca açık.

### 4 Aralık — Ana Menünün Referans Sol Yay Yerleşimi

- İki yana dağılmış daire menüsü emekli; kullanıcı referansındaki sol yay, altı renkli simge/koyu cam etiket ve maskotun sağındaki kısa konuşma/yazı çubuğu kaynak akışına bağlandı. Zemini saydam, aynı gerçek model/kamera/klip sahibidir. Hızlı mesaj mevcut owner-bound köprüden gönderilir, menü açık kalır ve mevcut gerçek yanıt gösterilir. Kullanıcı değişimi soru/yanıtı temizler. Yeni örnek konuşma/LLM sahibi yoktur.
- Güncel main’in belge/sohbet bağlamı, çıktı ve ders sahipleriyle entegrasyon korundu. Kaynak/birim ve gerçek model Chromium kabulü ölçülür; yeni SHA CI/PC watcher, Windows/DPI ve görsel kullanıcı kabulü ayrıca açık.

### 4 Aralık — Video Sonrası Maskot Boyut/Sürükleme Ve Fermuar

- Kaynakta bağlandı: boyut referansı yalnız açık tercih; menü/dans/bozuk viewport’tan normal boyut mirası kaldırıldı, dönüşte kanonik boyut ve menü sırasında geç ayar korunur. Pointer burst’ü birleştirme ve native aynı konuma tekrar yazmayı atlama gerçek sürükleme yolundadır.
- Mevcut modelin 141 fermuar köşesinin kalça bağı runtime kopyasında Spine2 bağına göç etti. Kaynak GLB/PBR/FBX/pozisyon ve diğer gövde ağırlıkları korunur. Gerçek GLB/animasyon ve native handler regresyonu kaynak kabulüdür; başlangıç büyüme anı kayıtta yoktur, gerçek Windows/DPI/DWM ve kullanıcı kabulü açıktır.

### 4 Aralık — Konuşma Geçmişi Sohbette

- Kullanıcı akışına bağlandı: Sohbet → Geçmiş içinde gün filtresi ve açık Günü Sil/Tüm Geçmişi Sil eylemleri. Aynı temalı onay ve profil bağlı mevcut silme sahibi kullanılır. İptal, profil/bağlantı değişimi ve başarısız cevap mutasyon/başarı üretmez; gerçek kayıtlar yeniden okunur, gönderilmemiş taslak korunur.
- Ayarlar’daki eski geçmiş paneli ve gereksiz snapshot okuması emekli; Yeni Sohbet kayıt silmez. Native/ortak backend ve 27 tarayıcı kontrolü kaynak kabulüdür; Windows ve kullanıcı kabulü ayrıca açıktır. Önceki menü, çalışma/dosya ve maskot regresyonları yeniden çalıştırılır.

### Masaüstü Menü Logo Ve Ad Görünürlüğü — 4 Aralık 2026

- Kaynak değişikliği: Masaüstü menüsündeki X kaldırıldı; Jarvis adı ve kapüşon logosu büyütüldü: normalde 24/44 px, dar menüde 18/32 px. Ses/mikrofon ile mevcut Escape/boş alan kapatma korundu.
- Doğrulama: Gerçek GLB menü kontrolü beş boyutta marka görünürlüğü/çakışmama ve normal boyuta dönüşü sınar; zorunlu masaüstü paketi ayrıca çalıştırılır. Canlı Windows görsel kabulü açıktır.

### Araç İçinde İşaret Eden Maskot Ve PDF Sayfaları — 4 Aralık 2026

- Kaynak/akış: Tek maskot seçili araç penceresinin sağ iç kenarına bağlanır; pencereyle taşınır, küçültülür, kapanınca önceki masaüstü konumuna döner. Kaynak Arm Gesture hareketinin açık avuç anı korunur; etkin motor durumları önceliklidir. Aynı hareket tekrar tekrar başlatılmaz.
- PDF: Yoğun sayfa PNG’sinin RPC sınırını aşması, özgün belgeyi değiştirmeyen bütçeli önizleme kodlamasıyla giderildi. Sayfa yükleme hatası önceki okunabilir sayfayı boşaltmaz. Gerçek yedi sayfalık test PDF’sinde ayrıntılı altıncı sayfa ve yedinci sayfa görüntülenir; kayıtlı PDF baytları korunur.
- Doğrulama: Native pencere/durum regresyonları, gerçek GLB/FBX tarayıcı kontrolü, PDF özgün sayfa testleri ve zorunlu masaüstü paketi. Kullanıcının özgün PDF’siyle ve Windows child-window/DPI ile fiziksel kabul henüz yapılmadı.

- 4 Aralık: Masaüstünde mesaj yazarken çıkan iç dikdörtgen odak çizgisi kaldırıldı; odak mevcut yuvarlak yazı çubuğunda gösterilir. Kaynak ve tarayıcı kontrolü hazır; fiziksel Windows görsel kabulü ayrıca açıktır.

- 4 Aralık menü hizası: Altı sekme tek yay geometrisinden eşit uzaklıkta, eşit düşey aralıklarla yerleşir. Beş boyutta yay açıklığı/satır boşluğu ve taşmama kontrolü eklendi; canlı Windows görsel kabulü ayrıca açıktır.

### Ayarlar Bölümleri Ve Açılan Formlar — 4 Aralık 2026

- Kaynak/akış düzeltmesi: Yeni bölüm eski kaydırma yerinde açılmaz. Yenile sabit başlıktadır ve açık form/okuma konumunu korur; gelişmiş bölümlere geri dönüş eklenmiştir. Arama doğru bölümü ve eşleşen paneli açar. Dar formlar, uzun seçiciler, onay kutuları ve uzun hata alanı düzenlendi.
- Kabul kanıtı: Gerçek tarayıcıda altı bölüm/üç genişlik, panel açma, özel API formu, arama/geri, yenileme, renk, bağlantı/okuma hatası ve güvenli onay iptali kontrol edilir. Zorunlu masaüstü testleri ayrıca çalıştırılır. Gerçek sağlayıcı çağrısı/ayar değişimi yapılmadı; fiziksel Windows kabulü açıktır.

### Sohbet, Çalışma, Günlük, Ekip Ve Telefon Kontrolü — 4 Aralık 2026

- Kaynak/akış: Gizli kalan Yenile/Geri araçları görünür. Günlük yenileme/işlem sonrası liste konumunu korur; yeni sekme eski konuma atlamaz. Ekip uzman düzenleyicisi görünür alana açılır. Gizlenen Telefon geç kamera görüntüsünü göstermez. Uzun hata metinleri ortak alt bilgide sınırlı kayar, çalışma alanını kapatmaz.
- Tarayıcı kontrolünde önce hatalar üretildi, ardından gerçek HTML/CSS/JS ile düzeltmeler sınandı. Genel ekran/okuma/geçmiş/onay kontrolleri ve zorunlu masaüstü paketi tamamlayıcı kanıttır. Gerçek hesaplara/görevlere/cihazlara yazılmadı; canlı Windows kabulü ayrıca açıktır.

### Maskot Çevresindeki Görünmez Tıklama Alanı — 4 Aralık 2026

- Kaynak/akış: Şeffaf pencere bütünü yerine görünen GLB gövdesi ve HUD kontrolleri etkileşim sahibidir. Boş alan native mouse-ignore ile geçişlidir; eski tüm dikdörtgeni yakalama davranışı emekli edildi. Gövde sürüklemesi/metin seçimi ve modal/dock öncelikleri korunur; gerçek masaüstü tıklaması programdan üretilmez.
- Gerçek GLB alfa/geometri tarayıcı eşleşmesi ve native yönlendirme/trust regresyonları hazırdır. Kaynak model/animasyon/kalite ayarları aynı kalır. Windows’un alttaki pencereye fiziksel tıklama iletimi ayrıca açık kabul maddesidir.


### Mimari temizlik — model hatası ve Dosya Masası

- Model hatasında serbest metni sözcüklerden akademik aramaya çeviren Core yolu kaldırıldı. Kabul edilen araştırma önerisi mevcut worker yolunu kullanır.
- Dosya Masası düğmeleri seçili işlemi tipli IPC ile taşır. Serbest yazılan metin Brain’e gider. Belgeye soru mevcut `ask` işlemini kullanır; Brain soruyu yalnız `analyze` için önerir, Core boş/4000 karakter üstü/NUL içeren veya açık `format` ile gelen soruyu reddeder.
- Kullanılmayan eski hafta sorgusu yorumlayıcısı ve bekleyen durum sarmalayıcısı kaldırıldı.
- Üretimden çağrılmayan bağımsız uzman planı ve yürütücüsü kaldırıldı. Uzman atama, Core doğrulaması ve dayanıklı adım yürütme güncel sahiplerinde çalışır.
- Çağrısız yerel dosya modülü, Python görev özeti kopyası ve eski oran freni kaldırıldı. Kullanıcı dosya işlemleri, web görev kartı ve sağlayıcı kota politikası mevcut uygulamalarını kullanır.
- Exact-SHA Windows CI ve aynı SHA PC Watcher (validation + desktop) geçti; manuel ses/kamera/restart kullanım kabulü ayrı ve açık.


### Dosya Masası — tek Core sözleşmesi

- Dosya Masası seçim ve mutasyon şeması uzmandan Core'a taşındı: `brain_core_map.file_selection`, `file_mutation`, `validate_file_selection`. `engine_queue` ve `web_files` aynı Core doğrulamasından geçer; `main_documents` artık seçim şeması sahibi değil. Tırnaklı tam dosya UI protokolü fiziksel kabul sonrasına kadar kurtarma yolu olarak `main_documents._file_command` içinde sınırlı kalır; yeni tipli Dosya Masası sözleşmesi bu yol değildir.
- Açık biçimli özet/analiz, `compare`, soru ve Workbench seçimleri `main_documents.execute_file_selection` sınırında yürür. `engine_intents` içindeki doğrudan `runtime.docs.*` / `workbench.handle` / `_result_or_file` istisnaları kaldırıldı.
- Biçimli çıktı kaydı uzman sınırına taşındı; `output.save_text_result` çağıranları `engine_intents`, `translate` ve `main_documents` olarak kilitli. `test_brain_pr3b_legacy_front_door_authority` ve `test_workbench` bu sözleşmeyi ölçer.
- Bu değişiklik önceki `2380c66e` exact-SHA kabulünü geçersiz kılar; yeni SHA için Windows CI ve PC Watcher ayrıca çalıştırılır, sonuç PR kabul yorumunda ve exact-SHA raporundadır.


### Brain temizliği — fotoğraf alımı ve şehir yanıtı

- Talimatsız fotoğraf alımında eski semantik yorum çalıştırılmaz. Artefakt ve sonraki soruya ait sahiplik korunur.
- Genel komut akışında bekleyen şehir yanıtının ikinci kez ham metinden seçilmesi kaldırıldı. Mevcut Core kesinti davranışı ve bekleyen mesaj çitleri korunur.
- Windows CI ve aynı SHA için PC Watcher kabulü açık.


### Brain temizliği — bekleyen mesaj yanıtları

- Açık WhatsApp taslağının seçimi ve cevabı Core üzerinden mevcut mesaj sahibine gider. Genel komut yorumlayıcısındaki mesaj devamı kaldırıldı.
- Olumsuz gönderim onayı açık taslağı temizler. Önizleme mevcut olsa da gönderim başlamaz.
- Windows CI ve aynı SHA için PC Watcher kabulü açık.


### Brain temizliği — bekleyen hava durumu sorusu

- Doğrulanan şehir cevabı ve kesin iptal, genel komut yorumlayıcısından mevcut Core hava durumu niyetine taşındı.
- Model kesintisindeki doğrulanmış kısa şehir cevabı aynı niyeti kullanır. Kapanmış bir soruya gelen eski cevap reddedilir.
- Aynı SHA için Windows CI ve PC Watcher kabulü açık.

### Brain temizliği — genel komut işleyicisine geri dönüş

- Serbest metni genel komut işleyicisine geri gönderen dal kaldırıldı. Sohbet mevcut Core akışından yürür.
- Genel komut işleyicisi doğrulanmış State/Fast eşleşmelerini, sahibi belirlenmiş bekleyen cevapları ve açık işlem protokollerini yürütür.
- Doğrulanmış planı olmayan işlem isteklerini Core durdurur ve kullanıcıdan hedefi belirtmesini ister.
- Windows CI, PC Watcher ve güncelleyici aynı işletim sistemi hesabında doğrulamayı ortak kaynak kilidiyle sıraya alır.
- Kullanılmayan eski yetenek sahipliği tabloları kaldırıldı. Yetenek eşlemesi mevcut Core tablosundan doğrulanır.
- EngineContext komut işleyicisini doğrudan bağlar. Tek çağrılı geçiş sarmalayıcısı kaldırıldı.
- Bekleyen telefon fotoğrafını Core kapatır. Doğrulanmış iptal, arada gelen yeni fotoğrafa dokunmaz.

### Brain temizliği — eski karar aktarımı

- Brain kararı JSON sınırından Core'a geçer. Genel komut işleyicisinden Brain kararına geri giden yürütme yolu ve ona bağlı kelime düzeltme listesi kaldırıldı.
- Sahibi bir protokolü işleyemezse Core başarısızlık bildirir. Kullanıcı isteği için ikinci bir görev ya da onay başlatılmaz.

### 2026-12-06 — #1080: Brain ve yürütme temizliği (açık PR)

- Eski `brain_understanding.py`, test-only `understand/dispatch_for`, model-kapalı kabul aracı ve `brain_actions.py` kaldırıldı. Canlı model projeksiyonu mevcut `brain_model_understanding.py` içindedir. Core'da ham şehir kurtarma ve ham hedef cevabı sınıflandırması yoktur. Bekleyen fotoğraf takibi model ilişkisi ve owner-bound kayıt kimliğine bağlandı.
- Geçersiz deterministik beklentiler ve emekli kabul baseline'ları kaldırıldı; canlı holdout, kullanıcı cümle örnekleri, gerçek davranış/owner/izin/iptal kontrolleri korunur. Sağlayıcı fixture'ı canlı semantik kabul değildir.
- Canonical mail taslağında writer kendi dosya kanıtını üretir; mükerrer verify önerisi kaldırıldı. Kuyruk plan doğrulaması ortak sözleşmeye bağlandı, cron/saniye tekrarı birleştirildi ve şimdi çalıştır mevcut occurrence kimliğini korur.
- Zamanlanmış görev göçü: timer artık vadesi gelen doğrulanmış DAG'ı doğrudan aynı Core GoalState/ExecutionRecord çiftine yayınlar; Worker'ı mevcut Canonical Scheduler çalıştırır. Eski queue execute/resume, claim ve heartbeat kaldırıldı. SQL yalnız zamanlama/occurrence geçmişi ve Core sonucunun projeksiyonudur; tekrar ancak Core done sonrası, iptal aynı hedef kimliği üzerinden uygulanır. Değişmemiş somut kayıtlı DAG'ın bütün node kanıtları kabul edilince model çağrısı olmadan mevcut completion kapısı çalışır; revize hedef semantic completion'a döner.
- Eski zamanlama tanımları ve geçmiş veriler korunur; başlamış veya belirsiz eski occurrence yeniden yürütülmez. Canonical kapsamı aşan eski planlar incelemede durur. Writer gerçek Core onayı bekler; izinsiz otomatik yazma açılmaz. Canlı medya→verify ve özel indexed account zincirlerinin tam paritesi ayrıca denetlenmelidir; bu durum göçün nihai kabulünü engeller.
- #1079'un ön plan/fallback işi tekrarlanmaz; ortak dosyalar kabul öncesi uzlaştırılır. Outbox'un eski görev günlüğü resume bağlantısı ve doğrudan task_agents çağıranları hâlâ ayrıştırılmalıdır. Eski test için eski kod geri getirilmez.
- Durum: uygulama ve kabul devam ediyor; Windows CI, aynı SHA PC Watcher ve gerçek kullanıcı akışı doğrulanmadan kapanış yoktur.

### 2026-12-06 — #1080: Canonical zamanlanmış hesap ve medya zinciri

- Aynı Core yapısal bağımlılık denetimi ilk plan kabulü ve WorkerResult/CAS aşamalarında kullanılır. Gmail list_unread → read_message/list_attachments/read_attachment, yalnız tek kabul edilmiş Gmail listesi ve kesin sıralarla yürür; kökte sıralı Gmail okuma yoktur. Yeni hesap aracı veya yürütücü yoktur.
- Açıkça istenen media → verify zinciri, aynı accepted WorkerResult ve dosya SHA-256/FFprobe yeniden doğrulama kapısından geçer. Verify salt okumadır; ikinci video render veya yazma izni vermez. Writer'ın gereksiz verify adımı eklenmez.
- Zamanlanmış betik testleri gerçek Core/Scheduler ve Gmail adapter'ı (sahte transport), medya domain kanıtı (sahte FFmpeg/FFprobe) ile sınırları kapsar. Gerçek Gmail/FFmpeg ve PC kabulü henüz doğrulanmadı; task_agents'ın doğrudan Gmail komutları ve diğer çağıranları ayrı açık iştir.

### 2026-12-06 — #1080: Hazır rapor/mail akışlarının tek Scheduler kabulü

- Açık `görev akışı rapor/mail:` protokolleri artık task_agents.execute çağırmaz; owner/RID ve çalışan Scheduler doğrulamasından sonra aynı canonical_goal_flow.try_create/publish_planned_goal yoluna girer. Core tam planın kullanıcının seçtiği sabit akışla birebir aynı olduğunu doğrular. Yeni regex NL fallback, yeni worker ya da ayrı yürütücü yoktur.
- Writer'ın kendi domain dosya/SHA-256 kanıtından sonra eklenen gereksiz verify kaldırıldı; gönderim eklenmez, Writer Core onayı zorunludur. Eski komut yöneticisinin kabul anında sonucu hazır diye söyleyen speech_override kaldırıldı. Gerçek çalışma ve sonuç yalnız Scheduler tarafından bildirilir.
- Sabit video/tarayıcı ve hazır rapor/mail komutları üç ayrı owner/RID/Scheduler kontrolü yerine aynı doğrudan kabul çağrısını kullanır. E2E senaryoları gerçek Core planı, kaynak hata kapısı, Gmail okuma fixture'ı, Writer onay ve dosya doğrulamasını kapsar. Sıradaki doğrudan Gmail mesaj/ek komutları için gösterilmiş mesajın kesin kimliği, owner ve accepted evidence bağı korunmalıdır; bu commit yalnız sabit rapor/mail akışlarını taşır. CI/PC kabulü eksiktir.

### 2026-12-06 — #1080: Gmail doğrudan okuma ve ek takibi

- Kullanıcının açık görev mail/ek protokolleri ve modelden Core'a gelen mail.read first_attachments/first_attachment_read aynı fixed Gmail DAG ve canonical_goal_flow.admit_direct üzerinden kabul edilir. task_agents.mail_attachments_typed ve doğrudan execute dalları kaldırıldı. Doğal dil ek alias yorumlayıcısı kaldırıldı; Brain modelinin kapalı source slotu otoritedir. Gmail/Outlook diğer salt-okuma özet yetenekleri değiştirilmedi.
- Takip, mevcut ExecutionRecord ve terminal Core kanıtından, UI tarafından kabul edilen son etkileşimli Gmail okuma kimliğini alır; background cron sonuçları bağlam olmaz. Eski görev journal'ı yeni bağlam otoritesi yapılmaz. Bitmemiş veya doğrulanamayan seçimde başka maile sessiz geçilmez. Geçmiş kayıtlar silinmez.
- Değişmemiş kesin Gmail okuma DAG'ı tüm WorkerResult kanıtlarıyla tamamlanır; model yeniden çağrılmaz. Aynı RID önce mevcut kabul kaydını okur, ardından gerekiyorsa bağlam seçer. Batch, kabul mesajını tamamlanmış mail verisi saymaz. Taslak writer mevcut gerçek Core onayı ve semantik completion kapısını korur. Eski eşzamanlı executor testleri yerine gerçek Core/Scheduler ve sahte Gmail transport ile mail değişimi, boş ek, bitmemiş seçim, aynı RID ve boş gelen kutusunda taslak engeli senaryoları yazıldı. Windows/PC kabulü eksik.

### 2026-12-06 — #1080: Genel görev girişi ve Outbox tek yürütme otoritesi

- Açık görev:/görev yap:/görev paralel: protokollerindeki senkron task_agents planlama ve execute dalı kaldırıldı. Aynı RID ile canonical_planning_queue.enqueue çağrılır; bağımsız adım paralelliği Scheduler kararına aittir. Scheduler yoksa eski yürütme başlamaz. #1079'un genel foreground/fallback göçü ayrı kalır.
- Scheduler ana döngüsünün outbox.poll → task_agents.continue_job zinciri kaldırıldı; outbox.has_pending/poll silindi. Eski işlem onayla protokolü artık göndermez; kesin kayıt sorgusu ve iptal korunur, canonical onay Core kartına aittir.
- Instagram hazırlık takibi yalnız aynı canlı, onaylı publish Worker içinde, exact work_key/container, lease, Core revocation, süre ve mevcut Outbox içerik/hesap/izin kontrolleriyle sürer. En çok sekiz 30 saniyelik takip; bilinmeyen gönderim asla tekrar uygulanmaz. Süre veya süreç kesintisinden sonra otomatik yayın yoktur; kayıt inceleme için korunur. Gerçek Instagram hazırlık süreleri/Windows kabulü henüz doğrulanmadı.
- Test senaryoları genel plan kabulü, eski onayın etki üretmemesi, gerçek Core onaylı hazırlık zinciri ve aynı immutable container'ın yeniden kullanılmasını kapsar. CI/PC kabulü eksiktir.
- Eski görev kartının onay düğmesine ait submit dalı da kaldırıldı; tarihî kayıt sorgulanabilir, iptal edilebilir ancak yeni dış etki yetkisi oluşturamaz. Görev durum sorgusu yeni canonical hedefleri görür; genel geçmiş/devam/iptal kontrol yüzeyinin tamamı sonraki temizliğe kalır. Instagram hazırlık sırasında iptal için ek test ve son sağlayıcı çağrısı öncesi iptal kontrolü eklendi.

### 2026-12-06 — #1080: Görev durum ve kontrol yüzeyinin tek Core otoritesi

- Açık görev devam/sürdür/iptal/durumu kimlikli canonical hedeflerde mevcut Core kontrolü ve snapshot fence üzerinden çalışır; birden fazla açık hedefte kimlik istenir, eski yürütme kaydı örtük seçilmez. Görev geçmişi mevcut doğrulanmış team_center.jobs_snapshot görünümünden okunur. Eski kayıtlar ve dosyalar korunur; açık kimlikli iptal ve kanıtlı görüntüleme dışında yürütme yetkileri yoktur.
- job_front.py, Brain task_job gözlemi ve job.resume/job.cancel State Gate dalları kaldırıldı. Eski continue_job ve kullanılmayan memory_context fiziksel olarak silindi. Boş iptal kontrolü canonical hedef adayını da dikkate alır; hiçbir eski görev yeniden başlamaz. Genel hedef seçim/fallback kapsamı #1079 ile uzlaştırılmalıdır.
- Eski görev kartındaki sürdür/onay düğmeleri ve Core dışı submit kaldırıldı; canonical kartların mevcut kontrol ve dosya teslimi korunur. Tarihî kayıtlar salt-okunur görünümde kalır. Windows CI ve PC kabulü henüz doğrulanmadı.
- Eski goal kayıtları da görev durumu üzerinden salt okunabilir. Cihazlar arası continuity ve günlük brifingin eski görev görünümü sonraki adımda tek Core görünümüne alınmalıdır; bu değişiklik yalnız görev kontrolü ve ekip kartı yüzeyini kapsar.

### 2026-12-06 — #1080: Ortak canlı Core görünümü ve Worker bağlantıları

- Cihazlar arası continuity ve günlük brifing, mevcut team_center.jobs_snapshot canonical-only görünümünü kullanır. Eski latest/task ayrımı ve task_agents.recent bağı kaldırıldı. Kimliği doğrulanmış profil bağlamı web girişinde kurulur; cihaz/oturum metadatası yetki vermez. En fazla 25 güncel canonical kart ve okuma uyarıları, gerçek doğrulanmış durumlarıyla sunulur. Eski kullanıcı kayıtları yalnız geçmiş görünümünde kalır; brifing doğrulanmamış sonucu tamamlandı veya eski onayı açık işlem olarak sunmaz.
- Salt-okunur sosyal analiz ve açık public-data kabulü doğrudan mevcut task_worker_adapter sınırını kullanır. goal_tools katalog kaynağı doğrudan task_plan_contracts oldu; task_agents katalog/istem alias'ları ve kullanılmayan _artifact kaldırıldı. Eski goal_tools noncanonical yürütme kolu #1079 ile ortak son temizlikte kaldırılmalıdır; bu değişiklik onun yetkisini genişletmez.
- Cihazlar arası aynı Core kayıtları, owner izolasyonu, günlük brifing doğrulanmamış sonuç/engel ayrımı ve salt-okunur kabul testleri güncellendi. Windows CI ve PC kabulü henüz doğrulanmadı.

### 2026-12-06 — #1080: Eski paralel yürütücünün tasfiyesi

- `task_agents._run_parallel`, ayrı ThreadPoolExecutor/ContextVars dalı, `parallel` yürütme parametresi ve yalnız bu dalın kullandığı _REPLAY_SAFE kaldırıldı. Açık görev paralel komutu mevcut Canonical planlama kuyruğuna gider; paralellik kararı Core/Scheduler ve ResourceLease sınırlarına aittir.
- Yalnız emekli paralel motoru çağıran test_parallel_roles.py kaldırıldı. Bağımsız köklerin gerçek eşzamanlı dispatch'i, birleşim adımı, owner/profile, hata izolasyonu ve tekrar etmeme kanıtları test_brain_07_canonical_scheduler_lane.py içindeki mevcut testlerde korunur. Kaldırılmış Outbox has_pending fonksiyonunu mock'layan iki Scheduler fixture'ı güncellendi; gerçek Scheduler testleri silinmedi.
- Seri task_agents.execute henüz kaldırılmadı: goal_executor legacy_plan dalı #1080 ve #1079'da mevcut; canlı fallback kesilmeden silinmesi kullanıcı işlevini kırabilir. #1079 ayrı kalır, ortak geçiş uzlaştırılmadan tam tasfiye iddiası yoktur. Önceki c623e2b Windows doğrulaması exit 1 (compileall geçti); CI logu bireysel hata çıktısı içermiyor ve artifact yok. Yeni SHA Windows/PC kabulü beklenir.
