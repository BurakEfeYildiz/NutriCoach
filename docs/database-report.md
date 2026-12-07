# Veritabanı Durum Raporu

Tarih: 2026-12-07 · Kaynak: yerel `nutricoach.db` (SQLite) · Yalnızca okuma yapıldı, hiçbir kayıt değiştirilmedi.

## Özet

| Tablo | Kayıt |
|---|---|
| foods | 3675 |
| food_aliases | 7290 |
| food_portions | 2984 |
| recipes | 2 |
| users | 4 |
| meals / meal_items | 12 / 20 |

Katalogdaki yiyeceklerin kaynak dağılımı:

| Kaynak | Kayıt | Oran | Baz | Güvenilirlik etiketi |
|---|---|---|---|---|
| starbucks_tr | 2108 | %57 | 2106 servis başı, 2 100 g | official_brand_reference |
| open_food_facts | 1468 | %40 | 1410 / 100 g, 58 / 100 ml | crowdsourced_label |
| manual | 90 | %2,5 | 100 g | manually_verified |
| usda | 9 | %0,2 | 100 g | government_reference |

Kullanıcı öğünlerinde bugüne kadar yalnızca **manual** kaynaklı yiyecekler kullanılmış. Starbucks ve OFF kayıtları aramada çıkıyor ama hiç seçilmemiş.

## Bulunan sorunlar

### 1. Starbucks kayıtlarında makro yok (kritik)
2108 Starbucks kaydının **tamamında** protein, karbonhidrat, yağ ve lif değerleri boş. Sadece kalori var. Bu ürünler öğüne eklenince makro barları ve koç analizleri eksik hesaplanıyor. Ayrıca katalogun yarısından fazlasını tek bir zincirin içecek varyantları oluşturuyor (ör. aynı Frappuccino × 5 süt × 4 boy). Bu da aramayı "yumurta", "yoğurt" gibi temel yiyeceklerde gürültülü hale getiriyor.

### 2. Kategori karmaşası
**805 farklı kategori** var ve tek bir sözlüğe bağlı değiller:
- Türkçe/İngilizce karışık: `Yogurts`, `en:yogurts`, `Yoğurt`
- OFF'tan ham gelen çok seviyeli yollar: `Cereals and their products, Penne rigate`
- Marka kategorileri: `Frappuccino® Krema Bazli Karişim İçecekler`
- 302 kayıtta kategori hiç yok.

### 3. Tekrar eden ürünler
Normalize isme göre **60 grup, 131 kayıt** tekrar ediyor. Örnekler: `Sütaş Ayran` (5), `Sütaş Kaymaksız Yoğurt` (5), `Ülker Hanımeller` (3), `Yoğurt` (manual + OFF). Barkod tekrarı yok; tekrarlar farklı barkodlu aynı ürün veya farklı gramajlardan geliyor.

### 4. Şüpheli enerji değerleri
39 kayıtta kalori ile makrolardan hesaplanan enerji (4·P + 4·K + 9·Y) arasında %35'ten büyük fark var. Bunlar büyük olasılıkla OFF'taki hatalı etiket girişleri.

### 5. İsim kalitesi
OFF kayıtlarında marka tekrarları (`Dr. Oetker Dr Oetker Do Whipped Cream`), gramaj isimde (`eti çikolatalı antep fıstıklı 17 gr`), Kiril karakterler (`Cappy … капи`) ve markasız/anlamsız isimler (`Boombastic`) var. 494 OFF kaydında lif değeri yok (kabul edilebilir).

### 6. Temel yiyecek kapsamı zayıf
Günlük hayatta en çok girilen genel yiyecekler (manual) sadece 90 kayıt. Türk mutfağının temel öğeleri (menemen, mercimek çorbası, simit, lahmacun, pilav çeşitleri vb.) ve porsiyon bilgileri eksik: 90 manual kayıt için yalnızca 12 porsiyon tanımı var.

### 7. Tarifler
Sadece 2 tarif var. Tarifler sayfasının boş görünmesinin asıl sebebi bu.

## Önerilen temizlik planı (uygulama güncellemesinden sonra)

1. **Starbucks:** Ya makrolarla birlikte yeniden içe aktar ya da varyantları sadeleştir (her içecek için tek kayıt + boy/süt porsiyonları). Makrosu olmayan kayıtları aramada en alta it veya gizle.
2. **Kategori sözlüğü:** ~15 Türkçe üst kategori tanımla (Kahvaltılık, Süt ürünleri, Et/Tavuk/Balık, Baklagil, Tahıl/Ekmek, Sebze, Meyve, Atıştırmalık, Tatlı, İçecek, Kahve zinciri, Hazır yemek, Sos/Yağ…). OFF ve Starbucks kategorilerini bu listeye eşle.
3. **Tekrarlar:** 60 grubu birleştir. Öğünlerde kullanılan kaydı koru, diğerlerini alias olarak bağla.
4. **Şüpheli 39 kayıt:** Elle gözden geçir veya katalogdan çıkar.
5. **İsim temizliği:** Marka tekrarını, gramaj ekini ve Latin dışı karakterleri normalizasyon katmanında düzelt.
6. **Temel yiyecekler:** `app/data/catalog/turkish_common_foods.json` dosyasını ~300 yaygın Türk yiyeceğine ve gerçekçi porsiyonlara (adet, kaşık, kase, dilim) genişlet.
7. **Arama sıralaması:** manual > usda > OFF (eksiksiz) > Starbucks.
