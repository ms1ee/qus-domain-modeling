"""Cost structure, contribution margin, break-even, profit and sensitivity analysis."""
from __future__ import annotations

from typing import Dict, List, Tuple

from ..core.project_models import Project, normalize_categories

DAYS_PER_MONTH: int = 30
EQUIPMENT_SHARE_OF_INVESTMENT: float = 0.40
DEPRECIATION_MONTHS: int = 60
NEVER_PAYS_BACK_MONTHS: float = 999.0
INFEASIBLE_VOLUME: float = 9999.0
SENSITIVITY_SHIFT: float = 0.10

# Tiered cost structures.
# (monthly revenue threshold, multiplier applied to ingredient cost ratio)
INGREDIENT_BULK_TIERS: Tuple[Tuple[float, float], ...] = (
    (300000.0, 0.90),
    (150000.0, 0.95),
)
# (daily order threshold, commission rate reduction in absolute percentage points)
DELIVERY_SUBSIDY_TIERS: Tuple[Tuple[float, float], ...] = (
    (300.0, 0.02),
    (200.0, 0.01),
)

SENSITIVITY_FACTORS: Dict[str, str] = {
    "avg_item_price": "unit_price",
    "daily_orders": "daily_orders",
    "ingredient_cost_ratio": "ingredient_ratio",
    "packaging_cost_ratio": "packaging_ratio",
    "commission_rate": "commission_rate",
    "platform_fee_rate": "platform_fee_rate",
    "monthly_rent": "monthly_rent",
    "monthly_labor_cost": "monthly_labor_cost",
    "monthly_marketing_cost": "monthly_marketing_cost",
    "initial_investment": "initial_investment",
}


def ingredient_bulk_multiplier(monthly_revenue: float) -> float:
    for threshold, multiplier in INGREDIENT_BULK_TIERS:
        if monthly_revenue >= threshold:
            return multiplier
    return 1.0


def delivery_commission_reduction(daily_orders: float) -> float:
    for threshold, reduction in DELIVERY_SUBSIDY_TIERS:
        if daily_orders >= threshold:
            return reduction
    return 0.0


def compute_monthly_economics(
    daily_orders: float,
    unit_price: float,
    ingredient_ratio: float,
    packaging_ratio: float,
    commission_rate: float,
    platform_fee_rate: float,
    monthly_rent: float,
    monthly_labor_cost: float,
    monthly_marketing_cost: float,
    initial_investment: float,
) -> Dict[str, object]:
    """Compute monthly revenue, costs, profit, payback and break-even for given inputs."""
    orders = max(float(daily_orders), 0.0)
    price = max(float(unit_price), 0.0)
    revenue = orders * DAYS_PER_MONTH * price

    ingredient_multiplier = ingredient_bulk_multiplier(revenue)
    commission_reduction = delivery_commission_reduction(orders)
    ingredient_eff = float(ingredient_ratio) * ingredient_multiplier
    commission_eff = max(float(commission_rate) - commission_reduction, 0.0)
    platform_eff = float(platform_fee_rate)
    packaging_eff = float(packaging_ratio)

    ingredient_cost = revenue * ingredient_eff
    packaging_cost = revenue * packaging_eff
    commission_cost = revenue * commission_eff
    platform_cost = revenue * platform_eff
    variable_items = {
        "ingredient": ingredient_cost,
        "packaging": packaging_cost,
        "commission": commission_cost,
        "platform_fee": platform_cost,
    }
    variable_total = sum(variable_items.values())
    variable_ratio = ingredient_eff + packaging_eff + commission_eff + platform_eff

    gross_profit = revenue - variable_total
    gross_margin = gross_profit / revenue if revenue > 0 else 0.0

    investment = max(float(initial_investment), 0.0)
    depreciation = investment * EQUIPMENT_SHARE_OF_INVESTMENT / DEPRECIATION_MONTHS
    fixed_items = {
        "rent": float(monthly_rent),
        "equipment_depreciation": depreciation,
        "core_labor": float(monthly_labor_cost),
        "marketing": float(monthly_marketing_cost),
    }
    fixed_total = sum(fixed_items.values())
    net_profit = gross_profit - fixed_total

    cash_flow = net_profit + depreciation
    if investment <= 0:
        payback = 0.0
    elif cash_flow <= 0:
        payback = NEVER_PAYS_BACK_MONTHS
    else:
        payback = min(investment / cash_flow, NEVER_PAYS_BACK_MONTHS)

    unit_contribution = price * (1.0 - variable_ratio)
    if unit_contribution > 0:
        break_even = min(fixed_total / (DAYS_PER_MONTH * unit_contribution), INFEASIBLE_VOLUME)
    else:
        break_even = INFEASIBLE_VOLUME

    return {
        "revenue": revenue,
        "variable_items": variable_items,
        "variable_total": variable_total,
        "variable_ratio": variable_ratio,
        "gross_profit": gross_profit,
        "gross_profit_margin": gross_margin,
        "fixed_items": fixed_items,
        "fixed_total": fixed_total,
        "net_profit": net_profit,
        "payback_months": payback,
        "unit_contribution": unit_contribution,
        "break_even_orders_per_day": break_even,
        "ingredient_multiplier": ingredient_multiplier,
        "commission_reduction": commission_reduction,
    }


