import json
import gzip
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select

from app.db.database import create_database
from app.db.migrate import upgrade_database
from app.food_catalog.audit import audit_foods
from app.food_catalog.importer import assert_local_import_target, import_foods
from app.food_catalog.normalization import is_valid_gtin, normalize_text, search_variants
from app.food_catalog.providers.manual import ManualJSONProvider
from app.food_catalog.providers.openfoodfacts import OpenFoodFactsCatalogProvider
from app.food_catalog.providers.openfoodfacts_bulk import OpenFoodFactsBulkProvider
from app.food_catalog.providers.usda import USDAFoodDataCatalogProvider
from app.food_catalog.quality import score_off_quality
from app.food_catalog.schemas import NormalizedAlias, NormalizedFood, NormalizedPortion
from app.food_catalog.validation import validate_food
from app.models.food import Food, FoodAlias, FoodPortion
from app.services.food_data import search_foods


def food(**overrides):
    values = dict(
        canonical_name="Egg, cooked", brand=None, source="usda", source_food_id="1",
        source_data_type="Foundation", category="Eggs", barcode=None, country="US",
        basis_type="per_100g", basis_amount="100", basis_unit="g", calories="155",
        protein_g="12.6", carbs_g="1.1", fat_g="10.6", fiber_g=None, sugar_g=None,
        sodium_mg="124", reliability="government_reference", source_metadata={"provider": "USDA"},
        aliases=[NormalizedAlias(alias="yumurta", language="tr", source="usda")],
        portions=[NormalizedPortion(label="large", unit="egg", gram_equivalent="50", source="usda")],
    )
    values.update(overrides)
    return NormalizedFood(**values)


@pytest.fixture
def catalog_db(tmp_path):
    url = f"sqlite:///{tmp_path / 'catalog.db'}"
    upgrade_database(url)
    engine, factory = create_database(url)
    with factory() as session:
        yield session
    engine.dispose()


def test_turkish_normalization_and_quantity_search_variants():
    assert normalize_text(" İçim, SÜTAŞ! Ülker ") == "icim sutas ulker"
    assert search_variants("2 adet Yumurta") == ["2 adet yumurta", "yumurta"]
    assert is_valid_gtin("3017620422003")
    assert not is_valid_gtin("123")


def test_openfoodfacts_mapping_preserves_basis_nulls_and_explicit_portion():
    result = OpenFoodFactsCatalogProvider("NutriCoach tests").normalize({
        "code": "3017620422003", "product_name_tr": "Protein Süt", "brands": "İçim",
        "countries_tags": ["en:turkey"], "nutrition_data_per": "100ml", "serving_size": "200 ml",
        "nutriments": {"energy-kcal_100g": 55, "proteins_100g": 6, "carbohydrates_100g": 4,
                        "fat_100g": 1, "sugars_100g": 0, "sodium_100g": .05},
    })
    assert result.canonical_name == "İçim Protein Süt"
    assert (result.basis_type, result.basis_unit) == ("per_100ml", "ml")
    assert result.fiber_g is None and result.sugar_g == Decimal("0.00")
    assert result.sodium_mg == Decimal("50.00")
    assert result.portions[0].ml_equivalent == Decimal("200")
    assert result.source_metadata["catalog_quality_tier"] == "B"


def test_openfoodfacts_explicit_serving_basis_is_not_assumed_per_100g():
    result = OpenFoodFactsCatalogProvider("NutriCoach tests").normalize({
        "code": "3017620422003", "product_name": "Bar", "nutrition_data_per": "serving",
        "serving_size": "35 g", "nutriments": {"energy-kcal_serving": 180, "proteins_serving": 4,
        "carbohydrates_serving": 20, "fat_serving": 9},
    })
    assert (result.basis_type, result.basis_amount, result.basis_unit) == ("per_serving", Decimal("1"), "serving")
    assert result.portions[0].serving_equivalent == Decimal("1")


def test_usda_mapping_and_nutrition_validation():
    result = USDAFoodDataCatalogProvider("test").normalize({
        "fdcId": 1, "description": "Egg, cooked", "dataType": "Foundation",
        "foodNutrients": [{"nutrient": {"number": number}, "amount": amount} for number, amount in
                          (("1008", 155), ("1003", 12.6), ("1005", 1.1), ("1004", 10.6))],
        "foodPortions": [{"amount": 1, "gramWeight": 50, "portionDescription": "large egg", "measureUnit": {"name": "egg"}}],
    }, ["yumurta"])
    assert result.calories == Decimal("155.00")
    assert result.portions[0].gram_equivalent == Decimal("50.00")
    assert validate_food(result).valid
    suspicious = food(calories="1000")
    assert "calorie_macro_mismatch" in validate_food(suspicious).warnings


