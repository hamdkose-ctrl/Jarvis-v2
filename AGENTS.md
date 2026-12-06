# JARVIS-v2 — Geliştirme ajanlarının kuralları

**Güncel kullanıcı kararı: 6 Aralık 2026.** Bu dosya geliştirme usulünün ana kaynağıdır. [Yol haritası](docs/Jarvis_Yol_Haritasi.md), [Brain sözleşmesi](docs/architecture/JARVIS_BRAIN_ARCHITECTURE_CONTRACT_V2.md) ve [program ledger](docs/architecture/JARVIS_PROGRAM_LEDGER_V1.md) ürün hedefi, yetki sınırı ve sıra için okunur. Tarihli PR notları geçmiş kanıttır; yeni iş emri değildir.

## Çalışma

- Güncel origin/main SHA, açık/merge edilmiş PR'lar, doğru dal ve gerçek üretim çağrı zincirini kontrol et. Aynı işi tekrar açma.
- Kullanıcı görevi ve yol haritası kapsamında inisiyatif al. Her küçük adım için izin isteme; yeni özellik/mimari kararı, gerçek kapsam değişikliği veya kullanıcı özelliği kaybı gerekiyorsa kullanıcıya bildir.
- Ayrı dal ve mümkünse tek uçtan uca PR kullan. Main'e doğrudan yazma, force push yapma; diğer geçerli çalışmaları ezme. Android ayrı çalışma kapsamıdır.
- Ajan raporu, README veya test sayısı gerçek çalışma kanıtı değildir. Üretim kodunu ve gerçek sonucu doğrula. Bilmediğini açıkça yaz.

## Sabit mimari ve deneyim

- Tek Brain genel niyet, konuşma/hedef ilişkisi ve uzman/yetenek seçiminin sahibidir. İkinci semantik router, keyword veto ve eski semantik fallback yok. Hızlı State/Fast refleksleri ve açık tipli UI işlemleri ikinci Brain değildir.
- Core tek yürütme, izin, durum, risk, etki, iptal ve completion otoritesidir. Brain–Core yapılandırılmış JSON sözleşmesi; GoalState/Reducer/CAS ve kanıt/receipt sınırları korunur.
- Tek Canonical Scheduler görev organizasyonu ve gerçek ilerlemenin sahibidir. Basit iş ağır planlama döngüsüne sokulmaz. OTO-SER mevcut mimarinin parçasıdır; yeni otorite kurulmaz.
- Uzman kendi alanında düşünür, planlar, araç seçer; Worker somut işlemi yürütür. Uzman genel niyeti yeniden sınıflandırmaz. Her araç için LLM gerekmez.
- Yetenek farkındalığı: tek mantıksal katalog, Brain'de kısa yetenek/uzman bilgisi, ayrıntılı araç sözleşmeleri yalnız gerektiğinde ilgili alana yüklenir. Yeni katalog/router kurma. Durum ve neden sorularında ilgili uzman ve gerçek Scheduler/Core kaydı kullanılır; ilerleme uydurulmaz.
- Tek JARVIS kişiliği, tek ses/sunum sahibi, voice-first. Uzun görevler konuşmayı engellemez. Windows öncelikli, ücretsiz sağlayıcılarla çalışabilen sistem; ücretli havuz otomatik kullanılmaz, yerel model isteğe bağlıdır. Gereksiz model çağrısı, büyük istem ve kaynak tüketiminden kaçın.
- Onaylı Electron/GLB tasarımı ve tek desktop/live3d kaynak ağacı korunur. Dosya Masası sohbet içindedir; eski ayrı ekran geri getirilmez. UI seçim, açık tipli işlem ve sunum taşır; serbest dili şablonla yeniden yönlendirmez. Çalışma/dosya bağlamı normal sohbete sızmaz.
- Faz 6 ileride: geliştiricinin araştırdığı, incelediği, onayladığı araç/skill; uzmanların kullanıcı işi için kod yazması ve izole çalıştırması mümkün. JARVIS kendi kaynak kodunu, mimarisini, sistem yapılandırmasını veya yetkilerini değiştiremez; kontrolsüz araç/kod/bağımlılık edinemez. Şifreli geliştirici modu geri gelmez. Bu karar Faz 6'yı şimdi başlatma yetkisi değildir.

## Temizlik

