# Görsel komutlar

Güncel çalışma kuralı [AGENTS.md](../../AGENTS.md); yetki sınırı [Brain sözleşmesi](../architecture/JARVIS_BRAIN_ARCHITECTURE_CONTRACT_V2.md) içindedir.

## Sahiplik ve kullanıcı davranışı

- Serbest doğal dilde görsel üretme, fotoğraf analizi, çeviri veya not isteğinin genel niyetini tek Brain belirler. Olumsuzlama, alıntı ve açıklama sorusu üretim emri değildir. Eski anahtar kelime/regex sınıflandırıcısı geri getirilmez.
- Görsel uzmanı kaynak, görsel türü, içerik ve üretim planını alan içinde belirler; Core izin, hedef, owner/RID, tipli değer ve işlem kanıtını doğrular. Tipli tür sınırı mevcut `visual_types` sözleşmesindedir: zihin haritası, akış şeması, infografik, zaman çizelgesi, el yazısı, teknik çizim, genel görselleştirme.
- Kaynak mevcut sohbet veya kullanıcının seçtiği gerçek dosyadır. Belirsizlikte yalnız gerekli soru sorulur; başka isteğe ait pending kaynak/artefakt ezilmez. Dosya Masası sohbet içindedir; eski ayrı Dosyalar ekranı veya ham dosya komutu geri getirilmez.
- Sorusuz fotoğraf istek kimliğine bağlı artefakt olarak tutulabilir; niyet uydurulmaz. Model gerçek dosya/artefakt kimliği üretemez. Core doğru kaynak ve erişimi yeniden doğrular.
- Yeniden dene yalnız açık olumlu kullanıcı isteği ve aynı geçerli kaynak/owner bağlamında yürür; sorular, alıntılar veya olumsuzlama üretim başlatmaz. Genel CHAT kararını eski retry parser'ına düşürme.

## Üretim ve teslim

- Mevcut `visual_commands` ve `image_gen` üretim katmanı kullanılır. Kullanıcının görsel üretim kararına göre çizim model tarafından yapılır. Yeni sağlayıcı veya ücretli fallback otomatik eklenmez.
- Cloudflare hesabı/token kullanıcıya özeldir. Anahtar yoksa veya kota/ağ/kimlik hatası varsa gerçek neden bildirilir; başka profil anahtarı kullanılmaz. Anahtar, ham sağlayıcı hata gövdesi ve gizli kaynak loga sızmaz.
- PNG imzası, açılabilirlik, izinli çıktı yolu ve gerçek kullanıcı teslimi doğrulanır; dosya `Jarvis Dosyaları/Görseller` mevcut alanına kaydedilir. Başarı uydurulmaz, kaynaklar ezilmez.
- Gerçek Windows + mevcut kullanıcı sağlayıcısıyla görsel üretim ve dosya/sohbet teslimi ayrı canlı kabul gerektirir. Mock test yalnız bağlantı ve sınırları ölçer; eski test sayıları veya geçmiş SHA kanıtı güncel başarı değildir.