def test_validation_rejects_missing_core_negative_and_bad_barcode():
    assert "missing_core_nutrition" in validate_food(food(calories=None)).errors
    assert "invalid_calories" in validate_food(food(calories="-1")).errors
    off = food(source="open_food_facts", source_food_id="bad", barcode="123")
    assert "invalid_barcode" in validate_food(off).errors


def test_off_quality_tiers_are_deterministic_and_do_not_infer_attributes():
    provider = OpenFoodFactsCatalogProvider("NutriCoach tests")
    complete = provider.normalize({
        "code": "8695077092021", "product_name_tr": "Tam Yağlı Süt", "brands": "Dost",
        "categories": "Milks", "countries_tags": ["en:turkey"], "nutrition_data_per": "100ml",
        "nutriments": {"energy-kcal_100ml": 61, "proteins_100ml": 3.2,
                        "carbohydrates_100ml": 4.8, "fat_100ml": 3.3},
    })
    assert complete.canonical_name == "Dost Tam Yağlı Süt"
    assert score_off_quality(complete).tier == "A"

    unspecified = provider.normalize({
        "code": "3017620422003", "product_name_tr": "Süt", "brands": "Dost",
        "categories": "Milks", "nutrition_data_per": "100ml",
        "nutriments": {"energy-kcal_100ml": 61, "proteins_100ml": 3.2,
                        "carbohydrates_100ml": 4.8, "fat_100ml": 3.3},
    })
    assert unspecified.canonical_name == "Dost Süt"
    assert "Tam Yağlı" not in unspecified.canonical_name
    assert score_off_quality(unspecified).tier == "B"

    ambiguous = food(
        canonical_name="İçecek", brand=None, category=None, source="open_food_facts",
        source_food_id="3017620422003", barcode="3017620422003", source_data_type="branded_product",
        source_metadata={"quality_tags": ["en:product-name-to-be-completed", "en:categories-to-be-completed"]},
    )
    assert score_off_quality(ambiguous).tier == "C"

    unusable = food(
        source="open_food_facts", source_food_id="bad", barcode="123", calories=None,
        source_data_type="branded_product",
    )
    result = score_off_quality(unusable)
    assert result.tier == "REJECT"
    assert {"invalid_barcode", "missing_core_nutrition"}.issubset(result.reasons)


def test_off_quality_conservatively_rejects_noise_and_obvious_non_food():
    legitimate = food(canonical_name="Monster Mango Loco", brand="Monster", category="Energy drinks",
                      source="open_food_facts", barcode="3017620422003")
    foreign = food(canonical_name="Нз Вафла", brand="Нз", category="Wafers",
                   source="open_food_facts", barcode="3017620422003")
    mixed = food(canonical_name="Cappy Orange капи", brand="Cappy", category="Beverages",
                 source="open_food_facts", barcode="3017620422003")
    tiny = food(canonical_name="a", brand=None, category=None,
                source="open_food_facts", barcode="3017620422003")
    non_food = food(canonical_name="El Vücut Losyonu", brand="El", category=None,
                    source="open_food_facts", barcode="3017620422003")

    assert score_off_quality(legitimate).tier == "A"
    assert score_off_quality(foreign).tier == "REJECT"
    assert score_off_quality(mixed).tier != "REJECT"
    assert "mixed_non_latin_name" in score_off_quality(mixed).reasons
    assert score_off_quality(tiny).tier == "REJECT"
    assert "obvious_non_food" in score_off_quality(non_food).reasons


