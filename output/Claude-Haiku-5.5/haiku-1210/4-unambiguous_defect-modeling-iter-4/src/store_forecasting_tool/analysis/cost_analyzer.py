"""Cost structure, contribution margin, break-even and sensitivity analysis."""

import math
from typing import Any, Dict, List, Tuple

from ..core.project_models import Project
from ..core.tiered_costs import effective_ingredient_ratio, effective_platform_fee_rate
from .prediction_engine import DEFAULT_SUBSIDY_RATE

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
MAX_PAYBACK_MONTHS = 999.0
SENSITIVITY_SHOCK = 0.10
BREAK_EVEN_STEPS = 12
MIN_KEY_AREAS = 2
MAX_KEY_AREAS = 5
TARGET_GROSS_MARGIN = 0.55
TARGET_LABOR_RATIO = 0.30
TARGET_RENT_RATIO = 0.12
TARGET_MARKETING_RATIO = 0.05
TARGET_PAYBACK_MONTHS = 24.0
HIGH_PLATFORM_RATE = 0.15

SENSITIVITY_LABELS: Dict[str, str] = {
    "daily_orders": "Daily order volume",
    "avg_item_price": "Average item price",
    "ingredient_cost_ratio": "Ingredient cost ratio",
    "packaging_cost_ratio": "Packaging cost ratio",
    "monthly_rent": "Monthly rent",
    "monthly_labor_cost": "Monthly labor cost",
    "monthly_marketing_cost": "Monthly marketing cost",
    "commission_rate": "Commission rate",
    "platform_fee_rate": "Platform fee rate",
    "initial_investment": "Initial investment",
}

CATEGORY_COST_INTENSITY: Dict[str, float] = {
    "seafood": 1.35, "beef": 1.35, "meat": 1.25, "pork": 1.20, "chicken": 1.10,
    "staple": 0.80, "rice": 0.80, "noodle": 0.80, "dessert": 0.80,
    "vegetable": 0.85, "veg": 0.85,
    "drink": 0.60, "beverage": 0.60,
}


def category_cost_intensity(category_name: str) -> float:
    text = str(category_name).lower()
    for keyword, intensity in CATEGORY_COST_INTENSITY.items():
        if keyword in text:
            return intensity
    return 1.0


def build_financial_params(project: Project, prediction_results: Dict[str, Any]) -> Dict[str, float]:
    """Collect the financial inputs used by every analysis in this module."""
    list_price = float(project.avg_item_price)
    daily = float(prediction_results["predicted_daily_orders"])
    customer_price = float(prediction_results.get(
        "subsidized_unit_price", list_price * (1.0 - DEFAULT_SUBSIDY_RATE)))
    price_ratio = customer_price / list_price if list_price > 0 else 1.0
    return {
        "daily_orders": daily,
        "avg_item_price": list_price,
        "price_ratio": price_ratio,
        "ingredient_cost_ratio": float(project.ingredient_cost_ratio),
        "packaging_cost_ratio": float(project.packaging_cost_ratio),
        "commission_rate": float(project.commission_rate),
        "platform_fee_rate": float(project.platform_fee_rate),
        "monthly_rent": float(project.monthly_rent),
        "monthly_labor_cost": float(project.monthly_labor_cost),
        "monthly_marketing_cost": float(project.monthly_marketing_cost),
        "initial_investment": float(project.initial_investment),
    }


def _payback_months(initial_investment: float, net_profit_month: float) -> float:
    if initial_investment <= 0:
        return 0.0
    if net_profit_month <= 0:
        return MAX_PAYBACK_MONTHS
    return min(initial_investment / net_profit_month, MAX_PAYBACK_MONTHS)


