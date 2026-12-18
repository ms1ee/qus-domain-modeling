"""Cost structure, contribution margin, break-even, payback and sensitivity analysis."""

from __future__ import annotations

from typing import Dict, List, Tuple

from ..core.project_models import Project, normalize_key

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
MAX_PAYBACK_MONTHS = 999.0
MAX_BREAK_EVEN_DAILY_ORDERS = 99999.0
BREAK_EVEN_SEARCH_LIMIT = 20000  # daily orders
BREAK_EVEN_CURVE_STEPS = 40

# (monthly order threshold, ingredient cost multiplier) for bulk purchasing discounts
INGREDIENT_TIERS: Tuple[Tuple[float, float], ...] = ((6000.0, 0.90), (3000.0, 0.95))
# Delivery subsidy rebate received per order once monthly volume reaches the threshold
DELIVERY_REBATE_THRESHOLD_MONTHLY = 4500.0
DELIVERY_REBATE_PER_ORDER = 1.0

SENSITIVITY_STEP = 0.10
GROSS_MARGIN_BENCHMARK = 60.0
PAYBACK_BENCHMARK_MONTHS = 24.0

CATEGORY_PRICE_FACTORS: Dict[str, float] = {
    "set_meal": 1.30,
    "main_dish": 1.10,
    "staple": 0.80,
    "side_dish": 0.70,
    "drink": 0.50,
    "snack": 0.60,
    "dessert": 0.70,
}

SENSITIVITY_LABELS: Dict[str, str] = {
    "predicted_daily_orders": "Daily orders",
    "avg_item_price": "Customer unit price",
    "ingredient_cost_ratio": "Ingredient cost ratio",
    "packaging_cost_ratio": "Packaging cost ratio",
    "commission_rate": "Platform commission rate",
    "platform_fee_rate": "Platform service fee rate",
    "monthly_rent": "Monthly rent",
    "monthly_labor_cost": "Monthly labor cost",
    "monthly_marketing_cost": "Monthly marketing cost",
    "equipment_depreciation": "Equipment depreciation",
}


def _ingredient_multiplier(monthly_orders: float) -> float:
    for threshold, multiplier in INGREDIENT_TIERS:
        if monthly_orders >= threshold:
            return multiplier
    return 1.0


def _fixed_costs(project: Project) -> Dict[str, float]:
    return {
        "rent": float(project.monthly_rent),
        "labor": float(project.monthly_labor_cost),
        "marketing": float(project.monthly_marketing_cost),
        "depreciation": max(0.0, float(project.initial_investment)) / DEPRECIATION_MONTHS,
    }


def _evaluate(
    price: float,
    daily_orders: float,
    ingredient_ratio: float,
    packaging_ratio: float,
    commission_rate: float,
    platform_fee_rate: float,
    fixed_total: float,
) -> Dict:
    """Single source of truth for monthly economics; used by analysis and sensitivity."""
    price = max(0.0, float(price))
    monthly_orders = max(0.0, float(daily_orders)) * DAYS_PER_MONTH
    multiplier = _ingredient_multiplier(monthly_orders)
    rebate = DELIVERY_REBATE_PER_ORDER if monthly_orders >= DELIVERY_REBATE_THRESHOLD_MONTHLY else 0.0

    unit_costs = {
        "ingredient": price * ingredient_ratio * multiplier,
        "packaging": price * packaging_ratio,
        "commission": price * commission_rate,
        "platform_fee": price * platform_fee_rate,
        "volume_rebate": rebate,
    }
    variable_per_order = (
        unit_costs["ingredient"]
        + unit_costs["packaging"]
        + unit_costs["commission"]
        + unit_costs["platform_fee"]
        - unit_costs["volume_rebate"]
    )
    contribution_per_order = price - variable_per_order
    revenue = price * monthly_orders
    variable_total = variable_per_order * monthly_orders
    contribution_total = contribution_per_order * monthly_orders
    cogs_total = (unit_costs["ingredient"] + unit_costs["packaging"]) * monthly_orders
    gross_margin = (revenue - cogs_total) / revenue * 100.0 if revenue > 0 else 0.0
    net_profit = contribution_total - fixed_total

    return {
        "monthly_orders": monthly_orders,
        "monthly_revenue": revenue,
        "variable_total": variable_total,
        "fixed_total": fixed_total,
        "monthly_total_cost": variable_total + fixed_total,
        "variable_cost_per_order": variable_per_order,
        "contribution_per_order": contribution_per_order,
        "gross_profit_margin": gross_margin,
        "net_profit": net_profit,
        "ingredient_multiplier": multiplier,
        "unit_costs": unit_costs,
    }