def test_off_bulk_provider_streams_and_filters_turkey(tmp_path):
    path = tmp_path / "off.tsv.gz"
    fields = ["code", "product_name", "brands", "categories", "countries_tags", "serving_size",
              "data_quality_errors_tags", "last_modified_t", "energy-kcal_100g", "fat_100g",
              "carbohydrates_100g", "sugars_100g", "fiber_100g", "proteins_100g", "sodium_100g"]
    rows = [
        ["3017620422003", "Türkiye Ürünü", "Marka", "Foods", "en:turkey", "", "", "1", "100", "2", "10", "3", "1", "4", ".1"],
        ["8695077092021", "Başka Ürün", "Brand", "Foods", "en:germany", "", "", "1", "100", "2", "10", "3", "1", "4", ".1"],
    ]
    with gzip.open(path, "wt", encoding="utf-8", newline="") as stream:
        stream.write("\t".join(fields) + "\n")
        for row in rows:
            stream.write("\t".join(row) + "\n")

    provider = OpenFoodFactsBulkProvider(path)
    result = list(provider.fetch(limit=10, country="TR"))
    assert len(result) == 1
    assert (provider.raw_scanned, provider.turkey_relevant, provider.fetched_count) == (2, 1, 1)
    assert result[0].source_food_id == "3017620422003"
    assert result[0].source_metadata["ingestion"] == "official_bulk_csv"


def test_importer_excludes_quality_reject_records(catalog_db):
    noisy = food(canonical_name="Нз Вафла", brand="Нз", category="Wafers",
                 source="open_food_facts", source_food_id="3017620422003", barcode="3017620422003")
    report = import_foods(catalog_db, [noisy], provider="openfoodfacts-bulk", dry_run=False)
    assert report.rejected == 1
    assert report.rejection_reasons["catalog_quality_reject"] == 1
    assert catalog_db.scalar(select(func.count()).select_from(Food)) == 0


def test_idempotent_upsert_syncs_aliases_portions_and_stable_id(catalog_db):
    first = import_foods(catalog_db, [food()], provider="usda", dry_run=False)
    row = catalog_db.scalar(select(Food).where(Food.source == "usda"))
    stable_id = row.id
    second_food = food(calories="156", aliases=[
        NormalizedAlias(alias="yumurta", language="tr", source="usda"),
        NormalizedAlias(alias="pişmiş yumurta", language="tr", source="usda"),
    ], portions=[NormalizedPortion(label="medium", unit="egg", gram_equivalent="44", source="usda")])
    second = import_foods(catalog_db, [second_food], provider="usda", dry_run=False)
    third = import_foods(catalog_db, [second_food], provider="usda", dry_run=False)
    catalog_db.expire_all()
    row = catalog_db.scalar(select(Food).where(Food.id == stable_id))
    assert (first.would_insert, second.would_update, third.unchanged) == (1, 1, 1)
    assert row.id == stable_id and row.calories == Decimal("156.00")
    assert catalog_db.scalar(select(func.count()).select_from(FoodAlias).where(FoodAlias.food_id == row.id)) == 2
    assert [p.label for p in catalog_db.scalars(select(FoodPortion).where(FoodPortion.food_id == row.id))] == ["medium"]


def test_dry_run_has_no_mutations(catalog_db):
    report = import_foods(catalog_db, [food()], provider="usda", dry_run=True)
    assert report.would_insert == 1
    assert catalog_db.scalar(select(func.count()).select_from(Food)) == 0


def test_barcode_conflict_is_skipped_but_source_identity_updates(catalog_db):
    first = food(source="open_food_facts", source_food_id="3017620422003", barcode="3017620422003")
    import_foods(catalog_db, [first], provider="openfoodfacts", dry_run=False)
    conflict = food(source="manual", source_food_id="other", barcode="3017620422003", reliability="manually_verified")
    report = import_foods(catalog_db, [conflict], provider="manual", dry_run=False)
    assert report.duplicate == 1
    updated = food(source="open_food_facts", source_food_id="3017620422003", barcode="3017620422003", calories="160")
    assert import_foods(catalog_db, [updated], provider="openfoodfacts", dry_run=False).would_update == 1
    assert catalog_db.scalar(select(func.count()).select_from(Food)) == 1


def test_user_owned_food_is_never_matched_or_overwritten(catalog_db):
    # Use an existing migrated user so the ownership FK remains valid.
    from app.models.user import User
    user = User(name="Owner", timezone="Europe/Istanbul")
    catalog_db.add(user); catalog_db.flush()
    custom = Food(owner_user_id=user.id, canonical_name="Private", normalized_name="private", source="user",
                  source_food_id="private-1", barcode="3017620422003", basis_type="per_100g", basis_amount=100,
                  basis_unit="g", calories=1, protein_g=1, carbs_g=1, fat_g=1, reliability="user_entered")
    catalog_db.add(custom); catalog_db.commit()
    imported = food(source="open_food_facts", source_food_id="3017620422003", barcode="3017620422003")
    assert import_foods(catalog_db, [imported], provider="openfoodfacts", dry_run=False).would_insert == 1
    catalog_db.refresh(custom)
    assert custom.canonical_name == "Private"


