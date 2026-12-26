import pytest

import app as app_module


@pytest.fixture()
def client(tmp_path, monkeypatch):
    db_file = tmp_path / "test_bitebudget.db"
    monkeypatch.setenv("BITEBUDGET_DB", str(db_file))
    app_module._db_initialized_for_current_path = None
    app_module.init_db(seed_presets=True)
    app_module.app.config["TESTING"] = True

    with app_module.app.test_client() as test_client:
        yield test_client


def test_presets_seeded_and_created(client):
    res = client.get("/api/presets")
    assert res.status_code == 200
    presets = res.get_json()["presets"]
    assert len(presets) >= 4

    create_res = client.post(
        "/api/presets",
        json={
            "name": "雞排飯",
            "vendor": "大仔炸雞",
            "category": "外食",
            "default_price": 120,
            "is_delivery": 0,
        },
    )
    assert create_res.status_code == 201
    created = create_res.get_json()
    assert created["name"] == "雞排飯"
    assert created["default_price"] == 120


def test_expense_crud_and_budget_calculation(client):
    budget_res = client.post(
        "/api/budgets",
        json={"month": "2026-12", "monthly_limit": 9000, "daily_target": 300},
    )
    assert budget_res.status_code == 200

    e1 = client.post(
        "/api/expenses",
        json={
            "date": "2026-12-27",
            "item_name": "炸雞套餐",
            "vendor": "大仔炸雞",
            "category": "外送",
            "amount": 220,
            "is_delivery": 1,
            "delivery_fee": 35,
        },
    )
    assert e1.status_code == 201
    expense_id = e1.get_json()["id"]

    e2 = client.post(
        "/api/expenses",
        json={
            "date": "2026-12-27",
            "item_name": "手搖飲",
            "vendor": "50嵐",
            "category": "飲料",
            "amount": 65,
            "is_delivery": 0,
            "delivery_fee": 99,  # 非外送應被歸零
        },
    )
    assert e2.status_code == 201
    assert e2.get_json()["delivery_fee"] == 0

    day_res = client.get("/api/day?date=2026-12-27")
    assert day_res.status_code == 200
    day_data = day_res.get_json()
    assert day_data["total"] == 285
    assert day_data["delivery_fees"] == 35
    assert day_data["month_summary"]["spent"] == 285
    assert day_data["month_summary"]["remaining"] == 8715

    stats_res = client.get("/api/stats?month=2026-12")
    assert stats_res.status_code == 200
    stats = stats_res.get_json()
    assert stats["total_spent"] == 285
    assert stats["total_delivery_fees"] == 35
    assert stats["top_vendors"][0]["label"] == "大仔炸雞"

    del_res = client.delete(f"/api/expenses/{expense_id}")
    assert del_res.status_code == 200

    after_res = client.get("/api/day?date=2026-12-27")
    assert after_res.get_json()["total"] == 65
    assert after_res.get_json()["delivery_fees"] == 0


def test_validation_errors(client):
    assert client.get("/api/day?date=2026/12/27").status_code == 400
    assert client.delete("/api/expenses/99999").status_code == 404
    bad_post = client.post(
        "/api/expenses",
        json={
            "date": "2026-12-27",
            "item_name": "測試",
            "category": "未知分類",
            "amount": -10,
        },
    )
    assert bad_post.status_code == 400