def _break_even_daily(
    price: float,
    ingredient_ratio: float,
    packaging_ratio: float,
    commission_rate: float,
    platform_fee_rate: float,
    fixed_total: float,
) -> float:
    for day in range(1, BREAK_EVEN_SEARCH_LIMIT + 1):
        ev = _evaluate(price, day, ingredient_ratio, packaging_ratio, commission_rate, platform_fee_rate, fixed_total)
        if ev["net_profit"] >= 0:
            return float(day)
    return MAX_BREAK_EVEN_DAILY_ORDERS


def _break_even_curve(
    price: float,
    ingredient_ratio: float,
    packaging_ratio: float,
    commission_rate: float,
    platform_fee_rate: float,
    fixed_total: float,
    daily: float,
    break_even: float,
) -> List[List[float]]:
    if break_even < MAX_BREAK_EVEN_DAILY_ORDERS:
        upper = max(daily * 1.5, break_even * 1.5, 50.0)
    else:
        upper = max(daily * 2.0, 50.0)
    curve: List[List[float]] = []
    for i in range(BREAK_EVEN_CURVE_STEPS + 1):
        x = upper * i / BREAK_EVEN_CURVE_STEPS
        ev = _evaluate(price, x, ingredient_ratio, packaging_ratio, commission_rate, platform_fee_rate, fixed_total)
        curve.append([
            round(x, 2),
            round(ev["monthly_revenue"], 2),
            round(ev["monthly_total_cost"], 2),
            round(ev["net_profit"], 2),
        ])
    return curve


def _category_contributions(project: Project, price: float, variable_per_order: float) -> Dict[str, float]:
    cats = project.normalized_categories()
    if not cats or price <= 0:
        return {}
    factors = {k: CATEGORY_PRICE_FACTORS.get(k, 1.0) for k in cats}
    average_factor = sum(cats[k] * factors[k] for k in cats)
    variable_ratio = variable_per_order / price
    result: Dict[str, float] = {}
    for key in cats:
        category_price = price * factors[key] / average_factor if average_factor > 0 else price
        result[key] = round(category_price * (1.0 - variable_ratio), 4)
    return result


