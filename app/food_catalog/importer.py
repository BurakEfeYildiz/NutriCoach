"""Safe, provider-neutral Food Catalog import and synchronization CLI.

Examples:
  python -m app.food_catalog.importer --provider openfoodfacts --country TR --limit 1000 --dry-run
  python -m app.food_catalog.importer --provider usda --limit 8 --dry-run
  python -m app.food_catalog.importer --provider manual --file data/manual/example.json --dry-run
"""

import argparse
from collections import Counter
from dataclasses import dataclass, field, fields
from decimal import Decimal
import json
from pathlib import Path
from typing import Iterable

from sqlalchemy import delete, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, selectinload

from app.core.config import Settings
from app.db.database import create_database
from app.food_catalog.deduplication import duplicate_reason
from app.food_catalog.providers import ManualJSONProvider, OpenFoodFactsBulkProvider, OpenFoodFactsCatalogProvider, USDAFoodDataCatalogProvider
from app.food_catalog.quality import score_off_quality
from app.food_catalog.schemas import NormalizedFood
from app.food_catalog.validation import validate_food
# Register every relationship target before SQLAlchemy configures mappers in this
# standalone CLI process. The web app normally imports these through app.main.
from app.models import activity, auth, chat, food as food_models, memory, nutrition, user  # noqa: F401
from app.models.food import Food, FoodAlias, FoodPortion
from app.models.user import utc_now


SYNC_FIELDS = (
    "canonical_name", "brand", "source_data_type", "category", "barcode", "country", "basis_type",
    "basis_amount", "basis_unit", "calories", "protein_g", "carbs_g", "fat_g", "fiber_g",
    "sugar_g", "sodium_mg", "reliability", "source_metadata",
)


@dataclass(slots=True)
class ImportReport:
    provider: str
    dry_run: bool
    fetched: int = 0
    valid: int = 0
    rejected: int = 0
    would_insert: int = 0
    would_update: int = 0
    unchanged: int = 0
    duplicate: int = 0
    aliases: int = 0
    portions: int = 0
    rejection_reasons: Counter = field(default_factory=Counter)
    warning_reasons: Counter = field(default_factory=Counter)
    provider_errors: Counter = field(default_factory=Counter)
    provider_stats: dict = field(default_factory=dict)
    quality_tiers: Counter = field(default_factory=Counter)
    quality_reasons: Counter = field(default_factory=Counter)

    def to_dict(self) -> dict:
        values = {item.name: getattr(self, item.name) for item in fields(self)}
        for key in ("rejection_reasons", "warning_reasons", "provider_errors", "quality_tiers", "quality_reasons"):
            values[key] = dict(values[key])
        return values

    def render(self) -> str:
        action = "Would insert/update" if self.dry_run else "Inserted/updated"
        return "\n".join((
            f"Provider: {self.provider} ({'DRY RUN' if self.dry_run else 'LOCAL IMPORT'})",
            f"Fetched: {self.fetched}", f"Valid: {self.valid}", f"Rejected: {self.rejected}",
            f"{action}: {self.would_insert}/{self.would_update}", f"Unchanged: {self.unchanged}",
            f"Duplicates: {self.duplicate}", f"Aliases: {self.aliases}", f"Portions: {self.portions}",
            f"Rejected reasons: {dict(self.rejection_reasons)}", f"Warnings: {dict(self.warning_reasons)}",
            f"Provider errors: {dict(self.provider_errors)}", f"Provider stats: {self.provider_stats}",
            f"Quality tiers: {dict(self.quality_tiers)}", f"Quality reasons: {dict(self.quality_reasons)}",
        ))


def assert_local_import_target(database_url: str, app_environment: str) -> None:
    """Refuse every non-local write target; there is deliberately no override."""
    backend = make_url(database_url).get_backend_name()
    if app_environment not in {"local", "development", "test"}:
        raise RuntimeError("Food catalog import is allowed only in local/development/test environments.")
    if backend != "sqlite":
        raise RuntimeError("Food catalog import refuses non-SQLite targets, including PostgreSQL/Cloud SQL.")


def _food_values(food: NormalizedFood) -> dict:
    values = food.model_dump(exclude={"aliases", "portions"})
    values["normalized_name"] = food.normalized_name
    values["owner_user_id"] = None
    return values


def _same(existing: Food, candidate: NormalizedFood) -> bool:
    values = _food_values(candidate)
    fields_match = existing.normalized_name == candidate.normalized_name and all(getattr(existing, key) == values[key] for key in SYNC_FIELDS)
    candidate_aliases = {(alias.normalized_alias, alias.language) for alias in candidate.aliases}
    existing_aliases = {(alias.normalized_alias, alias.language) for alias in existing.aliases}
    candidate_portions = {(p.label, p.amount, p.unit, p.gram_equivalent, p.ml_equivalent, p.serving_equivalent) for p in candidate.portions}
    existing_portions = {(p.label, p.amount, p.unit, p.gram_equivalent, p.ml_equivalent, p.serving_equivalent) for p in existing.portions if p.source == candidate.source}
    return fields_match and candidate_aliases.issubset(existing_aliases) and candidate_portions == existing_portions


def _sync_relations(session: Session, row: Food, food: NormalizedFood) -> None:
    aliases = {(alias.normalized_alias, alias.language) for alias in row.aliases}
    for alias in food.aliases:
        key = (alias.normalized_alias, alias.language)
        if key not in aliases:
            session.add(FoodAlias(food_id=row.id, alias=alias.alias, normalized_alias=alias.normalized_alias, language=alias.language, source=alias.source))
            aliases.add(key)
    # Replace only the current provider's portions. Manually curated or other-provider rows survive sync.
    session.execute(delete(FoodPortion).where(FoodPortion.food_id == row.id, FoodPortion.source == food.source))
    occupied_labels = {portion.label for portion in row.portions if portion.source != food.source}
    for portion in food.portions:
        if portion.label not in occupied_labels:
            session.add(FoodPortion(food_id=row.id, **portion.model_dump()))