def calculate_financials(params: Dict[str, float], ingredient_intensity: float = 1.0) -> Dict[str, float]:
    """Compute unit economics and monthly profit for the given parameters."""
    daily = max(float(params["daily_orders"]), 0.0)
    list_price = float(params["avg_item_price"])
    actual_price = list_price * float(params.get("price_ratio", 1.0))

    ingredient_ratio = effective_ingredient_ratio(
        float(params["ingredient_cost_ratio"]) * ingredient_intensity, daily)
    platform_rate = effective_platform_fee_rate(float(params["platform_fee_rate"]), daily)

    ingredient_unit = ingredient_ratio * list_price
    packaging_unit = float(params["packaging_cost_ratio"]) * list_price
    commission_unit = float(params["commission_rate"]) * actual_price
    platform_unit = platform_rate * actual_price
    variable_unit = ingredient_unit + packaging_unit + commission_unit + platform_unit
    unit_contribution = actual_price - variable_unit

    orders_month = daily * DAYS_PER_MONTH
    revenue_month = actual_price * orders_month
    cogs_month = (ingredient_unit + packaging_unit) * orders_month
    variable_cost_month = variable_unit * orders_month

    rent = float(params["monthly_rent"])
    labor = float(params["monthly_labor_cost"])
    marketing = float(params["monthly_marketing_cost"])
    initial = float(params["initial_investment"])
    depreciation = initial / DEPRECIATION_MONTHS
    fixed_cost_month = rent + labor + marketing + depreciation

    net_profit_month = revenue_month - variable_cost_month - fixed_cost_month
    gross_margin = (revenue_month - cogs_month) / revenue_month if revenue_month > 0 else 0.0
    cm_ratio = unit_contribution / actual_price if actual_price > 0 else 0.0

    return {
        "daily_orders": daily,
        "list_price": list_price,
        "unit_price": actual_price,
        "ingredient_rate": ingredient_ratio,
        "platform_rate": platform_rate,
        "ingredient_unit": ingredient_unit,
        "packaging_unit": packaging_unit,
        "commission_unit": commission_unit,
        "platform_unit": platform_unit,
        "variable_unit": variable_unit,
        "unit_contribution": unit_contribution,
        "contribution_margin_ratio": cm_ratio,
        "revenue_month": revenue_month,
        "cogs_month": cogs_month,
        "variable_cost_month": variable_cost_month,
        "rent_month": rent,
        "labor_month": labor,
        "marketing_month": marketing,
        "depreciation_month": depreciation,
        "fixed_cost_month": fixed_cost_month,
        "net_profit_month": net_profit_month,
        "gross_profit_margin": gross_margin,
        "payback_period_months": _payback_months(initial, net_profit_month),
    }


def _prediction_from_analysis(analysis_results: Dict[str, Any]) -> Dict[str, float]:
    return {
        "predicted_daily_orders": float(analysis_results["predicted_daily_orders"]),
        "subsidized_unit_price": float(analysis_results["avg_item_price"]),
    }


def analyze_costs_and_profits(project: Project, prediction_results: Dict[str, Any]) -> Dict[str, Any]:
    """Summarize key profitability indicators.

    Returns predicted_daily_orders, avg_item_price (customer unit price after subsidy),
    gross_profit_margin (ratio), net_profit (CNY per month) and payback_period_months.
    Payback is never None: 999.0 means the investment is not recovered.
    """
    params = build_financial_params(project, prediction_results)
    fin = calculate_financials(params)
    return {
        "predicted_daily_orders": float(params["daily_orders"]),
        "avg_item_price": float(fin["unit_price"]),
        "gross_profit_margin": float(fin["gross_profit_margin"]),
        "net_profit": float(fin["net_profit_month"]),
        "payback_period_months": float(fin["payback_period_months"]),
    }


