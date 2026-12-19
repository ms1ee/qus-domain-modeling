"""Cost structure, profit, break-even, sensitivity and improvement analysis."""

from __future__ import annotations

import copy
import math
from typing import Dict, List, Tuple

from ..config import DAYS_PER_MONTH, DEPRECIATION_MONTHS
from ..core.validation import get_benchmark
from .prediction_engine import predict_daily_orders

NEVER_PAYBACK_MONTHS = 999.0
UNREACHABLE_BREAK_EVEN_ORDERS = 999999.0
# (monthly revenue threshold, discount rate applied to the ingredient cost ratio)
INGREDIENT_TIERS = ((0.0, 0.0), (150000.0, 0.03), (300000.0, 0.06))
# (monthly revenue threshold, discount rate applied to the platform fee rate)
PLATFORM_FEE_TIERS = ((0.0, 0.0), (100000.0, 0.10))
SCENARIO_POINTS = 20
MAX_SUGGESTIONS = 5
MATERIALITY_THRESHOLD = 0.02
SENSITIVITY_STEP = 0.10
SENSITIVITY_FACTORS: Tuple[Tuple[str, str], ...] = (
    ("Average item price", "avg_item_price"),
    ("Daily customer flow", "daily_customers"),
    ("In-store conversion rate", "conversion_rate"),
    ("Ingredient cost ratio", "ingredient_cost_ratio"),
    ("Packaging cost ratio", "packaging_cost_ratio"),
    ("Monthly rent", "monthly_rent"),
    ("Monthly labor cost", "monthly_labor_cost"),
    ("Monthly marketing cost", "monthly_marketing_cost"),
    ("Commission rate", "commission_rate"),
    ("Platform fee rate", "platform_fee_rate"),
    ("Initial investment", "initial_investment"),
    ("Platform subsidy rate", "subsidy_rate"),
    ("Category influence factor", "category_influence"),
)
PASS_THROUGH_KEYS = (
    "location_factor", "exposure_customers", "category_match",
    "in_store_conversion_rate", "order_conversion_rate", "category_influence",
    "subsidy_rate", "price_elasticity", "customer_unit_price",
    "conversion_stages", "volume_curves", "decomposition_method",
)


def tier_discount(tiers, revenue: float) -> float:
    """Discount of the highest tier whose threshold is reached."""
    discount = 0.0
    for threshold, rate in tiers:
        if revenue >= threshold:
            discount = rate
    return discount


def _cost_components(project, revenue: float) -> Dict[str, float]:
    """Monthly variable cost components for a given monthly revenue."""
    ingredient_discount = tier_discount(INGREDIENT_TIERS, revenue)
    platform_discount = tier_discount(PLATFORM_FEE_TIERS, revenue)
    ingredient = revenue * project.ingredient_cost_ratio * (1.0 - ingredient_discount)
    packaging = revenue * project.packaging_cost_ratio
    commission = revenue * project.commission_rate
    platform = revenue * project.platform_fee_rate * (1.0 - platform_discount)
    return {
        "ingredient": ingredient,
        "packaging": packaging,
        "commission": commission,
        "platform_fee": platform,
        "variable_total": ingredient + packaging + commission + platform,
        "ingredient_discount": ingredient_discount,
        "platform_discount": platform_discount,
    }


def _fixed_costs(project) -> Dict[str, float]:
    depreciation = project.initial_investment / DEPRECIATION_MONTHS
    return {
        "rent": project.monthly_rent,
        "labor": project.monthly_labor_cost,
        "marketing": project.monthly_marketing_cost,
        "depreciation": depreciation,
        "fixed_total": (project.monthly_rent + project.monthly_labor_cost
                        + project.monthly_marketing_cost + depreciation),
    }


def _payback_months(investment: float, monthly_net_profit: float,
                    depreciation: float) -> float:
    """Payback uses monthly cash flow (net profit plus non-cash depreciation)."""
    if investment <= 0:
        return 0.0
    cash_flow = monthly_net_profit + depreciation
    if cash_flow <= 0:
        return NEVER_PAYBACK_MONTHS
    return min(investment / cash_flow, NEVER_PAYBACK_MONTHS)