- Eski mimariyle geriye dönük kod uyumluluğu zorunlu değil. Kullanıcı özellikleri, veriler ve gerekli güvenlik sınırları korunur; eski teknik uygulama korunmak zorunda değil.
- Kullanılmayan kod, görevini devretmiş motor, mükerrer katalog/karar/yürütme, geçersiz yama, fallback, wrapper ve test-only üretim yolu kaldırılır. Git geçmişi yeterlidir; yedek kaynak bırakma.
- Yama üstüne yama ekleme. Kök nedeni doğru sahibinde çöz; gerekiyorsa modülü güncel mimariye göre yeniden yaz. Canlı çağrılar, dinamik kayıtlar, gerekli veri geçişleri ve kullanıcı işlevlerini doğrula. Geçerli hata yönetimi ve bağımsız güvenlik sınırlarını körlemesine silme.
- Bitti: sözleşme + gerekli işlevin göçü + gerçek kullanıcı girişine bağlantı + eski yolun kaldırılması. Sadece testten çağrılan veya merge edilmiş kod tamamlanmış ürün değildir.
- Geçersiz eski talimatı ve mükerrer dokümantasyonu kaldır. Yalnız gerçekten değişen sözleşme, davranış veya kullanıcı kararı için ilgili belgeyi güncelle; her kod/test düzeltmesi için AGENTS.md satırı ve yeni kural eklemek zorunlu değil.

## Doğrulama ve merge

- Öncelik: kullanıcı ihtiyacı → güncel mimari → doğru üretim kodu → gerçek kullanıcı akışı → gerekli doğrulama. Önce düşen test yazmak zorunlu değil.
- Test sayısı/yeşil sonuç ürün hedefi değildir. Eski mimariyi, kaldırılan yamayı, mükerrer davranışı veya geçersiz uygulama ayrıntısını zorunlu tutan testleri ve fixture'ları sil. Eski testi geçirmek için eski üretim kodunu geri getirme.
- Gerçek regresyonları, güvenlik, profil izolasyonu, veri bütünlüğü, izin, iptal, eşzamanlılık, kurulum ve temel sistem sağlığı kontrollerini koru. Hata gizlemek için test atlama, kapsam düşürme veya sahte başarı yok.
- Gerekli odaklı ve mevcut tam doğrulama: `python -X utf8 -m modules.validation`. Windows CI ve PC Watcher ayrı kabul kapılarıdır. Mimari guard ve roadmap kontrolü güncel sözleşmeyi doğrular; eski kodu yaşatma gerekçesi değildir.
- Mock, canlı model, gerçek Windows/UI/STT/TTS ve fiziksel kullanıcı kabulü ayrı kanıttır.
- Merge yalnız kullanıcı yetkisi, uygun kapsam, çakışma kontrolü, güncel head SHA için Windows CI SUCCESS ve aynı SHA PC Watcher `passed`, `validation.exit_code = 0` ile yapılır. Eski SHA/synthetic merge SHA kabul değildir. Kanıt yoksa açık bırak. Sürekli polling ile kota harcama; yetki verilen işi gereksiz mikro adımlara bölme.
- Rapor: değişen/silinen bileşen, gerçek davranış, exact SHA, doğrulanan/doğrulanmayan sonuçlar, risk ve engel. Kanıtsız bitti yok.

## Alan belgeleri

İlgili alanı oku; tarihsel kayıtlar bugünkü kod ve güncel kuralların yerine geçmez.

- [Dosya ve belge](docs/agents/dosya-belge.md) · [Hoca](docs/agents/hoca.md) · [Arayüz](docs/agents/arayuz.md) · [PC](docs/agents/pc-masaustu.md)
- [Görev çekirdeği](docs/agents/gorev-cekirdegi.md) · [Persona](docs/agents/persona.md) · [Ses/video](docs/agents/ses-video.md) · [Görsel](docs/agents/gorsel-komutlar.md)
- [Haber](docs/agents/haber.md) · [Finans](docs/agents/finans.md) · [Mail/takvim](docs/agents/mail-takvim.md)
- [CI/kota](docs/agents/guncelleme-ci-kota.md) · [PR kabulü](docs/agents/pr-test-bekleme.md) · [Git güvenliği](docs/agents/yerel-git-emniyet-kemeri.md) · [Nöbet](docs/agents/nobet.md)
- [Kullanıcı senaryoları](docs/Kullanici_Senaryolari.md) · [Dış araç kabulü](docs/architecture/JARVIS_EXTERNAL_SKILL_ADOPTION_V1.md)
- [Geliştirme ortamı](docs/GELISTIRME_ORTAMI.md) · [PC Watcher](docs/PC_TEST_WATCHER.md) · [Mimari kurallar](docs/MIMARI_KURALLAR_v5.7.md) · [API/profil](docs/KULLANICI_API_KURALI.md)

Anahtarlar kullanıcıya özeldir; başka profilin anahtarı fallback olmaz. Kullanıcı verileri, günlükler, modeller, .venv, anahtarlar ve yerel .claude depoya girmez. Kurulum/açılışta izinsiz bağımlılık/model kurulumu veya otomatik kaynak güncellemesi yoktur. Mevcut açık kurulum ve resmî güncelleme yolları korunur. Ses değişikliklerinde gürültü/yankı, gizlilik ve gerçek aygıt kabulünü dikkate al.
