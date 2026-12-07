"""Build the reviewed Turkish common-food JSON from an official USDA SR CSV export.

The mapping below is deliberately editorial: Turkish names and preparation states
are reviewed one by one. Nutrition values are read from the official source files,
never estimated. Existing CoFID-backed milk records in the dataset are preserved.

Usage:
  python scripts/build_turkish_common_foods.py \
    --usda-csv-dir /path/to/FoodData_Central_sr_legacy_food_csv_2018-04
"""

import argparse
import csv
from decimal import Decimal
import json
from pathlib import Path


# slug, FDC ID, Turkish canonical name, category, aliases, default, priority
MAPPINGS = [
    ("boiled-egg", "173424", "Haşlanmış Yumurta", "Yumurta", ["haşlanmış yumurta", "boiled egg"], False, 90),
    ("chicken-thigh-cooked", "172388", "Tavuk But, Pişmiş", "Et ve kümes hayvanları", ["pişmiş tavuk but", "tavuk but"], False, 80),
    ("turkey-breast-cooked", "171496", "Hindi Göğsü, Pişmiş", "Et ve kümes hayvanları", ["pişmiş hindi göğsü", "hindi göğsü"], False, 85),
    ("ground-beef-95-raw", "171790", "Dana Kıyma (%5 Yağ), Çiğ", "Et ve kümes hayvanları", ["çiğ yağsız dana kıyma", "dana kıyma yüzde 5 yağ"], False, 80),
    ("ground-beef-95-cooked", "171792", "Dana Kıyma (%5 Yağ), Pişmiş", "Et ve kümes hayvanları", ["pişmiş yağsız dana kıyma"], False, 85),
    ("salmon-atlantic-cooked", "175168", "Somon, Pişmiş", "Balık", ["pişmiş somon", "somon"], True, 90),
    ("tuna-water-canned", "171986", "Ton Balığı, Suda Konserve", "Balık", ["suda ton balığı", "konserve ton balığı"], True, 90),
    ("sea-bass-cooked", "173694", "Levrek, Pişmiş", "Balık", ["pişmiş levrek", "levrek"], True, 90),
    ("bulgur-dry", "170688", "Bulgur, Çiğ", "Tahıllar", ["çiğ bulgur", "kuru bulgur"], False, 80),
    ("bulgur-cooked", "170287", "Bulgur, Pişmiş", "Tahıllar", ["pişmiş bulgur", "bulgur"], True, 90),
    ("pasta-dry", "168927", "Makarna, Çiğ", "Tahıllar", ["çiğ makarna", "kuru makarna"], False, 80),
    ("oats-dry", "173904", "Yulaf Ezmesi", "Tahıllar", ["yulaf", "oats"], True, 90),
    ("white-bread", "174924", "Beyaz Ekmek", "Ekmek", ["beyaz ekmek", "ekmek"], True, 90),
    ("whole-wheat-bread", "172688", "Tam Buğday Ekmeği", "Ekmek", ["tam buğday ekmeği", "tam tahıllı ekmek"], False, 85),
    ("potato-boiled", "170438", "Patates, Haşlanmış", "Sebzeler", ["haşlanmış patates"], False, 85),
    ("lentils-dry", "172420", "Mercimek, Kuru", "Baklagiller", ["kuru mercimek", "çiğ mercimek"], False, 80),
    ("chickpeas-dry", "173756", "Nohut, Kuru", "Baklagiller", ["kuru nohut", "çiğ nohut"], False, 80),
    ("white-beans-dry", "175202", "Kuru Fasulye, Kuru", "Baklagiller", ["kuru beyaz fasulye", "çiğ kuru fasulye"], False, 80),
    ("red-kidney-beans-cooked", "175194", "Kırmızı Fasulye, Pişmiş", "Baklagiller", ["pişmiş kırmızı fasulye"], False, 75),
    ("tomato-raw", "170457", "Domates", "Sebzeler", ["çiğ domates", "tomato"], True, 90),
    ("cucumber-raw", "168409", "Salatalık", "Sebzeler", ["çiğ salatalık", "cucumber"], True, 90),
    ("onion-raw", "170000", "Soğan", "Sebzeler", ["çiğ soğan", "onion"], True, 90),
    ("garlic-raw", "169230", "Sarımsak", "Sebzeler", ["çiğ sarımsak", "garlic"], True, 90),
    ("carrot-raw", "170393", "Havuç", "Sebzeler", ["çiğ havuç", "carrot"], True, 90),
    ("broccoli-raw", "170379", "Brokoli", "Sebzeler", ["çiğ brokoli", "broccoli"], True, 90),
    ("cauliflower-raw", "169986", "Karnabahar", "Sebzeler", ["çiğ karnabahar", "cauliflower"], True, 90),
    ("spinach-raw", "168462", "Ispanak", "Sebzeler", ["çiğ ıspanak", "spinach"], True, 90),
    ("zucchini-raw", "169291", "Kabak", "Sebzeler", ["sakız kabağı", "çiğ kabak", "zucchini"], True, 85),
    ("eggplant-raw", "169228", "Patlıcan", "Sebzeler", ["çiğ patlıcan", "eggplant"], True, 90),
    ("green-pepper-raw", "170427", "Yeşil Biber", "Sebzeler", ["çiğ yeşil biber", "biber"], True, 85),
    ("mushroom-white-raw", "169251", "Mantar", "Sebzeler", ["beyaz mantar", "çiğ mantar", "mushroom"], True, 90),
    ("lettuce-green-raw", "169249", "Marul", "Sebzeler", ["yeşil marul", "lettuce"], True, 90),
    ("peas-green-raw", "170419", "Bezelye, Çiğ", "Sebzeler", ["çiğ bezelye", "bezelye"], True, 85),
    ("corn-yellow-cooked", "169999", "Mısır, Haşlanmış", "Sebzeler", ["haşlanmış mısır", "mısır"], True, 85),
    ("cabbage-green-raw", "169975", "Lahana", "Sebzeler", ["beyaz lahana", "çiğ lahana"], True, 85),
    ("green-beans-raw", "169961", "Taze Fasulye, Çiğ", "Sebzeler", ["çiğ taze fasulye", "taze fasulye"], True, 85),
    ("beet-raw", "169145", "Pancar", "Sebzeler", ["kırmızı pancar", "çiğ pancar"], True, 85),
    ("celery-raw", "169988", "Kereviz Sapı", "Sebzeler", ["sap kereviz", "celery"], False, 75),
    ("leek-raw", "169246", "Pırasa", "Sebzeler", ["çiğ pırasa", "leek"], True, 85),
    ("sweet-potato-raw", "168482", "Tatlı Patates, Çiğ", "Sebzeler", ["çiğ tatlı patates", "sweet potato"], False, 80),
    ("orange-raw", "169097", "Portakal", "Meyveler", ["orange"], True, 90),
    ("mandarin-raw", "169105", "Mandalina", "Meyveler", ["tangerine", "mandarin"], True, 90),
    ("pear-raw", "169118", "Armut", "Meyveler", ["pear"], True, 90),
    ("strawberry-raw", "167762", "Çilek", "Meyveler", ["strawberry"], True, 90),
    ("grapes-raw", "174683", "Üzüm", "Meyveler", ["kırmızı üzüm", "yeşil üzüm", "grapes"], True, 90),
    ("peach-raw", "169928", "Şeftali", "Meyveler", ["peach"], True, 90),
    ("apricot-raw", "171697", "Kayısı", "Meyveler", ["apricot"], True, 90),
    ("watermelon-raw", "167765", "Karpuz", "Meyveler", ["watermelon"], True, 90),
    ("cantaloupe-raw", "169092", "Kavun", "Meyveler", ["cantaloupe", "melon"], True, 90),
    ("kiwi-raw", "168153", "Kivi", "Meyveler", ["kiwi"], True, 90),
    ("sweet-cherries-raw", "171719", "Kiraz", "Meyveler", ["tatlı kiraz", "cherry"], True, 90),
    ("pineapple-raw", "169124", "Ananas", "Meyveler", ["pineapple"], True, 85),
    ("plum-raw", "169949", "Erik", "Meyveler", ["plum"], True, 85),
    ("pomegranate-raw", "169134", "Nar", "Meyveler", ["pomegranate"], True, 85),
    ("avocado-raw", "171705", "Avokado", "Meyveler", ["avocado"], True, 85),
    ("blueberry-raw", "171711", "Yaban Mersini", "Meyveler", ["blueberry"], True, 80),
    ("almonds", "170567", "Badem", "Kuruyemiş ve tohumlar", ["almond"], True, 90),
    ("walnuts-english", "170187", "Ceviz", "Kuruyemiş ve tohumlar", ["walnut"], True, 90),
    ("hazelnuts", "170581", "Fındık", "Kuruyemiş ve tohumlar", ["hazelnut"], True, 90),
    ("peanuts-raw", "172430", "Yer Fıstığı, Çiğ", "Kuruyemiş ve tohumlar", ["çiğ yer fıstığı", "peanut"], True, 85),
    ("pistachios-raw", "170184", "Antep Fıstığı, Çiğ", "Kuruyemiş ve tohumlar", ["çiğ antep fıstığı", "pistachio"], True, 85),
    ("cashews-raw", "170162", "Kaju, Çiğ", "Kuruyemiş ve tohumlar", ["çiğ kaju", "cashew"], True, 85),
    ("sunflower-seeds-dried", "170562", "Ay Çekirdeği, Tuzsuz", "Kuruyemiş ve tohumlar", ["tuzsuz ay çekirdeği", "ay çekirdeği"], True, 80),
    ("pumpkin-seeds-dried", "170556", "Kabak Çekirdeği, Tuzsuz", "Kuruyemiş ve tohumlar", ["tuzsuz kabak çekirdeği", "kabak çekirdeği"], True, 80),
    ("sunflower-oil", "171025", "Ayçiçek Yağı", "Yağlar", ["ayçiçek yağı", "sunflower oil"], True, 90),
    ("mayonnaise-regular", "171009", "Mayonez", "Soslar ve ek ürünler", ["mayonnaise"], True, 85),
    ("ketchup", "168556", "Ketçap", "Soslar ve ek ürünler", ["ketchup", "catsup"], True, 85),
    ("mustard-yellow", "172234", "Hardal", "Soslar ve ek ürünler", ["sarı hardal", "mustard"], True, 85),
    ("honey", "169640", "Bal", "Soslar ve ek ürünler", ["honey"], True, 90),
    ("granulated-sugar", "169655", "Toz Şeker", "Soslar ve ek ürünler", ["şeker", "beyaz şeker", "sugar"], True, 90),
]

