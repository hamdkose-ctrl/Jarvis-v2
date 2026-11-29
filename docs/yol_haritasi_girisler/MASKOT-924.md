### 2026-11-29 — Maskot: canlı yüz durumları ve masaüstü konuşma balonu (#924)

- **Kod:** Duruma özgü yüz ifadeleri, mevcut .jclip okuyucusunun diğer hareketlere açılması, bozuk karede WebP geri dönüşü. TTS genliği yalnız konuşma durumuna bağlanır; mevcut ses sağlayıcısı korunur.
- **Kullanıcı bulgusu:** Masaüstü konuşma metni maskottan uzakta ve zeminsiz göründü. Balon artık eşlenmiş görüntünün ekran koordinatlarına bağlanır; koyu okunabilir zemin ve boyutu sınırlı önizleme kullanılır. Tam cevap mevcut kartta kalır.
- **Test kapsamı:** Gerçek paket yüz eşlemesi, durum geçişi, azaltılmış hareket, bozuk kare geri dönüşü, balon görünürlük/konum ve sahiplik kontrolleri. Son SHA için Windows CI ve PC Watcher sonuçları ayrıca doğrulanacak.
- **Paketler:** `calisma.jclip` (450 kare) ve `konusma2.jclip` (519 kare) depoya aktarıldı; ilk/orta/son kare ve canlı yüz davranışı için regresyon testi eklendi. Ana konuşma klibi arızalıysa sağlam alternatif hibrit klip tercih edilir.
- **Açık işler:** Diğer hareketler ve fiziksel görsel kabul. Bu giriş yeni testlerin geçtiğini iddia etmez.

- **Tek tık konuşma:** Ayak altı durum rozeti kaldırıldı; görevler sağ tık menüsünde erişilebilir. Maskota ilk tık mevcut manuel kayıt yolunu başlatır, ikinci tık kaydı sonlandırır ve kaydedilen PCM normal STT yoluna gider. Ana mikrofon ayarı değişmez; doğal cümle sonu ve süre sınırları korunur. Sürükleme ve çift bindtag aynı kaydı tetiklemez. Testler eklenmiştir, canlı kabul beklenir.

- **Masaüstü arayüzü:** Klasik Tk menüsü yerini koyu temalı, iki sütunlu, ikonlu kontrol paneline bıraktı. Yazı kartında çok satırlı editör, ayrı dosya/konuşma/gönderme araçları ve daha geniş cevap alanı bulunur. Enter gönderir; Shift+Enter satır ekler. Mevcut görev/yanıt/kısayol işlevleri korunur. Önceki fiziksel tıklama testindeki girinti ve yanlış konumlandırılmış beklenti düzeltildi; yeni menü ve yazı alanı gerçek Tk kabulüne eklendi.

- **Onaylanan holografik ana menü:** Sağ tıkta sekiz dairesel, tek turkuaz renkli kontrol ve koyu ofis esintili arka plan; merkezde mevcut canlı maskot kareleri, altta hızlı komut alanı. Sol tık konuşma başlat/bitir olarak kalır. Alt ekranlar mevcut canonical UI rotalarına bağlandı; ikinci motor veya maskot oynatıcısı yok. Onaylanan referans görselin fotogerçekçi arka planı henüz birebir aktarılmış değildir; Windows görsel kabulü beklenir.

- **Render denemeleri iptal:** Kullanıcı görsel sonuçları reddetti. Blender/FBX önizleme betiği, Actions iş akışı ve kurulum belgesi kaldırıldı. Mevcut üretim WebP/jclip varlıkları ve canlı maskot kodu aynen korunur; render çıktıları üretime alınmadı.

- **Canlı 3D kabul adımı:** Kullanıcının yerelde onayladığı V21 paketinin yolu `%LOCALAPPDATA%/Jarvis/live3d-path.txt` ile isteğe bağlı kaydedilir. Windows ana süreç Electron çocuğunu açar; stdin üzerinden yalnızca mevcut hub durumunu gönderir. HTTP/oturum anahtarı yok. Eski maskot kabul boyunca korunur; mikrofon, menü, gerçek ses senkronizasyonu ve üretim varlıklarının paketlenmesi bu adımda tamamlanmış değildir.

- **V22 / #944:** Kullanıcı isteğiyle eski kare tabanlı masaüstü ve web maskotu, JCLIP/WebP varlıkları ve bu oynatıcıya özel testler kaldırıldı. Tek masaüstü maskotu canlı 3D; kurulu değilse veya açılamazsa normal Komut Merkezi açılır. Eski Tk holografik menü ve balon 3D tarafına henüz taşınmadı; ses ölçer gerçek ses senkronizasyonu için korunuyor. Model ve Electron paketi yerel V22 kurulumu gerektirir.

- **V23:** Mevcut Edge/offline PCM ölçer yalnız canlı 3D aktifken açılır. Cihazın DAC zamanına göre ölçülen genlik, konuşmada yaklaşık 30 Hz ile mevcut stdin kanalına `mouthLevel` (0–1) olarak gönderilir. İptal, sessizlik, konuşma dışı durum ve ölçüm yokluğunda sıfırdır. V23 paketinde zamanlayıcı tabanlı sahte ağız hareketi ve kullanılmayan HTTP bağlantı modülü kaldırıldı. PCM dışındaki oynatıcılar ölçüm sağlamaz; fonem/viseme eşlemesi ve fiziksel görsel senkron kabulü bu adımda yapılmış sayılmaz.
