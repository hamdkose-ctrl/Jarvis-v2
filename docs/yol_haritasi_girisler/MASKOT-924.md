### 2026-11-29 — Maskot: canlı yüz durumları ve masaüstü konuşma balonu (#924)

- **Kod:** Duruma özgü yüz ifadeleri, mevcut .jclip okuyucusunun diğer hareketlere açılması, bozuk karede WebP geri dönüşü. TTS genliği yalnız konuşma durumuna bağlanır; mevcut ses sağlayıcısı korunur.
- **Kullanıcı bulgusu:** Masaüstü konuşma metni maskottan uzakta ve zeminsiz göründü. Balon artık eşlenmiş görüntünün ekran koordinatlarına bağlanır; koyu okunabilir zemin ve boyutu sınırlı önizleme kullanılır. Tam cevap mevcut kartta kalır.
- **Test kapsamı:** Gerçek paket yüz eşlemesi, durum geçişi, azaltılmış hareket, bozuk kare geri dönüşü, balon görünürlük/konum ve sahiplik kontrolleri. Son SHA için Windows CI ve PC Watcher sonuçları ayrıca doğrulanacak.
- **Açık işler:** Yeni yüksek kaliteli gövde paketlerinin depoya aktarılması, diğer hareketler ve fiziksel görsel kabul. Bu giriş yeni testlerin geçtiğini iddia etmez.
