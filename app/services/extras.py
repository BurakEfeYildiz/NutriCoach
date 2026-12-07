"""Water tracking, saved meals and the brand (Starbucks) menu browser."""
import re
from datetime import date

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.activity import SavedMeal, WaterLog
from app.models.food import Food
from app.schemas.extras import BrandRead, MenuCategory, MenuProduct, MenuVariant, SavedMealWrite, WaterRead, WaterWrite

# ---- Water -----------------------------------------------------------------


def get_water(session: Session, user_id: str, day: date) -> WaterRead:
    row = session.scalar(select(WaterLog).where(WaterLog.user_id == user_id, WaterLog.day == day))
    return WaterRead(day=day, glasses=row.glasses if row else 0)


def set_water(session: Session, user_id: str, data: WaterWrite) -> WaterRead:
    row = session.scalar(select(WaterLog).where(WaterLog.user_id == user_id, WaterLog.day == data.day))
    if row is None:
        session.add(WaterLog(user_id=user_id, day=data.day, glasses=data.glasses))
    else:
        row.glasses = data.glasses
    session.commit()
    return WaterRead(day=data.day, glasses=data.glasses)


# ---- Saved meals -----------------------------------------------------------


def list_saved_meals(session: Session, user_id: str) -> list[SavedMeal]:
    return list(session.scalars(select(SavedMeal).where(SavedMeal.user_id == user_id)
                                .order_by(SavedMeal.created_at.desc()).limit(50)))


def create_saved_meal(session: Session, user_id: str, data: SavedMealWrite) -> SavedMeal:
    row = SavedMeal(user_id=user_id, name=data.name, meal_type=data.meal_type,
                    items=[item.model_dump(mode="json") for item in data.items])
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def delete_saved_meal(session: Session, user_id: str, saved_id: str) -> None:
    row = session.scalar(select(SavedMeal).where(SavedMeal.id == saved_id, SavedMeal.user_id == user_id))
    if row is None:
        raise HTTPException(404, "Kayıtlı öğün bulunamadı.")
    session.delete(row)
    session.commit()


# ---- Brand menu ------------------------------------------------------------

# Add a chain here once its catalog is in app/data/catalog; it appears in the picker automatically.
# slug: (display name, catalog source, kind shown under the name, badge colour)
BRANDS = {"starbucks": ("Starbucks", "starbucks_tr", "Kahve", "#00704A")}
BRAND_SOURCES = {slug: brand[1] for slug, brand in BRANDS.items()}
SIZE_ORDER = {"Short": 0, "Tall": 1, "Grande": 2, "Venti": 3}
ADD_ON_WORDS = ("şurup", "ekstra", "sos", "köpük")
_menu_cache: dict[str, tuple[int, list[MenuCategory]]] = {}


def _strip_last_group(name: str) -> str:
    """Drop a trailing '( ... )' group, allowing one level of nesting."""
    name = name.rstrip()
    if not name.endswith(")"):
        return name
    depth = 0
    for index in range(len(name) - 1, -1, -1):
        depth += {")": 1, "(": -1}.get(name[index], 0)
        if depth == 0:
            return name[:index].rstrip()
    return name


def _product_name(food: Food, meta: dict) -> str:
    name = food.canonical_name
    if name.lower().startswith("starbucks "):
        name = name[len("starbucks "):]
    if meta.get("size") or meta.get("option"):
        name = _strip_last_group(name)
    # Regional recipes carry a long city list; keep them apart but readable.
    name = re.sub(r"\s*\([^()]*şehi?r[^()]*geçerlidir\.?\)", " · bölgesel", name, flags=re.IGNORECASE)
    name = re.sub(r"^Starbucks\s+", "", name.strip())
    return name.strip() or food.canonical_name


def list_brands(session: Session) -> list[BrandRead]:
    """Chains with at least one menu item, most items first."""
    brands = []
    for slug, (name, source, kind, color) in BRANDS.items():
        count = session.scalar(select(func.count()).select_from(Food).where(Food.source == source, Food.owner_user_id.is_(None))) or 0
        if count:
            brands.append(BrandRead(slug=slug, name=name, kind=kind, color=color, products=count))
    return sorted(brands, key=lambda brand: -brand.products)


def brand_menu(session: Session, brand: str) -> list[MenuCategory]:
    source = BRAND_SOURCES.get(brand)
    if source is None:
        raise HTTPException(404, "Menü bulunamadı.")
    count = session.scalar(select(func.count()).select_from(Food).where(Food.source == source, Food.owner_user_id.is_(None))) or 0
    cached = _menu_cache.get(source)
    if cached and cached[0] == count:
        return cached[1]
    categories: dict[str, dict[str, list[MenuVariant]]] = {}
    for food in session.scalars(select(Food).where(Food.source == source, Food.owner_user_id.is_(None))):
        meta = food.source_metadata or {}
        serving = f"{meta['serving_amount']} {meta.get('serving_unit') or ''}".strip() if meta.get("serving_amount") else None
        variant = MenuVariant(food_id=food.id, option=meta.get("option"), size=meta.get("size"),
                              calories=float(food.calories) if food.calories is not None else None, serving=serving)
        products = categories.setdefault(food.category or "Diğer", {})
        products.setdefault(_product_name(food, meta), []).append(variant)
    menu = []
    def order(c):
        addon = any(word in c.casefold() for word in ADD_ON_WORDS)
        return (addon, -sum(len(v) for v in categories[c].values()), c)
    for category in sorted(categories, key=order):
        products = [MenuProduct(name=name, variants=sorted(variants, key=lambda v: (v.option or "", SIZE_ORDER.get(v.size or "", 9), v.size or "")))
                    for name, variants in sorted(categories[category].items(), key=lambda pair: pair[0].casefold())]
        menu.append(MenuCategory(name=category, products=products))
    _menu_cache[source] = (count, menu)
    return menu
