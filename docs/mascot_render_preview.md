# Maskot render önizlemesi

Blender sadece geliştirme sırasında çalışır, JARVIS çalışma bağımlılığı değildir.
Kaynak ZIP bu genel depoya eklenmez. Orijinal dosyayı okumaya yetkili, kısa
ömürlü HTTPS indirme bağlantısı isteğe bağlı `MASCOT_SOURCE_URL` Actions
secret olarak tanımlanır. Drive paylaşım bağlantısı gdown ile indirilir; ZIP ve gerekli FBX kaynakları ve dokular doğrulanır. Bağlantı yoksa veya indirme başarısızsa iş akışı hata verir; smoke render maskot render başarısı değildir. Render önizleme artifact'leri genel
deponun erişim kurallarına tabidir; paylaşma hakkı doğrulanmadan kaynak
veya türetilmiş önizleme yayımlanmaz.

Önizleme orijinal PBR ve shaded FBX karakterlerini, dört gömülü Action'ı ve üç
orijinal hareket FBX'ini Blender'ın native Action bağlantısıyla karşılaştırır.
Kemik isimleri, hiyerarşi, bind dönüşleri, eklem uzaklıkları ve kanal çözümü
raporlanır. Özel retarget hesaplaması kaldırılmıştır. Native bağlantı görsel
uyumluluk kanıtı değildir. Videolar kaynak hızında üretilir; süre uzatma ve
üretim WebP/jclip değişikliği görsel kabulden sonra yapılır.
Yerel kullanım: `blender -b --factory-startup --python-exit-code 1 --python scripts/mascot_render_preview.py -- "Jarvis(2).zip" preview/`.

Yeni animasyon paketleri ve yüz iç konturu fiziksel/görsel kabul sonrası
aynı oynatıcı sözleşmesine göre üretilir. Windows CI ve PC Watcher ayrı kalır.