PORTIONS = {
    "boiled-egg": [("büyük", "adet", "50")],
    "white-bread": [("dilim", "dilim", "29")],
    "whole-wheat-bread": [("dilim", "dilim", "32")],
    "pear-raw": [("orta", "adet", "178")],
}

NUTRIENTS = {
    "208": "calories", "957": "calories", "958": "calories", "203": "protein_g",
    "205": "carbs_g", "204": "fat_g", "291": "fiber_g", "269": "sugar_g", "307": "sodium_mg",
}
CORE = ("calories", "protein_g", "carbs_g", "fat_g")


def number(value: str):
    decimal = Decimal(value)
    return int(decimal) if decimal == decimal.to_integral() else float(decimal)


def load_reference(root: Path):
    with (root / "food.csv").open(encoding="utf-8-sig", newline="") as handle:
        foods = {row["fdc_id"]: row for row in csv.DictReader(handle)}
    with (root / "nutrient.csv").open(encoding="utf-8-sig", newline="") as handle:
        nutrients = {row["id"]: row["nutrient_nbr"] for row in csv.DictReader(handle)}
    wanted_ids = {item[1] for item in MAPPINGS}
    values = {fdc_id: {} for fdc_id in wanted_ids}
    with (root / "food_nutrient.csv").open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            if row["fdc_id"] not in wanted_ids:
                continue
            number_code = nutrients.get(row["nutrient_id"])
            key = NUTRIENTS.get(number_code)
            if key and (key not in values[row["fdc_id"]] or number_code == "208"):
                values[row["fdc_id"]][key] = number(row["amount"])
    return foods, values


