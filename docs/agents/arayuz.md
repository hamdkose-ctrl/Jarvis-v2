# Masaüstünde Jarvis

## Güncel alan kuralı — 6 Aralık 2026

Onaylı masaüstü tasarımı ve tek desktop/live3d kaynak ağacı korunur. Dosya Masası sohbet içindedir; eski ayrı ekran geri getirilmez. UI seçim, açık tipli işlem ve sunum taşır; genel niyeti metin şablonuyla yeniden belirlemez. Kaynak/owner/RID ve güvenli çıktı açma sınırları korunur. Gerçek Electron/Windows kabulü ayrı kanıttır.

Genel geliştirme, test temizliği ve kabul kuralları [AGENTS.md](../../AGENTS.md) içindedir. Aşağıdaki teknik kayıtların tarihteki uygulama ayrıntıları canlı koddan doğrulanır; eski test/uyumluluk/fallback zorunluluğu doğurmaz. Gerekli davranış, veri ve güvenlik sınırları korunur.

---

## Electron masaüstü kaynak entegrasyonu — 1 Aralık 2026

- Normal başlangıç mevcut motorun `mascot_live3d.start()` yolundan; depodaki manifest kapsamı ve ana harita kaynağı yerel runtime'a eşlenir. Başlangıçta npm/ağ kurulumu yok; `kurulum.bat --desktop-only` mevcut Python ortamında açık kurulum/onarım komutudur. Eksik Electron binary için paket yeniden kurulmadan kendi kurulum betiği çağrılır.
- Motorun 16 kaynak yaması doğrudan izlenen kaynaklara taşındı; 5 yardımcı modülün tek kopyası `modules/` altında. `BAGLA` ve ayrı `KUR` silindi; kaynak yamalayıcısının çalıştırılabilir kurulum girişi yok. Tarihsel test fixture ayrı kaldı.
- Hazır olma kontrolü gerçek renderer ready protokolüne bağlıdır; stderr tanısı `LOCALAPPDATA/Jarvis/live3d/mascot-startup.log`. Önceki kontrol merkezi fiziksel kabul yapılana kadar hata kurtarmasıdır. Kabul henüz alınmadı; fiziksel GPU/masaüstü ve ses testleri ayrı.

- Windows’ta maskot varsayılan başlangıç yüzeyi. İlk pencere hazırsa Komut Merkezi kullanıcının isteğiyle açılır. Ayar kapalıysa ya da pencere kurulamıyorsa önceki açılış akışı kullanılır. Maskotlu akışta eski küçük pencere açılmaz.
- Açılışta maskot bir kez selam verir. Sesle uyandırmadan gelen dinleme durumu ve kısa yanıt, kapüşonun üstündeki yazıda gösterilir. Yanıta tıklamak ayrıntıyı açar. Son yanıt sağ tık menüsünden geri açılır. `Ctrl+Alt+J` yazı girişini açar. Sağ tık menüsü mikrofon ve görünürlük ayarlarına, tepsi maskota erişim sağlar.
- Cevaplar ve durumlar mevcut Hub olaylarından gelir. Masaüstü dinleyicileri tarayıcı istemcisi sayılmaz. Kullanıcı değişince açık kart, ek, yanıt ve görev seçimi temizlenir. Bildirimler başka pencerenin odağını almadan gösterilir.
- Dosya seçiminde mevcut izinli kökler kullanılır. Görevler aynı Core görünümünden okunur ve hedef kimliğiyle yönetilir. Ayrıntı düğmesi Komut Merkezi’nde ilgili işi seçer. Teslim kaydetme doğrulanmış dosya baytlarını kullanır.
- Durum klipleri aynı model, nötr duruş, kamera ve ışıkla üretilir. Selam, dinleme, düşünme ve çalışma farklı pozlardan okunur. Konuşma jesti hoparlör oynatmasıyla başlar ve sonraki konuşmada diğer klip seçilir. Masaüstü oynatıcısı WebP kare sürelerini izler. Boşta hareketler aralarda bir kez oynar. Windows hareket azaltma ayarı veya maskotu gizleme, kare oynatmayı durdurur.

# Tek konsol görünümü — 23 Kasım 2026

- Ekip İşleri ve hareket düğmesi ofis başlığında. Ekip İşleri, Hafıza, Yetenekler, Karakter ve Ayarlar mevcut sağ bölmede açılır. Telefon ofiste kendi görünümünü kullanır.
- Sağdaki Uzmanlar her uzmanın adını, anahtar sözcüklerini, etkinliğini ve araçlarını uzman kimliğine göre düzenler. Kaydetme mevcut profil ve ekip revizyonu üzerinden yapılır.
- Eski Sohbet ve Dosyalar sayfalarının HTML üretimi, stilleri ve arama arayüzü kaldırıldı. Eski adresler ana konsola döner. Sohbet geçmişi ve mesaj vurgusu ana sohbet alanında çalışır. Sohbet ekleri geldikçe hızlı işlem seçenekleri gösterilir. Düğme girdiyi hazırlar. Gönder düğmesi mevcut dosya komutunu çalıştırır.
- Çalışma Modu tek konu veya soru girişine sahiptir. Kaynak önizlemesi açılır, çalışma bölümleri bir seçim kutusunda toplanır. Mevcut çalışma, soru ve kaynak kayıtları kullanılır.
- Sohbette işlem adımları ve görev sonucu kartlarının zemin, kenarlık ve yazı renkleri konsol temasından gelir. Genel görünüm açıkken de seçili konsol rengi kullanılır.

# BRAIN-10 sonuç görünürlüğü — 14 Kasım 2026

Ekip merkezinin query projection'ı mevcut Core result_presentation servisini kullanır: kontrol edilen done adım, artifact ve receipt gösterilir; değişmiş/eksik/yanlış owner kanıtı unavailable/incomplete görünür. Projection özgün journal'ı değiştirmez. Butonların terminal kararı ve control fingerprint'i özgün record_state/kayıttan gelir; yalnız görünüm eksildi diye kapanmış task'a continue/stop önerilmez. İncomplete işler dikkat sayacına ve açık ayrıntıya dahil edilir. Kanıtı kontrol et butonu aynı Core/query sahibine gider; UI verifier, worker veya ikinci GoalState değildir.

---

# BRAIN-09 Hafıza tercihleri — 14 Kasım 2026

Hafıza ekranında sunumun9 kapalı tercihi mevcut Profile sahibine `pref_set` ile yazılır. Etkin değerin açık/öğrenilmiş/default kaynağı gösterilir; açık seçim kaldırılır veya learned öneri ayrı silinir. Bridge Core persona servisini çağırır; UI anlam/izin kararı üretmez. Render response owner ile snapshot owner'ı eşleştirir; select/button event'i de güncel owner'ı tekrar kontrol eder. Geç eski kullanıcı cevabı/yazımı yeni kullanıcıya uygulanmaz. Alan notu: `docs/agents/persona.md`.

---

# Masaüstü arayüzü — 21 Kasım 2026

- Masaüstü `/nx.html` üzerinden tek ana konsolla açılır. Sol sütun dünya haritasını ve bugünün takvimini, orta sütun çekirdeği ve hareketli ofisi, sağ sütun yazılı ve sesli iletişimi gösterir. Haber düğmesi aynı girişe bir komut hazırlar. Gönderimi kullanıcı başlatır.
- Ana konsol mevcut sohbet, dosya ekleme, ses ve ekip sahiplerini kullanır. Sohbet geçmişi, ekip özeti ve notlara aynı konsoldan erişilir. Haritadaki işaretler sabit konumlardır. Ofis canlandırması yerel olarak çizilir; gerçek işler Uzman görünümündeki `team_snapshot` projeksiyonundan gelir.
- Üst çubuktaki Tema seçimi tarayıcıda saklanır. Çekirdek, sol araçların rengi ve motorun ses durumuna tepki verir. Azaltılmış hareket tercihinde çizim durağandır. Önceki ana ekranın HTML'si, stili ve avatar dosyası kaldırıldı.
- Ekip Merkezi seçili çalışmanın adımlarını yanında gösterir. İptal, devam, soru ve onay mevcut team_control ve aynı Core kimliğini kullanır. Form taslağı yalnız aynı işlemin kontrol imzası korunurken yenilemede saklanır. Kullanıcı değişince eski sonuçlar gösterilmez. Uzman, kaynak, kuyruk ve doğrulama araçları mevcut sözleşmelerle çalışır.
- Teslim indirme, team_artifact üzerinden seçili işin etkin kullanıcıya ait kabul edilmiş adımını yeniden okur. Kanıt, benzersiz dosya adı, izinli kök ve okunan baytların özeti eşleşmesi gerekir. En çok 16 MB. İndirme sonucu işin durumunu değiştirmez.
- Dosyalar sayfasında arama ve liste solda, seçili dosya ve işlemleri sağdadır. `file_preview` etkin kullanıcıyı ve mevcut dosya köklerini denetler. İlk PDF sayfası mevcut PDFium okuyucusunda, desteklenen görseller Pillow ile yerelde küçültülerek çizilir. En çok 20 MB kaynak okunur. Yanıt yalnız istek sahibi ve seçili dosya hâlâ eşleşiyorsa gösterilir.
- Ayarlar: tek sayfa, mevcut form ve araç sahipleri. Sol bölüm seçimi, Ayarlarda ara, sağlayıcı kartları, ses, hesap, gizlilik ve GitHub işlemleri korunur. Gönderme, pencere ve onay kontrolleri mevcut yerel /api köprüsünü kullanır.
- Paylaşım, ana konsolun Görsel Alan sekmesinden, Ekran ve PC sayfasından veya ortak yazı çubuğundan açıkça seçilir. Ana konsolda yalnız çekirdek alanında önizlenir. Ekran ve PC sayfası kendi önizlemesini gösterir. Kamera ve Windows işlemleri gerçek cihazda ayrıca doğrulanır.
- Motorun user, assistant ve step olayları aynı istek kimliğiyle sohbete bağlanır. Telefon kullanıcı verisi farklı PC profiline gösterilmez. Yetkisiz HTTP, yerel oturum ve istek gövde sınırları mevcut web.py sahiplerindedir.