def test_openfoodfacts_pagination_and_retry_use_mock_transport():
    calls = []
    def handler(request):
        calls.append(request)
        if len(calls) == 1:
            return httpx.Response(503, request=request)
        product = {"code": "3017620422003", "product_name": "Product", "brands": "Brand",
                   "nutrition_data_per": "100g", "nutriments": {"energy-kcal_100g": 100,
                   "proteins_100g": 2, "carbohydrates_100g": 20, "fat_100g": 1}}
        return httpx.Response(200, json={"products": [product], "page_count": 1}, request=request)
    provider = OpenFoodFactsCatalogProvider("NutriCoach/1 (tests@example.com)", transport=httpx.MockTransport(handler), sleep=lambda _: None)
    rows = list(provider.fetch(limit=1, country="TR"))
    assert len(rows) == 1 and len(calls) == 2
    assert calls[-1].url.params["tagtype_0"] == "countries"
    assert calls[-1].url.params["tag_0"] == "turkey"


def test_manual_provider_and_local_safety(tmp_path):
    path = tmp_path / "manual.json"
    path.write_text(json.dumps({"schema_version": 1, "foods": [food(source="manual", source_food_id="verified-1", reliability="manually_verified").model_dump(mode="json")]}), encoding="utf-8")
    row = list(ManualJSONProvider(path).fetch(limit=1))[0]
    assert row.source == "manual" and row.source_metadata["dataset"] == "manual.json"
    assert_local_import_target("sqlite:///local.db", "local")
    with pytest.raises(RuntimeError):
        assert_local_import_target("postgresql+psycopg://host/db", "local")
    with pytest.raises(RuntimeError):
        assert_local_import_target("sqlite:///prod.db", "production")


def test_sqlite_amount_storage_is_scaled_but_domain_values_are_semantic(catalog_db):
    precise = food(
        source="manual", source_food_id="numeric-100g", source_data_type="curated_generic",
        basis_amount="100", calories="357.78", protein_g="33.0", carbs_g="38.0", fat_g="6.8",
        fiber_g="5.5", sugar_g="4.7", sodium_mg="0.1", reliability="manually_verified",
        aliases=[], portions=[],
    )
    liquid = food(
        canonical_name="Test Milk", source="manual", source_food_id="numeric-100ml",
        source_data_type="curated_generic", basis_type="per_100ml", basis_amount="100", basis_unit="ml",
        calories="32", protein_g="3", carbs_g="4.7", fat_g="0.1", fiber_g="0",
        sugar_g="4.7", sodium_mg="40", reliability="manually_verified", aliases=[], portions=[],
    )
    import_foods(catalog_db, [precise, liquid], provider="manual", dry_run=False)
    raw = catalog_db.connection().exec_driver_sql(
        "SELECT basis_amount, calories, protein_g, carbs_g, fat_g, fiber_g, sugar_g, sodium_mg "
        "FROM foods WHERE source_food_id='numeric-100g'"
    ).one()
    assert raw == (10000, 35778, 3300, 3800, 680, 550, 470, 10)
    row = catalog_db.scalar(select(Food).where(Food.source_food_id == "numeric-100g"))
    assert (row.basis_amount, row.calories, row.protein_g, row.carbs_g, row.fat_g, row.fiber_g, row.sugar_g, row.sodium_mg) == (
        Decimal("100.00"), Decimal("357.78"), Decimal("33.00"), Decimal("38.00"),
        Decimal("6.80"), Decimal("5.50"), Decimal("4.70"), Decimal("0.10"),
    )
    milk = catalog_db.scalar(select(Food).where(Food.source_food_id == "numeric-100ml"))
    assert (milk.basis_type, milk.basis_amount, milk.basis_unit, milk.calories, milk.fat_g) == (
        "per_100ml", Decimal("100.00"), "ml", Decimal("32.00"), Decimal("0.10"),
    )


