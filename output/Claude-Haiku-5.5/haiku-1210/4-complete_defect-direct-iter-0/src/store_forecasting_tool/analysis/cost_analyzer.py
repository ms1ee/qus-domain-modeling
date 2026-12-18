"""Cost structure, contribution margin, break-even, KPI and sensitivity analysis."""
from __future__ import annotations

import math
from typing import Dict, List, Tuple

from ..core.project_models import Project
from ..core.validators import BENCHMARKS
from .scenario import get_scenario

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36

# (minimum daily orders, discount on ingredient cost ratio)
INGREDIENT_BULK_TIERS: Tuple[Tuple[float, float], ...] = ((0.0, 0.0), (300.0, 0.03), (600.0, 0.06))
# (minimum daily orders, reduction of platform fee rate in ratio points)
DELIVERY_SUBSIDY_TIERS: Tuple[Tuple[float, float], ...] = ((0.0, 0.0), (150.0, 0.005), (300.0, 0.01))

CATEGORY_PRICE_INDEX: Dict[str, float] = {
    "main_meal": 1.0,
    "meal": 1.0,
    "combo": 1.4,
    "set_meal": 1.4,
    "beverage": 0.5,
    "drink": 0.5,
    "snack": 0.6,
    "side_dish": 0.6,
    "dessert": 0.7,
}

SENSITIVITY_FACTORS: Tuple[str, ...] = (
    "predicted_daily_orders",
    "avg_item_price",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
)
SENSITIVITY_SHOCK = 0.10


def _normalize_key(text: str) -> str:
    return str(text).strip().lower().replace(" ", "_").replace("-", "_")


def _tier_lookup(tiers: Tuple[Tuple[float, float], ...], value: float) -> float:
    result = tiers[0][1]
    for threshold, rate in tiers:
        if value >= threshold:
            result = rate
    return result


def monthly_revenue(project: Project, daily_orders: float) -> float:
    """Merchant revenue per month at list price (platform subsidy is platform-funded)."""
    return float(daily_orders) * DAYS_PER_MONTH * project.avg_item_price


def fixed_cost_breakdown(project: Project) -> Dict[str, float]:
    """Monthly fixed costs including equipment depreciation."""
    depreciation = project.initial_investment / DEPRECIATION_MONTHS
    rent = project.monthly_rent
    labor = project.monthly_labor_cost
    marketing = project.monthly_marketing_cost
    return {
        "rent": rent,
        "core_labor": labor,
        "promotion": marketing,
        "equipment_depreciation": depreciation,
        "total": rent + labor + marketing + depreciation,
    }


def variable_cost_breakdown(project: Project, daily_orders: float) -> Dict[str, float]:
    """Variable cost ratios (share of revenue) after tiered discounts/subsidies."""
    ingredient_discount = _tier_lookup(INGREDIENT_BULK_TIERS, daily_orders)
    platform_relief = _tier_lookup(DELIVERY_SUBSIDY_TIERS, daily_orders)
    ingredient = project.ingredient_cost_ratio * (1.0 - ingredient_discount)
    packaging = project.packaging_cost_ratio
    commission = project.commission_rate
    platform = max(0.0, project.platform_fee_rate - platform_relief)
    return {
        "ingredient": ingredient,
        "packaging": packaging,
        "commission": commission,
        "platform_fee": platform,
        "total": ingredient + packaging + commission + platform,
        "ingredient_discount": ingredient_discount,
        "platform_fee_relief": platform_relief,
    }


def monthly_variable_cost(project: Project, daily_orders: float) -> float:
    return monthly_revenue(project, daily_orders) * variable_cost_breakdown(project, daily_orders)["total"]


def monthly_fixed_cost(project: Project) -> float:
    return fixed_cost_breakdown(project)["total"]


def monthly_net_profit(project: Project, daily_orders: float) -> float:
    revenue = monthly_revenue(project, daily_orders)
    variable = revenue * variable_cost_breakdown(project, daily_orders)["total"]
    return revenue - variable - monthly_fixed_cost(project)


