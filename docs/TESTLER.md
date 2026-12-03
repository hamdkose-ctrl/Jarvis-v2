# Testleri çalıştırma

Windows'ta `run_tests.bat` dosyasını çalıştır. Hata varsa komut başarısız çıkar; başarısız veya çalıştırılmamış bir grup yeşil sayılmaz.

Bu proje Python testlerinde standart kütüphanedeki `unittest` kullanır. `pytest` kurulması gerekmez. Python testleri mevcut `.venv` ortamında, kişisel profil ve anahtar deposundan ayrı geçici verilerle çalışır. Ardından beş motor bütünleşme denemesi ve yedi JavaScript davranış grubu çalışır. Masaüstü erişim grubu URL dışında anahtar taşıma ve oturum kurulumunu denetler. Asıl script `scripts/run_tests.bat` içindedir; kökteki dosya uyumlu bir başlatıcıdır.

Python testlerini tek başına çalıştırmak için:

```powershell
$env:JARVIS_DATA_DIR = "$env:TEMP\jarvis-tests"
.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests -q
```

JavaScript testleri Node.js gerektirir. Başlatıcı önce sistemdeki Node.js'i, bulunamazsa mevcut Codex çalışma ortamındaki Node.js'i kullanır. İkisi de yoksa açıklama verip başarısız çıkar.

Testler donanımı, canlı model yanıtlarını ve uzak telefon bağlantısını taklit eder. Gerçek mikrofon/hoparlör ve HTTPS/Tailscale telefon denemesi ayrıca yapılmalıdır.


## 7 Ekim 2026 test düzeltmesi

- Testler sahte Google SDK'sını `sys.modules` içine kalıcı olarak eklemez. `google-genai` gerçek kurulum bağımlılığıdır; eksikse hata görünür kalır.
- YouTube anahtarının kayıt, geçiş, silme ve atomik yazma testleri geçici bir koruma adaptörü kullanır. Gerçek DPAPI testi yalnız Windows'ta çalışır; diğer sistemlerde açıkça atlanır. Üretimdeki Windows anahtar koruması değiştirilmedi.
- Telefon güvenlik testleri Tailscale IP keşfini test boyunca taklit eder; gerçek ağ arayüzü izinlerine bağımlı değildir. Yerel HTTP istekleriyle kimlik doğrulama denemesi devam eder.
- Bakım bütünleşme testi ekran/klavye bağımlılığını diğer headless testler gibi taklit eder.
- Türkçe PDF yazımı Windows fontlarını öncelikli kullanır; Linux/macOS'ta uygun Unicode fontu arar. Font yoksa eksik harfli çıktı üretmez ve mevcut hedef dosyayı korur.

Linux doğrulaması: 202 test, 201 başarılı, 1 Windows DPAPI testi atlandı; dört motor bütünleşme denemesi ve altı JavaScript grubu başarılı. Canlı API ve gerçek donanım denenmedi.


## Geliştirme modu

Şifre korumalı geliştirme modu kaldırıldı; eski `developer_smoke` test grubu ve `development.manage` kabul testleri de kaldırıldı. Yerine kod önerisi üreten sohbet akışı ayrı bir yazma/uygulama yetkisi vermez.

## Prosedürel öğrenme

Açık kullanıcı öğretiminden prosedür ve tekrarlanan rapor hatalarından sınırlı ders testleri:

```powershell
.venv\Scripts\python.exe -X utf8 -m unittest tests.test_procedures tests.test_lessons -q
```

Prosedürler yalnız advisory prompt bağlamıdır; izin, alıcı, ödeme veya otonomi kararını değiştirmez. Canlı mikrofonlu uçtan uca kabul ayrıca yapılmalıdır.