def test_curated_generic_search_ranking_and_brand_intent(catalog_db):
    from app.models.user import User

    dataset = ManualJSONProvider("app/data/catalog/turkish_common_foods.json")
    report = import_foods(catalog_db, dataset.fetch(limit=200), provider="manual", dry_run=False)
    assert report.would_insert == 90 and report.rejected == 0
    user = User(name="Search User", timezone="Europe/Istanbul")
    catalog_db.add(user)
    catalog_db.commit()

    branded = [
        food(canonical_name="Dost Süt", brand="Dost", source="open_food_facts", source_food_id="8695077092021",
             source_data_type="branded_product", barcode="8695077092021", country="TR", basis_type="per_100ml",
             basis_unit="ml", calories="32", protein_g="3", carbs_g="4.7", fat_g="0.1",
             reliability="crowdsourced_label", aliases=[], portions=[]),
        food(canonical_name="İçim Fit Protein Süt", brand="İçim", source="open_food_facts", source_food_id="3017620422003",
             source_data_type="branded_product", barcode="3017620422003", country="TR", basis_type="per_100ml",
             basis_unit="ml", calories="45", protein_g="6", carbs_g="4", fat_g="0.5",
             reliability="crowdsourced_label", aliases=[], portions=[]),
        food(canonical_name="Ülker Laviva", brand="Ülker", source="open_food_facts", source_food_id="8681630145013",
             source_data_type="branded_product", barcode="8681630145013", country="TR",
             reliability="crowdsourced_label", aliases=[], portions=[]),
        food(canonical_name="Milk, whole, 3.25% milkfat", source="usda", source_food_id="raw-milk",
             source_data_type="SR Legacy", reliability="government_reference",
             aliases=[NormalizedAlias(alias="süt", language="tr", source="usda")], portions=[]),
    ]
    import_foods(catalog_db, branded, provider="openfoodfacts", dry_run=False)

    assert search_foods(catalog_db, user.id, "süt")[0].canonical_name == "Süt"
    assert search_foods(catalog_db, user.id, "sut")[0].canonical_name == "Süt"
    assert search_foods(catalog_db, user.id, "tam yağlı süt")[0].canonical_name == "Tam Yağlı Süt"
    assert search_foods(catalog_db, user.id, "light süt")[0].canonical_name == "Yarım Yağlı Süt"
    assert search_foods(catalog_db, user.id, "içim fit")[0].canonical_name == "İçim Fit Protein Süt"
    assert search_foods(catalog_db, user.id, "içim süt")[0].canonical_name == "İçim Fit Protein Süt"
    assert search_foods(catalog_db, user.id, "yumurta")[0].canonical_name == "Yumurta"
    assert search_foods(catalog_db, user.id, "2 yumurta")[0].canonical_name == "Yumurta"
    assert search_foods(catalog_db, user.id, "ulker laviva")[0].canonical_name == "Ülker Laviva"
    milk_results = [row.canonical_name for row in search_foods(catalog_db, user.id, "süt")]
    assert milk_results.index("Dost Süt") < milk_results.index("Milk, whole, 3.25% milkfat")


def test_off_quality_modestly_influences_equivalent_search_results(catalog_db):
    from app.models.user import User

    user = User(name="Quality Search", timezone="Europe/Istanbul")
    catalog_db.add(user)
    catalog_db.commit()
    high = food(
        canonical_name="Alpha Kakaolu Protein Bar", brand="Alpha", category="Protein bars",
        source="open_food_facts", source_food_id="3017620422003", barcode="3017620422003",
        source_data_type="branded_product", reliability="crowdsourced_label", aliases=[], portions=[],
    )
    low = food(
        canonical_name="Kakaolu Protein Bar", brand=None, category=None,
        source="open_food_facts", source_food_id="8695077092021", barcode="8695077092021",
        source_data_type="branded_product", reliability="crowdsourced_label", aliases=[], portions=[],
        source_metadata={"quality_tags": ["en:product-name-to-be-completed", "en:categories-to-be-completed"]},
    )
    assert score_off_quality(high).tier == "A"
    assert score_off_quality(low).tier == "C"
    import_foods(catalog_db, [low, high], provider="openfoodfacts", dry_run=False)
    broken = food(
        canonical_name="Broken Protein Bar", brand="Broken", category="Protein bars",
        source="open_food_facts", source_food_id="123", barcode="123", calories=None,
        source_data_type="branded_product", reliability="crowdsourced_label", aliases=[], portions=[],
    )
    values = broken.model_dump(exclude={"aliases", "portions"})
    catalog_db.add(Food(**values, normalized_name=broken.normalized_name))
    catalog_db.commit()

    results = search_foods(catalog_db, user.id, "protein bar")
    assert results[0].canonical_name == high.canonical_name
    assert "Broken Protein Bar" not in {result.canonical_name for result in results}


