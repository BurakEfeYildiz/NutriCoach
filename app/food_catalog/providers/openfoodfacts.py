"""Turkey-focused Open Food Facts provider using the documented API."""

from decimal import Decimal, InvalidOperation
import math
import re
from typing import Any, Iterable

from app.food_catalog.normalization import clean_display_text, unique_aliases
from app.food_catalog.providers.base import RetryingHTTPProvider
from app.food_catalog.quality import score_off_quality
from app.food_catalog.schemas import NormalizedAlias, NormalizedFood, NormalizedPortion


def _decimal(value: Any) -> Decimal | None:
    try:
        number = Decimal(str(value))
        return number.quantize(Decimal(".01")) if number.is_finite() else None
    except (InvalidOperation, TypeError, ValueError):
        return None


def _serving(value: Any) -> tuple[Decimal, str] | None:
    match = re.search(r"(\d+(?:[.,]\d+)?)\s*(g|ml)\b", str(value or ""), re.IGNORECASE)
    if not match:
        return None
    return Decimal(match.group(1).replace(",", ".")), match.group(2).lower()


class OpenFoodFactsCatalogProvider(RetryingHTTPProvider):
    name = "openfoodfacts"
    source = "open_food_facts"
    # OFF's documented structured legacy JSON search is used here because the
    # v2 search endpoint is intermittently unavailable for multi-page queries.
    search_url = "https://world.openfoodfacts.org/cgi/search.pl"
    fields = ",".join((
        "code", "product_name", "product_name_tr", "product_name_en", "brands", "categories",
        "countries", "countries_tags", "nutriments", "nutrition_data_per", "serving_size",
        "data_quality_tags", "last_modified_t",
    ))

    def __init__(self, user_agent: str, *, page_delay_seconds: float = 6.1, **kwargs: Any):
        super().__init__(**kwargs)
        self.headers = {"User-Agent": user_agent}
        self.page_delay_seconds = max(0.0, page_delay_seconds)

    def fetch(self, *, limit: int, country: str = "TR", page_size: int = 100, **_: Any) -> Iterable[NormalizedFood]:
        yielded = 0
        page = 1
        size = min(max(page_size, 1), 100)
        page_count: int | None = None
        consecutive_failures = 0
        while yielded < limit:
            country_tag = "turkey" if country.upper() == "TR" else country.lower()
            params = {
                "action": "process", "json": 1, "tagtype_0": "countries", "tag_contains_0": "contains",
                "tag_0": country_tag, "page": page, "page_size": min(size, limit - yielded), "fields": self.fields,
            }
            try:
                payload = self.request("GET", self.search_url, params=params, headers=self.headers).json()
            except Exception as exc:
                self.errors.append(type(exc).__name__)
                consecutive_failures += 1
                if consecutive_failures >= 3 or (page_count is not None and page >= page_count):
                    break
                page += 1
                self.sleep(self.page_delay_seconds)
                continue
            consecutive_failures = 0
            products = payload.get("products") or []
            if not products:
                break
            self.fetched_count += len(products)
            for raw in products:
                try:
                    yield self.normalize(raw)
                    yielded += 1
                except (TypeError, ValueError) as exc:
                    self.errors.append(f"mapping:{type(exc).__name__}")
                if yielded >= limit:
                    return
            page_count = int(payload.get("page_count") or math.ceil(int(payload.get("count") or 0) / max(int(payload.get("page_size") or size), 1)) or page)
            if page >= page_count:
                break
            page += 1
            # OFF documents a low search rate limit. Ten pages for a 1000-row
            # pilot therefore take about a minute rather than bursting requests.
            self.sleep(self.page_delay_seconds)

    def normalize(self, raw: dict[str, Any]) -> NormalizedFood:
        code = str(raw.get("code") or "").strip()
        raw_name = raw.get("product_name_tr") or raw.get("product_name_en") or raw.get("product_name")
        name = clean_display_text(raw_name, limit=240)
        if not name or not code:
            raise ValueError("Product name and code are required")
        brand = clean_display_text(raw.get("brands"), limit=160)
        canonical = name if not brand or brand.casefold() in name.casefold() else f"{brand} {name}"[:240]
        nutrients = raw.get("nutriments") or {}
        nutrition_data_per = str(raw.get("nutrition_data_per") or "100g").lower()
        serving_basis = nutrition_data_per == "serving" and nutrients.get("energy-kcal_serving") is not None
        liquid = not serving_basis and (nutrition_data_per in {"100ml", "100_ml"} or any(key.endswith("_100ml") for key in nutrients))
        suffix = "_serving" if serving_basis else ("_100ml" if liquid else "_100g")
        # OFF commonly uses generic *_100g keys for drinks even when the declared basis is 100 ml.
        def nutrient(key: str) -> Decimal | None:
            fallback = nutrients.get(f"{key}_100g") if not serving_basis else None
            return _decimal(nutrients.get(f"{key}{suffix}", fallback))
        basis_type = "per_serving" if serving_basis else ("per_100ml" if liquid else "per_100g")
        aliases = [NormalizedAlias(alias=a, language=lang, source=self.source) for a, lang, _ in unique_aliases([
            (name, "tr" if raw.get("product_name_tr") else "und", self.source),
            (canonical, "tr" if raw.get("product_name_tr") else "und", self.source),
        ])]
        portions: list[NormalizedPortion] = []
        serving = _serving(raw.get("serving_size"))
        if serving:
            amount, unit = serving
            portions.append(NormalizedPortion(
                label=str(raw.get("serving_size"))[:120], amount=Decimal("1"), unit="serving",
                gram_equivalent=amount if unit == "g" else None,
                ml_equivalent=amount if unit == "ml" else None,
                serving_equivalent=Decimal("1") if serving_basis else None,
                source=self.source,
            ))
        food = NormalizedFood(
            canonical_name=canonical, brand=brand, source=self.source, source_food_id=code,
            source_data_type="branded_product", category=clean_display_text(raw.get("categories"), limit=160),
            barcode=code, country="TR" if "en:turkey" in (raw.get("countries_tags") or []) else clean_display_text(raw.get("countries"), limit=80),
            basis_type=basis_type, basis_amount=Decimal("1") if serving_basis else Decimal("100"),
            basis_unit="serving" if serving_basis else ("ml" if liquid else "g"),
            calories=nutrient("energy-kcal"), protein_g=nutrient("proteins"),
            carbs_g=nutrient("carbohydrates"), fat_g=nutrient("fat"), fiber_g=nutrient("fiber"),
            sugar_g=nutrient("sugars"),
            sodium_mg=(nutrient("sodium") * Decimal("1000") if nutrient("sodium") is not None else None),
            reliability="crowdsourced_label", aliases=aliases, portions=portions,
            source_metadata={
                "provider": "Open Food Facts", "provider_url": f"https://world.openfoodfacts.org/product/{code}",
                "database_license": "ODbL 1.0", "contents_license": "DbCL 1.0",
                "original_basis": nutrition_data_per, "quality_tags": (raw.get("data_quality_tags") or [])[:20],
                "source_updated_at": raw.get("last_modified_t"), "importer_version": 1,
            },
        )
        food.source_metadata.update(score_off_quality(food).metadata())
        return food