def _breakdown(project, prediction: dict) -> dict:
    daily = float(prediction["predicted_daily_orders"])
    unit = float(prediction["customer_unit_price"])
    revenue = daily * DAYS_PER_MONTH * unit
    comps = _cost_components(project, revenue)
    fixed = _fixed_costs(project)
    gross_profit = revenue - comps["ingredient"] - comps["packaging"]
    gross_margin = gross_profit / revenue if revenue > 0 else 0.0
    net_profit = revenue - comps["variable_total"] - fixed["fixed_total"]

    if revenue > 0:
        variable_ratio = comps["variable_total"] / revenue
    else:
        variable_ratio = (project.ingredient_cost_ratio + project.packaging_cost_ratio
                          + project.commission_rate + project.platform_fee_rate)
    contribution_per_order = unit * (1.0 - variable_ratio)
    if contribution_per_order > 0:
        # Assumes the variable cost ratio stays constant around break-even.
        break_even = fixed["fixed_total"] / (DAYS_PER_MONTH * contribution_per_order)
        break_even = min(break_even, UNREACHABLE_BREAK_EVEN_ORDERS)
    else:
        break_even = UNREACHABLE_BREAK_EVEN_ORDERS

    cost_items = [
        {"name": "Ingredients", "amount": round(comps["ingredient"], 2),
         "cost_behavior": "variable", "cost_type": "ingredient"},
        {"name": "Packaging", "amount": round(comps["packaging"], 2),
         "cost_behavior": "variable", "cost_type": "packaging"},
        {"name": "Delivery commission", "amount": round(comps["commission"], 2),
         "cost_behavior": "variable", "cost_type": "commission"},
        {"name": "Platform fee", "amount": round(comps["platform_fee"], 2),
         "cost_behavior": "variable", "cost_type": "platform_fee"},
        {"name": "Rent", "amount": round(fixed["rent"], 2),
         "cost_behavior": "fixed", "cost_type": "rent"},
        {"name": "Core personnel salaries", "amount": round(fixed["labor"], 2),
         "cost_behavior": "fixed", "cost_type": "labor"},
        {"name": "Promotional expenses", "amount": round(fixed["marketing"], 2),
         "cost_behavior": "fixed", "cost_type": "promotion"},
        {"name": "Equipment depreciation", "amount": round(fixed["depreciation"], 2),
         "cost_behavior": "fixed", "cost_type": "depreciation"},
    ]
    return {
        "revenue": revenue,
        "comps": comps,
        "fixed": fixed,
        "gross_profit": gross_profit,
        "gross_margin": gross_margin,
        "net_profit": net_profit,
        "variable_ratio": variable_ratio,
        "contribution_per_order": contribution_per_order,
        "break_even": break_even,
        "unit": unit,
        "daily": daily,
        "cost_items": cost_items,
    }


def _break_even_scenarios(project, breakdown: dict) -> List[dict]:
    unit = breakdown["unit"]
    fixed_total = breakdown["fixed"]["fixed_total"]
    predicted = breakdown["daily"]
    max_orders = max(predicted * 1.5, 1.0)
    if breakdown["break_even"] < UNREACHABLE_BREAK_EVEN_ORDERS:
        max_orders = max(max_orders, min(breakdown["break_even"] * 1.2,
                                         max(predicted * 4.0, 1.0)))
    scenarios = []
    for step in range(SCENARIO_POINTS + 1):
        orders = max_orders * step / SCENARIO_POINTS
        revenue = orders * DAYS_PER_MONTH * unit
        variable = _cost_components(project, revenue)["variable_total"]
        total_cost = variable + fixed_total
        scenarios.append({
            "daily_orders": round(orders, 2),
            "monthly_revenue": round(revenue, 2),
            "monthly_total_cost": round(total_cost, 2),
            "monthly_profit": round(revenue - total_cost, 2),
        })
    return scenarios


def analyze_costs_and_profits(project, prediction_results: dict) -> dict:
    """Cost structure, profitability, payback and break-even analysis.

    Returned keys include predicted_daily_orders, avg_item_price (the subsidised
    customer unit price), gross_profit_margin (fraction), net_profit (monthly),
    and payback_period_months (capped at NEVER_PAYBACK_MONTHS, never None).
    """
    b = _breakdown(project, prediction_results)
    payback = _payback_months(project.initial_investment, b["net_profit"],
                              b["fixed"]["depreciation"])
    result = {
        "predicted_daily_orders": b["daily"],
        "avg_item_price": b["unit"],
        "gross_profit_margin": b["gross_margin"],
        "net_profit": b["net_profit"],
        "payback_period_months": payback,
        "monthly_revenue": b["revenue"],
        "monthly_gross_profit": b["gross_profit"],
        "monthly_variable_costs": b["comps"]["variable_total"],
        "monthly_fixed_costs": b["fixed"]["fixed_total"],
        "cost_items": b["cost_items"],
        "contribution_per_order": b["contribution_per_order"],
        "contribution_margin_rate": (b["contribution_per_order"] / b["unit"]
                                     if b["unit"] > 0 else 0.0),
        "break_even_daily_orders": b["break_even"],
        "break_even_scenarios": _break_even_scenarios(project, b),
        "tier_discounts": {
            "ingredient": b["comps"]["ingredient_discount"],
            "platform_fee": b["comps"]["platform_discount"],
        },
        "category_contributions": {
            name: {
                "share": ratio,
                "unit_contribution": round(b["contribution_per_order"], 2),
                "weighted_contribution": round(ratio * b["contribution_per_order"], 2),
            }
            for name, ratio in project.categories.items()
        },
    }
    for key in PASS_THROUGH_KEYS:
        if key in prediction_results:
            result[key] = prediction_results[key]
    return result