def gross_profit_margin(project: Project, daily_orders: float) -> float:
    """Gross margin: revenue less food and packaging cost, as a share of revenue."""
    breakdown = variable_cost_breakdown(project, daily_orders)
    return 1.0 - breakdown["ingredient"] - breakdown["packaging"]


def contribution_per_order(project: Project, daily_orders: float) -> float:
    """Unit contribution per order after variable costs."""
    total_ratio = variable_cost_breakdown(project, daily_orders)["total"]
    return project.avg_item_price * (1.0 - total_ratio)


def payback_period_months(project: Project, monthly_net: float) -> float:
    """Months to recover the initial investment (math.inf if never)."""
    investment = float(project.initial_investment)
    if investment <= 0:
        return 0.0
    if monthly_net <= 0:
        return math.inf
    return investment / monthly_net


def break_even_daily_orders(project: Project, hint: float = 1.0) -> float:
    """Daily orders at which monthly net profit is zero (math.inf if unreachable)."""
    if monthly_fixed_cost(project) <= 0:
        return 0.0

    def net(orders: float) -> float:
        return monthly_net_profit(project, orders)

    high = max(1.0, float(hint))
    for _ in range(60):
        if net(high) >= 0:
            break
        high *= 2.0
    else:
        return math.inf

    low = 0.0
    for _ in range(100):
        mid = (low + high) / 2.0
        if net(mid) >= 0:
            high = mid
        else:
            low = mid
    return high


def category_contributions(project: Project, daily_orders: float) -> Dict[str, Dict[str, float]]:
    """Unit contribution and monthly contribution for each menu category."""
    total = sum(max(0.0, r) for r in project.categories.values())
    if total <= 0:
        return {}
    shares = {name: max(0.0, ratio) / total for name, ratio in project.categories.items()}
    indices = {name: CATEGORY_PRICE_INDEX.get(_normalize_key(name), 1.0) for name in shares}
    weighted_index = sum(shares[name] * indices[name] for name in shares)
    ratio_total = variable_cost_breakdown(project, daily_orders)["total"]

    result: Dict[str, Dict[str, float]] = {}
    for name, share in shares.items():
        price = project.avg_item_price * indices[name] / weighted_index if weighted_index > 0 else project.avg_item_price
        unit_contribution = price * (1.0 - ratio_total)
        orders = daily_orders * share
        result[name] = {
            "share": share,
            "estimated_price": price,
            "unit_contribution": unit_contribution,
            "monthly_contribution": orders * DAYS_PER_MONTH * unit_contribution,
        }
    return result


def analyze_costs_and_profits(project, prediction_results) -> dict:
    """Compute KPIs, cost structure, break-even and payback for a project."""
    daily_orders = float(prediction_results["predicted_daily_orders"])
    scenario = get_scenario()

    variable = variable_cost_breakdown(project, daily_orders)
    fixed = fixed_cost_breakdown(project)
    revenue = monthly_revenue(project, daily_orders)
    variable_total = revenue * variable["total"]
    net = revenue - variable_total - fixed["total"]
    payback = payback_period_months(project, net)
    break_even = break_even_daily_orders(project, daily_orders)

    if daily_orders > 0 and math.isfinite(break_even):
        safety_margin = (daily_orders - break_even) / daily_orders
    else:
        safety_margin = -1.0

    contribution_ratio = 1.0 - variable["total"]
    customer_price = project.avg_item_price * (1.0 - scenario.subsidy_rate)

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": customer_price,
        "list_item_price": project.avg_item_price,
        "gross_profit_margin": gross_profit_margin(project, daily_orders),
        "contribution_margin_ratio": contribution_ratio,
        "unit_contribution": contribution_per_order(project, daily_orders),
        "monthly_revenue": revenue,
        "monthly_variable_costs": variable_total,
        "monthly_fixed_costs": fixed["total"],
        "variable_cost_breakdown": variable,
        "fixed_cost_breakdown": fixed,
        "net_profit": net,
        "annual_net_profit": net * 12.0,
        "payback_period_months": payback,
        "break_even_daily_orders": break_even,
        "safety_margin": safety_margin,
        "category_contribution": category_contributions(project, daily_orders),
    }