def test_curated_dataset_passes_quality_audit_and_is_idempotent(catalog_db):
    foods = list(ManualJSONProvider("app/data/catalog/turkish_common_foods.json").fetch(limit=200))
    audit = audit_foods(foods)

    assert audit.concepts == 90
    assert audit.issue_count == 0
    assert audit.categories["Sebzeler"] == 23
    assert audit.categories["Meyveler"] == 18

    first = import_foods(catalog_db, foods, provider="manual", dry_run=False)
    second = import_foods(catalog_db, foods, provider="manual", dry_run=False)
    assert (first.would_insert, first.rejected) == (90, 0)
    assert (second.unchanged, second.would_insert, second.would_update) == (90, 0, 0)

    boiled_egg = catalog_db.scalar(select(Food).where(Food.canonical_name == "Haşlanmış Yumurta"))
    assert boiled_egg.source_metadata["reference_provider"] == "USDA FoodData Central"
    assert any(portion.gram_equivalent == Decimal("50.00") for portion in boiled_egg.portions)


def test_starbucks_official_dataset_preserves_energy_only_variants():
    path = Path("app/data/catalog/starbucks_tr.json")
    rows = list(ManualJSONProvider(path).fetch(limit=10_000))

    beverages = [row for row in rows if row.source_metadata["source_asset_id"] == "QTUHhBFh0N"]
    foods = [row for row in rows if row.source_metadata["source_asset_id"] == "cyDCqeAUW2"]
    assert (len(rows), len(beverages), len(foods)) == (2108, 2029, 79)
    assert len({(row.source, row.source_food_id) for row in rows}) == len(rows)
    assert all(row.source == "starbucks_tr" and row.reliability == "official_brand_reference" for row in rows)
    assert all(row.protein_g is None and row.carbs_g is None and row.fat_g is None for row in rows)
    assert all(validate_food(row).valid for row in rows)
    assert all("official_energy_only" in validate_food(row).warnings for row in rows)

    latte = {
        (row.source_metadata["option"], row.source_metadata["size"]): row.calories
        for row in beverages if row.source_metadata["original_product_name"] == "CAFFE LATTE"
    }
    assert latte[("%2 Yağlı Süt", "Tall")] == Decimal("164.00")
    assert latte[("%2 Yağlı Süt", "Grande")] == Decimal("215.00")
    assert latte[("%2 Yağlı Süt", "Venti")] == Decimal("233.00")

    broken_serving = next(row for row in foods if row.source_metadata["official_product_number"] == 60)
    assert broken_serving.basis_type == "per_100g"
    assert broken_serving.calories == Decimal("226.00")
    assert broken_serving.source_metadata["official_calories_kcal_per_serving"] == "#REF!"


def test_starbucks_import_is_idempotent_and_official_result_beats_off(catalog_db):
    from app.models.user import User

    rows = list(ManualJSONProvider("app/data/catalog/starbucks_tr.json").fetch(limit=10_000))
    official = next(
        row for row in rows
        if row.source_metadata.get("original_product_name") == "WHITE CHOCOLATE MOCHA"
        and row.source_metadata.get("option") == "%2 Yağlı Süt"
        and row.source_metadata.get("size") == "Grande"
    )
    first = import_foods(catalog_db, [official], provider="manual", dry_run=False)
    second = import_foods(catalog_db, [official], provider="manual", dry_run=False)
    assert (first.would_insert, second.unchanged) == (1, 1)

    off = food(
        canonical_name="Starbucks White Chocolate Mocha", brand="Starbucks",
        source="open_food_facts", source_food_id="3017620422003", barcode="3017620422003",
        source_data_type="branded_product", country="TR", reliability="crowdsourced_label",
        aliases=[], portions=[],
    )
    import_foods(catalog_db, [off], provider="openfoodfacts", dry_run=False)
    user = User(name="Starbucks Search", timezone="Europe/Istanbul")
    catalog_db.add(user)
    catalog_db.commit()

    results = search_foods(catalog_db, user.id, "starbucks white mocha")
    assert results[0].source == "starbucks_tr"
    assert any(row.source == "open_food_facts" for row in results)
