# PR ve doğrulama çalışma usulü

Güncel ana kural: [AGENTS.md](../../AGENTS.md).

- Kullanıcı görevi kapsamındaki işi mümkün olduğunca tek dikey PR'da uçtan uca tamamla. Sırf ayrı test edilebilir diye mikro PR açma.
- Önce ihtiyaç ve mimari, sonra doğru üretim kodu ve gerçek bağlantı; gerekli anlamlı doğrulama yapılır. Önce kırmızı test yazmak zorunlu değildir. Geçersiz/mükerrer/legacy/yama testleri temizlenir, gerçek regresyon ve güvenlik korunur.
- PR açtıktan sonra sürekli CI/Watcher sorgulayarak kota harcama. Kullanıcının verdiği yetki içinde ilerle; sonuç yoksa açıkça belirt. Bağımsız iş yapılabilir, gereksiz bekleme veya sürekli onay döngüsü kurma.
- Açık hatada kök nedeni çöz. Aynı iş için mevcut PR kullan; yeni SHA eski kabulü geçersiz kılar.
- Merge ancak kullanıcı yetkisi, exact head Windows CI SUCCESS ve aynı SHA PC Watcher passed/validation.exit_code = 0, uygun kapsam ve çakışma kontrolü ile yapılır. Yalnız yeşil CI yeterli değildir.
- Canlı kullanıcı/Windows/UI/model kabulü, mock ve otomatik validation ayrı raporlanır. Çalıştırılmayanı başarılı gösterme.
