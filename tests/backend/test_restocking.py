"""
Tests for restocking recommendation and order-placement API endpoints.
"""
import pytest


class TestRestockRecommendationsEndpoint:
    """Test suite for GET /api/restocking/recommendations."""

    def test_zero_budget_returns_no_recommendations(self, client):
        """A budget of 0 can't fund even the cheapest candidate."""
        response = client.get("/api/restocking/recommendations?budget=0")
        assert response.status_code == 200

        data = response.json()
        assert data["budget"] == 0
        assert data["total_cost"] == 0
        assert data["remaining_budget"] == 0
        assert data["recommendations"] == []

    def test_large_budget_funds_every_candidate(self, client):
        """A very large budget should fully fund every item with positive shortfall."""
        response = client.get("/api/restocking/recommendations?budget=100000")
        assert response.status_code == 200

        data = response.json()
        recs = data["recommendations"]
        assert len(recs) > 0
        assert all(r["fully_funded"] is True for r in recs)

        # Every recommended item's shortfall (forecasted - current) must be positive,
        # and items with no shortfall (e.g. a decreasing-trend item) must be excluded.
        for r in recs:
            assert r["forecasted_demand"] - r["current_demand"] > 0
            assert r["quantity"] == r["recommended_quantity"]

        calculated_total = sum(r["subtotal"] for r in recs)
        assert abs(data["total_cost"] - calculated_total) < 0.01
        assert abs(data["remaining_budget"] - (100000 - data["total_cost"])) < 0.01

    def test_increasing_trend_items_are_prioritized(self, client):
        """Items with 'increasing' trend must appear before 'stable'/'decreasing' ones."""
        response = client.get("/api/restocking/recommendations?budget=100000")
        data = response.json()
        recs = data["recommendations"]

        trend_priority = {"increasing": 0, "stable": 1, "decreasing": 2}
        priorities = [trend_priority[r["trend"]] for r in recs]
        assert priorities == sorted(priorities)

    def test_partial_fill_stops_further_recommendations(self, client):
        """A mid-size budget should fully fund some items, partially fund exactly one,
        and never include anything after the first partially-funded item."""
        response = client.get("/api/restocking/recommendations?budget=2000")
        assert response.status_code == 200

        data = response.json()
        recs = data["recommendations"]
        assert len(recs) > 0

        # At most the last item in the list may be partially funded; every item
        # before it must be fully funded, and nothing can follow a partial fill.
        partial_indexes = [i for i, r in enumerate(recs) if not r["fully_funded"]]
        assert len(partial_indexes) <= 1
        if partial_indexes:
            assert partial_indexes[0] == len(recs) - 1
            last = recs[-1]
            assert last["quantity"] < last["recommended_quantity"]
            assert last["quantity"] >= 0

        calculated_total = sum(r["subtotal"] for r in recs)
        assert abs(data["total_cost"] - calculated_total) < 0.01
        assert data["total_cost"] <= 2000

    def test_recommendation_structure(self, client):
        """Verify every recommendation has the full expected field set and types."""
        response = client.get("/api/restocking/recommendations?budget=5000")
        data = response.json()

        for r in data["recommendations"]:
            assert "item_sku" in r
            assert "item_name" in r
            assert "current_demand" in r
            assert "forecasted_demand" in r
            assert "trend" in r
            assert "unit_cost" in r
            assert "recommended_quantity" in r
            assert "quantity" in r
            assert "subtotal" in r
            assert "fully_funded" in r
            assert isinstance(r["quantity"], int)
            assert isinstance(r["recommended_quantity"], int)
            assert isinstance(r["fully_funded"], bool)
            assert r["quantity"] <= r["recommended_quantity"]

    def test_missing_budget_param_is_rejected(self, client):
        """budget is a required query param."""
        response = client.get("/api/restocking/recommendations")
        assert response.status_code == 422

    def test_negative_budget_is_rejected(self, client):
        """budget must be non-negative."""
        response = client.get("/api/restocking/recommendations?budget=-100")
        assert response.status_code == 422


class TestRestockOrderEndpoint:
    """Test suite for POST /api/restocking/order."""

    def test_place_order_with_funded_budget(self, client):
        """Placing an order with a budget that can afford at least one item should
        succeed and return a Submitted order with a valid lead time."""
        response = client.post("/api/restocking/order", json={"budget": 3000})
        assert response.status_code == 201

        data = response.json()
        order = data["order"]
        assert order["status"] == "Submitted"
        assert order["customer"] == "Internal Restocking Order"
        assert 7 <= order["lead_time_days"] <= 14
        assert order["order_number"].startswith("ORD-")
        assert order["total_value"] > 0
        assert len(order["items"]) == len(data["recommendations"])

        # total_value must match the sum of the order's own line items
        calculated_total = sum(item["quantity"] * item["unit_price"] for item in order["items"])
        assert abs(order["total_value"] - calculated_total) < 0.01

        # expected_delivery must be order_date + lead_time_days
        from datetime import datetime
        order_date = datetime.strptime(order["order_date"], "%Y-%m-%dT%H:%M:%S")
        expected_delivery = datetime.strptime(order["expected_delivery"], "%Y-%m-%dT%H:%M:%S")
        assert (expected_delivery - order_date).days == order["lead_time_days"]

    def test_placed_order_appears_in_orders_list(self, client):
        """A submitted order must be immediately visible via GET /api/orders."""
        post_response = client.post("/api/restocking/order", json={"budget": 1000})
        assert post_response.status_code == 201
        order_number = post_response.json()["order"]["order_number"]

        get_response = client.get("/api/orders")
        assert get_response.status_code == 200
        all_orders = get_response.json()

        matching = [o for o in all_orders if o["order_number"] == order_number]
        assert len(matching) == 1
        assert matching[0]["status"] == "Submitted"
        assert matching[0]["lead_time_days"] is not None

    def test_placed_order_filterable_by_submitted_status(self, client):
        """GET /api/orders?status=Submitted should include placed restock orders."""
        post_response = client.post("/api/restocking/order", json={"budget": 1500})
        assert post_response.status_code == 201
        order_number = post_response.json()["order"]["order_number"]

        get_response = client.get("/api/orders?status=Submitted")
        assert get_response.status_code == 200
        submitted_orders = get_response.json()

        assert all(o["status"] == "Submitted" for o in submitted_orders)
        assert any(o["order_number"] == order_number for o in submitted_orders)

    def test_zero_budget_order_is_rejected(self, client):
        """A budget too small to fund anything must fail with 400, not create an order."""
        response = client.post("/api/restocking/order", json={"budget": 0})
        assert response.status_code == 400

        data = response.json()
        assert "detail" in data

    def test_negative_budget_order_is_rejected(self, client):
        """A negative budget must be rejected."""
        response = client.post("/api/restocking/order", json={"budget": -50})
        assert response.status_code == 400

    def test_missing_budget_body_is_rejected(self, client):
        """budget is a required body field."""
        response = client.post("/api/restocking/order", json={})
        assert response.status_code == 422
