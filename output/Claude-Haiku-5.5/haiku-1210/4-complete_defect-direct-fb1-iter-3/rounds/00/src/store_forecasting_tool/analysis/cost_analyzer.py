"""Cost structure, contribution margin, profit, break-even, payback and sensitivity analysis."""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

from ..core.project_models import Project

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 60
PAYBACK_CAP_MONTHS = 999.0
MAX_BREAK_EVEN_ORDERS = 1_000_000.0
SENSITIVITY_STEP = 0.10
TARGET_PAYBACK_MONTHS = 24.0

# Bulk-purchase ingredient discount tiers: (minimum daily orders, multiplier on ingredient ratio)
INGREDIENT_TIERS = ((0.0, 1.00), (300.0, 0.97), (600.0, 0.94))
# Delivery subsidy: commission reduced when daily orders reach the threshold
DELIVERY_SUBSIDY_THRESHOLD = 200.0
DELIVERY_SUBSIDY_FACTOR = 0.90

BENCHMARK_RENT_SHARE_MAX = 0.12
BENCHMARK_LABOR_SHARE_MAX = 0.30
BENCHMARK_INGREDIENT_MAX = 0.35

SENSITIVITY_FACTORS = (
    ("Customer unit price", "avg_item_price"),
    ("Daily order volume", "predicted_daily_orders"),
    ("Ingredient cost ratio", "ingredient_cost_ratio"),
    ("Packaging cost ratio", "packaging_cost_ratio"),
    ("Commission rate", "commission_rate"),
    ("Platform fee rate", "platform_fee_rate"),
    ("Monthly rent", "monthly_rent"),
    ("Monthly labor cost", "monthly_labor_cost"),
    ("Monthly marketing cost", "monthly_marketing_cost"),
)


def cost_parameters(project: Project) -> Dict[str, float]:
    """Cost-related parameters of a project used by the economic model."""
    return {
        "ingredient_cost_ratio": float(project.ingredient_cost_ratio),
        "packaging_cost_ratio": float(project.packaging_cost_ratio),
        "commission_rate": float(project.commission_rate),
        "platform_fee_rate": float(project.platform_fee_rate),
        "monthly_rent": float(project.monthly_rent),
        "monthly_labor_cost": float(project.monthly_labor_cost),
        "monthly_marketing_cost": float(project.monthly_marketing_cost),
        "initial_investment": float(project.initial_investment),
    }


def ingredient_tier_multiplier(daily_orders: float) -> float:
    multiplier = 1.0
    for threshold, factor in INGREDIENT_TIERS:
        if daily_orders >= threshold:
            multiplier = factor
    return multiplier


def compute_monthly_economics(
    daily_orders: float, unit_price: float, params: Dict[str, float]
) -> Dict[str, Any]:
    """Monthly economics for a given daily order volume and customer unit price."""
    orders = max(0.0, float(daily_orders))
    price = max(0.0, float(unit_price))

    tier = ingredient_tier_multiplier(orders)
    delivery = DELIVERY_SUBSIDY_FACTOR if orders >= DELIVERY_SUBSIDY_THRESHOLD else 1.0

    # Variable costs (scale with each order)
    ingredient_per_order = params["ingredient_cost_ratio"] * tier * price
    packaging_per_order = params["packaging_cost_ratio"] * price
    commission_per_order = params["commission_rate"] * delivery * price
    platform_per_order = params["platform_fee_rate"] * price
    variable_per_order = (
        ingredient_per_order + packaging_per_order + commission_per_order + platform_per_order
    )
    contribution_per_order = price - variable_per_order

    monthly_orders = orders * DAYS_PER_MONTH
    monthly_revenue = monthly_orders * price
    monthly_variable = monthly_orders * variable_per_order
    monthly_food_packaging = monthly_orders * (ingredient_per_order + packaging_per_order)

    # Fixed costs (do not scale with orders)
    depreciation = params["initial_investment"] / DEPRECIATION_MONTHS
    fixed_breakdown = {
        "rent": params["monthly_rent"],
        "labor": params["monthly_labor_cost"],
        "marketing": params["monthly_marketing_cost"],
        "depreciation": depreciation,
    }
    monthly_fixed = sum(fixed_breakdown.values())

    gross_profit = monthly_revenue - monthly_food_packaging
    gross_margin = gross_profit / monthly_revenue * 100.0 if monthly_revenue > 0 else 0.0
    net_profit = monthly_revenue - monthly_variable - monthly_fixed

    return {
        "daily_orders": orders,
        "unit_price": price,
        "ingredient_tier_multiplier": tier,
        "variable_cost_per_order": variable_per_order,
        "variable_cost_breakdown": {
            "ingredient": ingredient_per_order,
            "packaging": packaging_per_order,
            "commission": commission_per_order,
            "platform_fee": platform_per_order,
        },
        "contribution_per_order": contribution_per_order,
        "monthly_revenue": monthly_revenue,
        "monthly_variable_cost": monthly_variable,
        "monthly_fixed_cost": monthly_fixed,
        "fixed_cost_breakdown": fixed_breakdown,
        "monthly_gross_profit": gross_profit,
        "gross_profit_margin": gross_margin,
        "monthly_net_profit": net_profit,
    }


