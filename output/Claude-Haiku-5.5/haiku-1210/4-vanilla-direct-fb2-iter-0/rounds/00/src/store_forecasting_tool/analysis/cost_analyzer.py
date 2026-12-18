"""Cost structure, contribution margin, break-even, payback and sensitivity analysis."""
from __future__ import annotations

from typing import Any, Dict, List, Tuple

from ..core.project_models import BENCHMARKS, Project

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36  # equipment depreciated straight-line over 3 years
BULK_MONTHLY_ORDER_THRESHOLD = 3000  # tier: ingredient bulk purchase discount
BULK_INGREDIENT_DISCOUNT = 0.05       # relative reduction of ingredient ratio
DELIVERY_DAILY_ORDER_THRESHOLD = 150  # tier: delivery platform fee subsidy
DELIVERY_FEE_DISCOUNT = 0.10          # relative reduction of platform fee rate
SENSITIVITY_SHIFT = 0.10              # +/-10% perturbation for sensitivity ranking

CATEGORY_PRICE_INDEX: Dict[str, float] = {
    "drink": 0.6,
    "beverage": 0.6,
    "snack": 0.7,
    "side": 0.8,
    "dessert": 0.8,
    "meal": 1.2,
    "main": 1.2,
    "combo": 1.3,
    "set": 1.3,
}

SENSITIVITY_FACTORS: List[Tuple[str, str]] = [
    ("daily orders", "orders"),
    ("average item price", "price"),
    ("ingredient cost ratio", "ingredient"),
    ("packaging cost ratio", "packaging"),
    ("commission rate", "commission"),
    ("platform fee rate", "platform"),
    ("monthly rent", "rent"),
    ("monthly labor cost", "labor"),
    ("monthly marketing cost", "marketing"),
]


def _base_params(project: Project, source: Dict[str, Any]) -> Dict[str, float]:
    """Collect the economic drivers from the project and a prediction/analysis result."""
    orders = float(source.get("predicted_daily_orders", 0.0))
    price = float(
        source.get(
            "effective_avg_item_price",
            source.get("avg_item_price", project.avg_item_price),
        )
    )
    return {
        "orders": orders,
        "price": price,
        "ingredient": float(project.ingredient_cost_ratio),
        "packaging": float(project.packaging_cost_ratio),
        "commission": float(project.commission_rate),
        "platform": float(project.platform_fee_rate),
        "rent": float(project.monthly_rent),
        "labor": float(project.monthly_labor_cost),
        "marketing": float(project.monthly_marketing_cost),
        "investment": float(project.initial_investment),
    }


def _economics(p: Dict[str, float]) -> Dict[str, Any]:
    """Monthly economics for given drivers. Tiered cost rules are applied here."""
    orders = max(p["orders"], 0.0)
    price = max(p["price"], 0.0)
    monthly_orders = orders * DAYS_PER_MONTH

    ingredient = p["ingredient"]
    if monthly_orders >= BULK_MONTHLY_ORDER_THRESHOLD:
        ingredient *= 1.0 - BULK_INGREDIENT_DISCOUNT
    platform = p["platform"]
    if orders >= DELIVERY_DAILY_ORDER_THRESHOLD:
        platform *= 1.0 - DELIVERY_FEE_DISCOUNT

    packaging = p["packaging"]
    commission = p["commission"]
    variable_rate = ingredient + packaging + commission + platform

    revenue = monthly_orders * price
    ingredient_cost = revenue * ingredient
    packaging_cost = revenue * packaging
    commission_cost = revenue * commission
    platform_cost = revenue * platform
    variable_cost = ingredient_cost + packaging_cost + commission_cost + platform_cost

    depreciation = p["investment"] / DEPRECIATION_MONTHS
    rent = p["rent"]
    labor = p["labor"]
    marketing = p["marketing"]
    fixed_cost = rent + labor + marketing + depreciation

    gross_profit = revenue - ingredient_cost - packaging_cost
    gross_margin = gross_profit / revenue * 100.0 if revenue > 0 else 0.0
    net_profit = revenue - variable_cost - fixed_cost

    contribution_per_order = price * (1.0 - variable_rate)
    cash_flow = net_profit + depreciation
    investment = p["investment"]
    if investment <= 0:
        payback = 0.0
    elif cash_flow > 0:
        payback = investment / cash_flow
    else:
        payback = -1.0  # sentinel: never pays back under current assumptions

    if contribution_per_order > 0:
        break_even = fixed_cost / (contribution_per_order * DAYS_PER_MONTH)
    else:
        break_even = -1.0  # sentinel: break-even unreachable

    return {
        "monthly_revenue": revenue,
        "monthly_variable_costs": variable_cost,
        "monthly_fixed_costs": fixed_cost,
        "ingredient_cost": ingredient_cost,
        "packaging_cost": packaging_cost,
        "commission_cost": commission_cost,
        "platform_fee_cost": platform_cost,
        "rent": rent,
        "labor": labor,
        "marketing": marketing,
        "depreciation": depreciation,
        "gross_profit": gross_profit,
        "gross_profit_margin": gross_margin,
        "net_profit": net_profit,
        "variable_cost_ratio": variable_rate,
        "contribution_per_order": contribution_per_order,
        "monthly_contribution": revenue * (1.0 - variable_rate),
        "payback_period_months": payback,
        "break_even_daily_orders": break_even,
        "effective_ingredient_ratio": ingredient,
        "effective_platform_fee_rate": platform,
    }