## Router V2 bağlantı alanı —14 Kasım2026

Yapay Zekâ alanı hazır Gemini/Groq/Cloudflare/isteğe bağlı yerel profilleri ve ayrı Özel API formunu sunar. Hazır rol sırası kullanıcı priority editörü değildir; ek API'ye Brain/sohbet/araştırma/uzun iş/vision rolü verilir. Hazır OpenAI/Claude kartları ve eski paid activation eylemleri emeklidir; generic protokol seçenekleri vendor seçimi değildir. Eski kayıtlar kapalı custom olarak görünür, key formda gösterilmez. Kaydetme/açılış inference yapmaz; tek test ayrıca açık tercihtir ve ücretsiz/rol kabulü sayılmaz.

Hazır Gemini, Groq ve Cloudflare kartında anahtarı kaydet ve bağlantıyı dene. Cloudflare hesap kimliğini de ister. Gemini konuşma ve seçilmiş içerik izinleri ayrı ve geri alınabilir. Kaydedilen anahtar tek başına bağlantıyı doğrulamaz. Kart gerçek yanıtı veya kota hatasını, Otomatik Model Seçimi son sohbeti yanıtlayan modeli gösterir. Hazır profillerin ücretli/ücretsiz beyanı ve yerel kota ayarı yoktur. Özel API alanında çağrı sınırı ve isteğe bağlı harcama sınırı ayarlanır.

İstek izleri owner/request/attempt ve policy/model/ana-yedek/ret/gerçek usage/reservation ayrımını gösterir; bilinmeyen null/ölçülmedi olur. Async save/test/model listesi cevapları ve değişiklikleri beklenen owner ile çitlidir; owner değişince önceki form/mesaj/model listesi gösterilmez. Bridge argüman sözleşmeleri ve gerçek HTTP/Chromium akışı ayrı doğrulanır. Kaynak/göç: `docs/architecture/JARVIS_ROUTER_V2_IMPLEMENTATION_AND_RETIREMENT_MAP.md`.

Hazır Cloudflare kartı owner Account ID/token kaydını mevcut image_gen key sahibine bağlar; kayıt/silme API veya model çağırmaz. Özel API için ayrıca açık **tek sentetik görüntü denemesi** vardır: beklenen kod yalnız görüntü piksellerindedir; doğru okuma endpoint/protokol/model/secret/revision taşıyıcısına süreli vision gözlemi bağlar. Bu, genel görüntü doğruluğu veya Brain rol kabulü değildir; metin bağlantı testi/checkbox vision açmaz, bağlantı değişimi gözlemi geçersizleştirir.

## Teslim makbuzu — 17 Kasım 2026 (PR-5)

- `engine_background._emit_for` pencere geri çağırmasını yutar ama artık iz bırakır: callback gerçekten fırlattıysa `_record_failure` yazılır ve fonksiyon `False` döner; her normal yol `True`. Yalnız ön-plan kullanıcısında UI koluna bakılır; yazılı olay kuyruğu (event_log/history) UI hatasından bağımsızdır.
- `event_channels.deliver` UI sink'i `is False` sonucunda `RuntimeError` yükseltir; `event_fanout` bunu `ui: failed:RuntimeError` olarak makbuza yazar. `None` dönen eski test klempleri "delivered" sayılmaya devam eder (davranış değişikliği yalnız gerçek hata yolundadır). Hiçbir sahip-kanalı teslim edilmezse deliver hata eder; çağıran kaydı teslim-edilmedi olarak tutar.
- `canonical_goal_flow._accepted_user_channel` yalnız `ui`/`ntfy` kanallarının tam `"delivered"` değerini kabul eder; `log`/`voice` tek başına makbuz değildir. Bu kabul insan tarafından okundu garantisi değildir — eski sözleşmeyle aynı: sink'in kabulü, end-to-end exactly-once değil.
- Kanıt: `tests/test_delivery_receipt_honesty.py` (16 test, pencere/telefon/model çağırmaz). Gerçek arayüz gecesi canlı kabul olarak ayrıdır.

## Eklenti listelemesi eklenti kodunu yürütmez — 18 Kasım 2026

- `plugins.listing()` (Ayarlar › eklenti kartları ve `web.py` yetenek sayacı) artık her `.py` dosyasını `ast.parse` ile okur; `NAME`/`DESCRIPTION` yalnız sabit dizgi atamasından, `handle` varlığı fonksiyon tanımıyla dosyanın kendi gövdesinden gelir. İmport modülü (`exec_module`) yalnız `plugins.handle()` gerçek komut dispatch'indedir: Ayarlar'ı açmak, listelemek veya saymak kullanıcı eklenti kodunu çalıştırmaz.
- Sabit olmayan `NAME` (ör. `os.getcwd()`) yürütülmez, dosya gövde adı (stem) varsayılan kalır. Bozuk sözdizimi yalnız kendi satırını `ok=false` + hata adıyla raporlar; diğer eklentiler ve Jarvis düşmez. `handle` yoksa aynı kayıtta neden olarak yazılır, komut yolunda zaten yürütülmez.
- Okunamayan dosya (OSError) sessiz başarısız sayılmaz; kayıt `error` alanıyla listelenir. Kanıt: `tests/test_plugin_listing_safety.py` (6 test; yan etme olarak dosya yazan eklenti tek kanıttır — `listing()` sonrasında dosya yoktur, `handle()` sonrasında vardır).
- Aynı paketin profil tarafı: profil kaydı hiç okunamazsa (OSError) sessiz `pass` kalktı, `profile_unreadable` bayrağı + `jarvis.profile` uyarısı var ve o kaydın üzerine hiçbir save yazılmaz. Ayrıntı: `docs/agents/persona.md`, `tests/test_profile_data_safety.py`.

- **Kullanılmayan arayüz/üretim yardımcıları silindi (18 Kasım 2026, ölü sembol göçü):** `richtext.inline_parts` + `INLINE` (satır içi bold/mono ayrıştırıcı) ve `vision.preview_b64` üretimde hiç çağrılmıyordu. Ekran önizlemesinin tek sahibi `vision.preview_multi` (`web.py` → `preview_multi((480, 270))[0]`), seslendirme temizliğinin tek sahibi `richtext.speakable`/`split_blocks`tır. Aynı turda silinen diğer çağrısız yüzeyler ve kalan sahipleri: `llm.OLLAMA_BIG_MODEL` (yerel model seçimi gerçek kurulu katalogdan), `when.WEEKDAYS_TITLE` (gün adları `when.WEEKDAYS`), `proactive_advisor.PRIORITIES` (öncelik `SuggestionPolicy.priority`), `codegen.scaffold` (kod üretimi `codegen.generate` ve tek kod bloku sözleşmesindedir), `brain_understanding.notes_read_view` (not okuma argümanları `_notes_arguments` + Core `core_plan` kapısı). Kanıt: `tests/test_dead_symbol_retirement.py` (15 test; yokluk + sahip canlılığı). Sunum davranışı değişmedi.

- Dosya listesi önbelleğinde tek yenileme yolu `nxapi.list_files(force=True)`dir; arayüzün "yenile"si de bunu kullanır. Test izolasyonu için üretime açık duran `nxapi.reset_file_cache` 18 Kasım 2026 ölçümünde üretimden hiç çağrılmıyordu ve kaldırıldı — belgelediği "yenile düğmesine ayrı zorlama yolu" iddiası gerçek sahibiyle (force) aynı şeydi. Test artık soğuk önbelleği kendi içinde kurar ve eski kopyayı geri koyar: `tests/test_repair_regressions.py`. Üretimde test hook'u bırakılmaz; negatif kilit `tests/test_dead_symbol_retirement_phase2.py`.

- Küçük Jarvis şeridinin çizim sahibi tek modüldür: `modules/widget.py` kendi renk sözlüğü (`COLORS`) ile çalışır. `modules/widget_styles.py` (FAMILIES/validate/draw sözlüğü) 18 Kasım 2026 taramasında depo genelinde hiçbir yerden adlandırılmayan yetim bir dosya olarak ölçüldü ve silindi; ZIP aktarımından (`8d46466d`) kalma, hiç kullanıcı akışına bağlanmamıştı. Arayüzde görünen davranış değişmedi. Kilitle: `tests/test_dead_symbol_retirement_phase2.py` (`OrphanModuleIsGoneTests`, `test_live_widget_owns_its_own_drawing`).

