# Kullanıcı senaryoları — ürün kabul örnekleri

Bu belge JARVIS'in gerçek kullanıcıya sağladığı değeri örnekler. Beş senaryo ile sınırlı bir ürün veya PR kontenjanı değildir. İş kapsamı güncel kullanıcı kararı ve yol haritasından; çalışma ve kabul usulü [AGENTS.md](../AGENTS.md) dosyasından gelir. Gerçek uygulama durumu güncel kod ve kabul kanıtından belirlenir; geçmiş durum tablosu burada tutulmaz.

## Temel örnekler

| Senaryo | Kullanıcı örneği | Beklenen davranış |
| --- | --- | --- |
| S1 Sabah brifingi | Bugün ne var? | İlgili takvim, mail, iş ve haber/hava kaynaklarıyla kısa güncel özet. Önceki 10 sn hedefi ölçüm hedefidir, sahte başarı gerekçesi değildir. |
| S2 Yazışma | Ali'den bu hafta kaç mail var? Şuna cevap taslağı yaz. | Doğru hesap, mesaj bazlı filtre, yerel tarih ve kişi doğrulaması; taslak ile izinli gönderim ayrılır. Core gerekli izin/onay ve gerçek gönderim kanıtını yönetir. |
| S3 Dosya | Bu Excel'i incele, karşılaştır ve rapor hazırla. | Seçili gerçek dosya, özgün soru, doğru işlem, kanıtlı çıktı ve sohbetten erişim. Kaynak/veri güvenliği, gerekli onay ve geri alma sınırları korunur. |
| S4 Araştırma | Şunu araştır, kaynaklarıyla anlat. | İlgili bağımsız kaynaklar ve doğrulanabilir bulgu; eksik kanıt açıkça belirtilir. Gerçek araştırma yerine genel tavsiye verilmez. |
| S5 PC kontrolü | Şu programda şu işi yap. | Doğru uygulama/hedef, uygun Worker ve Core izni, gerçek sonuç. UIA mümkünse imleç/odak çalmaz; fiziksel giriş ve riskli adımlarda geçerli izin sınırları korunur. |
| Çalışma/Hoca | Bu sayfayı anlat, sonra sorularla ölç. | Doğru ders/kaynak bağlamı, anlaşılır öğretim, doğru soru/çözüm ve ilerleme; normal sohbet bağlamından ayrım. |
| Ses ve eşzamanlı iş | Araştırma sürerken sesli başka iş ver. | Tek kişilik ve ses; bağımsız görevler birbirini kaybetmez, gerçek ilerleme ilgili uzman ve Scheduler'dan alınır. |
| Yetenek farkındalığı | Dosyalarda neler yapabiliyorsun? Şimdi ne yapıyorsun? | Katalog ve ilgili uzman bilgisine dayanır, yetenek veya ilerleme uydurulmaz. |

Bu örnekler yeni yetenek uygulama yetkisi değildir. Her geçerli kullanıcı görevi ve yol haritasındaki alan, bu örneklerle sınırlanmadan ele alınır. Çok kullanıcılı profil izolasyonu, ücretsiz sağlayıcı önceliği, veri güvenliği ve mevcut yetki sınırları korunur. Canlı kabul ile mock/CI sonucu ayrı raporlanır.