def analyze_costs_and_profits(project: Project, prediction_results: Dict) -> Dict:
    """Compute KPIs, cost structure, contribution, break-even and payback.

    Monetary values are in CNY. gross_profit_margin is a percentage.
    No value in the returned dict is None.
    """
    daily = float(prediction_results.get("predicted_daily_orders", 0.0))
    subsidy = float(prediction_results.get("platform_subsidy_rate", project.platform_subsidy_rate))
    price = float(prediction_results.get(
        "avg_effective_price", project.avg_item_price * (1.0 - subsidy)
    ))

    fixed = _fixed_costs(project)
    fixed_total = sum(fixed.values())
    ratios = (
        project.ingredient_cost_ratio,
        project.packaging_cost_ratio,
        project.commission_rate,
        project.platform_fee_rate,
    )

    ev = _evaluate(price, daily, *ratios, fixed_total)
    net = ev["net_profit"]

    investment = max(0.0, float(project.initial_investment))
    if investment <= 0:
        payback = 0.0
    elif net > 0:
        payback = min(MAX_PAYBACK_MONTHS, investment / net)
    else:
        payback = MAX_PAYBACK_MONTHS

    break_even = _break_even_daily(price, *ratios, fixed_total)
    curve = _break_even_curve(price, *ratios, fixed_total, daily, break_even)
    if break_even < MAX_BREAK_EVEN_DAILY_ORDERS and break_even > 0:
        safety_margin = (daily - break_even) / break_even * 100.0
    else:
        safety_margin = 0.0 if break_even >= MAX_BREAK_EVEN_DAILY_ORDERS else 100.0

    unit_costs = ev["unit_costs"]
    category_contrib = _category_contributions(project, price, ev["variable_cost_per_order"])

    fluctuation = prediction_results.get("fluctuation_curves", {})
    return {
        "predicted_daily_orders": daily,
        "avg_item_price": price,
        "list_price": float(project.avg_item_price),
        "platform_subsidy_rate": subsidy,
        "gross_profit_margin": float(ev["gross_profit_margin"]),
        "net_profit": float(net),
        "monthly_revenue": float(ev["monthly_revenue"]),
        "monthly_orders": float(ev["monthly_orders"]),
        "monthly_fixed_cost": float(fixed_total),
        "fixed_cost_breakdown": {k: float(v) for k, v in fixed.items()},
        "variable_cost_per_order": float(ev["variable_cost_per_order"]),
        "contribution_per_order": float(ev["contribution_per_order"]),
        "cost_structure": {
            "fixed": {k: float(v) for k, v in fixed.items()},
            "variable_per_order": {k: float(v) for k, v in unit_costs.items()},
        },
        "break_even_daily_orders": float(break_even),
        "safety_margin_pct": float(safety_margin),
        "payback_period_months": float(payback),
        "is_profitable": bool(net > 0),
        "unit_contribution_by_category": category_contrib,
        "break_even_curve": curve,
        "fluctuation_curves": fluctuation,
        "weekly_orders": list(prediction_results.get("weekly_orders", [])),
        "period_average_orders": dict(prediction_results.get("period_average_orders", {})),
        "in_store_conversion": float(prediction_results.get("in_store_conversion", 0.0)),
        "order_conversion": float(prediction_results.get("order_conversion", 0.0)),
        "category_match": float(prediction_results.get("category_match", 1.0)),
        "exposure": float(prediction_results.get("exposure", 0.0)),
    }


def _profit_from_inputs(inputs: Dict[str, float], ratios: Dict[str, float]) -> float:
    fixed_total = inputs["monthly_rent"] + inputs["monthly_labor_cost"] + inputs["monthly_marketing_cost"] + inputs["equipment_depreciation"]
    ev = _evaluate(
        inputs["avg_item_price"],
        inputs["predicted_daily_orders"],
        inputs["ingredient_cost_ratio"],
        inputs["packaging_cost_ratio"],
        inputs["commission_rate"],
        inputs["platform_fee_rate"],
        fixed_total,
    )
    return ev["net_profit"]


