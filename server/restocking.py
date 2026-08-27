"""Restocking recommendation logic: greedy shortfall-based selection under a budget constraint."""

TREND_PRIORITY = {"increasing": 0, "stable": 1, "decreasing": 2}


def compute_recommendations(demand_forecasts, budget):
    """Recommend restock quantities for demand-forecast items given a budget.

    Candidates are items whose forecasted_demand exceeds current_demand (a
    positive shortfall). Candidates are ranked by trend (increasing first),
    then by shortfall size, then walked in order spending the budget
    greedily: each item is either fully funded, or - if it's the first item
    that doesn't fully fit - partially funded with whatever whole units the
    remaining budget affords, after which no further (lower-priority) items
    are considered even if they would individually be cheaper.
    """
    candidates = []
    for forecast in demand_forecasts:
        shortfall = forecast["forecasted_demand"] - forecast["current_demand"]
        if shortfall > 0:
            item = dict(forecast)
            item["shortfall"] = shortfall
            candidates.append(item)

    candidates.sort(
        key=lambda f: (TREND_PRIORITY.get(f["trend"], 3), -f["shortfall"], f["item_sku"])
    )

    remaining_budget = round(budget, 2)
    recommendations = []
    total_cost = 0.0

    for item in candidates:
        unit_cost = item["unit_cost"]
        full_qty = item["shortfall"]
        full_cost = round(full_qty * unit_cost, 2)

        if full_cost <= remaining_budget:
            qty = full_qty
            fully_funded = True
        else:
            qty = int(remaining_budget // unit_cost) if unit_cost > 0 else 0
            fully_funded = False

        if qty <= 0:
            break

        subtotal = round(qty * unit_cost, 2)
        recommendations.append({
            "item_sku": item["item_sku"],
            "item_name": item["item_name"],
            "current_demand": item["current_demand"],
            "forecasted_demand": item["forecasted_demand"],
            "trend": item["trend"],
            "unit_cost": unit_cost,
            "recommended_quantity": full_qty,
            "quantity": qty,
            "subtotal": subtotal,
            "fully_funded": fully_funded,
        })

        remaining_budget = round(remaining_budget - subtotal, 2)
        total_cost = round(total_cost + subtotal, 2)

        if not fully_funded:
            break

    return {
        "budget": round(budget, 2),
        "total_cost": total_cost,
        "remaining_budget": round(budget - total_cost, 2),
        "recommendations": recommendations,
    }