def _category_price_index(name: str) -> float:
    lowered = name.lower()
    for keyword, index in CATEGORY_PRICE_INDEX.items():
        if keyword in lowered:
            return index
    return 1.0


def _category_unit_economics(
    categories: Dict[str, float], avg_price: float, variable_rate: float
) -> Dict[str, Dict[str, float]]:
    """Per-category unit price and unit contribution (price indices normalised to avg price)."""
    if not categories:
        return {}
    total_ratio = sum(max(float(v), 0.0) for v in categories.values()) or 1.0
    weighted = sum(
        max(float(r), 0.0) * _category_price_index(n) for n, r in categories.items()
    ) / total_ratio
    weighted = weighted or 1.0
    result: Dict[str, Dict[str, float]] = {}
    for cat_name, ratio in categories.items():
        unit_price = avg_price * _category_price_index(cat_name) / weighted
        result[cat_name] = {
            "ratio": float(ratio),
            "unit_price": round(unit_price, 2),
            "unit_contribution": round(unit_price * (1.0 - variable_rate), 2),
        }
    return result


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Compute monthly economics, KPIs, break-even and contribution analysis."""
    params = _base_params(project, prediction_results)
    econ = _economics(params)
    category_units = _category_unit_economics(
        project.categories, params["price"], econ["variable_cost_ratio"]
    )
    fixed_breakdown = {
        "rent": round(econ["rent"], 2),
        "labor": round(econ["labor"], 2),
        "marketing": round(econ["marketing"], 2),
        "depreciation": round(econ["depreciation"], 2),
    }
    variable_breakdown = {
        "ingredients": round(econ["ingredient_cost"], 2),
        "packaging": round(econ["packaging_cost"], 2),
        "commission": round(econ["commission_cost"], 2),
        "platform_fee": round(econ["platform_fee_cost"], 2),
    }
    return {
        "predicted_daily_orders": round(params["orders"], 4),
        "avg_item_price": round(params["price"], 4),
        "gross_profit_margin": round(econ["gross_profit_margin"], 4),
        "net_profit": round(econ["net_profit"], 2),
        "payback_period_months": round(econ["payback_period_months"], 2),
        "monthly_revenue": round(econ["monthly_revenue"], 2),
        "monthly_variable_costs": round(econ["monthly_variable_costs"], 2),
        "monthly_fixed_costs": round(econ["monthly_fixed_costs"], 2),
        "monthly_contribution": round(econ["monthly_contribution"], 2),
        "variable_cost_ratio": round(econ["variable_cost_ratio"], 6),
        "contribution_per_order": round(econ["contribution_per_order"], 4),
        "break_even_daily_orders": round(econ["break_even_daily_orders"], 4),
        "effective_ingredient_ratio": round(econ["effective_ingredient_ratio"], 6),
        "effective_platform_fee_rate": round(econ["effective_platform_fee_rate"], 6),
        "fixed_cost_breakdown": fixed_breakdown,
        "variable_cost_breakdown": variable_breakdown,
        "unit_contribution_by_category": category_units,
    }


def _build_suggestions(
    project: Project,
    params: Dict[str, float],
    econ: Dict[str, Any],
    swings: List[Tuple[str, float]],
) -> List[str]:
    suggestions: List[str] = []
    revenue = econ["monthly_revenue"]
    ing_upper = BENCHMARKS["ingredient_cost_ratio"][1]

    if params["ingredient"] > ing_upper:
        suggestions.append(
            "Ingredient cost ratio is %.1f%% (benchmark upper bound %.0f%%): renegotiate supplier "
            "contracts, standardise portioning and cut food waste."
            % (params["ingredient"] * 100, ing_upper * 100)
        )
    channel = params["commission"] + params["platform"]
    if channel > 0.2:
        suggestions.append(
            "Commission and platform fees absorb %.1f%% of revenue: grow private-domain "
            "membership and direct ordering to reduce channel dependence." % (channel * 100)
        )
    labor_ratio = params["labor"] / revenue if revenue > 0 else 1.0
    if labor_ratio > 0.25:
        suggestions.append(
            "Labour cost equals %.1f%% of revenue: align shift scheduling with the hourly "
            "demand curve and cross-train core staff." % (labor_ratio * 100)
        )
    rent_ratio = params["rent"] / revenue if revenue > 0 else 1.0
    if rent_ratio > 0.12:
        suggestions.append(
            "Rent equals %.1f%% of revenue: review lease terms or prioritise sales-volume "
            "initiatives to dilute fixed occupancy costs." % (rent_ratio * 100)
        )
    payback = econ["payback_period_months"]
    if payback < 0 or payback > 36:
        suggestions.append(
            "Payback is outside a 36-month horizon: raise daily orders or average price, or "
            "reduce the initial investment."
        )
    if project.conversion_rate < BENCHMARKS["conversion_rate"][0]:
        suggestions.append(
            "Order conversion (%.0f%%) is below benchmark: optimise menu photos, ratings and "
            "store-page copy to improve exposure-to-order conversion."
            % (project.conversion_rate * 100)
        )
    if project.categories:
        top_name, top_ratio = max(project.categories.items(), key=lambda kv: kv[1])
        if top_ratio > 0.6:
            suggestions.append(
                "Category '%s' makes up %.0f%% of the mix: add complementary categories to "
                "reduce concentration risk." % (top_name, top_ratio * 100)
            )
    if econ["break_even_daily_orders"] > params["orders"] > 0:
        suggestions.append(
            "Predicted orders (%.1f/day) are below break-even (%.1f/day): focus on volume "
            "growth in peak time windows." % (params["orders"], econ["break_even_daily_orders"])
        )
    if swings:
        suggestions.append(
            "Net profit is most sensitive to %s: set tight monitoring and control targets for it."
            % swings[0][0]
        )

    fillers = [
        "Track daily orders separately for weekdays, weekends and holidays, and staff "
        "ahead of the peaks.",
        "Concentrate promotional spending in low-demand windows and measure marketing ROI "
        "per campaign.",
        "Review monthly contribution per category and phase out or re-price low-margin items.",
        "Re-run this evaluation monthly with actual order data to refresh the forecast.",
    ]
    for filler in fillers:
        if len(suggestions) >= 3:
            break
        if filler not in suggestions:
            suggestions.append(filler)
    return suggestions[:5]


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank factors by net profit swing for a +/-10% change, and build suggestions.

    Returns:
        "suggestions": list of 3-5 actionable improvement strings.
        "sensitivity_analysis": list of (factor name, net profit swing) pairs, sorted by
            impact (largest first). The swing is |net profit(+10%) - net profit(-10%)| in
            currency per month.
    """
    params = _base_params(project, analysis_results)
    econ = _economics(params)
    swings: List[Tuple[str, float]] = []
    for label, key in SENSITIVITY_FACTORS:
        low = dict(params)
        high = dict(params)
        low[key] = params[key] * (1.0 - SENSITIVITY_SHIFT)
        high[key] = params[key] * (1.0 + SENSITIVITY_SHIFT)
        net_low = _economics(low)["net_profit"]
        net_high = _economics(high)["net_profit"]
        swings.append((label, round(abs(net_high - net_low), 2)))
    swings.sort(key=lambda item: item[1], reverse=True)
    suggestions = _build_suggestions(project, params, econ, swings)
    return {"suggestions": suggestions, "sensitivity_analysis": swings}
