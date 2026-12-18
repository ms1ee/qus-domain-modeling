"""Cost structure analysis, profit forecasting, break-even and sensitivity analysis."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Tuple

from ..core.project_models import Project

DAYS_PER_MONTH = 30
DEPRECIATION_YEARS = 5
SENSITIVITY_DELTA = 0.10
MAX_SUGGESTIONS = 5
PAYBACK_NEVER = float("inf")

# Tiered ingredient discounts for bulk purchasing: (monthly orders threshold, discount, label)
INGREDIENT_DISCOUNT_TIERS: List[Tuple[float, float, str]] = [
    (9000.0, 0.08, "Bulk purchase tier 3"),
    (6000.0, 0.05, "Bulk purchase tier 2"),
    (3000.0, 0.02, "Bulk purchase tier 1"),
]

# Delivery subsidy: (daily orders threshold, commission reduction in rate points, label)
DELIVERY_SUBSIDY_TIERS: List[Tuple[float, float, str]] = [
    (200.0, 0.02, "Delivery subsidy tier"),
]

BENCHMARKS: Dict[str, float] = {
    "food_cost_ratio": 0.35,
    "labor_ratio": 0.25,
    "rent_ratio": 0.12,
    "marketing_ratio": 0.08,
    "payback_months": 36.0,
    "break_even_utilization": 0.70,
}

CATEGORY_PRICE_INDEX: Dict[str, float] = {
    "drink": 0.5,
    "beverage": 0.5,
    "dessert": 0.7,
    "snack": 0.6,
    "side": 0.7,
    "staple": 1.0,
    "rice": 1.0,
    "noodle": 1.1,
    "main": 1.3,
    "meal": 1.3,
    "set": 1.4,
}

SENSITIVITY_FACTORS: List[Tuple[str, str]] = [
    ("Order volume (daily orders)", "daily_orders"),
    ("Customer unit price", "price"),
    ("Ingredient cost ratio", "ingredient_ratio"),
    ("Packaging cost ratio", "packaging_ratio"),
    ("Commission rate", "commission_rate"),
    ("Platform fee rate", "platform_fee_rate"),
    ("Monthly rent", "rent"),
    ("Monthly labor cost", "labor"),
    ("Monthly marketing cost", "marketing"),
    ("Initial investment", "investment"),
]


def _ingredient_discount_rate(monthly_orders: float) -> float:
    for threshold, rate, _ in sorted(INGREDIENT_DISCOUNT_TIERS, key=lambda t: -t[0]):
        if monthly_orders >= threshold:
            return rate
    return 0.0


def _commission_reduction(daily_orders: float) -> float:
    for threshold, reduction, _ in sorted(DELIVERY_SUBSIDY_TIERS, key=lambda t: -t[0]):
        if daily_orders >= threshold:
            return reduction
    return 0.0


def _base_params(project: Project, daily_orders: float, price: float) -> Dict[str, float]:
    return {
        "price": float(price),
        "daily_orders": float(daily_orders),
        "ingredient_ratio": float(project.ingredient_cost_ratio),
        "packaging_ratio": float(project.packaging_cost_ratio),
        "commission_rate": float(project.commission_rate),
        "platform_fee_rate": float(project.platform_fee_rate),
        "rent": float(project.monthly_rent),
        "labor": float(project.monthly_labor_cost),
        "marketing": float(project.monthly_marketing_cost),
        "investment": float(project.initial_investment),
    }


def _economics(p: Dict[str, float]) -> Dict[str, Any]:
    """Compute unit and monthly economics from a parameter dictionary."""
    price = float(p["price"])
    daily = max(float(p["daily_orders"]), 0.0)
    monthly_orders = daily * DAYS_PER_MONTH

    discount = _ingredient_discount_rate(monthly_orders)
    commission_cut = _commission_reduction(daily)

    effective_ingredient = float(p["ingredient_ratio"]) * (1.0 - discount)
    effective_commission = max(float(p["commission_rate"]) - commission_cut, 0.0)
    packaging = float(p["packaging_ratio"])
    platform_fee = float(p["platform_fee_rate"])

    variable_ratio = effective_ingredient + packaging + effective_commission + platform_fee
    unit_variable_cost = price * variable_ratio
    unit_contribution = price - unit_variable_cost
    contribution_ratio = unit_contribution / price if price > 0 else 0.0

    monthly_revenue = monthly_orders * price
    food_cost = monthly_revenue * (effective_ingredient + packaging)
    gross_profit = monthly_revenue - food_cost
    gross_margin = gross_profit / monthly_revenue if monthly_revenue > 0 else 0.0

    monthly_variable = monthly_orders * unit_variable_cost
    investment = float(p["investment"])
    depreciation = investment / (DEPRECIATION_YEARS * 12)
    fixed_breakdown = {
        "rent": float(p["rent"]),
        "labor": float(p["labor"]),
        "marketing": float(p["marketing"]),
        "depreciation": depreciation,
    }
    monthly_fixed = sum(fixed_breakdown.values())

    net_profit = monthly_revenue - monthly_variable - monthly_fixed

    if unit_contribution > 0:
        break_even_daily = monthly_fixed / (unit_contribution * DAYS_PER_MONTH)
    else:
        break_even_daily = PAYBACK_NEVER

    if investment <= 0:
        payback = 0.0
    elif net_profit > 0:
        payback = investment / net_profit
    else:
        payback = PAYBACK_NEVER

    return {
        "price": price,
        "daily_orders": daily,
        "monthly_orders": monthly_orders,
        "ingredient_discount_rate": discount,
        "commission_reduction": commission_cut,
        "effective_ingredient_ratio": effective_ingredient,
        "effective_commission_rate": effective_commission,
        "variable_ratio": variable_ratio,
        "unit_variable_cost": unit_variable_cost,
        "unit_contribution": unit_contribution,
        "contribution_margin_ratio": contribution_ratio,
        "monthly_revenue": monthly_revenue,
        "monthly_variable_costs": monthly_variable,
        "monthly_fixed_costs": monthly_fixed,
        "fixed_cost_breakdown": fixed_breakdown,
        "gross_profit": gross_profit,
        "gross_profit_margin": gross_margin,
        "net_profit": net_profit,
        "break_even_daily_orders": break_even_daily,
        "payback_period_months": payback,
    }


def compute_economics(project: Project, daily_orders: float, price: float) -> Dict[str, Any]:
    """Public helper: unit and monthly economics for a given volume and realized price."""
    return _economics(_base_params(project, daily_orders, price))


def _category_contributions(project: Project, econ: Dict[str, Any]) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    for name, proportion in project.categories.items():
        lowered = name.lower()
        index = 1.0
        for keyword, value in CATEGORY_PRICE_INDEX.items():
            if keyword in lowered:
                index = value
                break
        unit_price = econ["price"] * index
        contribution = unit_price * (1.0 - econ["variable_ratio"])
        results.append(
            {
                "category": name,
                "proportion": float(proportion),
                "price_index": index,
                "unit_price": unit_price,
                "unit_contribution": contribution,
            }
        )
    return results


def analyze_costs_and_profits(project: Project, prediction_results: Dict[str, Any]) -> Dict[str, Any]:
    """Analyze cost structure and profitability for the predicted order volume.

    Returned keys (all numeric, never None):
      predicted_daily_orders, avg_item_price (realized unit price after subsidy),
      gross_profit_margin (fraction), net_profit (monthly), payback_period_months
      (inf when the store never pays back). Additional economics keys are included.
    """
    daily = float(prediction_results["predicted_daily_orders"])
    price = float(prediction_results.get("adjusted_unit_price", project.avg_item_price))

    econ = compute_economics(project, daily, price)
    result: Dict[str, Any] = dict(econ)
    result["predicted_daily_orders"] = daily
    result["avg_item_price"] = price
    result["list_unit_price"] = float(project.avg_item_price)
    result["category_contributions"] = _category_contributions(project, econ)
    result["cost_structure"] = {
        "fixed": dict(econ["fixed_cost_breakdown"]),
        "variable_ratios": {
            "ingredient": econ["effective_ingredient_ratio"],
            "packaging": float(project.packaging_cost_ratio),
            "commission": econ["effective_commission_rate"],
            "platform_fee": float(project.platform_fee_rate),
        },
    }
    return result


def perform_sensitivity_analysis(project: Project, analysis_results: Dict[str, Any]) -> Dict[str, Any]:
    """Rank factors by profit sensitivity and generate improvement suggestions.

    Returns:
      "sensitivity_analysis": list of (factor name, score) sorted by score descending.
      "suggestions": list of improvement suggestion strings (count depends on findings).
    """
    daily = float(analysis_results["predicted_daily_orders"])
    price = float(analysis_results.get("avg_item_price", project.avg_item_price))
    base = _base_params(project, daily, price)
    base_econ = _economics(base)
    base_net = base_econ["net_profit"]
    denominator = max(abs(base_net), 1.0)

    scores: List[Tuple[str, float]] = []
    for label, key in SENSITIVITY_FACTORS:
        up = dict(base)
        down = dict(base)
        up[key] = base[key] * (1.0 + SENSITIVITY_DELTA)
        down[key] = base[key] * (1.0 - SENSITIVITY_DELTA)
        net_up = _economics(up)["net_profit"]
        net_down = _economics(down)["net_profit"]
        swing = abs(net_up - net_down)
        scores.append((label, round(swing / denominator, 6)))
    scores.sort(key=lambda item: item[1], reverse=True)

    suggestions = _build_suggestions(base, base_econ, scores)
    return {"suggestions": suggestions, "sensitivity_analysis": scores}


def _add_if_over(
    candidates: List[Tuple[float, str]],
    value: float,
    benchmark: float,
    area: str,
    text: str,
) -> None:
    if benchmark > 0 and value > benchmark:
        candidates.append((value / benchmark - 1.0, f"{area}: {text}"))


def _build_suggestions(
    base: Dict[str, float],
    econ: Dict[str, Any],
    scores: List[Tuple[str, float]],
) -> List[str]:
    candidates: List[Tuple[float, str]] = []
    revenue = econ["monthly_revenue"]
    daily = base["daily_orders"]

    if revenue > 0:
        food_ratio = econ["effective_ingredient_ratio"] + base["packaging_ratio"]
        _add_if_over(
            candidates,
            food_ratio,
            BENCHMARKS["food_cost_ratio"],
            "Food cost control",
            f"ingredient and packaging costs are {food_ratio:.1%} of revenue "
            f"(benchmark {BENCHMARKS['food_cost_ratio']:.0%}). Tighten portioning, "
            "renegotiate supplier prices and reduce waste.",
        )
        _add_if_over(
            candidates,
            base["labor"] / revenue,
            BENCHMARKS["labor_ratio"],
            "Labor efficiency",
            f"labor cost is {base['labor'] / revenue:.1%} of revenue "
            f"(benchmark {BENCHMARKS['labor_ratio']:.0%}). Optimize shift scheduling and "
            "core staffing levels.",
        )
        _add_if_over(
            candidates,
            base["rent"] / revenue,
            BENCHMARKS["rent_ratio"],
            "Rent burden",
            f"rent is {base['rent'] / revenue:.1%} of revenue "
            f"(benchmark {BENCHMARKS['rent_ratio']:.0%}). Negotiate lease terms or review "
            "site selection.",
        )
        _add_if_over(
            candidates,
            base["marketing"] / revenue,
            BENCHMARKS["marketing_ratio"],
            "Promotion efficiency",
            f"marketing spend is {base['marketing'] / revenue:.1%} of revenue "
            f"(benchmark {BENCHMARKS['marketing_ratio']:.0%}). Focus promotions on "
            "high-margin categories and measure returns.",
        )

    if econ["net_profit"] < 0:
        candidates.append(
            (10.0, "Profitability: monthly net profit is negative. Raise order volume, "
             "conversion or unit price, or cut fixed costs before opening.")
        )

    payback = econ["payback_period_months"]
    if math.isinf(payback):
        candidates.append(
            (5.0, "Investment recovery: the store does not pay back under current assumptions. "
             "Reduce initial investment or improve monthly net profit.")
        )
    elif payback > BENCHMARKS["payback_months"]:
        candidates.append(
            (payback / BENCHMARKS["payback_months"] - 1.0,
             f"Investment recovery: payback of {payback:.1f} months exceeds the "
             f"{BENCHMARKS['payback_months']:.0f}-month target. Reduce initial investment "
             "or raise profitability.")
        )

    be = econ["break_even_daily_orders"]
    if daily > 0 and (math.isinf(be) or be > daily * BENCHMARKS["break_even_utilization"]):
        if math.isinf(be):
            excess = 5.0
            detail = "unit contribution is not positive, so no break-even volume exists"
        else:
            excess = be / (daily * BENCHMARKS["break_even_utilization"]) - 1.0
            detail = (f"break-even requires {be:.0f} orders per day, "
                      f"{be / daily:.0%} of the forecast volume")
        candidates.append(
            (excess, f"Volume and conversion: {detail}. Improve exposure, in-store "
             "conversion or the category mix to lift order volume.")
        )

    if scores:
        top_factor, top_score = scores[0]
        candidates.append(
            (0.1, f"Key sensitivity: {top_factor} has the largest impact on net profit "
             f"(score {top_score:.3f}). Monitor and manage it closely.")
        )

    candidates.sort(key=lambda item: item[0], reverse=True)
    suggestions = [text for _, text in candidates[:MAX_SUGGESTIONS]]
    if not suggestions:
        suggestions = ["Maintain current operations: all key metrics are within benchmarks."]
    return suggestions
