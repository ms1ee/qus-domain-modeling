"""Cost structure, profitability, break-even and sensitivity analysis."""
from __future__ import annotations

import math

from ..core.project_models import Project
from .prediction_engine import category_diversity, normalized_categories

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
SENSITIVITY_SHOCK = 0.10
MAX_SUGGESTIONS = 5

# (monthly order threshold, multiplier on ingredient ratio, description)
INGREDIENT_TIERS = (
    (6000, 0.90, "Ingredient bulk-purchase discount of 10% applied"),
    (3000, 0.95, "Ingredient bulk-purchase discount of 5% applied"),
)
# (monthly revenue threshold, reduction of platform fee rate, description)
PLATFORM_FEE_TIERS = (
    (200000.0, 0.010, "Platform delivery subsidy: fee rate reduced by 1.0 pt"),
    (100000.0, 0.005, "Platform delivery subsidy: fee rate reduced by 0.5 pt"),
)

CATEGORY_MARGIN_FACTORS = {
    "beverage": 1.25,
    "drink": 1.25,
    "dessert": 1.15,
    "snack": 1.05,
    "set meal": 0.95,
    "main": 0.95,
    "staple": 0.90,
}

GROSS_MARGIN_BENCHMARK = 0.60
LABOR_RATIO_BENCHMARK = 0.30
RENT_RATIO_BENCHMARK = 0.15
MARKETING_RATIO_BENCHMARK = 0.08
CHANNEL_COST_BENCHMARK = 0.15
PAYBACK_BENCHMARK = 24.0
CONVERSION_BENCHMARK = 0.30
DIVERSITY_BENCHMARK = 0.40
VOLUME_RATIO_BENCHMARK = 0.80

SENSITIVITY_FACTORS = (
    ("Average item price", "avg_item_price"),
    ("Daily order volume", "daily_orders"),
    ("Ingredient cost ratio", "ingredient_cost_ratio"),
    ("Packaging cost ratio", "packaging_cost_ratio"),
    ("Commission rate", "commission_rate"),
    ("Platform fee rate", "platform_fee_rate"),
    ("Monthly rent", "monthly_rent"),
    ("Monthly labor cost", "monthly_labor_cost"),
    ("Monthly marketing cost", "monthly_marketing_cost"),
    ("Initial investment (depreciation)", "initial_investment"),
)