def calculate_break_even_orders(unit_price: float, params: Dict[str, float]) -> float:
    """Daily orders at which monthly net profit reaches zero (bisection on the tiered model)."""

    def net(orders: float) -> float:
        return compute_monthly_economics(orders, unit_price, params)["monthly_net_profit"]

    if net(0.0) >= 0:
        return 0.0
    if net(MAX_BREAK_EVEN_ORDERS) < 0:
        return MAX_BREAK_EVEN_ORDERS
    low, high = 0.0, MAX_BREAK_EVEN_ORDERS
    for _ in range(100):
        mid = (low + high) / 2.0
        if net(mid) >= 0:
            high = mid
        else:
            low = mid
    return high


def _payback_months(initial_investment: float, monthly_net_profit: float) -> float:
    if initial_investment <= 0:
        return 0.0
    if monthly_net_profit <= 0:
        return PAYBACK_CAP_MONTHS
    return min(initial_investment / monthly_net_profit, PAYBACK_CAP_MONTHS)


def analyze_costs_and_profits(project: Project, prediction_results: Dict[str, Any]) -> Dict[str, Any]:
    """Cost structure, contribution, profit and payback analysis.

    ``avg_item_price`` in the result is the customer unit price after the platform subsidy.
    ``payback_period_months`` is capped at 999 when the store never pays back.
    """
    orders = float(prediction_results.get("predicted_daily_orders", 0.0))
    params = cost_parameters(project)
    unit_price = float(project.avg_item_price) * (1.0 - float(project.subsidy_rate))

    econ = compute_monthly_economics(orders, unit_price, params)
    break_even = calculate_break_even_orders(unit_price, params)
    payback = _payback_months(project.initial_investment, econ["monthly_net_profit"])

    total_cats = sum(max(0.0, v) for v in project.categories.values())
    category_contribution: Dict[str, float] = {}
    for name, ratio in project.categories.items():
        share = max(0.0, ratio) / total_cats if total_cats > 0 else 0.0
        category_contribution[name] = share * econ["contribution_per_order"]

    contribution_rate = (
        econ["contribution_per_order"] / unit_price * 100.0 if unit_price > 0 else 0.0
    )

    return {
        "predicted_daily_orders": orders,
        "avg_item_price": unit_price,
        "list_item_price": float(project.avg_item_price),
        "subsidy_rate": float(project.subsidy_rate),
        "gross_profit_margin": float(econ["gross_profit_margin"]),
        "net_profit": float(econ["monthly_net_profit"]),
        "payback_period_months": float(payback),
        "monthly_revenue": float(econ["monthly_revenue"]),
        "monthly_gross_profit": float(econ["monthly_gross_profit"]),
        "monthly_variable_cost": float(econ["monthly_variable_cost"]),
        "monthly_fixed_cost": float(econ["monthly_fixed_cost"]),
        "fixed_cost_breakdown": {k: float(v) for k, v in econ["fixed_cost_breakdown"].items()},
        "variable_cost_per_order": float(econ["variable_cost_per_order"]),
        "variable_cost_breakdown": {k: float(v) for k, v in econ["variable_cost_breakdown"].items()},
        "contribution_per_order": float(econ["contribution_per_order"]),
        "contribution_margin_rate": float(contribution_rate),
        "category_unit_contribution": {k: float(v) for k, v in category_contribution.items()},
        "break_even_daily_orders": float(break_even),
        "days_per_month": DAYS_PER_MONTH,
    }


