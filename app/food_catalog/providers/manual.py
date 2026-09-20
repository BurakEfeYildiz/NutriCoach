"""Versioned JSON provider for future manually verified datasets."""

import json
from pathlib import Path
from typing import Any, Iterable

from app.food_catalog.providers.base import CatalogProvider
from app.food_catalog.schemas import NormalizedFood


class ManualJSONProvider(CatalogProvider):
    name = "manual"

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.errors: list[str] = []
        self.fetched_count = 0

    def fetch(self, *, limit: int, **_: Any) -> Iterable[NormalizedFood]:
        payload = json.loads(self.path.read_text(encoding="utf-8"))
        if payload.get("schema_version") != 1 or not isinstance(payload.get("foods"), list):
            raise ValueError("Manual dataset must use schema_version 1 and contain a foods array")
        for row in payload["foods"][:limit]:
            self.fetched_count += 1
            values = dict(row)
            values.setdefault("source", "manual")
            values.setdefault("source_data_type", "manually_verified")
            values.setdefault("reliability", "manually_verified")
            values.setdefault("source_metadata", {})
            values["source_metadata"] = {**values["source_metadata"], "dataset": self.path.name, "importer_version": 1}
            yield NormalizedFood.model_validate(values)