def build_record(mapping, foods, values):
    slug, fdc_id, name, category, aliases, default, priority = mapping
    nutrition = values[fdc_id]
    missing = [key for key in CORE if key not in nutrition]
    if fdc_id not in foods or missing:
        raise ValueError(f"USDA reference {fdc_id} is incomplete: {missing}")
    portions = [
        {"label": label, "amount": 1, "unit": unit, "gram_equivalent": number(grams), "source": "manual"}
        for label, unit, grams in PORTIONS.get(slug, [])
    ]
    return {
        "canonical_name": name, "source_food_id": f"tr-common-{slug}", "source_data_type": "curated_generic",
        "category": category, "basis_type": "per_100g", "basis_amount": 100, "basis_unit": "g",
        **{key: nutrition.get(key) for key in (*CORE, "fiber_g", "sugar_g", "sodium_mg")},
        "reliability": "manually_verified",
        "aliases": [{"alias": alias, "language": "en" if alias.isascii() and any(c.isalpha() for c in alias) and alias.casefold() in {"boiled egg", "oats", "tomato", "cucumber", "onion", "garlic", "carrot", "broccoli", "cauliflower", "spinach", "zucchini", "eggplant", "mushroom", "lettuce", "orange", "tangerine", "mandarin", "pear", "strawberry", "grapes", "peach", "apricot", "watermelon", "cantaloupe", "melon", "kiwi", "cherry", "pineapple", "plum", "pomegranate", "avocado", "blueberry", "almond", "walnut", "hazelnut", "peanut", "pistachio", "cashew", "sunflower oil", "mayonnaise", "ketchup", "catsup", "mustard", "honey", "sugar"} else "tr", "source": "manual"} for alias in aliases],
        "portions": portions,
        "source_metadata": {
            "record_kind": "curated_generic", "default_for_query": default, "search_priority": priority,
            "reference_provider": "USDA FoodData Central", "reference_id": fdc_id,
            "original_name": foods[fdc_id]["description"], "reference_basis": "per 100 g",
            "license": "CC0 1.0", "curation_version": 2,
        },
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--usda-csv-dir", type=Path, required=True)
    parser.add_argument("--dataset", type=Path, default=Path("app/data/catalog/turkish_common_foods.json"))
    args = parser.parse_args()
    payload = json.loads(args.dataset.read_text(encoding="utf-8"))
    mapped_ids = {f"tr-common-{item[0]}" for item in MAPPINGS}
    preserved = [food for food in payload["foods"] if food["source_food_id"] not in mapped_ids]
    foods, values = load_reference(args.usda_csv_dir)
    payload["foods"] = preserved + [build_record(mapping, foods, values) for mapping in MAPPINGS]
    args.dataset.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(payload['foods'])} curated concepts to {args.dataset}")


if __name__ == "__main__":
    main()