def _scenario_net_profit(
    orders: float, price: float, params: Dict[str, float], key: str
) -> float:
    scen_orders, scen_price, scen_params = orders, price, dict(params)
    factor = 1.0 + SENSITIVITY_STEP
    if key == "avg_item_price":
        scen_price *= factor
    elif key == "predicted_daily_orders":
        scen_orders *= factor
    else:
        scen_params[key] = scen_params[key] * factor
    return compute_monthly_economics(scen_orders, scen_price, scen_params)["monthly_net_profit"]


def perform_sensitivity_analysis(project: Project, analysis_results: Dict[str, Any]) -> Dict[str, Any]:
    """Sensitivity ranking and management suggestions.

    ``sensitivity_analysis`` is a list of (factor name, impact) pairs, where impact is the
    percentage change of monthly net profit caused by a +10% change of the factor,
    sorted by absolute impact (largest first).
    """
    orders = float(analysis_results["predicted_daily_orders"])
    price = float(analysis_results["avg_item_price"])
    params = cost_parameters(project)

    base = compute_monthly_economics(orders, price, params)
    base_net = base["monthly_net_profit"]
    scale = max(abs(base_net), 1.0)

    rows: List[Tuple[str, float]] = []
    for label, key in SENSITIVITY_FACTORS:
        new_net = _scenario_net_profit(orders, price, params, key)
        impact = (new_net - base_net) / scale * 100.0
        rows.append((label, round(float(impact), 4)))
    rows.sort(key=lambda item: abs(item[1]), reverse=True)

    payback = _payback_months(project.initial_investment, base_net)
    break_even = calculate_break_even_orders(price, params)
    revenue = base["monthly_revenue"]

    suggestions: List[str] = []
    if base_net < 0:
        suggestions.append(
            f"Monthly net profit is negative ({base_net:,.0f}) at {orders:.1f} orders/day. "
            "Reduce fixed costs or raise order volume before committing investment."
        )
    else:
        suggestions.append(
            f"Monthly net profit is positive ({base_net:,.0f}) under the current assumptions."
        )
    if payback >= PAYBACK_CAP_MONTHS:
        suggestions.append(
            "The initial investment is not recovered under current assumptions; "
            "revisit pricing, cost ratios or traffic forecasts."
        )
    elif payback > TARGET_PAYBACK_MONTHS:
        suggestions.append(
            f"Payback of {payback:.1f} months exceeds the {TARGET_PAYBACK_MONTHS:.0f}-month target; "
            "consider lowering the investment or improving margins."
        )
    if orders < break_even:
        suggestions.append(
            f"Forecast orders ({orders:.1f}/day) are below break-even volume "
            f"({break_even:.1f}/day); a gap of {break_even - orders:.1f} orders/day must be closed."
        )
    if revenue > 0:
        rent_share = project.monthly_rent / revenue
        if rent_share > BENCHMARK_RENT_SHARE_MAX:
            suggestions.append(
                f"Rent is {rent_share * 100:.1f}% of revenue, above the "
                f"{BENCHMARK_RENT_SHARE_MAX * 100:.0f}% benchmark; negotiate rent or improve sales density."
            )
        labor_share = project.monthly_labor_cost / revenue
        if labor_share > BENCHMARK_LABOR_SHARE_MAX:
            suggestions.append(
                f"Labour cost is {labor_share * 100:.1f}% of revenue, above the "
                f"{BENCHMARK_LABOR_SHARE_MAX * 100:.0f}% benchmark; optimise staffing schedules."
            )
    if project.ingredient_cost_ratio > BENCHMARK_INGREDIENT_MAX:
        suggestions.append(
            f"Ingredient cost ratio {project.ingredient_cost_ratio * 100:.1f}% exceeds the "
            f"{BENCHMARK_INGREDIENT_MAX * 100:.0f}% benchmark; review supplier pricing and bulk purchasing."
        )
    if rows:
        top_name, top_impact = rows[0]
        suggestions.append(
            f"Most sensitive driver: {top_name} ({top_impact:+.2f}% net profit for a 10% change); "
            "prioritise managing it."
        )

    return {
        "suggestions": suggestions,
        "sensitivity_analysis": rows,
    }
