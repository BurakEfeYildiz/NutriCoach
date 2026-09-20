"""Provider-neutral food catalog records."""

from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.food_catalog.normalization import clean_display_text, normalize_barcode, normalize_text


class CatalogModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NormalizedAlias(CatalogModel):
    alias: str = Field(min_length=1, max_length=240)
    language: str = Field(default="tr", min_length=2, max_length=12)
    source: str = Field(min_length=1, max_length=30)

    @property
    def normalized_alias(self) -> str:
        return normalize_text(self.alias)


class NormalizedPortion(CatalogModel):
    label: str = Field(min_length=1, max_length=120)
    amount: Decimal = Field(default=Decimal("1.00"), gt=0, max_digits=12, decimal_places=2)
    unit: str = Field(min_length=1, max_length=40)
    gram_equivalent: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)
    ml_equivalent: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)
    serving_equivalent: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)
    source: str = Field(min_length=1, max_length=30)

    @model_validator(mode="after")
    def has_explicit_equivalent(self):
        if self.gram_equivalent is None and self.ml_equivalent is None and self.serving_equivalent is None:
            raise ValueError("A portion requires an explicit gram, ml, or serving equivalent.")
        return self


class NormalizedFood(CatalogModel):
    canonical_name: str = Field(min_length=1, max_length=240)
    brand: str | None = Field(default=None, max_length=160)
    source: str = Field(min_length=1, max_length=30)
    source_food_id: str = Field(min_length=1, max_length=120)
    source_data_type: str | None = Field(default=None, max_length=80)
    category: str | None = Field(default=None, max_length=160)
    barcode: str | None = Field(default=None, max_length=80)
    country: str | None = Field(default=None, max_length=80)
    basis_type: Literal["per_100g", "per_100ml", "per_serving"]
    basis_amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    basis_unit: Literal["g", "ml", "serving"]
    calories: Decimal | None = Field(default=None, max_digits=12, decimal_places=2)
    protein_g: Decimal | None = Field(default=None, max_digits=12, decimal_places=2)
    carbs_g: Decimal | None = Field(default=None, max_digits=12, decimal_places=2)
    fat_g: Decimal | None = Field(default=None, max_digits=12, decimal_places=2)
    fiber_g: Decimal | None = Field(default=None, max_digits=12, decimal_places=2)
    sugar_g: Decimal | None = Field(default=None, max_digits=12, decimal_places=2)
    sodium_mg: Decimal | None = Field(default=None, max_digits=12, decimal_places=2)
    reliability: str = Field(min_length=1, max_length=30)
    source_metadata: dict[str, Any] = Field(default_factory=dict)
    aliases: list[NormalizedAlias] = Field(default_factory=list, max_length=30)
    portions: list[NormalizedPortion] = Field(default_factory=list, max_length=50)

    @field_validator("canonical_name", mode="before")
    @classmethod
    def clean_name(cls, value):
        return clean_display_text(value, limit=240)

    @field_validator("brand", mode="before")
    @classmethod
    def clean_brand(cls, value):
        return clean_display_text(value, limit=160)

    @field_validator("barcode", mode="before")
    @classmethod
    def clean_barcode(cls, value):
        return normalize_barcode(value)

    @model_validator(mode="after")
    def coherent_basis(self):
        expected = {
            "per_100g": (Decimal("100"), "g"),
            "per_100ml": (Decimal("100"), "ml"),
        }
        if self.basis_type in expected and (self.basis_amount, self.basis_unit) != expected[self.basis_type]:
            raise ValueError("A 100 g/ml basis must use its matching amount and unit.")
        if self.basis_type == "per_serving" and self.basis_unit != "serving":
            raise ValueError("A serving basis must use the serving unit.")
        return self

    @property
    def normalized_name(self) -> str:
        return normalize_text(self.canonical_name)
