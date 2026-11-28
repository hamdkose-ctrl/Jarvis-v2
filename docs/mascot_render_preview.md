# Maskot render önizlemesi

Blender sadece geliştirme sırasında çalışır, JARVIS çalışma bağımlılığı değildir.
Kaynak ZIP bu genel depoya eklenmez. Orijinal dosyayı okumaya yetkili, kısa
ömürlü HTTPS indirme bağlantısı isteğe bağlı `MASCOT_SOURCE_URL` Actions
secret olarak tanımlanır. Drive paylaşım bağlantısı gdown ile indirilir; ZIP ve gerekli üç kaynak doğrulanır. Bağlantı yoksa veya indirme başarısızsa iş akışı hata verir; smoke render maskot render başarısı değildir. Render önizleme artifact'leri genel
deponun erişim kurallarına tabidir; paylaşma hakkı doğrulanmadan kaynak
veya türetilmiş önizleme yayımlanmaz.

Önizleme iki Waving FBX hareketinin eşlenmiş pozlarını ve PBR modelin yeni
ışıklandırmasını üretir. Hareket eşleme ve ışık ayarları görsel kabulden
geçmeden onaylanmış sayılmaz. Üretim WebP/jclip dosyaları değiştirilmez.
Yerel kullanım: `blender -b --factory-startup --python-exit-code 1 --python scripts/mascot_render_preview.py -- "Jarvis(2).zip" preview/`.

Yeni animasyon paketleri ve yüz iç konturu fiziksel/görsel kabul sonrası
aynı oynatıcı sözleşmesine göre üretilir. Windows CI ve PC Watcher ayrı kalır.