---

## T5 masaüstü maskot penceresi — 27 Kasım 2026 (V22 ile kaldırıldı)

- Bu bölüm **tarihsel kayıt**: ayrı Tk `Toplevel` maskot penceresi V22 (#944) ile kaldırıldı.
  `modules/mascot_window.py`, `webui/mascot.js`, `tests/test_mascot_window.py` ve
  `tests/test_nxapi_mascot_settings.py` artık depoda yok.
- Aşağıdaki eski ölçümler (26 test, 25,15 MB ham kare, 8 maddelik manuel liste) kaldırılan yolun
  kaydıdır; güncel davranış değildir, güncel kabul için kullanılmaz.
- Güncel yüz: bu dosyanın başındaki "Masaüstünde Jarvis" bölümü (3B maskot, durum klipleri Hub
  olaylarından).

## Masaüstü Tasarım Sistemi — 2 Aralık 2026

- Tarihsel ilk taslak: geometrik Space Grotesk başlık, sistem gövde yazısı ve yuvarlak mat kartlar. Bu sunum 3 Aralık yeniden kurulumunda emekli edildi; güncel görünüm aşağıdaki bölümde. Beyaz kapüşonlu mevcut GLB/iskelet/FBX/göz katmanı değiştirilmez. Ortak SVG marka işareti yalnız sunumdur.
- `design-system.js/css` beş paleti (İndigo, Okyanus, Ametist, Mercan, Zümrüt) tüm native pencerelere uygular. Tercih yalnız görünüm için Chromium yerel depolamasındadır; kimlik/anahtar/mesaj içermez. Storage/focus senkronizasyonu, geçersiz değerde İndigo ve azaltılmış hareket CSS'i vardır. Gerçek Electron protokolü yeni CSS/JS/SVG/font dosyalarını tek tek izinli yollar ve doğru MIME ile sunar; manifest normal kaynak dağıtımına bağlıdır.
- Ana menü dairesel kalır; Sohbet/Çalışma/Ajanlar daha belirgin, ses/mikrofon küçük. Hızlı gönderim mevcut owner-bound IPC'dir ve sohbet penceresini açmaz. Ses/mikrofon açık/kapalı görünümü gerçek `frame` bayraklarından gelir; gönderilmiş tıklama gerçekleşmiş değişiklik sayılmaz.
- Ayrı Dosyalar sekmesi, klasör listesi ve render/arama/envanter sunumu kaldırıldı. Eski `files` UI rotası kaldırıldı; motorun dosya/izin/Core sahipleri kaldırılmadı. Özetle ve Soru Sor mevcut dosya işlemini seçer; Gönder seçili ekleri ve varsa soru alanını tipli IPC çağrısına taşır. Çalış seçili tek eki mevcut study `add` sahibine bağlar. Önizleme izinli dosya servisini kullanır; owner/epoch/aktif görünüm çiti geç yanıtı göstermez. Eski sohbet metnindeki açık dosya yolları yalnız tıklanan önizleme kısayoludur; otomatik dosya okunmaz ve ikinci ek/geçmiş deposu yoktur.
- Çalışma, aynı workspace'in iki alanlı modudur; Anlat/Soru Çöz/Kendimi Dene ile kaynak ve anlatım görünür. Kitap/çıkmış soru ekleme ve çalışma türü Kaynak Ekle altında; yanlışlar/deneme/program/ilerleme/hoca açılır menüdedir. Eski domain eylemleri/owner korunur. Sohbete dönmek mevcut konuşmayı yeniden göndermez. Çalışmayı yeni sohbet dönüşleriyle birleştiren ikinci kayıt deposu oluşturulmaz.
- Günlük açılışı bugünkü program + açık görevleri birlikte gösterir. Ekle açılır formunda etkinlik/görev/not aynı mevcut günlük köprüsüne gider; takvim ve görselli not düzenleyicisi erişilebilirdir.
- Ekipte Uzmanlar/Görevler/Geçmiş görünür; teslim arşivi ve gerçek iş günlüğü Geçmiş içindedir. Uzman seçimi katlanır listeden veya mevcut 3B sahneden; yalnız seçilen etiket öne çıkar. Düzenleme mevcut uzman ID/revizyon/model/araç sözleşmesini kullanır. Hareket aynı sahnenin küçük duraklat düğmesidir; yeni hareket bölümü yoktur.
- Ayarlarda Genel/Ses ve Görünüm/Yapay Zekâ/Bağlantılar; kişilik/hesap ve sistem Genel'in açılır bölümlerinden ve aramadan erişilir. Teknik köprü section adları değişmedi. Telefon önce eşleştirme/QR/erişim hazırlığını, teknik ayarları Gelişmiş altında gösterir. Bildirim/kamera ancak canlı snapshot telefonun bağlı olduğunu söylüyorsa görünür; QR/HTTP ve kullanıcı onayları değişmedi.
- Ekran/PC ve Mesajlar sohbetin isteğe bağlı, dar yan panelidir. Paylaşımı kapat gerçek mevcut vision eylemidir; paneli kapatmak görüntü alımını durdurur ama motor paylaşım durumunu değiştirdiğini iddia etmez. Mesaj gönderimi açık onayla aynı motor sahibindedir. Uzun yanıtlar ve kaynaklar katlanır; UI yeni haber üretmez veya tarih doğrulaması yapmaz.
- Kanıt: 21 izole Python masaüstü grubu + 27 Node masaüstü grubu, mevcut 9 maskot Python testi; palette/IPC regresyonları; Playwright `scripts/check_desktop_design.cjs` ile 31 etkileşim kontrolü (taklit taşıyıcı). Windows GPU, gerçek mikrofon/kamera/telefon/model, yeni SHA CI/PC watcher ve insan görsel kabulü henüz ayrı açık koşullardır. Görsel üretim örneği ile gerçek uygulama ekran görüntüsü ayrıdır.

### Logo, Yazı Birliği ve Şeffaf Masaüstü Menüsü

- Marka işareti kapüşonlu altıgenden hacimli, beyaz kapüşon ve turkuaz gözlü yüz amblemine geçti; harf/monogram yoktur, model değişmedi. İlk sürümde PNG tek SVG içine gömülüydü; 3 Aralık yeniden kurulumunda bu raster işaret temiz vektör kapüşon/yüz işaretiyle değiştirildi; dış URL veya çalışma zamanı indirmesi yoktur. Ofisin duvar logosu da aynı yerel SVG'yi kullanır.
- Türkçe arayüz etiketleri, açıklama/yardım metinleri ve ofis etiketleri CSS ile “Böyle Olmasını İstiyorum” biçiminde görünür. Sohbet/kaynak içeriği, dosya adları, form değerleri ve kopyalanan veri değiştirilmez. `titleCase` yalnız 3B tabela çiziminde sunum içindir; motor kimliği/arama metni değildir.
- Ofisin canvas levha/tabelalarındaki Cormorant/Georgia ve zorlanmış tamamı-büyük harf kaldırıldı. Sahne kurulmadan yerel font yüklemesi beklenir. DOM etiketleri ortak gövde fontundadır.
- `.hud-scene` zemin, çerçeve ve kutu gölgesi taşımaz. Native pencerenin mevcut `transparent:true` ayarı korunur; bağımsız buton/giriş yüzeyleri görünür kalır. PNG alpha ve hesaplanan CSS tarayıcıda ayrıca kontrol edilir.

Masaüstü yayı Sohbet, Çalışma, Ekip, Günlük, Telefon ve Ayarlar rotalarını açar. Anlat, Soru Çöz ve Kendimi Dene aynı çalışma yüzeyinde çalışır. Soru bankasında önce seçenek işaretlenir, Kontrol Et mevcut deneme kimliğine bağlı cevabı gönderir. Haber ve dünya haritası için ayrı panel yoktur.

## Cam Araç Pencereleri — 3 Aralık 2026

- Maskotun sağ tık menüsü şeffaf masaüstünde küçük iletişim balonu ve altı araç kısayoludur. Normal açılışta büyük konsol açılmaz. GLB ve iskelet değiştirilmedi, yeni karakter modeli kullanıcıdan ayrıca gelecek.
- Sohbet, çalışma, mevcut 3B ofis, günlük, telefon ve ayarlar buz mavisi cam yüzey, koyu yazı ve seçilebilir canlı vurgu renklerini kullanır. Native pencerelerde acrylic desteklenmeyince okunaklı CSS yüzeyi kalır.
- Dosya Masası aynı sohbet sahibinin seçili eklerini ve geçmişini kullanır. `Soru Sor`, `Sütunları Birleştir` ve PDF birleştirme dahil işlemler tipli dosya isteğine veri taşır; serbest sohbet cümlesi işlem şablonuna eşleştirilmez. Diğer işlemler ve serbest sohbet alanı bulunur. Araçlar açık dosya işlemini seçer, Gönder mevcut dosya IPC isteğini oluşturur. İşlem seçilmemiş serbest metin Brain’e gider. Escape işlem seçimini iptal eder. Ek seçimi ve kaldırma kullanıcıya aittir, masada ekler sonraki komut için korunur. Kullanıcı değişimi veya bağlantı kesilmesi ekleri temizler. Klasör gezgini veya ikinci dosya deposu eklenmez.
- Önizleme aynı izinli preview servisiyle ve owner/epoch çitiyle açılır. Çıktı dosyası yolu sohbet cevabında gelirse aynı önizleme düğmesi gösterilir. İşleme ait gerçek tablo/sonuç motor yanıtından gelir, UI örnek sonuç üretmez.
- Dosya Masası'na bırakılan dosya `webUtils.getPathForFile` ile gerçek yoldan alınır, en fazla 10 dosya aynı profil yükleme hattına gider; bağlantı yoksa/dosya yolu okunamazsa yerel hata gösterilir. Bırakma sırasında görünen çerçeve dosya bırakılınca kaldırılır.
- Dosya isteği gönderildikten sonra sohbet durumu yalnız "kuyruğa alındı" ile bırakılmaz; aynı owner+RID sonucu 2 saniyelik aralıklarla yoklanır, bitince geçmiş tazelenir. Kullanıcı/owner değişirse eski yoklama bırakılır.
- Model yanıtı düz metin olarak gösterilir; ham HTML çalıştırılmaz ve yeni bir Markdown renderer yoktur. Başlık, liste, kod veya tablo biçimi uygulanmaz. Çıktı kartı `open_result` çağrısında owner, RID, yol, SHA-256, boyut ve mtime kanıtını yeniden doğrular.

### Yeni Maskot ve Hareket Akışı — 3 Aralık 2026

- Son kullanıcı PBR modeli (4K renk, 2K normal ve metal/pürüz haritaları) aynı GLB girişine bağlandı. Yüz yerleşimi `face-layout.mjs` içinde ölçülüdür, eski 2K atlas varsayımı kullanılmaz. Gövdenin kaynak dokuları çözünürlüğünü korur. Yüzde eski doku parçasını küçültüp esnetme yolu kaldırıldı; göz/ağız model koordinatlarında türevle yumuşatılan shader çizgileridir. Kaynak dokudaki küçük ayrı göz adaları da yüz yüzeyi maskesiyle örtülür. Gerçek ses zarfı aynı EyeMotion sahibindedir; sessizlikte ağız kapanır.
- Kullanıcının Downloads arşivindeki 24 FBX ile önceki ikinci konuşma klibi katalogdadır. Mevcut menü ve durum IPC kanalı kullanılır. Animasyonlar yalnız ölçülen kemik kanalları eşleşince oynar, yüklenemeyen klip oturumun seçim havuzundan çıkarılır.
- Bekleme, dinleme, düşünme, çalışma ve konuşma için ayrı karışık seçim torbaları vardır. Aynı klip hemen tekrar seçilmez, son hareketlere öncelik verilmez. Konuşmadaki tekrar PCM zarfı klibi başa almaz. Döngü değişimi klip sınırında, tek seferlik jestten dönüş finished olayında yapılır.
- Danslar yalnız boşta, ilk 90–150 saniyelik bekleme sonrasında ve sonraki 100–180 saniyelik değişken aralıklarla gelir. Ses/dinleme/iş durumu dansı keser. Dans sırasında geniş render alanı açılır, geçiş sonunda normal ölçüye dönülür. Gövde geçişleri 0,32 saniye, geniş hareket geçişleri 0,55 saniyedir.
- Sayfa açılışı kullanıcının `Arm Gesture.fbx` klibini sıraya alır; açık el sola doğru alanı gösterir. `Hand Raising.fbx` katalogda El Kaldırma olarak kalır. Konuşma sırasında kuyrukta kalır, boşta bir kere oynar. Motor durumu veya gerçek izin/iş akışı değişmez. Azaltılmış hareket tercihinde sayfa jesti tetiklenmez.

- Kaynak hareketlerin 38 klibi aynı model üzerinde üç zaman noktasında görsel olarak incelendi. Dinlemede nefes/rahat/dikkatli duruş, düşünmede sakin duruş/cep arama, konuşmada iki konuşma ve açık el jestleri kullanılır. Alna el götürme, karşıya parmak uzatma ve telefonda yazma otomatik durum seçiminden çıkarıldı; elle önizlenebilir. Jestler beklemede nötr duruşa, konuşmada konuşma klibine döner. Nötr bekleyiş 18–32 saniyedir. Kaynak klibin başına eklenen sentetik baş eğimi kaldırıldı; gövde pozu FBX kanalından gelir.
- Yarım saniyelik Waving ve 1,4 saniyelik Walking kaynakları üç sonlu döngü oynar; hız ve kemik kanalları değiştirilmez. Son çevrim sonunda nötr duruşa geçer. Diğer tek seferlik klipler bir kez, sürekli durum klipleri durum boyunca oynar.

### Sürüklerken Boyut ve Gösterme Sonrası Hareket — 3 Aralık 2026

- Otomatik dans/normal alan değişimi sürükleme sırasında native pencereyi yeniden boyutlandıramaz; son istek bırakmada uygulanır. Aynı sürüklemede başlayıp biten dansın eski genişleme isteği tutulmaz. Bırakmada geri dönüş, taşınmış konumu korur. Sürükleme motor/konuşma komutu göndermez.
- Kamera FOV'u geniş alan bayrağını beklemek yerine gerçek viewport yüksekliğini son açık normal boyuta oranlar. Native resize bildirimi layout IPC'sinden önce gelse de karakterin izdüşüm boyu korunur; kullanıcının açık boyut seçimi yeni referans olur. Model/FBX ölçeği değiştirilmez. Gerçek Windows/çoklu DPI monitör testi ayrıca açıktır.
- Gerçek sürüklemede yalnız gövde mixer'ı, gövde geçişi ve boşta hareket saati geçici durur; göz/ağız ve gerçek ses zarfı güncellenmeye devam eder. Bırakma, pointer cancel veya capture kaybı tutmayı bitirir. Dinleme/konuşma/iş durumunun sahibi yine mevcut motor kanalıdır.
- Ekranı gösterme klibi bittikten sonra 3–5 saniye nötr bekleyiş ve kullanıcı kaynaklarından etrafa bakma/cep arama/yerinde yürüme karışımından bir hareket gelir. Gösterme sürekli tekrarlanmaz; konuşma/dinleme/işe geçiş bu devamı temizler. Diğer jestlerin 18–32 saniyelik sakin aralığı ve dans sınırları korunur.
- Regresyon: gerçek Electron ana süreç handler'ı mock pencere üzerinde sürüklerken büyümeyi önce yeniden üretti; erteleme, son isteğin üstünlüğü ve taşınmış konuma geri dönüş doğrulanır. Kamera izdüşümü ve gösterme sonrası akış mevcut Node gruplarında kilitlidir. `scripts/check_mascot_drag.cjs` isteğe bağlı Chromium kontrolü gerçek GLB/FBX oynatıcısında alfa sınırlarını ve tutma/bırakma karelerini karşılaştırır; Brain/Core veya gerçek cihaz çağrısı yapmaz.

### Yüz Ve Renk Kalitesi — 3 Aralık 2026

- Kaynak 4K PBR dokusu korunur; varsayılan dengeli palet kullanıcının referansındaki soğuk kırık beyaz, antrasit ve turkuaz tonlarını uygular. Özgün renk seçimi de kalır. Neutral tone mapping ve daha düşük çevre/dolgu ışığı beyaz kumaş kıvrımlarını ve turkuaz ayrıntıları korur; dengeli renk seçimi kalır. Yüz ışığı tone mapping sonrasında uygulanır, pastel renge kaymaz.
- Kaynak GLB dosyası, iskelet ve FBX hareketleri değişmez. Kabartılı eski yüz işaretlerinin 357 köşesi yalnız runtime geometrisinin kopyasında komşu siyah yüz yüzeyine oturtulur; kaynak köşe koordinatları birebir eşleşmeden uygulanmaz ve en büyük düzeltme 0,016 model biriminden küçüktür. Ölçülü model-yerel yüz işaretleri UV eğrilmesi ve sprite kesilmesi olmadan cilde bağlı kalır. Her karede doku yüklemek yerine yalnız iki göz ve ağız uniform değerleri güncellenir. Eski göz maskesi dosyası, shader/sprite yolu ve atlas dönüşüm yardımcıları kaldırıldı.
- 600×800 gerçek oynatıcı görüntüsünde açık/kırpılmış göz, açık/kapalı ağız ve kaynak kumaş ayrıntıları karşılaştırıldı. Yerel bir test konuşmasının PCM kaydı mevcut mascot_audio_meter ile ölçülüp mevcut durum girişine verilerek 24 kare/saniye önizleme kaydedildi. Bu örnek native Windows ses kabulü değildir; normal ağız girişi yine gerçek VoiceLane ses seviyesidir.

- Referans göz stili: yüksek ve kalın yuvarlak kavis + her gözün içindeki ayrı ışık noktası geri getirildi. Kavis kapanırken nokta da söner; tek göz kırpmada yalnız ilgili taraf etkilenir. Yumuşak turkuaz hale, kısaltılmış kalın gülümseme ve yüzün hafif koyu yüzey parlaması referansa göre çizilir. Pantolon/eldiven orta koyu tonları doku kontrastını koruyarak koyulaşır.
- Pantolon ve ayakkabının nötr koyu parçaları model-yerel bölge maskeleriyle ayrıca antrasite çekilir. Cilt duruşu yerine kaynak vertex konumu kullanıldığı için hareket sırasında palet kaymaz. Kırık beyaz burun/bağcık/taban ve turkuaz parçalar renk/parlaklık maskesiyle korunur. Özgün renk modunda bu bölgesel ayar uygulanmaz.
- Sweatshirtte kaynak haritalara en çok 8× anizotropik filtre uygulanır. Açık üst kumaşın malzemesi daha mat, ince normal pürüzleri daha dengeli; kaynak dikiş/gölge tonlarının kontrastı hafifçe artırılır. Cep, manşet ve alt ribana ayrıntıları yeniden çizilmez; GLB doku/normal verisi korunur. Ölçülü fermuar çekme parçasındaki sıcak renk gümüşe nötrlenir. Bu kumaş/renk ayarları dengeli modda etkindir.


### Araç Görünümlerinin Yeniden Kurulması — 3 Aralık 2026

- Eski `compact-ui.css` görünüm katmanı kaldırıldı; yalnız yapısal/güvenli görünürlük kuralları kaldı. Workspace, Ayarlar, Telefon ve ofisin önceki koyu stilleri temizlendi. Tek renk, yazı, kart, düğme ve odak sistemi `design-system.css` sahibindedir. Kullanılmayan başlık fontu ve lisans varlığı kaldırıldı; bütün araç pencereleri Segoe UI/sistem fontunu kullanır. Aynı kapüşonlu vektör simge, beş vurgu paleti ve gerçek modelden alınmış Ayarlar önizlemesi yereldir, ağdan görsel/font indirilmez.
- Native araç pencerelerinde gizli OS başlığı + Windows titleBarOverlay gerçek küçült/büyüt/kapat kontrollerini sağlar. HTML sahte pencere kontrolleri çizmez; sağ üst alan native düğmeler için ayrılır. Başlık sürüklenebilir, kontroller sürükleme alanı dışındadır. Acrylic desteği bulunmayan ortamda okunabilir cam CSS malzemesi kalır. Maskotun şeffaf penceresi ve GLB/FBX/yüz/renk davranışı değiştirilmedi.
- Sohbette tek ince araç sırası; Geçmiş, Dosya Masası, Çalışma Modu görünür. Yeni sohbet, işi durdurma ve cihaz araçları Diğer içinde; diğer workspace rotaları üstte Araçlar açılır menüsündedir. Tek satırlı ek/mikrofon/gönder alanı alt kenardadır. Eklenen dosyalar, seçili ekler, serbest dosya komutu ve owner/epoch çitleri aynı sohbet sahibindedir. Araç tıklaması kendiliğinden dosya komutu göndermez.
- Çalışma yeniden kuruldu: üstte kaynağı seç / kaynak ekle; tek çalışma kağıdında solda kaynak ve sayfa kontrolleri, sağda gerçek anlatım ve Anlat/Soru Çöz/Kendimi Dene. Anlatım araçları ve Geçmiş ve İlerleme katlanır. Kaynak seçimi, bölge seçimi, matematik çizimi, soru denemesi, kaynak ekleme ve özgün dosya geri yükleme mevcut API'lerdedir. Kaynak içeriği, kullanıcı metni ve konuşma yanıtına başlık biçimi uygulanmaz.
- Günlük: program, gerçek görevi tamamlayan onay kutuları ve son kayıtlı not birlikte görünür. Ekle aynı etkinlik/görev/not sahiplerini kullanır. Ekran/PC'de isteğe bağlı önizleme alanı solda daha geniştir; gerçek konuşma sağda rehber olarak kalır. Paylaşımı kapat ile yalnız paneli kapat farklı mevcut eylemlerdir. PC görev başlatma/izinler Gelişmiş içindedir.
- Mesajlar alıcı ve düzenlenebilir cevap taslağına odaklanır. Gönder hâlâ kullanıcı onayı ve mevcut WhatsApp sahibini gerektirir; gelmeyen mesaj, teslimat veya başarı üretilmez. Telefon eşleştirme kartı önce, bildirim/kamera yalnız gerçek snapshot bağlıysa, ağ seçenekleri aşağıdaki Gelişmiş'tedir. Telefon bağlı olması PC'den dosya gönderme yeteneği uydurmaz.
- Ayarlar aynı dört kategori ve gerçek ayar sahiplerini kullanır. Ses ve Görünüm'de beş renk, gerçek maskot boyutu/üstte tutma, mikrofon ve konuşma sesi öne çıkar; teknik ses motoru Gelişmiş'tedir. Ekip aynı isteğe bağlı etkileşimli 3B ofistir; üç ana sekme ve seçilen uzmanın gerçek işi/ayarları korunur.
- Doğrulama: 12 üst düzey masaüstü/belge grubu (21 izole Python ve 27 Node masaüstü grubu dahil) geçti; 96 dosyalı gerçek dağıtım iki kez doğrulandı. `scripts/check_desktop_design.cjs` gerçek kaynak HTML/CSS/JS'sinde başsız Chromium ile 54 kontrolü geçti; 740×520 alt sınırında Çalışma eylemlerinin kesilmemesi, açık anahtarların etkin gösterimi ve telefon kartlarının çakışmaması da doğrulandı. Tarayıcı taşıyıcısındaki belge, soru, takvim, ayar ve telefon verileri açık test verisidir; gerçek Windows veya hizmet kabulü değildir. Native Windows camı/pencere kontrolleri, gerçek mikrofon/telefon/kamera ve kullanıcı görsel kabulü ayrıca açıktır.


### Birleşik Kalite ve Kaynak Kontrolü — 3 Aralık 2026

- Güncel main + cam araç görünümü + maskot düzeltmesi aynı adayda test edilir. Ayrı maskot düzeltmesi cam arayüz PR'ına dahil edilir; eski sonuç yeni SHA kabulü sayılmaz. Ayrıntı ve cihaz kabul sınırı: `docs/DESKTOP_QUALITY_REVIEW_2026-12-03.md`.
- Ekran/PC veya Mesajlar açıkken Dosya Masası dikey rayı konuşmayı sıkıştırmaz: aynı ekler küçük görünür/seçilebilir bölgede kalır. Kapatınca tam dosya işlem alanı geri gelir. Önizleme yüksekliği görev girişi ve tek dosya eylemlerini kesmez; içerik ve dosya sahipleri değişmez.
- Ofiste pause yalnız insan/nesne simülasyon saatini durdurur. Kamera damping'i, yeniden boyutlandırma ve görsel saat değişimi dirty kare olarak çizilir; boşta paused/gizli görünümde GPU çizimi yoktur. Aktif animasyon/elle ilerletme gölge haritasını yeniler; kamera-only karede gölge tekrar hesaplanmaz. Görüntü çözünürlüğü, AA ve gölge kalitesi azaltılmaz.
- Ofis kapatılırken geometri, malzeme ve doğrudan doku alanları benzersiz kümelerle bir kez dispose edilir; çizgi kaynakları ve ışık gölge hedefleri de kapsanır. Dispose idempotenttir ve yalnız ofisin WebGL context'i kaybettirilir. Yeniden açılış bir yeni canvas/context sahibidir; maskot renderer'ına dokunulmaz.
- Gerçek tarayıcı kontrolü kaynak sahnede kamera dönüşünü duraklatılmışken doğrular, boşta çizimin durduğunu sayar ve üç aç/kapat döngüsünde tek/sıfır tuval + GC sonrası sınırlı JS heap'i ölçer. Toplam native RAM/VRAM veya Windows GPU kabulü değildir.

## Dengeli Ofis Yerleşimi Ve Tabela — 3 Aralık 2026

- `office/layout.mjs` görsel yerleşimin tek sahibidir: yönetim arka sırada ortada, dinlenme/arşiv iki yanında eşit hücrede; uzman odaları eşit genişlikte sıralanır. Oda asgari ölçüleri korunur. İki taraflı yatakhane ana binayla aynı ön/arka hizadadır; kapı açıklıkları gerçek hareket yolu ile aynı oda derinliğini kullanır. Üye/uzman kimlikleri, ekip işi ve hareket durumunun sahipleri değişmez. Varsayılan kamera 45° izometriktir.
- Duvar markası büyük beyaz `Jarvis` yazısı ve turkuaz kapüşon/yüz amblemidir. SVG'de açık piksel boyutu vardır: Chromium WebGL'de yalnız viewBox içeren SVG yüklenmiş görünse bile boş doku üretebiliyordu. Resim sonradan yüklendiğinde duraklatılmış sahne bir dirty kare çizer; kapatılmış sahneye geç gelen doku bırakılır.
- Geometri regresyonları 0–8 bölümde merkezleme, oda minimumları, çakışmama ve bina hizasını; yaşam döngüsü testi geç logo/kapanışı doğrular. Gerçek Chromium kontrolü SVG'yi WebGL'de çizip beyaz ve turkuaz piksellerini sayar. Gerçek çalışan arayüzden alınan örnek ekranın uzman verileri test taşıyıcısından gelir; fiziksel Windows kabulü değildir.

### Maskotun Kullanım İpuçları — 3 Aralık 2026

- `mascot-coach.cjs` sabit, gerçek UI yeteneklerini anlatan kısa ipuçlarını yerel olarak seçer; model/ses/API çağrısı veya sohbet kaydı üretmez. İlk ipucu dahil aralar rastgele 30–60 dakikadır. Kaçan ipuçları birikmez; görülmemiş havuz tükenmeden tekrar yoktur.
- Yalnız bağlı, görünür, hazır ve boşta masaüstü maskotunda çıkar. Konuşma/yanıt, dinleme/iş, sürükleme, yakalama, menü veya açık araç penceresi önceliklidir; ipucu kesilir, sonrasında en az 20 saniye sakinlik gerekir. Mevcut yanıt baloncuğunun sahibi ve önceliği korunur.
- Aynı küçük baloncukta en az 18 saniye; uzunluğa göre en çok 30 saniye okunma süresi vardır. Üzerinde fare tutulursa süre durur; ayrılınca en az 6 saniye kalır. Anladım kapatır. İpuçlarını Kapat, sağ tık ve Ses ve Görünüm > Kullanım İpuçları aynı tercihtir.
- Etkinlik tercihi ve yalnız sabit ipucu kimlikleri Electron userData/mascot-coach.json dosyasına sırayla, geçici dosya + yeniden adlandırma ile yazılır. Kullanıcı içeriği tutulmaz. Timer 1 saniyelik unref zamanlayıcıdır; kapanışta temizlenir. Baloncuk odağı almaz; yalnız ipucunda fare alır. Eylem IPC’si baloncuğun kendi ana frame’i ve tip türüyle sınırlıdır.
- Zaman saati enjekte edilen testler 30/45/60 dakika sınırlarını, okunma/hover süresini, kesilme ve tekrar önlemeyi, tercihin geri yüklenmesini doğrular. Gerçek ana süreç baloncuk/seçenek/IPC fonksiyonları ayrıca test edilir. Masaüstü zorunlu paketine 28. Node grubu olarak bağlıdır. Fiziksel Windows yerleşimi ve kullanıcı kabulü ayrıca açıktır.

### Ana Menünün Dairesel Düzene Dönüşü — 4 Aralık 2026

- Kart ızgarası, büyük Hazırım paneli ve sağa itilmiş maskot kaldırıldı. Tek dairesel menü sahibi `style.css` + `hud.js`dir; ortak araç tasarım dosyasında ikinci HUD görünümü yoktur. Menü alanı saydamdır. Sohbet/Çalışma/Ekip solda, Günlük/Telefon/Ayarlar sağda altı küçük daireyle modelin çevresindedir; altta tek ince komut çubuğu kalır. Ses/mikrofon küçük kontrolleri gerçek frame bayraklarından gelir; bilinmiyorsa kapalı varsayılmaz, kontrol devre dışıdır.
- Normal maskotun aynı canvas/GLB/FBX/kamera sahibi korunur. Menü açılıp kapanınca yeni model/renderer kurulmaz; mevcut kamera FOV ve native boyut/konum geri dönüşü kullanılır. Kartlara miras kalan kare aspect-ratio ile sınırsız grid büyümesi yolu emekli edildi. Sohbete geçiş açık Sohbet eylemidir; yazmak/göndermek kendiliğinden sohbet penceresi açmaz. Mevcut pick/draft/send ve route IPC değişmedi.
- `scripts/check_radial_menu.cjs` gerçek modelle 1.5× cihaz piksel oranında saydam zemin, altı eşlenmiş daire, 420×340–1100×750 arası beş boyutta kesilmeme/taşmama, canvas kimliği, maskot piksel boyutu, rotalar, gönderim ve gerçek ses/mikrofon bayraklarını sınar. Kaynak HTML/CSS/JS görüntüsü test taşıyıcısıyla alınır. Fiziksel Windows DPI ve kullanıcı görsel kabulü ayrıca açıktır.

### Tek Menü Ve Temalı Onaylar — 4 Aralık 2026

- HUD/Sohbet/Ekip/Ayarlar/Telefon açılışı ana süreçte tek seçim sırasını kullanır. Önceki araç gizlenir; aynı pencere ve taslaklar yeniden kullanılır. Geç tamamlanan eski yükleme yeni seçimin üstüne çıkamaz. Ekran yakalama yalnız seçili yüzeyi geri getirir, önbellekteki bütün araçları yeniden göstermez.
- `ui-dialog.js` ve ortak cam CSS’i çalışan Jarvis’in onay/bilgi kutularının tek sahibidir. Telefon, Ayarlar, Sohbet, Çalışma, Günlük ve Ekip native confirm kullanmaz. Dosya bırakma soruları, tanılama ve çalışma zamanı pencere hataları da aynı temalı kutudadır. OS dosya seç/kaydet ve arayüz yüklenemeyen başlangıç hata kutusu native kalır; bunlar Jarvis bildirim görünümü değildir.
- Bir yüzeyde tek onay vardır; yenisi eskisini iptal eder. Vazgeç/Escape/Enter varsayılanı, pencere kaybı, menü geçişi ve bağlantı kaybı onay üretmez. Ana frame/tek kullanımlık istek kimliği ve düğme aralığı kontrolü native isteğin cevabını sınırlar. Metinler textContent ile gösterilir. Onaydan sonra profil/bağlantı/kaynak bağlamı tekrar kontrol edilir; işlem sahipleri ve Core onayları değiştirilmedi.
- Gizlenen araç kendi pending onayını kapatır; native bildirim eylemleri yeni pencere seçiminde iptal edilir. Yalnız gezinti açılır menüleri tekil açılır; kullanıcı formu olan genel detay bölümleri topluca kapatılmaz.
- Gerçek main handler regresyonu yavaş yükleme yarışı, tek görünür pencere, yeniden kullanım, yakalama geri dönüşü ve bildirim cevabı sınırlarını sınar. Gerçek HTML/JS tarayıcı kontrolü Telefon’daki etkin eylemin açık onaydan önce gönderilmediğini, profil değişiminde durduğunu; dört araçta tek kutu, beş palet ve klavye/odak iptalini sınar. Fiziksel Windows kabulü ayrıca açıktır.

- Sohbette üç nokta ve açılır Diğer listesi kaldırıldı. Geçmiş/Dosya Masası yanında Ekran/PC, Mesajlar, Yeni Sohbet ve İşi Durdur doğrudan düğmedir; Çalışma Modu sağdadır. Dar pencerede araçlar taşmak yerine sarılır. Eylem/veri sahipleri değişmedi.
- Telefonun QR penceresi ortak modal malzemesi, başlık, logo ve ölçüleriyle çizilir. Kapatma 32 px ikon düğmesidir; uzun açıklama düğmeyi uzatmaz. İçerik dar yükseklikte kendi alanında kayar, QR kare ve siyah/beyaz kalır. Escape, dış alan ve açık menü değişimi kodları/süreyi temizler; Tab odağı eşleştirme içinde kalır. Süre ve tek kullanımlık kod üretimi mevcut backend sahibindedir.

### Çalışma Ve Sohbette Okuma Alanı — 4 Aralık 2026

- Ortak çalışma penceresi ekran çalışma alanını aşmadan 1280×840 açılır; Ofis/Ayarlar/Telefon 1040×690 kalır. Native büyütme/yeniden kullanım ve tek görünür pencere sahibi değişmedi.
- `workspace-room.js` ekran geometrisi ve görüntü sığdırmanın tek sahibidir. Çalışmada kaynak ilk açılışta %60, sohbet dosya önizlemesinde konuşma %52 pay alır. Ayırıcı sürükleme, sol/sağ oklar, Home ve çift tıklama ile değişir; yalnız sınırlı oranlar yerel tercihe yazılır. Kaynak/mesaj içeriği depolanmaz, yeni servis/model isteği yoktur.
- Sayfaya Sığdır belgenin tamamını; Genişliğe Sığdır okunabilir genişliği kullanır. Yakınlaştırma aynı görüntüyü ve okuma yerini korur. Belgeyi Büyüt tek okuma alanına, İki Alan/Sohbetle Birlikte önceki düzene döner. Çalışma yanıtı aynı kaynak sayfasının kaydırma yerini ve seçili bölgesini korur; değişen belge/sayfaya eski konum aktarılmaz. Region koordinatı gerçek görüntüden normalize edilir.
- Çalışmanın büyük işlem düğmeleri ve boşlukları küçüldü; Geçmiş ve İlerleme üst araç sırasındadır. Sohbette uzun yanıtlar otomatik kesilmez. Önizleme açıldığında dosya listesi kompakt kalır; Ekran/PC veya Mesajlar geçici gizlenir, önizleme kapanınca aynı panel geri gelir. Belge hakkında mesaj göndermek açık önizlemeyi kapatmaz. Owner/epoch/bağlantı kaybı ve geç yanıt çitleri korunur.
- `test-workspace-room.cjs` zorunlu masaüstü paketine bağlıdır. `scripts/check_workspace_room.cjs` gerçek HTML/CSS/JS'de fit, ayırıcı, odak/geri dönüş, seçim/okuma konumu, gönderim, panel geri dönüşü ve üç pencere boyutunu sınar. Örnek taşıyıcı gerçek Windows PDF/model kabulü değildir; fiziksel DPI ve kullanıcı kabulü açıktır.

### Referans Görsele Göre Sol Yay Menüsü — 4 Aralık 2026

- Önceki iki yana dağılmış altı daire yerleşimi emekli. Ana menü `style.css`/`hud.js` içinde tek soldaki yay sahibidir: Sohbet turkuaz, Çalışma eflatun, Ekip şeftali, Günlük açık sarı, Telefon açık mavi, Ayarlar pembe simge; koyu saydam cam etiket, beyaz kenar ve ince turkuaz yay. Masaüstü zemini tamamen saydam kalır. Yeni arka plan/kapak görseli veya ikinci maskot kurulmaz.
- Gerçek GLB/canvas/FBX aynı kalır. Ana menü en çok 900×500, alan küçükse ekrana sığar; maskotun yeni sahne merkeziyle native konum hesabı eşleşir, normal/model piksel boyutu korunur. Altı eylem solda; kısa konuşma ve ince yazı çubuğu sağdadır. Küçük ekranda yazı çubuğu alta geçer. Ses/mikrofon gerçek frame bayraklarıyla gösterilir.
- Hızlı gönderim mevcut owner-bound sohbet köprüsüdür; gönderince menü açık kalarak gerçek yanıtı gösterir. `demo:hud-caption` yalnız ana süreçten, etkin bağlantının mevcut reply/speech verisiyle ve değişince yayımlanır; PCM/3B frame gövdesine metin eklenmez. Önizleme en çok 1200 karakterdir; tam yanıta tıklama mevcut sohbeti açar. Başarılı yerel gönderim soru baloncuğunu doldurur. Kullanıcı veya bağlantı değişimi eski soru/yanıtı temizler. Örnek toplantı cevabı ürün kodunda yoktur.
- `scripts/check_radial_menu.cjs` gerçek GLB ile 1.5× DPR’de beş boyutta saydamlık, altı yatay simge/etiketin sol yayda çakışmaması, normal menü/geri dönüş piksel boyutu, tek canvas, gönderim/rota, gerçek ses/mikrofon ve baloncuk kullanıcı temizliğini ölçer. Native owner, tek gönderim ve eski menü çitleri zorunlu testte kalır. Fiziksel Windows/DPI ve kullanıcı görsel kabulü açık.

### Mesaj Sonrası Boyut, Fermuar Ve Sürükleme — 4 Aralık 2026

- Kullanıcı kaydı büyümüş maskotla başlıyor; büyümenin başlangıç anı kayıtta yok. Normal kamera referansı artık native pencerenin o anki yüksekliğinden türetilmez. `sizeScale` + ekran çalışma alanı tek boyut sahibidir; renderer hazır olduğunda, menü açıldığında ve dönüşte yayınlanır. Eski büyümüş ölçü geri dönüşte normal boyuta dönüştürülür. Menü açıkken geç gelen açık boyut tercihi menü penceresini yeniden boyutlandırmaz; kayıtlı normal boyutu günceller. Dans/geçiş ertelemesi ve profil bağlı gönderim yolu değişmedi.
- Gerçek GLB’nin fermuar çekme parçası altı bağlı ada/141 köşedir; kaynağın kalça ağırlığı üst gövdeyle ayrık hareket ettiriyordu. `garment-skin.mjs`, model köşe sayısı/141 rest koordinatı/Spine2 ismini doğrulayıp yalnız runtime geometri kopyasının skinIndex/skinWeight alanlarını bu göğüs kemiğine bağlar. Kaynak GLB, konum, UV, normal, doku, diğer gövde ağırlıkları ve FBX dosyaları değişmez. Yüz geometrisi düzeltmesi bu bağları korur.
- Pointer hareketleri bir animasyon karesinde tek move IPC’ye birleşir; bırakmada son konum iptal edilmeden önce uygulanır. Native süreç konumu tam sayıya yuvarlar, aynı x/y isteğini yeniden setPosition yapmaz; DWM/DPI konumu bir piksel farklı döndürse de tekrar düzeltme döngüsüne girmez; animasyonlu pencere taşıması istenmez. Gövde yalnız gerçek sürüklemede donar; göz/ses ve bırakınca kaynak hareketin devamı korunur.
- Zorunlu `test-mascot-layout.cjs`: bozulmuş 900×1190 ölçü, menü/dans/normal dönüş, menü sırasında geç boyut ayarı, kesirli koordinat, aynı konumu yirmi kez isteme, pointer burst/final flush sınırları. `test-garment-skin.mjs`: gerçek GLB’nin hatalı ilk bağı, 141 doğru göğüs bağı, değiştirilmemiş kaynak/geometri/gövde ve model eşleşmeme çiti.
- `scripts/check_mascot_drag.cjs` gerçek GLB/FBX ile normal/geniş/geri dönüşte 309/309/309 piksel ölçtü. Oynayan fermuar 141 köşede gerçek Spine2 matrisini <1e-5 hatayla izledi; tutulan gövde farkı 0, bırakınca hareket devam etti. Test taşıyıcısındaki model getter yalnız gözlem içindir, ürün runtime’ına eklenmez. Bu test fiziksel Windows/DWM titremesi kabulü değildir; kullanıcının PC’sinde aynı akış ayrıca açıktır.

### Geçmiş Yönetiminin Sohbete Taşınması — 4 Aralık 2026

- Sohbet → Geçmiş açıldığında aynı konuşma alanında gün seçimi/filtresi, Günü Sil, Tüm Geçmişi Sil ve Sohbete Dön görünür. Normal sohbette ek şerit yoktur. Günler mevcut sınırlı geçmiş okumasından gelir; ikinci kayıt deposu yoktur. Gün silme onayı, seçilen tarihin bütün kayıtlarını kapsadığını açıkça yazar. Yeni Sohbet kısa bağlamı sıfırlar; kayıt silme eylemi değildir.
- Ayarlar’daki `historyPanel` ve kişisel ayar snapshot’ının geçmiş okuması kaldırıldı. Sohbetteki iki yeni dar IPC eylemi, ana frame/alan/confirmed kontrollerinden sonra mevcut settings conversation_delete/conversation_clear operasyonlarına çevrilir. WebChat/history, profil pinleme, tarih doğrulama ve gerçek silme/reset sahibi değişmez; renderer genel settings operasyonu çalıştıramaz.
- Onay kullanıcı/epoch/gün/aktif geçmiş görünümüne bağlıdır; iptal, bağlantı kaybı, kullanıcı veya görünüm değişimi silme üretmez. Eski pending okuma tamamlanmadan mutasyon başlamaz; yanıtta owner/success tekrar kontrol edilir. Hata başarı sayılmaz. Silme sonrasında gerçek geçmiş yeniden okunur. Gönderilmemiş metin ve ekler silinmez.
- `scripts/check_chat_history.cjs`: 27 gerçek DOM kontrolü; gün filtresi, onaydan önce sıfır çağrı, iptal, tek onaylı istek, hata, kullanıcı/bağlantı değişimi, taslak koruma, tam temizleme, Yeni Sohbet ayrımı, 740/1040/1280 genişlikte dosya masasıyla okunabilir alan ve eski ayar panelinin yokluğu. Native dar adaptör, yetkisiz gönderici, onay tipi/ek alan ve ortak backend tarih doğrulaması zorunlu testtedir. Gerçek kullanıcı kayıtları testte silinmez.

- Aynı turdaki toplu kontrolde 12 zorunlu grup, 70 genel arayüz, 28 geniş okuma, beş boyutlu gerçek model menüsü ve gerçek GLB/FBX sürükleme/fermuar kontrolü yeniden geçti. Boyut ölçümünde sabit süre yerine gerçek fade bitişi gözlenir; karşılaştırılan poz aynıdır. Test introspection getter’ları yalnız tarayıcı taşıyıcısındadır.

### Masaüstü Menü Markası — 4 Aralık 2026

- HUD kapatma X’i ve kullanılmayan olay/CSS kaldırıldı. Kapüşon logosu/isim normalde 44/24 px, dar menüde 32/18 px ile görünür; gerçek ses/mikrofon kontrolleri aynı başlıkta kalır. Menü, mevcut Escape ve boş alan davranışlarıyla kapanır.
- Mevcut gerçek GLB tarayıcı kontrolü beş boyutta logo/ad görünürlüğü, başlık öğelerinin çakışmaması ve Escape ile normal maskota dönüşü kapsar. Windows fiziksel kabulü ayrıca açıktır.

### Pencere Kenarında Sunum Ve Tam PDF Gezintisi — 4 Aralık 2026

- Aynı native maskot penceresi seçili Sohbet/Çalışma/Günlük/Ekip/Ayarlar/Telefon penceresinin alt sağ iç kenarına child olarak bağlanır; ikinci GLB/canvas/renderer yoktur. Pencere taşıma/boyut değişimini izler, küçültme/gizlemede kaybolur, kapanınca masaüstündeki önceki normal konum/boyut ve fare davranışı geri gelir. İçeride fareyi alttaki araca geçirir. Açık boyut tercihi canonical model yüksekliğini korur; ana menü geçişi eski parent bağını kaldırır.
- `demo:presentation` active bayrağı yalnız native yüzey sahibinden gelir. Verilen `gesture.fbx` değiştirilmez; orijinal klibin 1.1 saniyesindeki açık avuç duruşu pencere açık/idle iken tutulur. Dinleme/düşünme/çalışma/konuşma önceliklidir; idle dönüşünde sunum geri gelir. Aynı durum kareleri pozu baştan oynatmaz; kapatma duruşu serbest bırakır. Azaltılmış hareket tercihi korunur.
- Yoğun PDF sayfasının kayıpsız PNG’si RPC sınırını aşabiliyordu. `study_preview.image_url` 1.2 milyon karakter önizleme bütçesi içinde önce PNG, gerekirse yüksek kaliteli JPEG üretir; yalnız son çare boyut azaltır. 1.5 MB RPC sınırı yükseltilmez. Özgün PDF, model için kullanılan sayfa ve seçim kimliği aynı kalır. Geçici sayfa hatasında önceki görüntü/sayfa/seçim korunur; yeniden ilerlenebilir.
- Kaynak GLB/FBX ile tarayıcı kontrolü sunumun tutulmasını, dinleme/dönüş/kapatmayı; native lifecycle testi iç sınırları, taşıma, küçültme/geri dönüş, tek pencere, boyut tercihi ve masaüstüne dönüşü doğrular. Yedi sayfalık gerçek PDF’de ayrıntılı altıncı sayfa dahil yanıt bütçesi kontrol edilir. Kullanıcının özgün PDF’si ve fiziksel Windows child-window/DPI kabulü ayrıca açıktır.

- Masaüstü hızlı mesaj girişinde `input:focus-visible` iç dikdörtgeni kaldırıldı; `hud-composer:focus-within` dış yuvarlak çubuğu vurgular. Düğmelerin klavye odak çizgisi korunur. Gerçek menü tarayıcı kontrolü yazarken input outline olmamasını doğrular.

- 4 Aralık menü aralıkları: Sekmelerin ayrı yüzde koordinatları kaldırıldı. `hud.js` aynı SVG yayının ekrandaki normalini kullanarak simge dış kenarını yaydan 12 px açık tutar; sıralar eşit düşey adımla iner, boşluk en az 8 px’dir. Dar görünümde yazı çubuğu için 10 px boşluk korunur. Ölçüm yalnız açılış/boyut değişiminde yapılır; animasyon karesi döngüsü yoktur. Hover sekmeyi hizadan çıkarmaz. Gerçek tarayıcı kontrolü beş boyutta en yakın yay mesafesini ve satır aralıklarını ölçer.

### Ayarlar Gezinme Ve Yerleşim Kontrolü — 4 Aralık 2026

- Yeni bölüm seçimi önceki uzun formun kaydırma konumunu taşımaz; bölüm baştan açılır. Yenile native başlıkta sabittir, açık ayrıntı panellerini ve okuma konumunu korur. Bölüm başlığı içerikte sabit kalır. Kişiselleştirme/Sistem, Genel menüsünü etkin gösterir ve Genel Ayarlar geri düğmesi sunar; dört ana bölüm korunur.
- Boyut/Maskot/Renk/Palet araması Ses ve Görünüm’e gider. Diğer gerçek ayar terimleri dizine eklendi; sonuç ilgili paneli açıp alanı başlığın altında gösterir. Arama eski yüklemenin yenileme kilidini bırakır; geç yanıtın bölümü değiştirmesi epoch çitiyle engellenir. Okuma başarısızsa hata görünür ve Yenile ile tekrar denenebilir.
- Dar içerikte uzun seçiciler ve metin-kaydet satırları alta geçer; ayar adı ile kontrolün erişilebilir bağı vardır. Uzun cihaz/ses adları başlık ipucunda tam okunur. Form sütunu küçülebilir, özetler kırılır, onay kutuları hizalıdır. Uzun hata alt bilgisi kendi sınırlı alanında kayar; bütün ayar gövdesini kapatmaz.
- `scripts/check_settings_layout.cjs` gerçek HTML/CSS/JS’yi altı bölüm ve 1040/740/600 genişlikte açar: kesilmeme, gezinme/yenileme konumu, bağımsız form/draft, özel API parametreleri, arama paneli, geri dönüş, uzun hata, renk menüsü, bağlantı kaybında onay iptali ve okuma hatasından yeniden deneme. Taşıyıcı gerçek hesap/anahtar/cihaz değiştirmez. Backend/Core ve yerel ayar sahipleri değişmez; fiziksel Windows kabulü ayrıca açıktır.

### Diğer Araç Ekranlarının Genel Kontrolü — 4 Aralık 2026

- Sohbet/Çalışma/Günlük başlığındaki `top-right` araçları artık CSS ile topluca gizlenmez; mevcut Yenile ve Ayarlar/Ekip’e Geri eylemleri erişilebilirdir. Eylem sahipleri değişmez. Ortak alt bilgi uzun durum/hata metninde en çok 70 px alır, metin kendi alanında kayar; sohbet/çalışma/telefon gövdesi sıfıra inmez. Ayarlardaki aynı sınır ortak tasarım sahibine taşındı.
- Günlük, aynı bağlantı dönemi/sahip/sekme/gün/ay için mevcut liste kaydırmasını yeniden çizimde korur. Yeni sekme veya sahip eski okuma yerini almaz; form taslaklarının mevcut sahibi korunur. Yalnız canlı DOM sunum verisi tutulur.
- Ekipte farklı uzman seçimi detay kartını, düzenleme düğmesi formun ilk alanını görünür alana getirir. Yeniden gelen aynı seçim/durum karesi formu kaydırmaz. Sekme değişimi üstten başlar, düzenlemeden Vazgeç detay başlığına döner. Model, uzman kayıtları ve görev/izin sahipleri değişmez.
- Telefonun native yüzey gizleme olayı kamera önizlemesini ve QR’ı durdurur. Bekleyen kamera cevabı önizleme dönemiyle reddedilir; pencere yeniden gösterildiğinde paylaşım kendiliğinden başlamaz. Mobil kamera sunucusu ve izinleri değişmedi.
- `scripts/check_screen_edges.cjs` bu hataları gerçek DOM’da üretir: Günlük Yenile görünürlüğü/okuma konumu/sekme dönüşü, uzun sohbet-çalışma-telefon hatası, native gizleme sonrası geç kamera yanıtı ve uzman editörünün görünürlüğü/taslağı. Test taşıyıcısı gerçek mesaj/görev/hesap/cihaz işlemi yapmaz. 70 genel ekran, 28 okuma alanı, 27 sohbet geçmişi ve temalı onay tarayıcı kontrolleriyle birlikte değerlendirilir. Fiziksel Windows kabulü ayrıca açıktır.

### Maskotun Şeffaf Alanlarında Fare Geçişi — 4 Aralık 2026

- Şeffaf native pencere varsayılan olarak fareyi alttaki pencereye geçirir. Renderer yalnız görünen model geometrisi veya gerçek HUD kontrolü altındaki imleç için `demo:pointer-hit` boolean’ı gönderir; ana frame/sender/tip doğrulaması ve tekrar durumunda native çağrı atlama vardır. Windows `forward:true` mousemove olayları ve yerleşim sonrası native imleç probu, geçiş açıkken geri giriş sağlar. Sentetik tıklama veya başka pencereye fare/klavye komutu üretilmez.
- GLB/iskelet/FBX/kamera/renk değişmez. CPU seçim proxy’si aynı geometri/malzeme referanslarını kullanır, görünür sahneye eklenmez ve GPU kaynağı ayırmaz. Her probda her köşe bir kez gerçek skinned konumdan alınır; animasyonlu kol/bacak sınırları da günceldir. GPU piksel okuması veya çözünürlük düşürme yoktur. Fare hareketleri tek RAF’ta birleşir; durağan imleç en sık 80 ms’de yeniden sınanır; imleç yokken seçim işi yoktur. Araç içine bağlı model geometrik probu atlar; native tam fare geçişi önceliklidir.
- Gerçek model sürüklemesi ve HUD metin seçimi/düğme tutuşu bırakılana kadar fareyi korur. Modalın görünen arka perdesi onay/iptal için etkindir. HUD’ın boş alanı da geçişlidir; Escape ve maskotta sağ tık kapatma korunur.
- `scripts/check_mascot_pointer.cjs`: gerçek GLB’nin 24 dolu ve 24 boş alfa örneğiyle geometri eşleşmesi, yerleşim probu, sürükleme/bırakma, HUD boş alan/düğme/yazı seçimi ve modal iptali. Native test güvenilmeyen gönderici/yanlış tip, tekrarlı çağrı, drag önceliği, dock/geri dönüşü sınar. Fiziksel Windows’ta alttaki uygulamanın tıklamayı alması ayrıca kabul edilmelidir; tarayıcı kontrolü OS yönlendirmesi kanıtı değildir.