def _economics_inputs(project: Project, orders: float, price: float) -> Dict[str, float]:
    return {
        "daily_orders": orders,
        "unit_price": price,
        "ingredient_ratio": float(project.ingredient_cost_ratio),
        "packaging_ratio": float(project.packaging_cost_ratio),
        "commission_rate": float(project.commission_rate),
        "platform_fee_rate": float(project.platform_fee_rate),
        "monthly_rent": float(project.monthly_rent),
        "monthly_labor_cost": float(project.monthly_labor_cost),
        "monthly_marketing_cost": float(project.monthly_marketing_cost),
        "initial_investment": float(project.initial_investment),
    }


def _category_base_index(name: str) -> float:
    lowered = name.lower()
    if any(key in lowered for key in ("drink", "beverage", "tea", "coffee", "juice")):
        return 0.5
    if any(key in lowered for key in ("side", "snack", "dessert")):
        return 0.7
    return 1.0


def _category_price_index(shares: Dict[str, float]) -> Dict[str, float]:
    raw = {name: _category_base_index(name) for name in shares}
    weighted_mean = sum(shares[name] * raw[name] for name in shares)
    if weighted_mean <= 0:
        return {name: 1.0 for name in shares}
    return {name: raw[name] / weighted_mean for name in shares}


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Analyze cost structure, profitability, payback and break-even for a forecast."""
    orders = float(prediction_results.get("predicted_daily_orders", 0.0) or 0.0)
    price = float(prediction_results.get("customer_unit_price", project.avg_item_price))
    econ = compute_monthly_economics(**_economics_inputs(project, orders, price))

    shares = normalize_categories(project.categories)
    indices = _category_price_index(shares)
    category_contribution = {
        name: round(price * indices[name] * (1.0 - econ["variable_ratio"]), 2)
        for name in shares
    }

    break_even = float(econ["break_even_orders_per_day"])
    safety_margin = (orders - break_even) / orders * 100.0 if orders > 0 else -100.0

    return {
        "predicted_daily_orders": round(orders, 2),
        "avg_item_price": round(price, 2),
        "monthly_revenue": round(float(econ["revenue"]), 2),
        "gross_profit": round(float(econ["gross_profit"]), 2),
        "gross_profit_margin": round(float(econ["gross_profit_margin"]), 4),
        "net_profit": round(float(econ["net_profit"]), 2),
        "payback_period_months": round(float(econ["payback_months"]), 2),
        "unit_contribution": round(float(econ["unit_contribution"]), 2),
        "variable_cost_ratio": round(float(econ["variable_ratio"]), 4),
        "fixed_costs_monthly": round(float(econ["fixed_total"]), 2),
        "break_even_orders_per_day": round(break_even, 2),
        "safety_margin_pct": round(safety_margin, 2),
        "fixed_cost_breakdown": {k: round(v, 2) for k, v in econ["fixed_items"].items()},
        "variable_cost_breakdown": {k: round(v, 2) for k, v in econ["variable_items"].items()},
        "category_unit_contribution": category_contribution,
        "tier_adjustments": {
            "ingredient_multiplier": econ["ingredient_multiplier"],
            "commission_reduction": econ["commission_reduction"],
        },
    }


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank drivers by the net profit swing caused by a +/-10% change, and suggest improvements."""
    orders = float(analysis_results.get("predicted_daily_orders", 0.0) or 0.0)
    price = float(analysis_results.get("avg_item_price", project.avg_item_price))
    base = _economics_inputs(project, orders, price)

    sensitivity: List[Tuple[str, float]] = []
    for label, kwarg in SENSITIVITY_FACTORS.items():
        base_value = base[kwarg]
        high = dict(base)
        low = dict(base)
        high[kwarg] = base_value * (1.0 + SENSITIVITY_SHIFT)
        low[kwarg] = base_value * (1.0 - SENSITIVITY_SHIFT)
        net_high = compute_monthly_economics(**high)["net_profit"]
        net_low = compute_monthly_economics(**low)["net_profit"]
        sensitivity.append((label, round(abs(float(net_high) - float(net_low)), 2)))
    sensitivity.sort(key=lambda item: item[1], reverse=True)

    suggestions = _build_suggestions(project, analysis_results, sensitivity)
    return {"suggestions": suggestions, "sensitivity_analysis": sensitivity}


