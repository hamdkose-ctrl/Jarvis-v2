# Görsel komutlar

## Güncel alan kuralı — 6 Aralık 2026

Serbest doğal dilde görsel niyeti tek Brain belirler; görsel türü ve alan işlemleri uzman/araç sınırındadır. Core hedef, izin ve gerçek çıktı kanıtını doğrular. Eski brain_understanding/regex semantik motorunu geri getirme; tipli görsel işlemleri ve sahipli bekleyen cevapları koru.

Genel geliştirme, test temizliği ve kabul kuralları [AGENTS.md](../../AGENTS.md) içindedir. Aşağıdaki teknik kayıtların tarihteki uygulama ayrıntıları canlı koddan doğrulanır; eski test/uyumluluk/fallback zorunluluğu doğurmaz. Gerekli davranış, veri ve güvenlik sınırları korunur.

---

**BRAIN-03 tek-PR bounded retry düzeltmesi (TASLAK):** Son görseli yeniden üretme yalnız bütün turu kaplayan olumlu `yeniden dene/tekrar dene/bir daha dene` sözüyle mümkündür. `yeniden dene demedim`, sorular ve alıntılar eski substring eşleşmesiyle üretim başlatmaz. Kaynak cevabında `sohbet` ve `dosya` birlikte geçip canonical seçim yoksa görsel oluşturulmaz, yeniden netleştirilir. Yeni görüntü türü sınıflandırıcısı veya Cloudflare/ses değişikliği yoktur; CI/PC kabulü beklenir.

## Güncel canonical akış — PR3C-6 (5 Kasım 2026)

PR #521 sohbetten gelen görsel talebinin erken `visual_chat` keyword kapısını kaldırıp isteği Brain → Core sınırına taşır. BRAIN-01 (merge `f5132fb…`) modelin birincil semantik owner'ı olmasını sağladı; BRAIN-02 (PR #525, squash `eb5ea39…`) photo turunu da aynı zarfa bağladı. **Tür önerisi hâlâ model-birincil değildir:** görsel tür seçimi `brain_understanding._visual_kind` ve `visual_types.match_type` içindeki kapalı bounded regex gramerine dayanır (domain grammar, semantic authority değil).

