# Masaüstü Kalite Kontrolü — 3 Aralık 2026

Arayüz yenilemesi (#1030) ve maskot düzeltmesi (#1031), güncel main üzerinde aynı aday sürümde birlikte kontrol edildi. Bu kayıt kaynak/test kabulüdür; gerçek Windows cihazı ve kullanıcının görsel kabulü ayrıca açıktır.

## Bulunan ve Düzeltilenler

| Alan | Sorun | Son Davranış |
| --- | --- | --- |
| Maskot | Otomatik geniş alan geçişi sürüklerken pencereyi büyütüp sürüklemeyi kesebiliyordu; geç layout bildirimi kamerayı yakınlaştırıyordu. | Tutarken boyut ve gövde sabit, bırakınca kaynak hareket sürer. Kamera normal/geniş/geri dönüşte aynı izdüşüm boyunu korur. |
| Ekranı Gösterme | Jest sonrası uzun süre sakin duruşta kalıyordu. | 3–5 saniyelik sakin geçişten sonra kaynak ambient klibi; aktif dinleme/konuşma/iş bu devamı keser. |
| Ekran/PC ve Dosyalar | Dosya Masası rayı dar sağ konuşma alanını sıkıştırıyordu. Büyük önizleme, görev girişini aşağı itiyordu. | Ekler küçük ama görünür/seçilebilir alanda kalır; konuşma tam sütunu kullanır. Görev girişi ve tek dosya eylemleri normal pencere boyunda görünür; tam dosya işlemleri panele dönünce geri gelir. |
| 3B Ofis | Duraklatma kamera dönüşünü, yakınlaştırmayı, yeniden boyutlandırmayı ve ışık güncellemesini de durduruyordu. | Simülasyon durur; kamera/yeniden boyutlandırma/ışık gerektiğinde yeniden çizilir. Hareketsiz duraklamada ve gizli pencerede GPU çizimi yapılmaz. |
| Ofis Kaynakları | Ortak malzeme/geometri/dokular tekrar tekrar dispose ediliyor; çizgiler, diğer doku alanları ve gölge hedefleri eksik kalabiliyordu. | Benzersiz kaynaklar ve gölge hedefleri bir kez bırakılır. Kapanış idempotenttir; yalnız ofisin WebGL bağlamı bırakılır. |

## Kaliteyi Koruyan Sınırlar

- Mevcut GLB, iskelet, FBX, kaynak PBR/renk haritaları, referans yüz ve kıyafet paleti korundu. Yeni düşük çözünürlüklü model/doku veya yapay kol animasyonu üretilmedi.
- Kenar yumuşatma, en çok 2× cihaz piksel oranı, maskotta en çok 8× anizotropi ve ofiste 2048 gölge haritası korunur. Aktif ofiste gölgeler güncellenir; duraklatılmış kamerada değişmeyen gölge haritası yeniden hesaplanmaz. Elle kare ilerletme gölgeleri yeniler.
- Ekran/telefon önizlemeleri mevcut izinli sahibinden gelir. Paylaşımı kapat, paneli kapat ve mesaj gönder onayı ayrıdır. Kaynak içerikleri ve kullanıcı yazıları başlık biçimine dönüştürülmez.
- Açılış, normal pencere boyutu, yerel dosya protokolü, IPC göndereni, sahip değişimi/geç yanıt, sohbet ekleri ve ses zarfı mevcut regresyon gruplarında doğrulanır. Çalışma, günlük ve ayarlar mevcut sahiplerini kullanır; yeni model/servis çağrısı yoktur.

## Kanıt

- `python -m unittest tests.test_desktop_ui_suite tests.test_agents_layout tests.test_agents_docs_references tests.test_agents_links tests.test_agents_index`: 12 üst düzey grup; 21 izole Python ve 27 Node masaüstü grubu dahil. Gerçek 97 dosyalı dağıtım manifesti ve tekrar dağıtım kontrol edilir.
- `python -m unittest tests.test_mascot_live3d tests.test_mascot_audio_meter`: 12 test. Bozuk PCM örneği bilerek verilir; beklenen hata yolu test çıktısındaki tanı kaydıdır.
- `scripts/check_desktop_design.cjs`: örnek veri taşıyıcısıyla gerçek HTML/CSS/JS, sekiz görünüm, beş palet, 740×520 alt sınırı, kaynak/ek/soru/görev akışı, kamera kontrolü ve tekrar aç/kapat. GPU çizimleri yalnız test sayacıyla sayılır; üretime tanı hook'u eklenmez.
- Aynı sekmede ofis üç kez açılıp kapatıldı. Her açılışta bir tuval, kapanışta sıfır tuval. GC sonrasında JavaScript heap 5.10 MB → 10.97 MB. Bu sayı toplam uygulama RAM'i veya VRAM ölçümü değildir.
- `scripts/check_mascot_drag.cjs`: gerçek GLB/FBX oynatıcısında normal/geniş/geri dönüş 309/309/309 piksel; tutulan iki gövde karesinde değişim 0, bırakınca hareket var. Gösterme klibinden sonra kaynak ambient hareketi ve sıfır JavaScript hatası doğrulandı.
- Sınırlayıcı zaman bütçesi, etkin ses karelerini koruma, 20 dakikalık hareket simülasyonu, duraklamada kamera/çizim ve kaynakların tek bırakılması mevcut Node testlerinde doğrulanır.

Tarayıcı görüntüleri çalışan koddan alınır; belge, kişi, görev, telefon ve ayar verileri test verisidir. Yazılımsal WebGL FPS'i Windows GPU performansı olarak raporlanmaz. Gerçek Windows acrylic/titlebar, çoklu DPI, donanım FPS/RAM/VRAM, mikrofon, kamera ve telefon kabulü henüz yapılmadı.

## Ofis Yerleşimi Ve Logo Düzeltmesi

- Eski ekrana göre paketleme ve orantısız oda genişlikleri kaldırıldı. Yönetim ortada, dinlenme/arşiv iki yanda; çalışma odaları eşit hücrelerde. Yatakhane iki taraflıdır ve ana binanın ön/arka çizgileriyle hizalıdır. Kapı açıklıkları ve yürüyüş noktaları aynı oda ölçüsünü kullanır. Kamera eşit açılı izometrik bakışla açılır.
- Duvar tabelası daha büyük beyaz Jarvis yazısı ve turkuaz yüz amblemidir. ViewBox-only SVG'nin Chromium WebGL'de boş doku olması açık 256×256 raster boyutuyla giderildi. Logo yüklendiğinde duran sahne de bir kez yenilenir; kapanmış sahne geç gelen resmi bırakır.
- Yeni geometri testleri 0, 1, 2, 3, 4, 5 ve 8 bölümde merkezleme, minimum ölçüler, çakışmama ve bina hizasını doğrular. Geç resim/duraklatma/kapanış regresyonu Node'da, logonun gerçekten beyaz/turkuaz piksel üretmesi Chromium WebGL'de ölçülür. Önce/sonra görüntüleri çalışan kaynak arayüzden aynı 1200×850 boyutta ve gündüz ayarında alındı.

Bu düzeltmeyle 12 üst düzey masaüstü/belge grubu ve 70 Chromium kontrolü geçti; 97 dosyalı dağıtım ve tekrar dağıtım doğrulandı. Gerçek Windows görünümü ve kullanıcı görsel kabulü ayrıca açık.

## Seyrek Maskot İpuçları

İlk gösterim dahil 30–60 dakika aralık, 18–30 saniye okuma ve fare üzerinde bekletme eklendi. Aynı baloncuk ve mevcut gerçek yanıt önceliği kullanılır. Kapatma tercihi ve görülen sabit ipucu kimlikleri yerelde kalır. Bu eklemede 12 üst düzey masaüstü/belge grubu (28 Node masaüstü grubu dahil) ve 98 dosyalı dağıtım doğrulandı. `scripts/check_mascot_coach.cjs` 10 ipucunun tamamının gerçek 324×186 baloncuğa sığmasını, hover/Anladım/kapatma, konuşmaya dönüş, güvenli metin ve Ayarlar anahtarını doğruladı. Fiziksel Windows kabulü ayrıca açıktır.

## 4 Aralık — Tek Görünür Yüzey Ve Temalı Onay

- Native araç pencereleri ana süreçte tek seçime bağlandı. Önbellekteki pencereler/taslaklar korunur; diğer araçlar gizlenir. Eski asenkron yükleme ve ekran yakalama geri dönüşü yeni seçimin üstüne çıkmaz.
- Native confirm/çalışma zamanı bilgi soruları ortak cam HTML dialoguna taşındı. Varsayılan odak Vazgeç; onay, profil/bağlantı bağlamı ve native istek cevapları tekrar doğrulanır. Gizleme, Escape, odak kaybı ve değiştirme iptaldir. OS dosya seçimi ve arayüz kurulamayan başlangıç hatası native kalır.
- 12 üst düzey masaüstü/belge grubu (29 Node masaüstü grubu dahil) ve 99 dosyalı dağıtım geçti. Yeni gerçek main testi tek görünür pencere, son yükleme seçimi, yeniden kullanım, yakalama geri dönüşü ve bildirim cevap sınırlarını doğruladı.
- `scripts/check_glass_dialogs.cjs` Telefon’daki gerçek düğmede onaydan önce istek gitmediğini, eski profil onayının yürütülmediğini, dört araçta tek kutu, beş palet, güvenli metin ve Escape/Enter/odak/menü iptalini doğruladı. `scripts/check_desktop_design.cjs` 70 kontrolü yeniden geçti; sıfır JS hatası. Ekran görüntüleri gerçek HTML/CSS/JS ve açık test taşıyıcısından, fiziksel Windows kabulü değildir.

## 4 Aralık — Çalışma Ve Sohbet Okuma Alanı

Çalışma belgesi dar alanda kırpılıyor, büyük düğmeler ve alttaki geçmiş şeridi okuma yüksekliğini azaltıyordu. Ortak pencere ekran çalışma alanına sığacak şekilde 1280×840 açılır. Çalışmada %60 kaynak payı ve sürüklenebilir ayırıcı; her iki görünümde sayfaya/genişliğe sığdırma, yerinde yakınlaştırma ve belge odağı vardır. İşlem düğmeleri küçültüldü, geçmiş üst sıraya alındı. Yanıt sonrası aynı sayfanın okuma konumu ve seçili bölgesi korunur.

Sohbetin dar, sabit dosya önizlemesi genişletilebilir okuma alanına taşındı. Mesaj gönderimi önizlemeyi kapatmaz; uzun yanıtlar otomatik kısaltılmaz. Ekran/PC ve Mesajlar dosya önizlemesi açıkken geçici gizlenir; kapatınca mevcut panel geri gelir. Dosya seçimleri/işlemleri, kullanıcı ve geç yanıt çitleri korunur.

- Zorunlu 12 masaüstü/belge grubu geçti: 21 izole Python, 30 Node masaüstü grubu ve 100 dosyalı dağıtım/tekrar dağıtım. Belge alan notları ayrıca 9 kontrolden geçti.
- `scripts/check_desktop_design.cjs`: 70 Chromium kontrolü geçti; minimum 740×520 pencere ve diğer araçların görünümü dahil.
- `scripts/check_workspace_room.cjs`: 28 gerçek DOM kontrolü geçti. Portre sayfanın tamamen sığması, klavye/sürükleme, yakınlaştırırken ve yanıt alırken okuma yeri, seçimin kaynak kimliği/normalize koordinatı, üç pencere boyutu, belge odağı/geri dönüş, açık belgeyle mesaj ve geçici panel geri dönüşü ölçüldü.
- Görüntüler çalışan kaynak arayüzden örnek belge/mesaj taşıyıcısıyla alındı. Fiziksel Windows, gerçek kullanıcı belgesi, DPI ve kullanıcı görsel kabulü ayrıca açık.

## 4 Aralık — Referanstaki Sol Yay Ana Menü

Kullanıcının referansındaki altı renkli simge/koyu cam etiket, tek sol yay ve maskotun sağındaki konuşma/yazı çubuğu uygulandı. Önceki çift taraflı daire düzeni kaldırıldı; masaüstü zemini saydamdır. Mevcut GLB/PBR/FBX/canvas ve normal maskot piksel boyutu korunur. Menü en çok 900×500 alana sığar.

Hızlı mesajdan sonra menü açık kalır; soru yerel başarılı gönderimden, yanıt mevcut motor reply/speech alanından gelir. Örnek toplantı metni yalnız test taşıyıcısındadır. Caption ayrı küçük IPC’dir, metin değişince gönderilir; ses örnekleri/3B frame verisine metin eklenmedi. Kullanıcı/bağlantı kaybı eski baloncukları temizler. Tıklanan yanıt mevcut sohbeti açar.

Gerçek modelle 1.5× DPR ve beş boyutta sol yay yerleşimi, saydamlık, çakışmama, tek canvas, sabit model piksel boyutu/geri dönüş, altı rota, hızlı gönderim, gerçek ses/mikrofon bayrakları ve baloncuk kullanıcı temizliği geçti. Native hızlı gönderim/owner çitleri ve mevcut performans testi korunur. Güncel main’in bağlam/çıktı/ders değişiklikleriyle entegrasyonda cam onaylar ve geniş okuma alanı ayrıca sınanır. Kaynak görüntüsü gerçek Windows/DPI veya kullanıcı görsel kabulü değildir.

## 4 Aralık — Kullanıcı Videosundan Sonra Maskot Düzeltmeleri

Kayıt, maskot büyük durumdayken başlar. Kamera referansının geçici native pencere ölçüsünden etkilenme yolu kaldırıldı; açık boyut tercihi tek referanstır. 900×1190 bozuk ölçüden normal boyuta dönüş, menü açıkken geç boyut ayarı, dans/normal dönüş ve ilk ready yayını native handler üzerinden doğrulanır.

GLB’nin fermuar çekme parçasının altı adasındaki 141 köşe göğüs yerine çoğunlukla kalçaya bağlıydı. Kaynak eşleşmesiyle runtime skin bağı Spine2’ye taşındı. Gerçek konum/UV/normal/doku/klip, kaynak GLB ve diğer gövde bağları korunur. Pointer hareketleri kare başına birleştirilir; native aynı konum tekrarları atlanır ve son hareket bırakmadan önce uygulanır.

`check_mascot_drag.cjs` gerçek GLB/FBX üzerinde normal/geniş/geri dönüşte 309/309/309 piksel, tutulan gövdede 0 değişim ve bırakınca hareketin devamını ölçtü. Fermuarın 141 köşesi gerçek animasyondaki göğüs matrisini en çok 5.1e-8 model birimi hatayla izledi. İki yeni zorunlu Node grubu bozulmuş ölçü/geç ayar, aynı konum tekrarları, pointer final flush ve gerçek kaynak skin bağını sınar. Windows DWM titremesi, başlangıç büyüme anı ve kullanıcı PC’sindeki DPI ayrıca doğrulanmalıdır.

## 4 Aralık — Geçmiş Yönetimi Ve Toplu Kontrol

Geçmiş yönetimi Ayarlar/Kişiselleştirme’nin altından Sohbet → Geçmiş’e taşındı. Gün filtresi, Günü Sil ve Tüm Geçmişi Sil aynı sohbet alanındadır; normal görünümde yer kaplamaz. Eski ayar paneli ve ayar snapshot’ının geçmiş okuması kaldırıldı. Silme, mevcut profil bağlı WebChat/history sahibine dar native adaptörle gider; ikinci silme veya kayıt sahibi kurulmadı.

27 Chromium kontrolü gün seçimi, onay/iptal, kullanıcı/bağlantı kaybı, hata, tek mutasyon, taslak koruma, boş geçmiş, Yeni Sohbet’in ayrılığı ve üç genişlikte dosya masasıyla kullanılabilir alanı doğrular. Backend gerçek tarih ve confirmed kontrolleri korunur. Kontroller yalnız örnek kayıtlarla çalışır. Önceki geniş okuma, altı menü, maskot boyutu/drag ve fermuar kontrolleri topluca yeniden yürütülür; fiziksel Windows/DWM ve kullanıcı kabulü ayrı kalır.

Son toplu koşum: 12 zorunlu masaüstü/belge grubu (21 izole Python, 32 Node, 101 dosyalı dağıtım/tekrar dağıtım), 27 geçmiş, 70 genel arayüz ve 28 geniş okuma Chromium kontrolü geçti. Sol yay gerçek modelle beş boyutta yeniden doğrulandı. Maskot normal/geniş/geri dönüşte 309/309/309 piksel, fermuar 141 köşede <1e-5 hata ve tutulan gövdede 0 değişim verdi; bırakınca kaynak hareket sürdü. Ölçüm harness’ları sabit süre yerine gerçek geçişin bitişini gözler, böylece aynı poz karşılaştırılır; ürün renderer’ına kontrol kancası eklenmez.
