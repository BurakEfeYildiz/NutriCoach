"""Water tracking, saved meals, brand menu and the service worker route."""
import re

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.db.migrate import upgrade_database
from app.main import create_app
from app.models.food import Food
from app.services.extras import _product_name
from tests.fakes import FakeGeminiProvider


def _client(tmp_path):
    settings = Settings(_env_file=None, database_url=f"sqlite:///{tmp_path / 'extras.db'}")
    upgrade_database(settings.database_url)
    app = create_app(settings, provider=FakeGeminiProvider())
    client = TestClient(app)
    client.__enter__()
    assert client.post("/api/v1/auth/register", json={"name": "Su", "email": "su@example.com",
        "password": "password123", "timezone": "Europe/Istanbul"}).status_code == 201
    token = re.search(r'name="csrf-token" content="([^"]+)"', client.get("/today").text).group(1)
    client.headers["X-CSRF-Token"] = token
    return client, app


def test_water_and_saved_meals_round_trip(tmp_path):
    client, _ = _client(tmp_path)
    try:
        assert client.get("/api/v1/me/water?day=2026-12-07").json() == {"day": "2026-12-07", "glasses": 0, "target": 8, "glass_ml": 250}
        assert client.put("/api/v1/me/water", json={"day": "2026-12-07", "glasses": 5}).json()["glasses"] == 5
        assert client.put("/api/v1/me/water", json={"day": "2026-12-07", "glasses": 6}).json()["glasses"] == 6
        assert client.get("/api/v1/me/water?day=2026-12-07").json()["glasses"] == 6
        assert client.put("/api/v1/me/water", json={"day": "2026-12-07", "glasses": -1}).status_code == 422

        item = {"name": "yumurta", "quantity": 2, "unit": "adet", "calories": 143, "protein_g": 12, "carbs_g": 1, "fat_g": 10}
        saved = client.post("/api/v1/me/saved-meals", json={"name": "Sabah", "meal_type": "breakfast", "items": [item]})
        assert saved.status_code == 201
        listing = client.get("/api/v1/me/saved-meals").json()
        assert [row["name"] for row in listing] == ["Sabah"]
        assert listing[0]["items"][0]["name"] == "yumurta"
        assert client.delete(f"/api/v1/me/saved-meals/{saved.json()['id']}").status_code == 204
        assert client.get("/api/v1/me/saved-meals").json() == []
    finally:
        client.__exit__(None, None, None)


def test_brand_menu_groups_sizes_and_options(tmp_path):
    client, app = _client(tmp_path)
    try:
        with app.state.session_factory() as session:
            for size, kcal in (("Tall", 160), ("Grande", 215), ("Venti", 270)):
                session.add(Food(canonical_name=f"Starbucks Caffe Latte (%2 Yağlı Süt, {size})", normalized_name=f"latte {size}",
                                 source="starbucks_tr", source_food_id=f"latte-{size}", category="Sıcak İçecekler",
                                 basis_type="per_serving", basis_amount=1, basis_unit="serving", calories=kcal,
                                 reliability="official", source_metadata={"option": "%2 Yağlı Süt", "size": size}))
            session.commit()
        menu = client.get("/api/v1/me/foods/brands/starbucks/menu").json()
        assert menu[0]["name"] == "Sıcak İçecekler"
        product = menu[0]["products"][0]
        assert product["name"] == "Caffe Latte"
        assert [v["size"] for v in product["variants"]] == ["Tall", "Grande", "Venti"]
        assert client.get("/api/v1/me/foods/brands/unknown/menu").status_code == 404
        assert client.get("/api/v1/me/foods/brands").json() == [{"slug": "starbucks", "name": "Starbucks", "kind": "Kahve", "color": "#00704A", "products": 3}]
    finally:
        client.__exit__(None, None, None)


def test_product_name_strips_variant_and_region():
    class Row:
        canonical_name = "Starbucks Chai Tea Latte (Laktozsuz Süt (Yüksek Proteinli), Grande)"
    assert _product_name(Row(), {"size": "Grande"}) == "Chai Tea Latte"
    Row.canonical_name = "Starbucks Limonlu Kek (İzmir, Muğla şehirleri için geçerlidir.)"
    assert _product_name(Row(), {}) == "Limonlu Kek · bölgesel"


def test_service_worker_served_from_root(tmp_path):
    settings = Settings(_env_file=None, database_url=f"sqlite:///{tmp_path / 'sw.db'}")
    upgrade_database(settings.database_url)
    with TestClient(create_app(settings, provider=FakeGeminiProvider())) as client:
        response = client.get("/sw.js")
        assert response.status_code == 200
        assert "javascript" in response.headers["content-type"]
        assert "/api/" in response.text


def test_bundled_catalog_seeds_once(nutrition_app):
    from sqlalchemy import func, select
    from app.main import _seed_bundled_catalog, _seed_curated_recipes
    from app.models.food import Food
    from app.models.recipe import Recipe
    factory = nutrition_app.state.session_factory
    _seed_bundled_catalog(factory)
    with factory() as session:
        starbucks = session.scalar(select(func.count()).select_from(Food).where(Food.source == "starbucks_tr"))
        total = session.scalar(select(func.count()).select_from(Food))
    assert starbucks == 2108
    _seed_bundled_catalog(factory)  # second run is a no-op
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(Food)) == total
    _seed_curated_recipes(factory)
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(Recipe)) > 0