def contribution_margin_by_category(project: Project, prediction_results: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Unit contribution per category, assuming each category sells at the store's average price
    and carries a category-specific ingredient cost intensity."""
    params = build_financial_params(project, prediction_results)
    rows: List[Dict[str, Any]] = []
    categories = dict(project.categories) or {"All items": 1.0}
    for name, share in categories.items():
        intensity = category_cost_intensity(name)
        fin = calculate_financials(params, ingredient_intensity=intensity)
        rows.append({
            "category": name,
            "share": float(share),
            "cost_intensity": intensity,
            "unit_price": fin["unit_price"],
            "variable_unit": fin["variable_unit"],
            "unit_contribution": fin["unit_contribution"],
            "contribution_margin_ratio": fin["contribution_margin_ratio"],
            "weighted_contribution": float(share) * fin["unit_contribution"],
        })
    return rows


def break_even_volume(project: Project, prediction_results: Dict[str, Any]) -> float:
    """Daily orders needed to cover fixed costs (math.inf if unit contribution is not positive)."""
    params = build_financial_params(project, prediction_results)
    fin = calculate_financials(params)
    unit = fin["unit_contribution"]
    fixed = fin["fixed_cost_month"]
    if fixed <= 0:
        return 0.0
    if unit <= 0:
        return math.inf
    return fixed / (unit * DAYS_PER_MONTH)


def compute_break_even_scenarios(project: Project, prediction_results: Dict[str, Any],
                                 steps: int = BREAK_EVEN_STEPS) -> List[Dict[str, float]]:
    """Monthly revenue and cost for a range of daily order volumes."""
    params = build_financial_params(project, prediction_results)
    break_even = break_even_volume(project, prediction_results)
    upper = max(params["daily_orders"] * 2.0, 50.0)
    if math.isfinite(break_even):
        upper = max(upper, break_even * 1.5)
    scenarios: List[Dict[str, float]] = []
    for i in range(steps + 1):
        volume = upper * i / steps
        fin = calculate_financials(dict(params, daily_orders=volume))
        scenarios.append({
            "order_volume": volume,
            "total_cost": fin["variable_cost_month"] + fin["fixed_cost_month"],
            "total_revenue": fin["revenue_month"],
            "net_profit": fin["net_profit_month"],
        })
    return scenarios


def _key_area_suggestions(impacts: List[Tuple[str, float, float, float]], base_np: float) -> List[str]:
    threshold = max(abs(base_np) * 0.02, 1.0)
    significant = sum(1 for item in impacts if item[1] > threshold)
    count = min(max(significant, MIN_KEY_AREAS), MAX_KEY_AREAS)
    suggestions: List[str] = []
    for rank, (key, swing, np_low, np_high) in enumerate(impacts[:count], start=1):
        label = SENSITIVITY_LABELS[key]
        gain = max(np_low, np_high) - base_np
        if gain > 0:
            move = f"raising {label.lower()} by {SENSITIVITY_SHOCK:.0%}" if np_high >= np_low \
                else f"lowering {label.lower()} by {SENSITIVITY_SHOCK:.0%}"
            suggestions.append(
                f"Priority {rank}: {label} is a key area (swing {swing:,.0f} CNY/month). "
                f"Consider {move}; this would lift monthly net profit by about {gain:,.0f} CNY.")
        else:
            suggestions.append(
                f"Priority {rank}: {label} is a key area (swing {swing:,.0f} CNY/month). "
                f"Protect it from adverse changes; a {SENSITIVITY_SHOCK:.0%} adverse move costs about "
                f"{swing / 2:,.0f} CNY/month.")
    return suggestions


def _rule_based_suggestions(base: Dict[str, float]) -> List[str]:
    items: List[str] = []
    revenue = base["revenue_month"]
    net = base["net_profit_month"]
    daily = base["daily_orders"]
    if net < 0:
        items.append(
            f"Monthly net profit is {net:,.0f} CNY, so the store does not cover its costs at the "
            "forecast volume. Review pricing, traffic and fixed costs before committing capital.")
    gross = base["gross_profit_margin"]
    if gross < TARGET_GROSS_MARGIN:
        items.append(
            f"Gross profit margin {gross:.1%} is below the {TARGET_GROSS_MARGIN:.0%} target; "
            "renegotiate ingredient purchasing or tighten portioning.")
    if revenue > 0:
        labor_ratio = base["labor_month"] / revenue
        if labor_ratio > TARGET_LABOR_RATIO:
            items.append(
                f"Labor cost is {labor_ratio:.1%} of revenue (target below {TARGET_LABOR_RATIO:.0%}); "
                "adjust shift scheduling to match peak-hour demand.")
        rent_ratio = base["rent_month"] / revenue
        if rent_ratio > TARGET_RENT_RATIO:
            items.append(
                f"Rent is {rent_ratio:.1%} of revenue (target below {TARGET_RENT_RATIO:.0%}); "
                "consider a lease renegotiation or a smaller footprint.")
        marketing_ratio = base["marketing_month"] / revenue
        if marketing_ratio > TARGET_MARKETING_RATIO:
            items.append(
                f"Marketing spend is {marketing_ratio:.1%} of revenue; shift spend toward "
                "measurable conversion campaigns.")
    if base["platform_rate"] > HIGH_PLATFORM_RATE:
        items.append(
            f"Effective platform fee rate is {base['platform_rate']:.1%}; grow direct-order "
            "channels to reduce delivery platform dependence.")
    if net > 0 and base["payback_period_months"] > TARGET_PAYBACK_MONTHS:
        items.append(
            f"Payback period of {base['payback_period_months']:.1f} months exceeds the "
            f"{TARGET_PAYBACK_MONTHS:.0f}-month target; reduce the initial investment or raise volume.")
    be = base.get("break_even_daily", math.inf)
    if math.isfinite(be) and be > 0 and daily < be * 1.2:
        items.append(
            f"Safety margin over break-even is thin: forecast {daily:.1f} orders/day versus "
            f"break-even {be:.1f} orders/day.")
    return items


def perform_sensitivity_analysis(project: Project, analysis_results: Dict[str, Any]) -> Dict[str, Any]:
    """Rank drivers by the swing in monthly net profit for a +/-10% change, and build suggestions.

    Returns {"suggestions": [str, ...], "sensitivity_analysis": [(factor name, swing), ...]}
    sorted from most to least sensitive.
    """
    prediction = _prediction_from_analysis(analysis_results)
    params = build_financial_params(project, prediction)
    base = calculate_financials(params)
    base["break_even_daily"] = break_even_volume(project, prediction)
    base_np = base["net_profit_month"]

    impacts: List[Tuple[str, float, float, float]] = []
    for key in SENSITIVITY_LABELS:
        low = dict(params)
        high = dict(params)
        low[key] = params[key] * (1.0 - SENSITIVITY_SHOCK)
        high[key] = params[key] * (1.0 + SENSITIVITY_SHOCK)
        np_low = calculate_financials(low)["net_profit_month"]
        np_high = calculate_financials(high)["net_profit_month"]
        impacts.append((key, abs(np_high - np_low), np_low, np_high))
    impacts.sort(key=lambda item: item[1], reverse=True)

    sensitivity = [(SENSITIVITY_LABELS[key], round(swing, 2)) for key, swing, _, _ in impacts]
    suggestions = _key_area_suggestions(impacts, base_np) + _rule_based_suggestions(base)
    return {"suggestions": suggestions, "sensitivity_analysis": sensitivity}
