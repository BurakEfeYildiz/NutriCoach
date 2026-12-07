# Food Catalog import ve senkronizasyonu

NutriCoach öğün aramalarında yerel `foods`, `food_aliases` ve `food_portions` tablolarını kullanır. Dış servisler yalnızca veri alma ve senkronizasyon kaynağıdır; normal öğün kaydı sırasında ağ isteği yapılmaz. Importer mevcut kullanıcı gıdalarına dokunmaz ve bütün dış kayıtları `owner_user_id = NULL` olarak saklar.

## Mimari

`app/food_catalog/providers` içindeki sağlayıcılar dış veriyi ortak `NormalizedFood`, `NormalizedAlias` ve `NormalizedPortion` modellerine çevirir. `validation.py` yazma öncesi zorunlu besinleri, negatif/gerçek dışı değerleri, GTIN'i, porsiyonları ve kalori-makro tutarlılığını denetler. Tutarlılık farkı toleranslı bir uyarıdır; tek başına kayıt reddetmez. Eksik opsiyonel besinler `NULL` kalır.

`importer.py` kayıtları toplu olarak önceden yükler. Kimlik sırası şöyledir:

1. Aynı `(source, source_food_id)` aynı NutriCoach kaydını günceller ve kararlı `id` değerini korur.
2. Başka bir global kayıtta bulunan geçerli barkod yeni kayıt oluşturulmasını engeller ve çatışma olarak raporlanır.
3. Ad benzerliği otomatik birleştirme yapmaz.

Aynı kaynak tekrar çalıştırıldığında alias çoğalmaz. Yalnızca o sağlayıcıya ait porsiyonlar yenilenir; başka bir sağlayıcının veya manuel kürasyonun porsiyonları korunur. Senkronizasyon `last_synced_at` alanını günceller ve ham yanıt yerine küçük provenance bilgileri saklar.

## Türkçe canonical katman ve arama sıralaması

`app/data/catalog/turkish_common_foods.json`, kaynak kayıtlarından ayrı 90 kontrollü kullanıcı kavramı içerir. Bunların `source_data_type` değeri `curated_generic`, reliability değeri `manually_verified` ve her birinin metadata alanında özgün USDA/CoFID kayıt adı, kimliği, temeli ve lisansı bulunur. Ham İngilizce USDA satırı silinmez; provenance/reference kaydı olarak daha düşük sırada kalır.

Veri seti; süt ürünleri, yumurta, et ve kümes hayvanları, balık, tahıl, ekmek, baklagil, sebze, meyve, kuruyemiş/tohum, yağ ve temel sosları kapsar. Türk mutfağına özgü birleşik yemekler ile güvenilir ve birebir referansı bulunmayan genel ürün adları bu katmana alınmaz. Özellikle peynir türleri veya ayran gibi üretim tarifine göre ciddi değişen kavramlar, uygun Türkiye kaynağı bulunmadan yabancı bir ürünle eşleştirilmez.

Arama deterministik bir puan kullanır. Kişisel gıdalar, tam canonical eşleşme, marka niyeti, curated generic türü, varsayılan kavram işareti, tam alias, bütün sorgu tokenlarının eşleşmesi, prefix ve reliability değerlendirilir. `source_metadata.search_priority` yalnızca küçük curated veri setinin kendi içindeki anlaşılır sıralamayı belirler. Ham USDA açıklamalarına UX cezası uygulanır. Böylece `süt` genel kavramları, `içim fit` ise marka ve ürün tokenlarını içeren ürünü öne çıkarır. Bu puanlama ML kullanmaz ve testlerle sabittir.

Küratörlü veriyi dry-run veya yerel import etmek için:

```sh
python -m app.food_catalog.importer \
  --provider manual --file app/data/catalog/turkish_common_foods.json --dry-run

python -m app.food_catalog.importer \
  --provider manual --file app/data/catalog/turkish_common_foods.json
```