def import_foods(session: Session, foods: Iterable[NormalizedFood], *, provider: str, dry_run: bool, batch_size: int = 250) -> ImportReport:
    report = ImportReport(provider=provider, dry_run=dry_run)
    candidates = list(foods)
    report.fetched = len(candidates)
    source_keys = {(food.source, food.source_food_id) for food in candidates}
    barcodes = {food.barcode for food in candidates if food.barcode}
    existing = list(session.scalars(
        select(Food).options(selectinload(Food.aliases), selectinload(Food.portions)).where(
            Food.owner_user_id.is_(None),
            (Food.source.in_({source for source, _ in source_keys}) | Food.barcode.in_(barcodes or {"__none__"})),
        ).execution_options(populate_existing=True)
    ).unique())
    by_source = {(row.source, row.source_food_id): row for row in existing}
    barcode_sources = {row.barcode: (row.source, row.source_food_id) for row in existing if row.barcode}
    seen: set[tuple[str, str]] = set()
    changed = 0
    for food in candidates:
        validation = validate_food(food)
        report.warning_reasons.update(validation.warnings)
        if food.source == "open_food_facts":
            quality = score_off_quality(food)
            food.source_metadata.update(quality.metadata())
            report.quality_tiers[quality.tier] += 1
            report.quality_reasons.update(quality.reasons)
            if quality.tier == "REJECT":
                report.rejected += 1
                report.rejection_reasons.update(("catalog_quality_reject", *quality.reasons))
                continue
        if not validation.valid:
            report.rejected += 1
            report.rejection_reasons.update(validation.errors)
            continue
        reason = duplicate_reason(food, seen_sources=seen, existing_source_ids=set(by_source), global_barcode_sources=barcode_sources)
        if reason:
            report.duplicate += 1
            report.rejection_reasons[reason] += 1
            continue
        seen.add((food.source, food.source_food_id))
        report.valid += 1
        report.aliases += len(food.aliases)
        report.portions += len(food.portions)
        row = by_source.get((food.source, food.source_food_id))
        if row is None:
            report.would_insert += 1
            if not dry_run:
                row = Food(**_food_values(food), last_synced_at=utc_now())
                session.add(row)
                session.flush()
                row.aliases = []
                row.portions = []
                _sync_relations(session, row, food)
                by_source[(food.source, food.source_food_id)] = row
                if food.barcode:
                    barcode_sources[food.barcode] = (food.source, food.source_food_id)
                changed += 1
        elif _same(row, food):
            report.unchanged += 1
            if not dry_run:
                row.last_synced_at = utc_now()
        else:
            report.would_update += 1
            if not dry_run:
                for key, value in _food_values(food).items():
                    setattr(row, key, value)
                row.last_synced_at = utc_now()
                _sync_relations(session, row, food)
                changed += 1
        if not dry_run and changed and changed % batch_size == 0:
            session.commit()
    if dry_run:
        session.rollback()
    else:
        session.commit()
    return report


def _provider(args: argparse.Namespace, settings: Settings):
    common = {"timeout_seconds": settings.food_provider_timeout_seconds}
    if args.provider == "openfoodfacts":
        return OpenFoodFactsCatalogProvider(settings.open_food_facts_user_agent, **common)
    if args.provider == "openfoodfacts-bulk":
        if not args.file:
            raise ValueError("--file is required for the Open Food Facts bulk provider")
        return OpenFoodFactsBulkProvider(args.file)
    if args.provider == "usda":
        secret = settings.usda_fdc_api_key.get_secret_value() if settings.usda_fdc_api_key else ""
        key = "DEMO_KEY" if args.demo_key else secret
        if not key:
            raise ValueError("USDA_FDC_API_KEY is required; --demo-key is only for a small local smoke run.")
        return USDAFoodDataCatalogProvider(key, **common)
    if not args.file:
        raise ValueError("--file is required for the manual provider")
    return ManualJSONProvider(args.file)


def main() -> None:
    parser = argparse.ArgumentParser(description="Import/sync the persistent NutriCoach food catalog")
    parser.add_argument("--provider", required=True, choices=("openfoodfacts", "openfoodfacts-bulk", "usda", "manual"))
    parser.add_argument("--country", default="TR")
    parser.add_argument("--limit", type=int, default=100, choices=range(1, 10001), metavar="1..10000")
    parser.add_argument("--file", type=Path)
    parser.add_argument("--demo-key", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--json-report", type=Path)
    args = parser.parse_args()
    settings = Settings()
    assert_local_import_target(settings.database_url, settings.app_environment)
    provider = _provider(args, settings)
    foods = list(provider.fetch(limit=args.limit, country=args.country))
    engine, factory = create_database(settings.database_url)
    try:
        with factory() as session:
            report = import_foods(session, foods, provider=args.provider, dry_run=args.dry_run)
    finally:
        engine.dispose()
    report.fetched = max(report.fetched, getattr(provider, "fetched_count", 0), getattr(provider, "turkey_relevant", 0))
    mapping_errors = sum(1 for error in getattr(provider, "errors", []) if error.startswith("mapping:"))
    report.rejected += mapping_errors
    if mapping_errors:
        report.rejection_reasons["provider_mapping_error"] += mapping_errors
    report.provider_errors.update(getattr(provider, "errors", []))
    for key in ("raw_scanned", "turkey_relevant"):
        if hasattr(provider, key):
            report.provider_stats[key] = getattr(provider, key)
    print(report.render())
    if args.json_report:
        args.json_report.write_text(json.dumps(report.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