def _suggestions(project, metrics: dict, sensitivity: List[Tuple[str, float]]) -> List[str]:
    candidates: List[Tuple[float, str]] = []
    revenue = metrics.get("monthly_revenue", 0.0)

    def add(gap: float, text: str) -> None:
        if gap > 0:
            candidates.append((gap, text))

    bm = get_benchmark("ingredient_cost_ratio")
    add(project.ingredient_cost_ratio - bm,
        f"Ingredient cost ratio is {project.ingredient_cost_ratio:.1%} against a benchmark of "
        f"{bm:.1%}: negotiate bulk purchasing and tighten portion control.")
    bm = get_benchmark("packaging_cost_ratio")
    add(project.packaging_cost_ratio - bm,
        f"Packaging cost ratio is {project.packaging_cost_ratio:.1%} against a benchmark of "
        f"{bm:.1%}: consolidate packaging suppliers and reduce single-use items.")
    if revenue > 0:
        labor_ratio = project.monthly_labor_cost / revenue
        bm = get_benchmark("labor_cost_ratio")
        add(labor_ratio - bm,
            f"Labor cost is {labor_ratio:.1%} of revenue against a benchmark of {bm:.1%}: "
            f"review shift scheduling and peak-hour staffing.")
        rent_ratio = project.monthly_rent / revenue
        bm = get_benchmark("rent_cost_ratio")
        add(rent_ratio - bm,
            f"Rent is {rent_ratio:.1%} of revenue against a benchmark of {bm:.1%}: "
            f"consider lease renegotiation or a smaller footprint.")
        marketing_ratio = project.monthly_marketing_cost / revenue
        bm = get_benchmark("marketing_cost_ratio")
        add(marketing_ratio - bm,
            f"Marketing spend is {marketing_ratio:.1%} of revenue against a benchmark of "
            f"{bm:.1%}: shift spend toward channels with measurable order returns.")
    gm = metrics.get("gross_profit_margin", 0.0)
    bm = get_benchmark("gross_profit_margin")
    add(bm - gm,
        f"Gross profit margin is {gm:.1%} against a benchmark of {bm:.1%}: "
        f"revisit menu pricing and product mix.")
    bm = get_benchmark("conversion_rate")
    add(bm - project.conversion_rate,
        f"In-store conversion is {project.conversion_rate:.1%} against a benchmark of "
        f"{bm:.1%}: improve store presentation, speed of service and promotions.")
    payback = metrics.get("payback_period_months", 0.0)
    bm = get_benchmark("payback_period_months")
    if payback > bm:
        add((payback - bm) / bm,
            f"Payback period is {payback:.1f} months against a target of {bm:.0f} months: "
            f"reduce initial investment or raise contribution per order.")
    if metrics.get("net_profit", 0.0) < 0:
        add(1.0, "The store is loss-making at the forecast volume: prioritise volume growth "
                 "and fixed-cost reduction before expansion.")
    if sensitivity:
        name, value = sensitivity[0]
        add(abs(value) / 100.0,
            f"Focus on {name}: a 10% change moves monthly net profit by {value:+.1f}%.")

    candidates.sort(key=lambda item: item[0], reverse=True)
    if not candidates:
        return ["All critical metrics are within industry benchmarks; maintain current "
                "operating discipline and monitor monthly."]
    material = [c for c in candidates if c[0] >= MATERIALITY_THRESHOLD]
    count = min(MAX_SUGGESTIONS, max(1, len(material)))
    return [text for _, text in candidates[:count]]


def perform_sensitivity_analysis(project, analysis_results: dict) -> dict:
    """Sensitivity ranking and improvement suggestions.

    sensitivity_analysis: list of (factor name, % change in monthly net profit for a
    +10% change in the factor), sorted by absolute impact, largest first.
    suggestions: list of improvement suggestions (strings).
    """
    base_metrics = analyze_costs_and_profits(project, predict_daily_orders(project))
    metrics = {**base_metrics, **analysis_results}
    base_net = base_metrics["net_profit"]

    impacts: List[Tuple[str, float]] = []
    for label, attr in SENSITIVITY_FACTORS:
        original = getattr(project, attr)
        if original == 0:
            impacts.append((label, 0.0))
            continue
        variant = copy.copy(project)
        setattr(variant, attr, original * (1.0 + SENSITIVITY_STEP))
        variant_net = analyze_costs_and_profits(
            variant, predict_daily_orders(variant))["net_profit"]
        if base_net != 0:
            change = (variant_net - base_net) / abs(base_net) * 100.0
        else:
            change = 0.0 if math.isclose(variant_net, base_net) else math.copysign(100.0, variant_net - base_net)
        impacts.append((label, round(change, 2)))
    impacts.sort(key=lambda item: abs(item[1]), reverse=True)

    return {
        "suggestions": _suggestions(project, metrics, impacts),
        "sensitivity_analysis": impacts,
    }