USDA SR Legacy resmi CSV arşivinden aynı dosyayı yeniden üretmek ve kalite denetimini çalıştırmak için:

```sh
python scripts/build_turkish_common_foods.py \
  --usda-csv-dir /path/to/FoodData_Central_sr_legacy_food_csv_2018-04

python -m app.food_catalog.audit \
  --file app/data/catalog/turkish_common_foods.json \
  --json-report /tmp/nutricoach-curated-audit.json
```

Builder besin değeri tahmin etmez. Editoryal eşleme yalnızca tam USDA kaydı kimliğini ve Türkçe kullanıcı kavramını bağlar; makro ve kalori değerlerini resmi CSV satırından okur. Mevcut süt kayıtları CoFID referansını korur. Audit; canonical/source kimliği tekrarlarını, riskli alias çakışmalarını, eksik temel besin veya provenance alanlarını, geçersiz temel/değerleri ve kullanıcıya sunulmaması gereken ham kaynak adlarını denetler.

### SQLite sayısal sözleşmesi

Uygulamanın `Amount` SQLAlchemy tipi semantic Decimal değerleri iki ondalıkla taşır. SQLite backend’i bu değerleri floating point hatasından kaçınmak için integer hundredths olarak saklar; PostgreSQL aynı alanları `NUMERIC(12,2)` saklar. Örneğin semantic `100.00`, SQLite dosyasında `10000`; `357.78` ise `35778` görünür. `process_result_value` bunları domain/API sınırında tekrar `100.00` ve `357.78` yapar. Importer değerleri bölmez veya çarpmaz; TypeDecorator bu sınırı yönetir.

Küratörlü süt referansları CoFID tarafından 100 g temeliyle yayımlandığı için aynı temel korunmuştur. Yoğunluk verisi olmadan 100 g → 100 ml dönüşümü yapılmamıştır. Open Food Facts etiketi açıkça 100 ml verdiğinde paketli ürün `per_100ml` saklanır.

## Sağlayıcılar ve kalite

- **USDA FoodData Central:** Ortak gıdalar için küçük, açıkça küratörlü sorgu listesi ve yalnızca tam ad eşleşmesi kullanılır. `reliability=government_reference`.
- **Open Food Facts:** `countries_tags_en=turkey` filtresiyle paketli ürünleri sayfalar. Geçerli ad, GTIN ve temel kalori/makroları olmayan kayıtlar elenir. İçeceklerde bildirilen 100 ml temeli korunur; bilinmeyen yoğunlukla gram/ml dönüşümü yapılmaz. `reliability=crowdsourced_label`.
- **Starbucks Türkiye:** `app/data/catalog/starbucks_tr.json`, Starbucks Türkiye'nin resmî içecek ve yiyecek enerji tablolarından alınan kayıtları taşır. İçecek boyutu ve süt/içecek seçeneği başına ayrı besin kaydı kullanılır; böylece farklı Tall/Grande/Venti enerjileri tek değerde birleştirilmez. Kaynak yalnızca enerji yayımladığı için makro, şeker, lif ve sodyum alanları `NULL` kalır. `reliability=official_brand_reference`.
- **Manual JSON:** İnsan tarafından doğrulanmış gelecek veri setleri için `data/manual/food-catalog.schema.json` sözleşmesini kullanır. `reliability=manually_verified`.

Türkçe arama normalizasyonu Unicode NFKC/NFKD, case folding, `ı/İ` dönüşümü, noktalama ve boşluk normalizasyonunu tek uygulamada yapar. Görünen ad korunur. Arama `İçim/icim`, `Ülker/ulker`, `Sütaş/sutas` ve `2 yumurta` gibi girdileri destekler. Alias üretimi yalnızca kaynak adı ve güvenilir küratörlü karşılıklarla sınırlıdır.

## Güvenli çalıştırma

