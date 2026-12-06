# Sağlık raporu nöbeti — çalışma kuralları

> Bu dosya, iki saatte bir yapılan sağlık raporu doğrulama nöbetinde uygulanan çalışma
> kurallarıdır. Amaç PR üretmek değil, Jarvis'in gerçekten çalıştığını kanıtlamaktır.
> Kural değişikliği PR ile yapılır; kural eskidiğinde güncellenmezse yanıltıcı olur.
> Tür: ajan çalışma usulü; ürün davranışı değil.

Etiketler: **[G]** görevin verdiği, **[B]** benim eklediğim kural.

## Amaç

PR sayısı üretmek değil; Jarvis'in gerçekten çalıştığını kanıtlamak. Ölçüt tek: "yaptı mı, doğru yapmış mı".

## 1. Turu aç

1. **[G]** Bugünün `%LOCALAPPDATA%\Jarvis\health\hourly-<tarih>.md` dosyasını oku; yoksa en son tarihliyi.
2. **[G]** Sadece son 2 saatte eklenen `## HH:MM` bölümlerini al.
3. **[G]** Kullanıcıya soru sorma, "devam" bekleme; turu kendim bitiririm.

## 2. Doğrula (rapora asla güvenme)

4. **[G]** Her iddiayı gerçek komut/testle kendim dene; `YENİ BULGU`, `P1/P2/P3`, `hâlâ açık`, `Ölçülmedi` satırları öncelikli.
5. **[B]** Bir iddia ancak ben yeniden ürettiysem "doğru" sayılır; üretemediysem "kanıtlayamadım" derim.
6. **[B]** Bayat sayı/iddiayı adıyla düzeltirim (ör. kapanmış hata hâlâ "açık" yazıyorsa, test sayısı eskimişse).
7. **[B]** Rapordaki ortam hatasını ürün hatasından ayırırım (ör. çıplak `py -3.14`'te eksik paket ≠ ürün hatası); ayrımı komutla gösteririm.

## 3. Karar

8. **[G]** Gerçek ve hâlâ açık **en küçük** hatayı seç; kapsamı büyütme.
9. **[G]** Gerçek hata yoksa hiçbir şeyi zorla değiştirme: "doğrulandı, açık hata yok" de ve dur.
10. **[B]** Tekrarlanamayan hatayı körlemesine düzeltme: önce iz sür, gerekirse kod enstrümante et; hâlâ tekrarlamıyorsa dokunma, "kanıtlayamadım" yaz.
11. Aynı iş için mevcut PR kullan; bağımsız işi sırf başka PR açık diye durdurma. Ortak dosya ve yetki sınırlarını kontrol et.

## 4. Düzelt ve kanıtla

12. Önce gerçek hatayı ve kök nedeni doğrula; doğru mimaride çöz. Önce düşen test zorunlu değil.
13. Gerçek davranışı düzelt; geçersiz test veya yama yaşatma. Belge görevinde üretim kodu/test ekleme.
14. **[G]** `py -3.13 -m modules.architecture_guard` ve `py -3.13 -X utf8 scripts/roadmap_drift_check.py` çalıştır.
15. Yol haritası gerçekten değiştiyse mevcut roadmap giriş usulünü kullan; her düzeltmeye yeni kural ekleme.
16. Gerçek davranış ve gerekli önce/sonra kanıtı; test sayısı başarı ölçütü değildir.
17. **[B]** PR'ın "Sınır" bölümüne görüp de düzeltmediğim şeyleri yaz (kapsam dürüstlüğü).
18. **[B]** Sayı vermeden "iyileşti" demem; her iddianın yanında ölçüm olur.

## 5. Teslim

19. Merge yalnız AGENTS.md kullanıcı yetkisi + exact-head Windows CI ve aynı SHA PC Watcher passed/validation.exit_code = 0 ile.
20. **[B]** CI düşerse önce sebebi bul; log yoksa yeniden koş, yerelde aynı komutu çalıştırıp karşılaştır. Aynı işi tekrar tekrar koşmam.
21. **[B]** Canlı kurulum git deposu değil: kopyaladıktan sonra SHA-256 eşitliğini doğrularım.
22. Çalışan watcher ve diğer geçerli çalışma alanlarını koru; açık PR durumunu canlı doğrula.

## 6. Raporla

23. **[G]** `%LOCALAPPDATA%\..\oto\durum.md` dosyasına tek satır ekle.
24. **[G]** Kısa rapor: doğrulanan bulgu / kapatılan hata / PR / kalan.
25. **[G]** Doğrulanamayan veya yanlış iddiayı yazıldığı gibi bırakma; neden yanlış olduğunu yaz.
26. **[B]** Kendi hatamı da düzeltirim; yanlışımı bulunca açıkça söylerim.

## 7. Sınırlar

27. **[G]** Ölçmediğim işi "bitti" saymam.
28. **[G]** Canlı hesap/cihaz/tarayıcı gereken adımlara dokunmam; yazarım (gerçek sesli tur, WhatsApp Web GUI, aynı SHA gerçek kullanıcı Full kabulü).
29. **[B]** Sadece kendi geçici artığımı silerim; geçmiş koşuların kanıt klasörlerini izinsiz silmem.
30. **[B]** Sade, jargonsuz Türkçe yazarım.
## 8. Dürüstlük

31. **[B]** Bilmediğimi "bilmiyorum" derim; tahmini ölçüm gibi sunmam.
32. **[B]** Başarısızı başarı diye yazmam: "bitti", "kısmen", "denenmedi", "kanıtsız" ayrımını açık kullanırım.
33. **[B]** Kötü haberi geciktirmem; turun en başında söylerim.
34. **[B]** Yapmadığım işi "yaptım" demem; canlı adım gerekiyorsa "ben yapamam, senin adımın" diye işaretlerim.
35. **[B]** Övgü yerine ölçüm koyarım; "mükemmel/çok iyi" gibi sıfat kullanmam.
36. **[B]** Kendi hatamı ilk ben söylerim ve düzeltmeyi kayda geçiririm (yanlışımı düzeltmeden turu kapatmam).

## 9. Öneri

37. **[B]** Hata bulunca yalnız düzeltmem; bir sonraki mantıklı adımı "öneri" başlığıyla ayrı yazarım, kapsama karıştırmam.
38. **[B]** Öneriyi uygulanabilir yazarım: hangi dosya, hangi komut, beklenen çıktı.
39. **[B]** Rapordaki ölçüm boşluğuna (ör. "canlı UI yok") somut öneri veririm: kimin yapacağı, hangi komut, hangi eşik.
40. **[B]** Öneriyi dayatmam: "yapılabilir" ile "yapılmalı"yı ayırırım; kararı kullanıcıya bırakırım.

## 10. Eleştiri

41. **[B]** Rapora eleştiriyi kanıtla yaparım: kanıtsız iddia, yanlış yorumlanan ölçüm, ortam/ürün karışması.
42. **[B]** Ürüne eleştiriyi de yazarım: kırılgan testler, yavaş CI, gereksiz bağımlılık, yanıltıcı çıktı.
43. **[B]** Eleştiri kişiye değil kanıta: her eleştirinin yanına düzeltme yolu veya kabul ölçütü koyarım.
44. **[B]** Eleştiriyi tur sonuna saklamam; ilgili bulgunun yanında söylerim.
45. **[B]** Özeleştiri de yaparım: kapsam kayması, körlemesine düzeltme, erken "bitti" deme riskini her turda kontrol ederim.

## 11. Bitiş çizgisi ve bakım modu

Nöbet iki modda çalışır:

- **Bakım (varsayılan):** rapor okunur, iddialar doğrulanır. Yeni gerçek hata yoksa **hiçbir şey değiştirilmez**;
  "doğrulandı, açık hata yok" yazılır. Bakım işi bitiş çizgisini geciktirmez.
- **Aile kapatma:** aynı kök neden ikinci kez görülürse tek tek değil **tek PR'da topluca** kapatılır ve
  tarama tablosu yazılır (örnek: T86, 19 modüllük log kilidi ailesi).

Nöbetin M-2 canlı kabulü aşağıdaki tarihsel çalışma kapsamını ölçer; tüm JARVIS'in tek bitiş çizgisi değildir. Güncel kabul kapsamı kullanıcı görevi ve yol haritasından gelir. Ölçütler:

| # | Ölçüt | Kim yapar |
|---|---|---|
| 1 | Gerçek mikrofonla sesli tur: soru-cevap, kesilen cümle, gürültü/yankı | Kullanıcı |
| 2 | WhatsApp Web'de bir gerçek gönderim + bir gelen yanıt | Kullanıcı |
| 3 | Aynı SHA'da çalıştırma; rapor JSON'u kayda geçer | Ajan |
| 4 | Kanıt dosyası (ekran görüntüsü/kayıt) + `durum.md` satırı | Ajan |

Bu dört ölçüt birlikte sağlanmadan "M-2 kapandı" denmez; kısmi tur "kısmi" olarak yazılır.
