"""Small deterministic quality classifier for Open Food Facts records."""

from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import random
import unicodedata
from typing import Any

from app.food_catalog.normalization import is_valid_gtin, normalize_text


QUALITY_SCORE_KEY = "catalog_quality_score"
QUALITY_TIER_KEY = "catalog_quality_tier"
QUALITY_REASONS_KEY = "catalog_quality_reasons"
QUALITY_VERSION_KEY = "catalog_quality_version"
QUALITY_VERSION = 2
TIERS = ("A", "B", "C", "REJECT")
CORE_NUTRIENTS = ("calories", "protein_g", "carbs_g", "fat_g")
PLACEHOLDER_NAMES = {"food", "gida", "product", "urun", "unknown", "bilinmiyor", "none", "null", "test", "deneme"}
GENERIC_PRODUCT_WORDS = {
    "ayran", "biskuvi", "cikolata", "icecek", "kefir", "makarna", "sut", "yogurt",
}
NON_FOOD_NAME_MARKERS = ("body lotion", "cigarette", "vucut losyonu", "sigara")


@dataclass(frozen=True, slots=True)
class QualityResult:
    score: int
    tier: str
    reasons: tuple[str, ...]

    def metadata(self) -> dict[str, Any]:
        return {
            QUALITY_SCORE_KEY: self.score,
            QUALITY_TIER_KEY: self.tier,
            QUALITY_REASONS_KEY: list(self.reasons),
            QUALITY_VERSION_KEY: QUALITY_VERSION,
        }


def _decimal(value: Any) -> Decimal | None:
    try:
        result = Decimal(str(value))
        return result if result.is_finite() else None
    except (InvalidOperation, TypeError, ValueError):
        return None


def _script_counts(value: str) -> tuple[int, int]:
    latin = non_latin = 0
    for character in value:
        if not unicodedata.category(character).startswith("L"):
            continue
        if "LATIN" in unicodedata.name(character, ""):
            latin += 1
        else:
            non_latin += 1
    return latin, non_latin


def score_off_quality(food: Any) -> QualityResult:
    """Score one OFF-shaped record without inferring missing product attributes."""
    reasons: list[str] = []
    display_name = getattr(food, "canonical_name", "") or ""
    name = normalize_text(display_name)
    brand = normalize_text(getattr(food, "brand", "") or "")
    barcode = getattr(food, "barcode", None)
    metadata = getattr(food, "source_metadata", None)
    metadata = metadata if isinstance(metadata, dict) else {}
    tags = set(metadata.get("quality_tags") or [])

    latin_letters, non_latin_letters = _script_counts(display_name)
    total_letters = latin_letters + non_latin_letters
    if not name or name in PLACEHOLDER_NAMES or total_letters <= 1:
        reasons.append("invalid_or_placeholder_name")
    non_latin_ratio = Decimal(non_latin_letters) / Decimal(max(total_letters, 1))
    if non_latin_letters >= 3 and non_latin_ratio >= Decimal("0.60"):
        reasons.append("predominantly_non_latin_name")
    if any(marker in name for marker in NON_FOOD_NAME_MARKERS):
        reasons.append("obvious_non_food")
    if not is_valid_gtin(barcode):
        reasons.append("invalid_barcode")

    nutrients = {key: _decimal(getattr(food, key, None)) for key in CORE_NUTRIENTS}
    if any(value is None for value in nutrients.values()):
        reasons.append("missing_core_nutrition")
    elif any(value < 0 for value in nutrients.values()):
        reasons.append("invalid_core_nutrition")

    basis_type = getattr(food, "basis_type", None)
    basis_amount = _decimal(getattr(food, "basis_amount", None))
    basis_unit = getattr(food, "basis_unit", None)
    valid_basis = (
        (basis_type == "per_100g" and basis_amount == 100 and basis_unit == "g")
        or (basis_type == "per_100ml" and basis_amount == 100 and basis_unit == "ml")
        or (basis_type == "per_serving" and basis_amount is not None and basis_amount > 0 and basis_unit == "serving")
    )
    if not valid_basis:
        reasons.append("invalid_nutrition_basis")

    if nutrients["calories"] is not None and nutrients["calories"] > (1200 if basis_type != "per_serving" else 10000):
        reasons.append("implausible_nutrition")
    if any(nutrients[key] is not None and nutrients[key] > (150 if basis_type != "per_serving" else 2000)
           for key in ("protein_g", "carbs_g", "fat_g")):
        reasons.append("implausible_nutrition")

    critical = {
        "invalid_or_placeholder_name", "invalid_barcode", "missing_core_nutrition",
        "invalid_core_nutrition", "invalid_nutrition_basis", "implausible_nutrition",
        "predominantly_non_latin_name", "obvious_non_food",
    }
    if critical.intersection(reasons):
        return QualityResult(0, "REJECT", tuple(dict.fromkeys(reasons)))

    score = 100
    if non_latin_letters >= 2 and non_latin_ratio >= Decimal("0.25"):
        score -= 20
        reasons.append("mixed_non_latin_name")
    if not brand:
        score -= 15
        reasons.append("missing_brand")
    if not getattr(food, "category", None):
        score -= 10
        reasons.append("missing_category")

    name_tokens = name.split()
    brand_tokens = set(brand.split())
    detail_tokens = [token for token in name_tokens if token not in brand_tokens]
    if brand and not detail_tokens:
        score -= 25
        reasons.append("brand_only_name")
    elif brand and len(detail_tokens) == 1 and detail_tokens[0] in GENERIC_PRODUCT_WORDS:
        score -= 10
        reasons.append("limited_product_detail")
    elif len(name_tokens) == 1:
        score -= 15
        reasons.append("very_short_name")

    if "en:product-name-to-be-completed" in tags:
        score -= 15
        reasons.append("off_product_name_incomplete")
    if "en:brands-to-be-completed" in tags:
        score -= 10
        reasons.append("off_brand_incomplete")
    if "en:categories-to-be-completed" in tags:
        score -= 5
        reasons.append("off_category_incomplete")
    if any(tag.startswith("en:nutrition-") and any(word in tag for word in ("does-not-match", "greater-than", "reversed", "total-over")) for tag in tags):
        score -= 15
        reasons.append("off_nutrition_warning")

    calculated = nutrients["protein_g"] * 4 + nutrients["carbs_g"] * 4 + nutrients["fat_g"] * 9
    difference = abs(nutrients["calories"] - calculated)
    tolerance = max(Decimal("100"), nutrients["calories"] * Decimal("0.40"))
    if difference > tolerance:
        score -= 10
        reasons.append("calorie_macro_mismatch")

    score = max(1, min(100, score))
    tier = "A" if score >= 95 else ("B" if score >= 70 else "C")
    return QualityResult(score, tier, tuple(dict.fromkeys(reasons)))