def _build_suggestions(project: Project, results: Dict, ranking: List[Tuple[str, float]]) -> List[str]:
    suggestions: List[str] = []
    gm = float(results.get("gross_profit_margin", 0.0))
    revenue = float(results.get("monthly_revenue", 0.0))
    daily = float(results.get("predicted_daily_orders", 0.0))
    break_even = float(results.get("break_even_daily_orders", MAX_BREAK_EVEN_DAILY_ORDERS))
    payback = float(results.get("payback_period_months", MAX_PAYBACK_MONTHS))
    profitable = bool(results.get("is_profitable", False))
    channel_rate = project.commission_rate + project.platform_fee_rate

    if gm < GROSS_MARGIN_BENCHMARK:
        suggestions.append(
            f"Gross margin of {gm:.1f}% is below the {GROSS_MARGIN_BENCHMARK:.0f}% benchmark: renegotiate "
            "ingredient supply contracts, tighten portion control and review packaging specifications."
        )
    if channel_rate > 0.20:
        suggestions.append(
            f"Delivery platform commission and service fees total {channel_rate * 100:.1f}% of order value: "
            "grow direct-channel and membership orders to dilute channel costs."
        )
    if revenue > 0 and project.monthly_rent / revenue > 0.12:
        suggestions.append(
            f"Rent is {project.monthly_rent / revenue * 100:.1f}% of revenue (benchmark 5-12%): review lease "
            "terms, rent-free periods or relocation options."
        )
    if revenue > 0 and project.monthly_labor_cost / revenue > 0.30:
        suggestions.append(
            f"Labor cost is {project.monthly_labor_cost / revenue * 100:.1f}% of revenue (benchmark 20-30%): "
            "align shift scheduling with the weekday, weekend and holiday demand peaks."
        )
    if not profitable or payback >= PAYBACK_BENCHMARK_MONTHS:
        suggestions.append(
            f"Payback of {payback:.1f} months with monthly net profit "
            f"{'negative' if not profitable else 'below target'}: raise order volume through promotion or "
            "location-based exposure, or reduce fixed cost."
        )
    if break_even < MAX_BREAK_EVEN_DAILY_ORDERS:
        suggestions.append(
            f"Break-even requires about {break_even:.0f} orders per day versus a forecast of {daily:.0f}: "
            "monitor daily orders against this threshold."
        )
    if ranking:
        top_name, top_impact = ranking[0]
        label = SENSITIVITY_LABELS.get(top_name, top_name)
        suggestions.append(
            f"The most sensitive factor is {label}; a {SENSITIVITY_STEP * 100:.0f}% change moves monthly "
            f"net profit by {top_impact:,.0f} CNY, so it deserves the closest monthly control."
        )

    generic = [
        "Use the weekday, weekend and holiday fluctuation curves to schedule staff and stock, avoiding "
        "overstock on low-demand days.",
        "Review the category mix and grow high-contribution categories such as set meals to raise the "
        "average contribution per order.",
        "Test platform subsidy levels: when price elasticity is high, a moderate subsidy can lift order "
        "conversion and total contribution.",
    ]
    for item in generic:
        if len(suggestions) >= 3:
            break
        suggestions.append(item)
    return suggestions[:5]


def perform_sensitivity_analysis(project: Project, analysis_results: Dict) -> Dict:
    """Rank factors by impact on monthly net profit and generate improvement suggestions.

    Each factor is increased by 10%; the change in monthly net profit (CNY) is reported.
    sensitivity_analysis is a list of (factor name, impact) pairs sorted by absolute impact.
    """
    subsidy = float(analysis_results.get("platform_subsidy_rate", project.platform_subsidy_rate))
    price = float(analysis_results.get("avg_item_price", project.avg_item_price * (1.0 - subsidy)))
    daily = float(analysis_results.get("predicted_daily_orders", 0.0))
    fixed = _fixed_costs(project)

    base_inputs = {
        "predicted_daily_orders": daily,
        "avg_item_price": price,
        "ingredient_cost_ratio": float(project.ingredient_cost_ratio),
        "packaging_cost_ratio": float(project.packaging_cost_ratio),
        "commission_rate": float(project.commission_rate),
        "platform_fee_rate": float(project.platform_fee_rate),
        "monthly_rent": fixed["rent"],
        "monthly_labor_cost": fixed["labor"],
        "monthly_marketing_cost": fixed["marketing"],
        "equipment_depreciation": fixed["depreciation"],
    }
    base_profit = _profit_from_inputs(base_inputs, {})

    ranking: List[Tuple[str, float]] = []
    for name, value in base_inputs.items():
        perturbed = dict(base_inputs)
        perturbed[name] = value * (1.0 + SENSITIVITY_STEP)
        impact = _profit_from_inputs(perturbed, {}) - base_profit
        ranking.append((name, round(float(impact), 2)))
    ranking.sort(key=lambda item: abs(item[1]), reverse=True)

    suggestions = _build_suggestions(project, analysis_results, ranking)
    return {"suggestions": suggestions, "sensitivity_analysis": ranking}