Importer hem dry-run hem yazma modunda yalnızca `APP_ENV=local|development|test` ve SQLite hedefini kabul eder. PostgreSQL, Cloud SQL ve `production` ortamı koşulsuz reddedilir. Importer tablo silmez, truncate etmez ve kullanıcı verisini değiştirmez.

```sh
# Yaklaşık 1000 Türkiye ürünü; sıfır DB mutasyonu
python -m app.food_catalog.importer \
  --provider openfoodfacts --country TR --limit 1000 --dry-run

# Aynı pilotu yerel SQLite'a yaz
python -m app.food_catalog.importer \
  --provider openfoodfacts --country TR --limit 1000

# Küçük USDA küratörlü örnek (USDA_FDC_API_KEY gerekir)
python -m app.food_catalog.importer --provider usda --limit 8 --dry-run
python -m app.food_catalog.importer --provider usda --limit 8

# USDA'nın kısıtlı DEMO_KEY kotasıyla yalnızca küçük smoke denemesi
python -m app.food_catalog.importer --provider usda --limit 2 --demo-key --dry-run

# Manuel veri seti
python -m app.food_catalog.importer \
  --provider manual --file data/manual/verified-products.json --dry-run

# Starbucks Türkiye resmî enerji tabloları
python -m app.food_catalog.importer \
  --provider manual --file app/data/catalog/starbucks_tr.json --dry-run
python -m app.food_catalog.importer \
  --provider manual --file app/data/catalog/starbucks_tr.json
```

Starbucks Türkiye kaydı resmi enerji tablolarındaki kcal ve kJ değerlerini
`source_metadata` içinde saklar. Katalog modelinde makro, şeker, lif ve sodyum
alanları bulunmadığı için resmi tabloda yer almayan bu alanlar `null` bırakılır;
hiçbir değer tahmin edilmez. Boyut/süt seçimi besin değeri değişiyorsa ayrı
idempotent food kaydı ve resmi porsiyon olarak tutulur.

`--json-report report.json` ile makinece okunur rapor üretilebilir. Rapor fetched/valid/rejected, insert/update/unchanged, duplicate, alias/porsiyon, ret nedenleri, uyarılar ve güvenli hata sınıflarını içerir. API anahtarı ve ham ürün yanıtı rapora yazılmaz.

Gerekli ayarlar:

```env
USDA_FDC_API_KEY=...
OPEN_FOOD_FACTS_USER_AGENT=NutriCoach/1.0 (https://github.com/BurakEfeYildiz/NutriCoach)
```

Open Food Facts, özel User-Agent ve ölçülü istek ister. API oran sınırları için bounded retry/backoff vardır. Birkaç yüz kaydı aşan düzenli senkronizasyonlarda API sayfalaması yerine resmi bulk export önerilir. Bu görev scheduler veya bulut job eklemez.

### Open Food Facts kalite katmanı

`app.food_catalog.quality`, OFF kayıtlarını deterministik olarak A, B, C veya REJECT seviyesine ayırır. Puan ve nedenler mevcut `source_metadata` alanında tutulur; migration gerekmez. Eksik marka/kategori, belirsiz ad ve ilgili OFF kalite uyarıları puanı azaltır. Geçersiz barkod, eksik temel makrolar, geçersiz beslenme temeli veya yapısal olarak imkânsız değerler REJECT üretir. Arama A/B/C için yalnızca küçük bir ağırlık kullanır; curated generic ve açık marka niyeti daha güçlü kalır. REJECT kayıtlar normal sonuçlardan çıkarılır.

Mevcut yerel OFF kayıtlarını ağ isteği yapmadan analiz etmek veya puanları metadata'ya yazmak için:

```sh
python -m app.food_catalog.quality --json-report /tmp/off-quality.json
python -m app.food_catalog.quality --apply --json-report /tmp/off-quality.json
```

Komut yalnızca local/development/test ortamındaki SQLite veritabanını kabul eder.