def stored_or_calculated_quality(food: Any) -> QualityResult:
    metadata = getattr(food, "source_metadata", None)
    metadata = metadata if isinstance(metadata, dict) else {}
    tier = metadata.get(QUALITY_TIER_KEY)
    score = metadata.get(QUALITY_SCORE_KEY)
    reasons = metadata.get(QUALITY_REASONS_KEY)
    if metadata.get(QUALITY_VERSION_KEY) == QUALITY_VERSION and tier in TIERS and isinstance(score, int) and isinstance(reasons, list):
        return QualityResult(score, tier, tuple(str(reason) for reason in reasons))
    return score_off_quality(food)


def analyze_off_foods(foods: list[Any], *, apply: bool = False, examples_per_tier: int = 10) -> dict[str, Any]:
    tier_counts = Counter()
    reason_counts = Counter()
    by_tier: dict[str, list[str]] = {tier: [] for tier in TIERS}
    for food in foods:
        result = score_off_quality(food)
        tier_counts[result.tier] += 1
        reason_counts.update(result.reasons)
        by_tier[result.tier].append(food.canonical_name)
        if apply:
            metadata = dict(food.source_metadata or {})
            metadata.update(result.metadata())
            food.source_metadata = metadata
    rng = random.Random(20260919)
    examples = {}
    for tier, names in by_tier.items():
        examples[tier] = sorted(rng.sample(names, min(examples_per_tier, len(names))), key=normalize_text)
    return {
        "total": len(foods),
        "tier_counts": {tier: tier_counts[tier] for tier in TIERS},
        "reason_counts": dict(reason_counts.most_common()),
        "examples": examples,
    }


def main() -> None:
    from sqlalchemy import select

    from app.core.config import Settings
    from app.db.database import create_database
    from app.models import activity, auth, chat, food as food_models, memory, nutrition, user  # noqa: F401
    from app.models.food import Food

    parser = argparse.ArgumentParser(description="Analyze existing local Open Food Facts catalog quality")
    parser.add_argument("--apply", action="store_true", help="Store scores in existing source_metadata")
    parser.add_argument("--json-report", type=Path)
    parser.add_argument("--examples-per-tier", type=int, default=10, choices=range(1, 21), metavar="1..20")
    args = parser.parse_args()
    settings = Settings()
    if settings.app_environment not in {"local", "development", "test"} or not settings.database_url.startswith("sqlite"):
        raise RuntimeError("OFF quality analysis only accepts a local SQLite database.")
    engine, factory = create_database(settings.database_url)
    try:
        with factory() as session:
            foods = list(session.scalars(select(Food).where(Food.source == "open_food_facts").order_by(Food.id)))
            report = analyze_off_foods(foods, apply=args.apply, examples_per_tier=args.examples_per_tier)
            if args.apply:
                session.commit()
    finally:
        engine.dispose()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if args.json_report:
        args.json_report.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
