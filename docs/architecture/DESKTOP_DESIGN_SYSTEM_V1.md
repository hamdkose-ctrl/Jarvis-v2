# Masaüstü Tasarım Sistemi v1

Hamdi'nin onayladığı hibrit görsel yön ve 12 bölümlü kullanıcı akışı, `desktop/live3d` üretim kaynağında uygulanır. Bu belge ekran görüntülerindeki örnek konuşma/görevleri gerçek motor kabulü saymaz.

## Sözleşme

- Görünüm: yalnız kökte `data-palette`; izinli palet kimlikleri `indigo`, `ocean`, `violet`, `ember`, `forest`. Görünüm tercihi `jarvis.design.palette.v1` altında, geçersizde `indigo`. Normal başlangıçta uzaktan font/ikon/paket indirilmez.
- Marka: yerel `jarvis-mark.svg`; başlık fontu yerel Space Grotesk (OFL dosyası aynı klasörde), metin Segoe UI/sistem. Mevcut model ve animasyon dosyaları bayt olarak korunur.
- Maskot: mevcut engine state → hareket/göz sahibi korunur. Gövde ve baş pozu kullanıcının FBX kliplerinden gelir; ilave baş kemiği ofseti uygulanmaz. Dinleme sakin duruşları, konuşma özgün konuşma/jest kliplerini kullanır. Jestler tamamlanınca nötr veya konuşma duruşuna döner; danslar yalnız boşta ve aralıklıdır. Görsel tepki görev başarı kanıtı değildir.
- Ses durumu: `modules.mascot_live3d.frame` yalnız gerçek flags mic/speak boolean değerlerini taşır. Parent decoder yalnız boolean alanlarını kabul eder. UI tıklamadan başarı üretmez.
- Ekler: yalnız native picker/çekirdekten alınan `owner/path/name`; Özetle ve Soru Sor açık gönderilecek taslak hazırlar. Önizleme mevcut yetkili dosya okuyucusudur. Geç yanıt owner/epoch/ticket/aktif görünüm eşleşmezse atılır. Çalış yalnız tek ekle mevcut kaynağa ekleme eylemini çağırır; eğitim modeli veya veri deposu kurulmaz.
- Emeklilik: Dosyalar sekmesi ve klasör/arama/envanter renderer'ı kaldırılır. Dosya işlemlerinin Core/bridge sözleşmeleri korunur; farklı kullanıcıya veya izinli kök dışına okuma yetkisi eklenmez. Eski adres sohbete yönlenir.
- Gizlilik: görünüm seçimi hesap/model/mesaj göndermez; görev/mesaj/cihaz işlemleri mevcut onay/köprü sahibinde kalır. Örnek veriler üretim UI'ına eklenmez, yalnız test taşıyıcısındadır.

## Doğrulama

`python -m unittest tests.test_desktop_ui_suite tests.test_mascot_live3d`

Üretim manifesti ve gerçek Electron protokolü CSS, font ve SVG için de test edilir. Node palette testi saklama/senkronizasyon/geçersiz değerleri, parent testi yalnız gerçek boolean ses durumunu kontrol eder.

İsteğe bağlı tarayıcı regresyonu (Playwright + Chromium geliştirme ortamında kurulu olmalı):

```
node scripts/check_desktop_design.cjs
```

`CHROMIUM_PATH` mevcut Chromium binary'sini, `JARVIS_DESKTOP_PREVIEW` dağıtılmış UI klasörünü, `JARVIS_DESKTOP_SCREENSHOTS` çıktı dizinini seçer. Testler canlı motora/model/mesaj servisine bağlanmaz. 31 kontrol; beş renk/pencere senkronizasyonu, ek taslağı ve gönderilmeme, önizleme, çalışma, günlük, dar panel, geç yanıt/owner temizliği, 740/1100 genişlik, telefon ve uzman erişimi.

## Kabul Sınırı

Kod/manifest/testler hazır olmak, gerçek Windows UI/GPU/voice/telefon/model kabulü değildir. Aynı SHA Windows CI ve PC watcher, gerçek masaüstü etkileşimi ve Hamdi'nin görsel kabulü ayrıca beklenir. Açık #995 çalışma/dosya domain düzeltmeleri bu PR'a alınmamıştır; ortak dosyalar merge sırasında güncel tabanla karşılaştırılmalıdır.

- Yüz, kaynak PBR doku parçalarını esnetmez. `face-layout.mjs` ölçülü model-yerel merkezlerini, `face-live.mjs` kenar yumuşatmalı göz/ağız shaderını taşır. Renk varsayılanı kaynak dokuyu kullanan soğuk beyaz/antrasit/turkuaz dengeli palet + Neutral tone mapping, yüz ışığı bundan sonra uygulanır. Yalnız mevcut ses zarfı ağzı açar; ek TTS veya tahmini ses hareketi yoktur.
