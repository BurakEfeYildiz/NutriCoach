"""Curated USDA FoodData Central provider for common foods."""

from decimal import Decimal, InvalidOperation
from typing import Any, Iterable

from app.food_catalog.normalization import unique_aliases
from app.food_catalog.providers.base import RetryingHTTPProvider
from app.food_catalog.schemas import NormalizedAlias, NormalizedFood, NormalizedPortion


NUTRIENTS = {
    "1008": "calories", "2047": "calories", "2048": "calories", "208": "calories",
    "1003": "protein_g", "203": "protein_g", "1005": "carbs_g", "205": "carbs_g",
    "1004": "fat_g", "204": "fat_g", "1079": "fiber_g", "291": "fiber_g",
    "2000": "sugar_g", "1063": "sugar_g", "269": "sugar_g", "1093": "sodium_mg", "307": "sodium_mg",
}

CURATED_QUERIES = {
    "Egg, whole, cooked, hard-boiled": ["yumurta", "haşlanmış yumurta"],
    "Chicken, broilers or fryers, breast, meat only, cooked, roasted": ["tavuk göğsü", "pişmiş tavuk göğsü"],
    "Rice, white, long-grain, regular, enriched, cooked": ["pirinç", "pişmiş pirinç"],
    "Bananas, raw": ["muz"], "Yogurt, plain, whole milk": ["yoğurt", "sade yoğurt"],
    "Milk, whole, 3.25% milkfat, with added vitamin D": ["süt", "tam yağlı süt"],
    "Oil, olive, salad or cooking": ["zeytinyağı", "zeytin yağı"],
    "Lentils, mature seeds, cooked, boiled, without salt": ["mercimek", "pişmiş mercimek"],
}
PRIORITY = {"Foundation": 0, "SR Legacy": 1, "Survey (FNDDS)": 2}


def _decimal(value: Any) -> Decimal | None:
    try:
        number = Decimal(str(value))
        return number.quantize(Decimal(".01")) if number.is_finite() else None
    except (InvalidOperation, TypeError, ValueError):
        return None


class USDAFoodDataCatalogProvider(RetryingHTTPProvider):
    name = "usda"
    source = "usda"
    base_url = "https://api.nal.usda.gov/fdc/v1"

    def __init__(self, api_key: str, **kwargs: Any):
        if not api_key:
            raise ValueError("USDA FoodData Central API key is required")
        super().__init__(**kwargs)
        self.api_key = api_key

    def fetch(self, *, limit: int, **_: Any) -> Iterable[NormalizedFood]:
        for query, aliases in list(CURATED_QUERIES.items())[:limit]:
            payload = {"query": query, "pageSize": 10, "dataType": list(PRIORITY)}
            try:
                rows = self.request("POST", f"{self.base_url}/foods/search", params={"api_key": self.api_key}, json=payload).json().get("foods", [])
            except Exception as exc:
                self.errors.append(type(exc).__name__)
                continue
            self.fetched_count += len(rows)
            if not rows:
                self.errors.append("no_results")
                continue
            exact = next((row for row in rows if (row.get("description") or "").casefold() == query.casefold()), None)
            if exact is None:
                self.errors.append("no_exact_match")
                continue
            yield self.normalize(exact, aliases)

    def normalize(self, raw: dict[str, Any], aliases: list[str] | None = None) -> NormalizedFood:
        nutrient_values = {name: None for name in set(NUTRIENTS.values())}
        for row in raw.get("foodNutrients") or []:
            nutrient = row.get("nutrient") or row
            key = NUTRIENTS.get(str(nutrient.get("number") or row.get("nutrientNumber") or ""))
            value = _decimal(row.get("amount", row.get("value")))
            if key and value is not None and nutrient_values[key] is None:
                nutrient_values[key] = value
        portions: list[NormalizedPortion] = []
        for row in raw.get("foodPortions") or raw.get("foodMeasures") or []:
            grams = _decimal(row.get("gramWeight"))
            if not grams or grams <= 0:
                continue
            unit = row.get("measureUnit") or {}
            label = row.get("portionDescription") or row.get("disseminationText") or row.get("modifier") or unit.get("name") or "portion"
            portions.append(NormalizedPortion(label=str(label)[:120], amount=_decimal(row.get("amount")) or Decimal("1"), unit=str(unit.get("abbreviation") or unit.get("name") or "portion")[:40], gram_equivalent=grams, source=self.source))
        alias_rows = unique_aliases([(value, "tr", self.source) for value in aliases or []])
        return NormalizedFood(
            canonical_name=str(raw.get("description") or "").strip(), brand=None, source=self.source,
            source_food_id=str(raw.get("fdcId") or ""), source_data_type=raw.get("dataType"),
            category=(raw.get("foodCategory") or {}).get("description") if isinstance(raw.get("foodCategory"), dict) else raw.get("foodCategory"),
            country="US", basis_type="per_100g", basis_amount=Decimal("100"), basis_unit="g",
            reliability="government_reference", aliases=[NormalizedAlias(alias=a, language=l, source=s) for a, l, s in alias_rows],
            portions=portions, source_metadata={"provider": "USDA FoodData Central", "provider_url": f"https://fdc.nal.usda.gov/fdc-app.html#/food-details/{raw.get('fdcId')}/nutrients", "license": "CC0 1.0 / public domain", "publication_date": raw.get("publicationDate"), "importer_version": 1},
            **nutrient_values,
        )