def perform_sensitivity_analysis(project, analysis_results) -> dict:
    """Rank factors by impact on monthly net profit and generate suggestions.

    Each factor is raised by 10%; ``sensitivity_analysis`` holds (factor, change)
    pairs where change is the fractional change in monthly net profit, sorted by
    absolute impact (largest first).
    """
    base_orders = float(analysis_results["predicted_daily_orders"])
    base_net = monthly_net_profit(project, base_orders)
    denominator = max(abs(base_net), 1.0)

    ranking: List[Tuple[str, float]] = []
    for factor in SENSITIVITY_FACTORS:
        if factor == "predicted_daily_orders":
            shocked_net = monthly_net_profit(project, base_orders * (1.0 + SENSITIVITY_SHOCK))
        else:
            current = float(getattr(project, factor))
            shocked_project = project.copy_with(**{factor: current * (1.0 + SENSITIVITY_SHOCK)})
            shocked_net = monthly_net_profit(shocked_project, base_orders)
        change = (shocked_net - base_net) / denominator
        ranking.append((factor, round(change, 6)))
    ranking.sort(key=lambda item: abs(item[1]), reverse=True)

    suggestions: List[str] = []
    revenue = monthly_revenue(project, base_orders)
    payback = payback_period_months(project, base_net)

    if base_net < 0:
        suggestions.append(
            "Monthly net profit is negative: raise daily order volume or reduce fixed costs "
            "(rent, core labor, promotion)."
        )
    if not math.isfinite(payback):
        suggestions.append("The initial investment is not recovered under current assumptions.")
    elif payback > DEPRECIATION_MONTHS:
        suggestions.append(
            f"Payback period is {payback:.1f} months, longer than the {DEPRECIATION_MONTHS}-month "
            "depreciation horizon; consider reducing the initial investment."
        )

    for key in ("ingredient_cost_ratio", "packaging_cost_ratio", "commission_rate",
                "platform_fee_rate", "conversion_rate"):
        low, high, _ = BENCHMARKS[key]
        value = float(getattr(project, key))
        if value > high:
            suggestions.append(
                f"{key} ({value:.1%}) is above the industry benchmark ({high:.0%}); negotiate or optimise."
            )
        elif value < low and key != "platform_fee_rate":
            suggestions.append(
                f"{key} ({value:.1%}) is below the typical range ({low:.0%}); verify the input data."
            )

    if revenue > 0:
        rent_share = project.monthly_rent / revenue
        labor_share = project.monthly_labor_cost / revenue
        if rent_share > 0.12:
            suggestions.append(f"Rent is {rent_share:.1%} of revenue; keep it below roughly 12%.")
        if labor_share > 0.30:
            suggestions.append(f"Core labor is {labor_share:.1%} of revenue; review staffing levels.")

    if analysis_results.get("gross_profit_margin", 1.0) < 0.5:
        suggestions.append("Gross profit margin is below 50%; review menu pricing and ingredient costs.")

    break_even = break_even_daily_orders(project, base_orders)
    if math.isfinite(break_even) and base_orders < break_even:
        suggestions.append(
            f"Predicted orders ({base_orders:.1f}/day) are below break-even ({break_even:.1f}/day)."
        )

    if ranking:
        top_factor = ranking[0][0]
        suggestions.append(
            f"Net profit is most sensitive to '{top_factor}'; prioritise managing this driver."
        )

    if get_scenario().subsidy_rate > 0.10:
        suggestions.append("Platform subsidy above 10% may erode margin; monitor subsidy cost.")

    if not suggestions:
        suggestions.append("Store economics are within benchmarks; maintain current operating plan.")

    return {"suggestions": suggestions, "sensitivity_analysis": ranking}
