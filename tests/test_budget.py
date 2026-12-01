"""
Budget planner retail cost — FR-15, FR-16.

calculate_budget() is pure (no database), so the arithmetic is tested
directly. The route is tested with db.query_all monkeypatched.
"""

from decimal import Decimal

import pytest

from app import auth, create_app, db
from app.services.budget import calculate_budget


def mat(mid, retail, transferable=True, course="CSCE 1030", title=None):
    return {
        "material_id": mid,
        "title": title or f"Book {mid}",
        "retail_price": None if retail is None else Decimal(str(retail)),
        "transferable": transferable,
        "course_number": course,
    }


def test_retail_total_sums_required_materials():
    result = calculate_budget([mat(1, 100), mat(2, 50.50)])
    assert result["retail_total"] == Decimal("150.50")


def test_shared_material_counted_once():
    result = calculate_budget(
        [mat(1, 100, course="A 1"), mat(1, 100, course="B 2")]
    )
    assert result["retail_total"] == Decimal("100.00")
    assert len(result["lines"]) == 1


def test_unknown_retail_price_excluded_from_totals():
    result = calculate_budget([mat(1, None), mat(2, 50)])
    assert result["retail_total"] == Decimal("50.00")
    assert [l["material_id"] for l in result["unpriced"]] == [1]


def test_empty_is_zero():
    result = calculate_budget([])
    assert result["retail_total"] == Decimal("0.00")


# ---- route ----------------------------------------------------------

@pytest.fixture
def client():
    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()


def _sign_in(monkeypatch):
    monkeypatch.setattr(
        auth, "current_user",
        lambda: {"id": 7, "first_name": "Jess", "last_name": "P", "verified": True},
    )


def test_budget_requires_login(client, monkeypatch):
    monkeypatch.setattr(auth, "current_user", lambda: None)
    assert client.get("/budget").status_code == 302


def test_budget_page_shows_totals(client, monkeypatch):
    _sign_in(monkeypatch)

    def fake_query_all(sql, params=()):
        if "FROM user_courses" in sql and "course_materials" in sql:
            return [mat(1, 100, course="ACCT 2010", title="Financial Accounting")]
        if "FROM user_courses" in sql:
            return [{"course_id": 1, "course_number": "ACCT 2010", "title": "Acct"}]
        raise AssertionError(sql)

    monkeypatch.setattr(db, "query_all", fake_query_all)
    response = client.get("/budget?term=Spring2026")
    body = response.data.decode()

    assert response.status_code == 200
    assert "Financial Accounting" in body
    assert "$100.00" in body   # retail total


def test_budget_page_empty_state(client, monkeypatch):
    _sign_in(monkeypatch)
    monkeypatch.setattr(db, "query_all", lambda sql, params=(): [])
    response = client.get("/budget")
    assert response.status_code == 200
    assert b"No courses" in response.data