def _as_float(value, default: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    if math.isnan(number):
        return default
    return number


def _safe_ratio(numerator: float, denominator: float) -> float:
    if denominator > 0:
        return numerator / denominator
    return float("inf") if numerator > 0 else 0.0


def _economics(
    avg_item_price: float,
    daily_orders: float,
    ingredient_cost_ratio: float,
    packaging_cost_ratio: float,
    commission_rate: float,
    platform_fee_rate: float,
    monthly_rent: float,
    monthly_labor_cost: float,
    monthly_marketing_cost: float,
    initial_investment: float,
) -> dict:
    """Core monthly economics shared by analysis, sensitivity and charting."""
    monthly_orders = daily_orders * DAYS_PER_MONTH
    revenue = monthly_orders * avg_item_price
    notes: list[str] = []

    ingredient_ratio = ingredient_cost_ratio
    for threshold, multiplier, note in INGREDIENT_TIERS:
        if monthly_orders >= threshold:
            ingredient_ratio = ingredient_cost_ratio * multiplier
            notes.append(note)
            break

    platform_ratio = platform_fee_rate
    for threshold, reduction, note in PLATFORM_FEE_TIERS:
        if revenue >= threshold:
            platform_ratio = max(0.0, platform_fee_rate - reduction)
            notes.append(note)
            break

    ingredient_cost = revenue * ingredient_ratio
    packaging_cost = revenue * packaging_cost_ratio
    commission_cost = revenue * commission_rate
    platform_cost = revenue * platform_ratio
    variable_cost = ingredient_cost + packaging_cost + commission_cost + platform_cost

    gross_profit = revenue - ingredient_cost - packaging_cost
    gross_margin = gross_profit / revenue if revenue > 0 else 0.0
    contribution = revenue - variable_cost

    depreciation = max(0.0, initial_investment) / DEPRECIATION_MONTHS
    fixed_cost = monthly_rent + monthly_labor_cost + monthly_marketing_cost + depreciation
    net_profit = contribution - fixed_cost

    variable_ratio = ingredient_ratio + packaging_cost_ratio + commission_rate + platform_ratio
    contribution_per_order = avg_item_price * (1.0 - variable_ratio)
    if contribution_per_order > 0:
        break_even_daily = fixed_cost / (contribution_per_order * DAYS_PER_MONTH)
    else:
        break_even_daily = float("inf")

    return {
        "monthly_orders": monthly_orders,
        "monthly_revenue": revenue,
        "ingredient_cost": ingredient_cost,
        "packaging_cost": packaging_cost,
        "commission_cost": commission_cost,
        "platform_fee_cost": platform_cost,
        "variable_cost": variable_cost,
        "variable_cost_ratio": variable_ratio,
        "gross_profit": gross_profit,
        "gross_profit_margin": gross_margin,
        "contribution_margin": contribution,
        "contribution_per_order": contribution_per_order,
        "fixed_cost": fixed_cost,
        "depreciation": depreciation,
        "rent": monthly_rent,
        "labor": monthly_labor_cost,
        "marketing": monthly_marketing_cost,
        "net_profit": net_profit,
        "break_even_daily_orders": break_even_daily,
        "tier_notes": notes,
    }


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Compute monthly cost structure, profitability and payback.

    Fixed costs = rent + labour + marketing + depreciation (investment over 36 months).
    Variable costs = ingredients + packaging + delivery commission + platform fee.
    Payback = initial investment / monthly cash flow (net profit + depreciation).
    """
    daily_orders = _as_float(prediction_results.get("predicted_daily_orders"), 0.0)
    subsidy = _as_float(getattr(project, "platform_subsidy_rate", 0.0), 0.0)
    default_price = float(project.avg_item_price) * (1.0 - subsidy)
    price = _as_float(prediction_results.get("avg_item_price"), default_price)

    econ = _economics(
        avg_item_price=price,
        daily_orders=daily_orders,
        ingredient_cost_ratio=float(project.ingredient_cost_ratio),
        packaging_cost_ratio=float(project.packaging_cost_ratio),
        commission_rate=float(project.commission_rate),
        platform_fee_rate=float(project.platform_fee_rate),
        monthly_rent=float(project.monthly_rent),
        monthly_labor_cost=float(project.monthly_labor_cost),
        monthly_marketing_cost=float(project.monthly_marketing_cost),
        initial_investment=float(project.initial_investment),
    )

    investment = float(project.initial_investment)
    cash_flow = econ["net_profit"] + econ["depreciation"]
    if investment <= 0:
        payback = 0.0
    elif cash_flow > 0:
        payback = investment / cash_flow
    else:
        payback = float("inf")

    revenue = econ["monthly_revenue"]
    shares = normalized_categories(project.categories)
    category_unit = {}
    for category, _ in shares.items():
        factor = CATEGORY_MARGIN_FACTORS.get(category.lower(), 1.0)
        category_unit[category] = round(econ["contribution_per_order"] * factor, 2)

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": price,
        "original_item_price": float(project.avg_item_price),
        "platform_subsidy_rate": subsidy,
        "conversion_rate": float(project.conversion_rate),
        "monthly_orders": econ["monthly_orders"],
        "monthly_revenue": revenue,
        "ingredient_cost": econ["ingredient_cost"],
        "packaging_cost": econ["packaging_cost"],
        "commission_cost": econ["commission_cost"],
        "platform_fee_cost": econ["platform_fee_cost"],
        "variable_cost": econ["variable_cost"],
        "variable_cost_ratio": econ["variable_cost_ratio"],
        "contribution_margin": econ["contribution_margin"],
        "contribution_per_order": econ["contribution_per_order"],
        "category_unit_contribution": category_unit,
        "category_diversity": category_diversity(project.categories),
        "gross_profit": econ["gross_profit"],
        "gross_profit_margin": econ["gross_profit_margin"],
        "fixed_cost_monthly": econ["fixed_cost"],
        "depreciation_monthly": econ["depreciation"],
        "rent_ratio": _safe_ratio(econ["rent"], revenue),
        "labor_ratio": _safe_ratio(econ["labor"], revenue),
        "marketing_ratio": _safe_ratio(econ["marketing"], revenue),
        "channel_cost_ratio": float(project.commission_rate) + float(project.platform_fee_rate),
        "net_profit": econ["net_profit"],
        "net_profit_margin": econ["net_profit"] / revenue if revenue > 0 else 0.0,
        "cash_flow_monthly": cash_flow,
        "payback_period_months": payback,
        "break_even_daily_orders": econ["break_even_daily_orders"],
        "tier_notes": list(econ["tier_notes"]),
    }


def _net_profit_for(base: dict, key: str, factor: float) -> float:
    params = dict(base)
    params[key] = base[key] * factor
    if key == "daily_orders":
        pass
    return _economics(
        avg_item_price=params["avg_item_price"],
        daily_orders=params["daily_orders"],
        ingredient_cost_ratio=params["ingredient_cost_ratio"],
        packaging_cost_ratio=params["packaging_cost_ratio"],
        commission_rate=params["commission_rate"],
        platform_fee_rate=params["platform_fee_rate"],
        monthly_rent=params["monthly_rent"],
        monthly_labor_cost=params["monthly_labor_cost"],
        monthly_marketing_cost=params["monthly_marketing_cost"],
        initial_investment=params["initial_investment"],
    )["net_profit"]


def _build_suggestions(project: Project, results: dict) -> list[str]:
    """Rank triggered improvement areas by severity and keep a data-driven number."""
    issues: list[tuple[float, str]] = []

    net_profit = _as_float(results.get("net_profit"), 0.0)
    gross_margin = _as_float(results.get("gross_profit_margin"), 0.0)
    labor_ratio = _as_float(results.get("labor_ratio"), 0.0)
    rent_ratio = _as_float(results.get("rent_ratio"), 0.0)
    marketing_ratio = _as_float(results.get("marketing_ratio"), 0.0)
    channel_ratio = _as_float(results.get("channel_cost_ratio"), 0.0)
    payback = _as_float(results.get("payback_period_months"), float("inf"))
    break_even = _as_float(results.get("break_even_daily_orders"), float("inf"))
    daily_orders = _as_float(results.get("predicted_daily_orders"), 0.0)
    conversion = _as_float(results.get("conversion_rate"), float(project.conversion_rate))
    diversity = _as_float(results.get("category_diversity"), 0.0)

    if net_profit < 0:
        issues.append((10.0, "Monthly net profit is negative: prioritise restoring breakeven through revenue growth and cost cuts."))
    if math.isfinite(break_even) and daily_orders > 0 and break_even > daily_orders * VOLUME_RATIO_BENCHMARK:
        issues.append((9.0, f"Break-even requires about {break_even:.1f} orders/day versus a forecast of {daily_orders:.1f}; grow traffic and order volume."))
    if gross_margin < GROSS_MARGIN_BENCHMARK:
        issues.append((8.0 + (GROSS_MARGIN_BENCHMARK - gross_margin) * 10, "Gross margin is below the 60% benchmark: review ingredient procurement and portioning."))
    if labor_ratio > LABOR_RATIO_BENCHMARK:
        issues.append((7.0, "Labour cost exceeds 30% of revenue: optimise shift scheduling and core staffing."))
    if payback > PAYBACK_BENCHMARK:
        issues.append((6.5, "Payback period exceeds 24 months: reduce initial investment or raise contribution per order."))
    if rent_ratio > RENT_RATIO_BENCHMARK:
        issues.append((6.0, "Rent exceeds 15% of revenue: renegotiate the lease or relocate to a more productive frontage."))
    if channel_ratio > CHANNEL_COST_BENCHMARK:
        issues.append((5.5, "Delivery commission and platform fees exceed 15% of price: shift traffic to self-owned channels."))
    if marketing_ratio > MARKETING_RATIO_BENCHMARK:
        issues.append((5.0, "Marketing spend exceeds 8% of revenue: focus promotions on higher-return campaigns."))
    if conversion < CONVERSION_BENCHMARK:
        issues.append((5.0, "Order conversion rate is below 30%: improve menu presentation, photos and ratings."))
    if diversity < DIVERSITY_BENCHMARK:
        issues.append((4.0, "Category mix is concentrated: broaden the menu to lift in-store conversion."))

    issues.sort(key=lambda item: item[0], reverse=True)
    count = min(len(issues), MAX_SUGGESTIONS)
    if count == 0:
        return ["All key indicators meet benchmarks; focus on sustaining order volume and monitoring cost ratios."]
    return [text for _, text in issues[:count]]


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank profit drivers by the monthly net-profit swing of a +/-10% shock.

    Returns ``{"suggestions": [...], "sensitivity_analysis": [(factor, swing), ...]}``
    with the ranking sorted by descending swing.
    """
    base = {
        "avg_item_price": _as_float(analysis_results.get("avg_item_price"), project.avg_item_price),
        "daily_orders": _as_float(analysis_results.get("predicted_daily_orders"), 0.0),
        "ingredient_cost_ratio": float(project.ingredient_cost_ratio),
        "packaging_cost_ratio": float(project.packaging_cost_ratio),
        "commission_rate": float(project.commission_rate),
        "platform_fee_rate": float(project.platform_fee_rate),
        "monthly_rent": float(project.monthly_rent),
        "monthly_labor_cost": float(project.monthly_labor_cost),
        "monthly_marketing_cost": float(project.monthly_marketing_cost),
        "initial_investment": float(project.initial_investment),
    }

    ranking: list[tuple[str, float]] = []
    for label, key in SENSITIVITY_FACTORS:
        high = _net_profit_for(base, key, 1.0 + SENSITIVITY_SHOCK)
        low = _net_profit_for(base, key, 1.0 - SENSITIVITY_SHOCK)
        swing = abs(high - low)
        ranking.append((label, round(float(swing), 2)))
    ranking.sort(key=lambda item: item[1], reverse=True)

    merged = dict(analysis_results)
    if "net_profit" not in merged:
        merged.update(analyze_costs_and_profits(project, analysis_results))

    return {
        "suggestions": _build_suggestions(project, merged),
        "sensitivity_analysis": ranking,
    }