def _build_suggestions(
    project: Project, results: dict, sensitivity: List[Tuple[str, float]]
) -> List[str]:
    candidates: List[str] = []
    revenue = float(results.get("monthly_revenue", 0.0) or 0.0)
    variable = results.get("variable_cost_breakdown", {}) or {}
    fixed = results.get("fixed_cost_breakdown", {}) or {}

    if revenue > 0:
        ingredient_ratio = float(variable.get("ingredient", 0.0)) / revenue
        if ingredient_ratio > 0.35:
            candidates.append(
                f"Ingredient cost is {ingredient_ratio:.1%} of revenue (benchmark 28%-35%): "
                "renegotiate supplier contracts, tighten portioning and use bulk purchasing tiers."
            )
        labor_ratio = float(fixed.get("core_labor", 0.0)) / revenue
        if labor_ratio > 0.25:
            candidates.append(
                f"Core labor cost is {labor_ratio:.1%} of revenue (benchmark <= 25%): "
                "align shift scheduling with peak hours and cross-train staff."
            )
        rent_ratio = float(fixed.get("rent", 0.0)) / revenue
        if rent_ratio > 0.12:
            candidates.append(
                f"Rent is {rent_ratio:.1%} of revenue (benchmark <= 12%): review lease terms "
                "or relocate to an area with lower rent and comparable traffic."
            )
        delivery_ratio = (
            float(variable.get("commission", 0.0)) + float(variable.get("platform_fee", 0.0))
        ) / revenue
        if delivery_ratio > 0.15:
            candidates.append(
                f"Platform commission and fees take {delivery_ratio:.1%} of revenue: "
                "grow private-domain ordering and membership to reduce channel dependence."
            )

    safety = float(results.get("safety_margin_pct", 0.0))
    if safety < 20.0:
        candidates.append(
            f"Safety margin over break-even is only {safety:.1f}%: raise daily orders with "
            "targeted marketing, combo products and peak-hour promotions."
        )
    payback = float(results.get("payback_period_months", 0.0))
    net = float(results.get("net_profit", 0.0))
    if net <= 0:
        candidates.append(
            "The store is loss-making at the forecast volume: prioritize volume growth and "
            "cost reduction before expansion."
        )
    elif payback > 24.0:
        candidates.append(
            f"Payback period of {payback:.1f} months is long: consider phased investment "
            "and a higher-margin product mix."
        )

    category_contrib = results.get("category_unit_contribution", {}) or {}
    if category_contrib:
        weakest = min(category_contrib, key=category_contrib.get)
        candidates.append(
            f"Category '{weakest}' has the lowest unit contribution "
            f"({category_contrib[weakest]:.2f}): review its pricing, cost or menu placement."
        )
    if sensitivity:
        top_factor, top_swing = sensitivity[0]
        candidates.append(
            f"Net profit is most sensitive to {top_factor} (swing {top_swing:.0f} CNY per "
            "+/-10% change): place this driver under tight control."
        )

    generic = [
        "Track daily orders by time period and align staffing with the weekday, weekend and holiday curves.",
        "Review the menu each quarter to promote high-contribution items.",
        "Monitor order conversion monthly against the 20%-45% industry benchmark.",
        "Test platform subsidy rates to balance demand elasticity against unit price erosion.",
    ]
    result = candidates[:5]
    for item in generic:
        if len(result) >= 3:
            break
        result.append(item)
    return result[:5]
