# Mimari kurallar — 6 Aralık 2026

Dosya adı mevcut bağlantıları korumak için değişmedi. Geliştirme usulü [AGENTS.md](../AGENTS.md), ayrıntılı yetki sözleşmesi [Brain V2](architecture/JARVIS_BRAIN_ARCHITECTURE_CONTRACT_V2.md) içindedir.

1. GitHub main tek ana kod sürümüdür; Ev/İş ayrı ürün değildir.
2. Açılışta güncelleme kontrol edilir; açık kullanıcı kararı olmadan kurulmaz.
3. Tek Brain genel niyetin, Core yürütme ve izinlerin, Canonical Scheduler görev organizasyonunun sahibidir. Uzmanlar alan içinde karar verir ve araç kullanır.
4. Her profil kendi Gemini/Groq ve diğer kullanıcıya özel anahtarını kullanır; kullanıcılar arası fallback yoktur.
5. UI anahtar durumu aktif profil üzerinden hesaplanır; global/legacy anahtar Aktif göstergesi oluşturmaz.
6. JARVIS kendi kaynak kodunu, mimarisini, yetki sistemini veya sistem yapılandırmasını değiştirmez. Yeni araçları geliştirici araştırır, denetler, onaylar ve entegre eder. Kullanıcı görevi için güvenli kod çalıştırma ilerideki ayrı Faz 6 kapsamıdır.
7. Eski kod, test ve yama mimari otorite değildir. Gerekli kullanıcı işlevleri, veriler ve güvenlik korunarak eski yollar kaldırılır.
