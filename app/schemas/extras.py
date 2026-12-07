from datetime import date, datetime
from typing import Literal

from pydantic import Field

from app.schemas.nutrition import ItemWrite
from app.schemas.user import Schema


class WaterWrite(Schema):
    day: date
    glasses: int = Field(ge=0, le=40)


class WaterRead(WaterWrite):
    target: int = 8
    glass_ml: int = 250


class SavedMealWrite(Schema):
    name: str = Field(min_length=1, max_length=200)
    meal_type: Literal['breakfast', 'lunch', 'dinner', 'snack', 'extra', 'other'] = 'other'
    items: list[ItemWrite] = Field(min_length=1, max_length=50)


class SavedMealRead(SavedMealWrite):
    id: str
    created_at: datetime


class MenuVariant(Schema):
    food_id: str
    option: str | None
    size: str | None
    calories: float | None
    serving: str | None


class MenuProduct(Schema):
    name: str
    variants: list[MenuVariant]


class MenuCategory(Schema):
    name: str
    products: list[MenuProduct]


class BrandRead(Schema):
    slug: str
    name: str
    kind: str
    color: str
    products: int
