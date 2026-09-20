"""Validation and nutrition sanity checks applied before catalog writes."""

from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal

from app.food_catalog.normalization import is_valid_gtin
from app.food_catalog.schemas import NormalizedFood


CORE_NUTRIENTS = ("calories", "protein_g", "carbs_g", "fat_g")
ALL_NUTRIENTS = CORE_NUTRIENTS + ("fiber_g", "sugar_g", "sodium_mg")


@dataclass(slots=True)
class ValidationResult:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def valid(self) -> bool:
        return not self.errors


def validate_food(food: NormalizedFood) -> ValidationResult:
    result = ValidationResult()
    if not food.normalized_name:
        result.errors.append("missing_name")
    if food.source == "user":
        result.errors.append("invalid_global_source")
    if food.source == "open_food_facts" and not is_valid_gtin(food.barcode):
        result.errors.append("invalid_barcode")
    for nutrient in ALL_NUTRIENTS:
        value = getattr(food, nutrient)
        if value is not None and (not value.is_finite() or value < 0):
            result.errors.append(f"invalid_{nutrient}")
    if any(getattr(food, nutrient) is None for nutrient in CORE_NUTRIENTS):
        # Starbucks Türkiye'nin resmî enerji tabloları yalnızca enerjiyi
        # yayımlar. Bu kaynağı eksik makroları sıfırmış gibi göstermeden
        # katalogda tut; diğer bütün kaynaklar için mevcut katı sözleşme
        # aynen devam eder.
        if food.source == "starbucks_tr" and food.calories is not None:
            result.warnings.append("official_energy_only")
        else:
            result.errors.append("missing_core_nutrition")
    if food.calories is not None and food.calories > (Decimal("1200") if food.basis_type != "per_serving" else Decimal("10000")):
        result.errors.append("implausible_calories")
    macro_limit = Decimal("150") if food.basis_type != "per_serving" else Decimal("2000")
    if any((getattr(food, nutrient) or Decimal("0")) > macro_limit for nutrient in ("protein_g", "carbs_g", "fat_g")):
        result.errors.append("implausible_macros")
    if food.sodium_mg is not None and food.sodium_mg > Decimal("100000"):
        result.errors.append("implausible_sodium")
    for portion in food.portions:
        equivalents = [portion.gram_equivalent, portion.ml_equivalent, portion.serving_equivalent]
        if any(value is not None and value > Decimal("100000") for value in equivalents):
            result.errors.append("implausible_portion")
            break
    if all(getattr(food, nutrient) is not None for nutrient in CORE_NUTRIENTS):
        calculated = food.protein_g * 4 + food.carbs_g * 4 + food.fat_g * 9
        difference = abs(food.calories - calculated)
        tolerance = max(Decimal("100"), food.calories * Decimal("0.40"))
        if difference > tolerance:
            result.warnings.append("calorie_macro_mismatch")
    return result


def rejection_counts(results: list[ValidationResult]) -> Counter[str]:
    return Counter(reason for result in results for reason in result.errors)