1. `modules/visual_types.py` yedi kapalı görsel türünü ve ortak Türkçe/İngilizce tür sözlüğünü sağlar.
2. `modules/brain_understanding.py` görsel tür + tam eylem biçimi veya açık “istiyorum/isterim” talebi eşleşirse `visual.create` + kind önerir. “Süreç özeti” mevcut doğal talep biçimi olarak korunur. Olumsuz ve pasif olumsuz istekler (“istemiyorum”, “oluşturulmasın”, “çizilmesin”) görsel capability üretmez. Eylem fiilleri tam sözcük/sonek sınırıyla eşleşir; “zaman çizgisi” veya “yapay zekâ” içindeki parçalar eylem sayılmaz. “İnfografik nedir?” gibi açıklamalar CHAT kalır.
3. Explicit `pc görevi:` ve `görev akışı` protokolleri ortak `brain_precedence` owner helper'larıyla domain eşleşmesinden önce korunur. Böylece “görev akışı rapor: infografik tasarla” görev akışından görsel isteğine çalınmaz.
4. `modules/brain_core_map.py` kind değerini yedi türlük allowlist'e göre yeniden doğrular; `engine_intents.visual_create` mevcut görsel akışına dispatch eder.
5. `visual_chat.begin` yalnız “sohbetten mi, dosyadan mı?” kaynak sorusunu açar. Zaten `pending_visual` kaynak sorusu varsa ikinci görsel isteği ilk isteğin metin/tür/source bilgisini ezmez; kullanıcıya önce bekleyen kaynağı cevaplaması söylenir.
6. Kaynak cevabı State Gate tarafından sahiplenilir; `visual_chat.handle` yalnız bu bağlı source cevabını veya son görsel retry'ını işler. “Sohbet” bounded geçmişi içerik yapar; “dosya” cevabı kullanıcıyı Dosyalar ekranındaki açık Görselleştir düğmesine yönlendirir.
7. Dosyalar ekranındaki Görselleştir düğmesi ayrı, açık UI eylemi olarak kalır: `main_documents._file_command` açık dosya özetini ve kullanıcı tarafından seçilen türü mevcut worker'a verir. Bu chat sınıflandırması değildir ve bu PR onu Brain'e taşımayı iddia etmez.
8. Üretim mevcut image_gen/Cloudflare yapılandırmasını kullanır; yeni sağlayıcı, ücretli fallback veya yeni effect yetkisi eklenmez. Üretilen PNG mevcut Görseller klasörüne kaydedilir.
9. Photo turları (analiz/çeviri/not) BRAIN-02'den beri `engine_loop.py:250–254` üzerinden aynı birincil zarfı çalıştırır; bayrak `model_understanding=bool(question)` şeklindedir, çünkü sorusuz photo turunda yüzey zaten "ne yapayım?" sorusunu yazar ve model kararı kullanılmaz (boş kota çağrısı açılmaz). Model photo argümanına yol yazamaz: `"photo"` `_MODEL_DENIED_ARGUMENT_KEYS` içindedir ve yazsaydı canonical artifact eşitliği çiti tüm isteği `PHOTO_TARGET_NOT_VALIDATED`'a düşürürdü. Kanıt: `tests/test_brain_photo_model_understanding.py` (14 test; kabul head `e835bd6…` Windows CI #1452 + aynı SHA PC watcher `passed`, squash `eb5ea39…`).

## Davranış ve kabul kanıtı

- Testler olumsuz/pasif cümleleri, açıklama sorularını, olumlu Türkçe biçim paritesini, eylem kelime sınırını, PC/görev-akışı owner önceliğini, pending source korumasını, sohbet ve dosya source seçimlerini kapsar.
- Uçtan uca test gerçek `brain_entry.prepare → handoff → State Gate → Core/source adapter → visual_commands.create_visual` çağrı zincirini izler; yalnız dış görsel worker sahte/fake sonuçla sınırlandırılır.
- Code/test head `a52808be95ae9fecba3382bfa6d9dd4f3bf30432`: Windows CI #1439 **SUCCESS**; 4.945 Python testi + 47 final validation testi geçti ve “Tüm test grupları başarılı.” kaydı alındı. Gerçek Windows PC watcher aynı SHA'da **Genel PASS / Validation PASS** verdi.
- Gerçek Cloudflare API'ye canlı görsel üretim çağrısı bu kabulde yapılmadı; provider/credential kaynaklı canlı üretim kanıtı sayılmaz.
- PR #521 **MERGED** (BRAIN-00 ölçümü, 5 Kasım 2026): kabul head `76f8709d7bdc10d6c918b131fd6ac29d4b04d952` → `Windows testleri` #1443 **SUCCESS** ve aynı SHA gerçek PC watcher `passed`; squash merge `700a7fe4be5abd2b75dc4944207a2990e743f77b` = güncel `main`, sonrasında main için `Windows testleri` #1444 ve `Main bekçisi` #329 SUCCESS. Kod/test head'i `a52808be…` kendi turunda #1439 + watcher `passed` almıştı; merge öncesi eklenen doküman-only head ayrı kendi exact-SHA turunu aldı.
- [ ] **Sonraki gerçek cihaz testi:** Windows Jarvis'te mevcut kullanıcı Cloudflare Workers AI yapılandırmasıyla sohbetten görsel üretimini gerçekten çalıştır; `sohbetten` kaynağını seç, dönen içeriğin PNG imzasını/açılabilirliğini, mevcut Görseller klasörüne kaydını ve kullanıcıya teslimini doğrula. Kota, ağ ve kimlik doğrulama hatalarının güvenli sınıflandırıldığını; anahtarların log/çıktıya sızmadığını da kontrol et. Mock worker round-trip testi bu canlı kabulin yerine geçmez.

## Tarihsel karar notu — Görsel üretimi v1 (25 Ekim 2026)

## Görsel üretimi v1 — 25 Ekim 2026

`modules/image_gen.py`: kullanıcının doğal dille istediği bir görseli
(mindmap/akış şeması/infografik/zaman çizelgesi/el yazısı/teknik çizim/
genel görselleştirme — 7 tür, Hamdi'nin kararıyla hiçbiri literal bir
komut adı değil, "süreç özeti" gibi doğal ifadeyle tetiklenecek) üretmek
için Cloudflare Workers AI'nin FLUX modelini çağıran, salt üretim/iletişim
katmanı.

**Neden Cloudflare, neden Gemini değil:** Gemini'nin güncel görsel üretim
modellerinde (Nano Banana ailesi: `gemini-nano-banana-2.1`,
`gemini-3.1-flash-image`, `gemini-3.1-flash-lite-image`) ücretsiz katman
yok, hepsi resim başına ücretli. `AGENTS.md`'deki "ücretli sağlayıcılar
otomatik havuza girmez" kuralı nedeniyle varsayılan olarak kullanılmadı.
Cloudflare Workers AI'nin FLUX modeli (`@cf/black-forest-labs/flux-1-schnell`)
kredi kartı istemeden günlük 10.000 Neuron ücretsiz kota veriyor (resim
başına ~14 Neuron, günde kabaca birkaç yüz görsel).

**Anahtar deseni:** `modules/llm.py`'deki `user_key`/`user_groq_key` ile
birebir aynı — kullanıcıya özel, `privacy.protect` ile korumalı, ayrı
dosyalarda (`<kullanıcı>.cf_account.txt`, `<kullanıcı>.cf_token.txt`)
saklanan Cloudflare hesap kimliği + API token. Kullanıcılar arası fallback
yok; anahtarı olmayan kullanıcı için `NO_KEY` hatasıyla reddedilir.

**Kapsam dışı (bilinçli):** Bu modül hangi görselin ne zaman, hangi
prompt'la isteneceğine karar vermez — doğal dil tetikleme ve 7 görsel
türü için prompt/orkestrasyon katmanı ayrı bir iş olarak planlandı, henüz
yazılmadı. Çizimi her zaman model yapar; kod hiçbir pikseli kendisi
çizmez (Hamdi'nin açık kararı).

**Doğrulama:** `tests/test_image_gen.py` (13 test, ağa çıkmaz — sahte
`_session` ile). Ayrıca elle, gerçek bir PNG baytı (1×1 piksel) ile
uçtan uca akış (URL/Authorization header/yanıt çözümleme) çalıştırılıp
doğru PNG imzasıyla (`\x89PNG`) döndüğü doğrulandı. Gerçek Cloudflare
API'sine canlı çağrı bu sandbox'ın ağ izin listesi dışında olduğu için
yapılamadı — bu, Hamdi'nin PC'sinde ayrıca denenmeli.

## Tür tespiti ve teslim v1 — 25 Ekim 2026

`modules/visual_commands.py`: Hamdi ile konuşularak netleşen tasarım:

- **Tetikleme — hibrit:** önce ücretsiz sabit kelime kalıbı
  (`detect_type_by_keyword`); hiçbiri uymazsa modele bir kez sorulur
  (`detect_type_via_model`, kota yalnız bu durumda harcanır).
- **İçerik kaynağı:** Dosyalar ekranındaysa açık dosya/rapor otomatik
  kullanılır; sohbetteyse Jarvis "sohbetten mi, dosyadan mı?" diye
  sorar — bu soru-cevap akışı (`engine_commands.py`'ye bağlanma) henüz
  yazılmadı, `create_visual()` şimdilik içeriği hazır metin olarak alır.
- **Teslim:** üretilen PNG sohbete değil, mevcut Dosyalar ekranının
  zaten taradığı `Jarvis Dosyaları/Görseller` klasörüne kaydedilir —
  yeni bir ekran kurulmadı, var olan `PAGES.files` (nxapi.FILES_DIR)
  aynen kullanıldı.
- **Kalite:** kötü sonuçta kullanıcı yeniden deneyebilsin istendi;
  "yeniden dene" düğmesi/akışı da sohbet entegrasyonuyla birlikte
  yapılacak, henüz yok.

**Doğrulama:** `tests/test_visual_commands.py` (21 test, ağa/modele
çıkmaz). Tam paket (`modules.validation`): değişiklik öncesi/sonrası
aynı 1 failure/87 error (sandbox'ın önceden var olan `google-genai`
eksikliği) — regresyon yok. Bir gerçek hata bu PR'da bulundu ve
düzeltildi: `detect_type_via_model`'deki geniş `except Exception`
tanılama kaydı (`_record_failure`) tutmuyordu (proje kuralı:
`test_cleanup_security.test_every_broad_catch_has_diagnostic`).

## Sohbet entegrasyonu v1 — 25 Ekim 2026

`modules/visual_chat.py` (`command_manager.dispatch`'e bağlı, `desktop_agent`
gibi aynı seviyede): önceki PR'da bilinçli olarak dışarıda bırakılan
kısım tamamlandı.

- **Sohbette tetikleme:** `visual_commands.detect_type` eşleşirse
  `session.pending_visual` ile "sohbetten mi, dosyadan mı?" sorulur.
  "sohbet" → son konuşma geçmişi (`context.history_read`) içerik olur.
  "dosya" → kullanıcı Dosyalar ekranındaki "Görselleştir" düğmesine
  yönlendirilir (dosya adı çözümleme burada tekrar kurulmadı, tek
  yerde — Dosyalar ekranında — tutuldu).
- **Dosyalar ekranından tetikleme:** `nxapi.ACTIONS['gorsellestir']`
  ("dosyasını görselleştir") + `main_documents._file_command`: açık
  dosyanın `runtime.docs.summarize()` özeti içerik olur, soru
  sorulmaz (Hamdi'nin kararı: "Dosya kısmında olduğum için sohbeti
  sormaması gerekmiyormuş"). Eylem metninde tür kelimesi geçiyorsa
  ("...zaman çizelgesi olarak görselleştir") o tür zorlanır, yoksa
  `visualize` (genel) türüne düşer.
- **Yeniden dene:** `session.last_visual` son içerik+türü tutar;
  "yeniden dene"/"tekrar dene" aynı parametrelerle yeniden üretir
  (Hamdi: "tabii ki tekrar denesin, kota harcar ama sonuç olmadıktan
  sonra ne işe yarar").
- `webui/nx.js`: Dosyalar ekranına PDF/Word/Excel/Diğer satırlarına
  ve detay panelinin Yapay Zekâ sekmesine "Görselleştir" düğmesi
  eklendi; "Nasıl çalışır?" açıklamasına bir satır eklendi.

**Doğrulama:** `tests/test_visual_chat.py` (12 test — pending-soru
akışı, yeniden dene, hata yönetimi, Dosyalar ekranı eylemi; hepsi
sahte `create_visual` ile, ağa çıkmaz). Bir gerçek hata bulundu ve
düzeltildi: `detect_type_via_model`'de `from modules import llm`
import'u `try` bloğunun DIŞINDaydı — bu sandbox'ta `google-genai`
eksikliği yüzünden `ImportError` try/except'i atlayıp doğrudan
patlıyordu; import artık `try` içinde. Ayrıca `visual_chat.py`'deki
bir `except Exception`'da tanılama kaydı ilk ifade olmadığı için
proje testi (`test_cleanup_security`) yakaladı, düzeltildi.

Tam paket: `_file_command` üzerinden geçen 2 yeni test, bu sandbox'ta
zaten var olan `modules.llm`/`google-genai` eksikliğine çarpıyor
(`test_translation_regressions.py`'deki eşdeğer test de aynı şeyi
yapıyor, kontrol edildi) — gerçek bir regresyon değil, PC'de sorun
olmaz. 1 failure/89 error (87+2), öncekiyle aynı kategori.

**Hâlâ kapsam dışı:** gerçek Cloudflare API'sine canlı çağrı (sandbox
izin vermiyor, PC'de denenmeli); sohbetten "dosya" cevabında dosya
adını doğrudan chat'te yazdırıp otomatik çözme (şimdilik Dosyalar
ekranına yönlendiriliyor).

### Windows CI düzeltmesi — 25 Ekim 2026

Gerçek Windows CI'da (bu sandbox'ta değil — orada `google-genai`
gerçekten kurulu) iki gerçek hata çıktı, Hamdi'nin paylaştığı log'dan
bulundu:

1. `visual_chat.handle`, `session.pending_visual`/`last_visual`'e
   doğrudan öznitelik erişimiyle bakıyordu. `test_command_manager.py`
   gibi bazı eski testler `session`'ı hafif bir `SimpleNamespace` ile
   taklit ediyor (yalnız o testin ihtiyacı olan alanlarla) — bu
   alanlar orada yoktu, `AttributeError` fırlıyordu. Düzeltme:
   `getattr(session, "...", None)`.
2. Bu PR'ın kendi testindeki (`FileButtonGorsellestirTests._runtime`)
   sahte `runtime` nesnesinde `tr` alanı unutulmuştu;
   `_file_command` her eylemde `runtime.tr.target_from_command(act)`
   çağırıyor (üretimde `runtime.tr` her zaman var, bu yalnız test
   fixture'ının eksikliğiydi). Düzeltme: fixture'a gerçek
   `modules.translate` eklendi.

Doğrulama: bu sandbox'ta `google.genai`/`google.genai.types` sahte
modüllerle (gerçek davranış değiştirilmeden, yalnız import zincirini
açmak için) taklit edilip tüm paket (2446 test, `unittest discover`)
çalıştırıldı — her iki düzeltmeden sonra kalan tek hata ilgisiz bir
alt-süreç testiydi. Normal (taklitsiz) ortamda tam paket tekrar 1
failure/87 error'a döndü — PR açılmadan önceki orijinal baseline ile
birebir aynı, hiç fazladan hata yok.

### Sohbette gereksiz model çağrısı düzeltmesi — 25 Ekim 2026

Yukarıdaki iki düzeltmeden sonra Windows CI'da farklı, daha önemli bir
hata çıktı: geliştirme modu duman testi (sonradan kaldırıldı), cevapta
beklenen `\`\`\`diff` ve `data:image/svg+xml;base64,` metinlerini
bulamayıp başarısız oldu.

Kök neden: `visual_chat.handle`, `command_manager.dispatch`'in en
başında HER sohbet mesajında çalışıyor. Sabit kelime kalıbı
(`detect_type_by_keyword`) uymazsa `detect_type` otomatik olarak
modele bir kez soruyordu ("bu bir görsel isteği mi?") —
`gorsel-komutlar.md`'nin "Tür tespiti" bölümünde bu model çağrısı
"nadiren" ve yalnız açık bir eylemde (Dosyalar ekranındaki
"Görselleştir" düğmesi) harcanması amaçlanmıştı. Ama sohbete bağlanınca
bu, kalıba uymayan HER normal cümle için (ör. geliştirme modunda model
araç çağrısı üretirken) fazladan bir Gemini isteği anlamına geliyordu
— hem `AGENTS.md`'deki "gereksiz Gemini çağrısı eklenmez (kota)"
kuralına aykırı hem de geliştirme modunun kendi model çağrı sırasını
bozup testi patlatıyordu (test, `dev.llm.ask`'i sahte sabit bir cevap
listesiyle değiştiriyor; araya giren bu ekstra çağrı listeyi kaydırdı).

Düzeltme: `visual_chat.handle`'daki otomatik sohbet tetiklemesi artık
yalnız ücretsiz `detect_type_by_keyword`'ü kullanıyor, model
fallback'ine (`detect_type_via_model`) hiç düşmüyor. Dosyalar
ekranındaki "Görselleştir" düğmesi (`main_documents._file_command`)
zaten sabit "görselleştir" kelimesiyle `visualize` türüne eşleştiği
için bu değişiklikten etkilenmedi — model çağrısı o yolda zaten hiç
tetiklenmiyordu.

Doğrulama: geliştirme modu duman testi gerçekten çalıştırılıp (sahte
`google.genai` ile) düzeltmeden önce başarısız, sonra geçtiği
doğrulandı. `tests/test_visual_chat.py` + `tests/test_visual_commands.py`
(33 test) hepsi geçti. Tam paket (`modules.validation`) bu sandbox'ta
görsel/ses modülleriyle ilgisiz, önceden var olan sahte-modül
eksikliklerinde (13 failure/25 error, hem düzeltme öncesi hem sonrası
birebir aynı sayı) duruyor — bu değişiklikten kaynaklı yeni bir hata
yok.

## Dosyalar ekranına açıklama sekmesi — 25 Ekim 2026

`webui/nx.js` `PAGES.files`'a "Nasıl çalışır?" düğmesi eklendi
(`ACT.fhelp`): dosya yükleme, arama, yapay zekâ araçları, dosya
listesi/detay paneli ve kategori filtrelerini düz dilde açıklayan bir
pencere açar. Saf arayüz değişikliği, backend'e dokunmadı;
`node --check webui/nx.js` ile sözdizimi doğrulandı.


**BRAIN-03 #613 accepted CHAT fallback ayrımı:** Model CHAT kararı kabul edildiyse son görsel retry'ını tetikleyen eski ham domain parser'a cümle geri bırakılmaz. `visual_chat.handle` ayrıca olumlu tam retry grameri ister; gerçek Cloudflare/PNG canlı üretimi test edilmedi, accepted-chat/şüpheli quoted data Full model holdout açık.