### Resmî OFF bulk export

Yüzlerce ürünü aşan katalog işleri paginated arama API'si yerine OFF'nin resmî sıkıştırılmış CSV/TSV export'unu kullanır. `OpenFoodFactsBulkProvider` dosyayı belleğe yüklemeden satır satır okur, yalnızca `countries_tags` içinde `en:turkey` bulunan kayıtları normalizer'a geçirir ve mevcut validation, quality, deduplication ve importer hattını aynen kullanır. Görseller indirilmez.

```sh
curl -L --continue-at - \
  -o /tmp/en.openfoodfacts.org.products.csv.gz \
  https://static.openfoodfacts.org/data/en.openfoodfacts.org.products.csv.gz

python -m app.food_catalog.importer \
  --provider openfoodfacts-bulk \
  --file /tmp/en.openfoodfacts.org.products.csv.gz \
  --country TR --limit 6000 --dry-run \
  --json-report /tmp/off-bulk-dry-run.json
```

Kaynak attribution ve ODbL/DbCL metadata'sı korunur. Bulk dosyası büyük olduğundan repoya eklenmez. Sağlayıcı `raw_scanned` ve `turkey_relevant` sayaçlarını raporlar.

## Yeni sağlayıcı veya manuel veri seti

Yeni sağlayıcı `CatalogProvider.fetch()` uygulayıp her kaydı `NormalizedFood` olarak üretmelidir. Ağ sağlayıcıları `RetryingHTTPProvider` üzerinden timeout ve bounded retry davranışını kullanabilir. CLI'daki sağlayıcı fabrikasına eklendikten sonra aynı validation/dedup/upsert hattı otomatik kullanılır.

Manuel veri seti `schema_version: 1` ve `foods` dizisi içerir. Her porsiyon gram, ml veya serving karşılıklarından en az birini açıkça belirtmelidir. Kaynağın vermediği besin veya dönüşüm uydurulmamalıdır. Starbucks veri setindeki `source_food_id` değerleri ürün, seçenek, boyut ve resmî porsiyon bilgisinden deterministik üretilmiştir; aynı dosyayı yeniden çalıştırmak duplicate oluşturmaz.

## Kaynak ve lisans notları

- USDA FoodData Central API rehberi, verinin kamu malı olduğunu ve CC0 1.0 ile yayımlandığını belirtir; kullanım izni gerekmez, kaynak gösterimi istenir: <https://fdc.nal.usda.gov/api-guide.html>
- Open Food Facts veritabanı ODbL 1.0, tekil içerikler DbCL 1.0 kapsamındadır; görseller CC BY-SA koşullarına tabidir: <https://openfoodfacts.github.io/openfoodfacts-server/api/> ve <https://world.openfoodfacts.org/data>
- UK CoFID 2021 veri seti resmi GOV.UK yayınıdır ve Open Government Licence v3.0 altında sunulur: <https://www.gov.uk/government/publications/composition-of-foods-integrated-dataset-cofid>

Bu importer OFF görsellerini almaz. ODbL attribution ve share-alike yükümlülükleri korunmalıdır. Katalog halka açık ürün özelliğine dönüştürülmeden önce kullanıcı arayüzünde attribution ve türetilmiş veritabanının dağıtım koşulları hukuk/ürün açısından gözden geçirilmelidir.

## Şema ve performans kararı

Mevcut migration zaten `(source, source_food_id)` unique constraint'ini ve `normalized_name`, `normalized_alias`, `barcode`, `owner_user_id` indekslerini içerdiği için yeni migration gerekmedi. İlk pilot ve mevcut arama için bunlar yeterli. PostgreSQL trigram uzantısı bu aşamada etkinleştirilmedi; katalog büyüyüp ölçülmüş arama gecikmesi oluşursa ayrı, belgelenmiş bir migration olarak değerlendirilebilir.
