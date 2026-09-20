"""Conservative identities used by catalog imports."""

from dataclasses import dataclass

from app.food_catalog.schemas import NormalizedFood


@dataclass(frozen=True, slots=True)
class CatalogIdentity:
    source: str
    source_food_id: str
    barcode: str | None


def identity(food: NormalizedFood) -> CatalogIdentity:
    return CatalogIdentity(food.source, food.source_food_id, food.barcode)


def duplicate_reason(
    food: NormalizedFood,
    *,
    seen_sources: set[tuple[str, str]],
    existing_source_ids: set[tuple[str, str]],
    global_barcode_sources: dict[str, tuple[str, str]],
) -> str | None:
    source_identity = (food.source, food.source_food_id)
    if source_identity in seen_sources:
        return "duplicate_source_id_in_batch"
    barcode_owner = global_barcode_sources.get(food.barcode or "")
    if barcode_owner and barcode_owner != source_identity and source_identity not in existing_source_ids:
        return "barcode_conflict"
    return None
