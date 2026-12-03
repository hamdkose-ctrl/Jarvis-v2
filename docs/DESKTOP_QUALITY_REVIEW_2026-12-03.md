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

- `python -m unittest tests.test_desktop_ui_suite tests.test_agents_layout tests.test_agents_docs_references tests.test_agents_links tests.test_agents_index`: 12 üst düzey grup; 21 izole Python ve 27 Node masaüstü grubu dahil. Gerçek 96 dosyalı dağıtım manifesti ve tekrar dağıtım kontrol edilir.
- `python -m unittest tests.test_mascot_live3d tests.test_mascot_audio_meter`: 12 test. Bozuk PCM örneği bilerek verilir; beklenen hata yolu test çıktısındaki tanı kaydıdır.
- `scripts/check_desktop_design.cjs`: örnek veri taşıyıcısıyla gerçek HTML/CSS/JS, sekiz görünüm, beş palet, 740×520 alt sınırı, kaynak/ek/soru/görev akışı, kamera kontrolü ve tekrar aç/kapat. GPU çizimleri yalnız test sayacıyla sayılır; üretime tanı hook'u eklenmez.
- Aynı sekmede ofis üç kez açılıp kapatıldı. Her açılışta bir tuval, kapanışta sıfır tuval. GC sonrasında JavaScript heap 5.36 MB → 5.74 MB. Bu sayı toplam uygulama RAM'i veya VRAM ölçümü değildir.
- `scripts/check_mascot_drag.cjs`: gerçek GLB/FBX oynatıcısında normal/geniş/geri dönüş 309/309/309 piksel; tutulan iki gövde karesinde değişim 0, bırakınca hareket var. Gösterme klibinden sonra kaynak ambient hareketi ve sıfır JavaScript hatası doğrulandı.
- Sınırlayıcı zaman bütçesi, etkin ses karelerini koruma, 20 dakikalık hareket simülasyonu, duraklamada kamera/çizim ve kaynakların tek bırakılması mevcut Node testlerinde doğrulanır.

Tarayıcı görüntüleri çalışan koddan alınır; belge, kişi, görev, telefon ve ayar verileri test verisidir. Yazılımsal WebGL FPS'i Windows GPU performansı olarak raporlanmaz. Gerçek Windows acrylic/titlebar, çoklu DPI, donanım FPS/RAM/VRAM, mikrofon, kamera ve telefon kabulü henüz yapılmadı.
