### 2026-11-29 — Maskot: canlı yüz durumları ve masaüstü konuşma balonu (#924)

- **Kod:** Duruma özgü yüz ifadeleri, mevcut .jclip okuyucusunun diğer hareketlere açılması, bozuk karede WebP geri dönüşü. TTS genliği yalnız konuşma durumuna bağlanır; mevcut ses sağlayıcısı korunur.
- **Kullanıcı bulgusu:** Masaüstü konuşma metni maskottan uzakta ve zeminsiz göründü. Balon artık eşlenmiş görüntünün ekran koordinatlarına bağlanır; koyu okunabilir zemin ve boyutu sınırlı önizleme kullanılır. Tam cevap mevcut kartta kalır.
- **Test kapsamı:** Gerçek paket yüz eşlemesi, durum geçişi, azaltılmış hareket, bozuk kare geri dönüşü, balon görünürlük/konum ve sahiplik kontrolleri. Son SHA için Windows CI ve PC Watcher sonuçları ayrıca doğrulanacak.
- **Paketler:** `calisma.jclip` (450 kare) ve `konusma2.jclip` (519 kare) depoya aktarıldı; ilk/orta/son kare ve canlı yüz davranışı için regresyon testi eklendi. Ana konuşma klibi arızalıysa sağlam alternatif hibrit klip tercih edilir.
- **Açık işler:** Diğer hareketler ve fiziksel görsel kabul. Bu giriş yeni testlerin geçtiğini iddia etmez.
