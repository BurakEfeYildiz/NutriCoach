"""Streaming reader for the official Open Food Facts TSV/CSV gzip export."""

from __future__ import annotations

import csv
import gzip
from pathlib import Path
from typing import Any, Iterable

from app.food_catalog.providers.openfoodfacts import OpenFoodFactsCatalogProvider
from app.food_catalog.schemas import NormalizedFood


OFF_BULK_CSV_URL = "https://static.openfoodfacts.org/data/en.openfoodfacts.org.products.csv.gz"


def _split_tags(value: str | None) -> list[str]:
    return [item.strip() for item in (value or "").split(",") if item.strip()]


def _number(value: str | None) -> str | None:
    value = (value or "").strip()
    return value or None


class OpenFoodFactsBulkProvider:
    """Filter Turkey products while streaming the official compressed export."""

    name = "openfoodfacts-bulk"
    source = "open_food_facts"

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.normalizer = OpenFoodFactsCatalogProvider("NutriCoach bulk/local")
        self.raw_scanned = 0
        self.turkey_relevant = 0
        self.fetched_count = 0
        self.errors: list[str] = []

    def _raw(self, row: dict[str, str]) -> dict[str, Any]:
        nutrients = {
            "energy-kcal_100g": _number(row.get("energy-kcal_100g")),
            "proteins_100g": _number(row.get("proteins_100g")),
            "carbohydrates_100g": _number(row.get("carbohydrates_100g")),
            "fat_100g": _number(row.get("fat_100g")),
            "fiber_100g": _number(row.get("fiber_100g")),
            "sugars_100g": _number(row.get("sugars_100g")),
            "sodium_100g": _number(row.get("sodium_100g")),
        }
        return {
            "code": row.get("code"), "product_name": row.get("product_name"),
            "brands": row.get("brands"), "categories": row.get("categories") or row.get("categories_en"),
            "countries": row.get("countries"), "countries_tags": _split_tags(row.get("countries_tags")),
            "nutrition_data_per": "100g", "serving_size": row.get("serving_size"),
            "nutriments": nutrients, "data_quality_tags": _split_tags(row.get("data_quality_errors_tags")),
            "last_modified_t": _number(row.get("last_modified_t")),
        }

    def fetch(self, *, limit: int, country: str = "TR", **_: Any) -> Iterable[NormalizedFood]:
        if country.upper() != "TR":
            raise ValueError("The bulk pilot currently supports only country=TR.")
        csv.field_size_limit(10 * 1024 * 1024)
        opener = gzip.open if self.path.suffix == ".gz" else open
        with opener(self.path, "rt", encoding="utf-8", errors="replace", newline="") as stream:
            reader = csv.DictReader(stream, delimiter="\t")
            for row in reader:
                self.raw_scanned += 1
                if "en:turkey" not in _split_tags(row.get("countries_tags")):
                    continue
                self.turkey_relevant += 1
                try:
                    food = self.normalizer.normalize(self._raw(row))
                    metadata = dict(food.source_metadata)
                    metadata.update({
                        "ingestion": "official_bulk_csv", "bulk_source_url": OFF_BULK_CSV_URL,
                        "bulk_format": "tsv.gz",
                    })
                    food.source_metadata = metadata
                    self.fetched_count += 1
                    yield food
                except (TypeError, ValueError) as exc:
                    self.errors.append(f"mapping:{type(exc).__name__}")
                if self.fetched_count >= limit:
                    return
