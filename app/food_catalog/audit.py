"""Automated quality audit for curated food catalog datasets."""

import argparse
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
import json
from pathlib import Path

from app.food_catalog.normalization import normalize_text
from app.food_catalog.providers.manual import ManualJSONProvider
from app.food_catalog.schemas import NormalizedFood
from app.food_catalog.validation import CORE_NUTRIENTS, validate_food


PROVENANCE_KEYS = {"record_kind", "reference_provider", "reference_id", "original_name", "reference_basis", "license"}
RAW_NAME_MARKERS = {
    "milk whole", "chicken broilers", "mature seeds", "commercially prepared",
    "all commercial varieties", "includes foods for usda", "cooked boiled without salt",
}


@dataclass(slots=True)
class AuditReport:
    concepts: int = 0
    categories: Counter = field(default_factory=Counter)
    duplicate_canonical_names: list[str] = field(default_factory=list)
    duplicate_source_identities: list[str] = field(default_factory=list)
    suspicious_aliases: list[str] = field(default_factory=list)
    missing_nutrition: list[str] = field(default_factory=list)
    missing_provenance: list[str] = field(default_factory=list)
    invalid_nutrition_or_basis: list[str] = field(default_factory=list)
    raw_source_names: list[str] = field(default_factory=list)

    @property
    def issue_count(self) -> int:
        return sum(len(getattr(self, name)) for name in (
            "duplicate_canonical_names", "duplicate_source_identities", "suspicious_aliases",
            "missing_nutrition", "missing_provenance", "invalid_nutrition_or_basis", "raw_source_names",
        ))

    def to_dict(self) -> dict:
        values = asdict(self)
        values["categories"] = dict(self.categories)
        values["issue_count"] = self.issue_count
        return values

    def render(self) -> str:
        values = self.to_dict()
        lines = [f"Curated concepts: {self.concepts}", f"Categories: {dict(self.categories)}", f"Issues: {self.issue_count}"]
        for key, value in values.items():
            if key not in {"concepts", "categories", "issue_count"}:
                lines.append(f"{key}: {value or 'none'}")
        return "\n".join(lines)


def audit_foods(foods: list[NormalizedFood]) -> AuditReport:
    report = AuditReport(concepts=len(foods))
    canonical_counts = Counter(food.normalized_name for food in foods)
    identity_counts = Counter((food.source, food.source_food_id) for food in foods)
    alias_owners: dict[tuple[str, str], set[str]] = defaultdict(set)
    for food in foods:
        report.categories[food.category or "Uncategorized"] += 1
        for alias in food.aliases:
            normalized = alias.normalized_alias
            if len(normalized) < 2:
                report.suspicious_aliases.append(f"{food.canonical_name}: {alias.alias}")
            alias_owners[(normalized, alias.language)].add(food.canonical_name)
        missing = [key for key in CORE_NUTRIENTS if getattr(food, key) is None]
        if missing:
            report.missing_nutrition.append(f"{food.canonical_name}: {','.join(missing)}")
        missing_metadata = sorted(PROVENANCE_KEYS - set(food.source_metadata))
        if missing_metadata:
            report.missing_provenance.append(f"{food.canonical_name}: {','.join(missing_metadata)}")
        validation = validate_food(food)
        if validation.errors:
            report.invalid_nutrition_or_basis.append(f"{food.canonical_name}: {','.join(validation.errors)}")
        normalized_name = normalize_text(food.canonical_name)
        if any(marker in normalized_name for marker in RAW_NAME_MARKERS):
            report.raw_source_names.append(food.canonical_name)
    report.duplicate_canonical_names = sorted(name for name, count in canonical_counts.items() if count > 1)
    report.duplicate_source_identities = sorted(f"{source}:{source_id}" for (source, source_id), count in identity_counts.items() if count > 1)
    for (alias, language), owners in sorted(alias_owners.items()):
        if len(owners) > 1:
            report.suspicious_aliases.append(f"{alias}/{language}: {', '.join(sorted(owners))}")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Audit a curated NutriCoach food catalog")
    parser.add_argument("--file", type=Path, required=True)
    parser.add_argument("--json-report", type=Path)
    args = parser.parse_args()
    provider = ManualJSONProvider(args.file)
    foods = list(provider.fetch(limit=10_000))
    report = audit_foods(foods)
    print(report.render())
    if args.json_report:
        args.json_report.write_text(json.dumps(report.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    raise SystemExit(1 if report.issue_count else 0)


if __name__ == "__main__":
    main()
