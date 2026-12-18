"""Cost structure, contribution margin, profit, break-even and sensitivity analysis."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Mapping, Tuple

from ..core.project_models import Project

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
# (monthly ingredient spend threshold, discount rate); checked from highest to lowest.
INGREDIENT_BULK_TIERS: Tuple[Tuple[float, float], ...] = ((100000.0, 0.08), (50000.0, 0.05))
DELIVERY_SUBSIDY_ORDER_THRESHOLD = 300
DELIVERY_SUBSIDY_REDUCTION = 0.20
SENSITIVITY_STEP = 0.10
TARGET_PAYBACK_MONTHS = 24.0
MAX_SUGGESTIONS = 5

BENCHMARK_RATIOS: Dict[str, float] = {
    "food_and_packaging": 0.38,
    "rent": 0.12,
    "labor": 0.25,
    "marketing": 0.05,
    "platform_and_commission": 0.12,
}

SENSITIVITY_FACTORS: Tuple[Tuple[str, str], ...] = (
    ("avg_item_price", "price"),
    ("daily_orders", "daily_orders"),
    ("ingredient_cost_ratio", "ingredient_cost_ratio"),
    ("packaging_cost_ratio", "packaging_cost_ratio"),
    ("commission_rate", "commission_rate"),
    ("platform_fee_rate", "platform_fee_rate"),
    ("monthly_rent", "monthly_rent"),
    ("monthly_labor_cost", "monthly_labor_cost"),
    ("monthly_marketing_cost", "monthly_marketing_cost"),
    ("initial_investment", "initial_investment"),
)


def _round_value(value: Any, digits: int = 2) -> Any:
    if isinstance(value, float) and math.isfinite(value):
        return round(value, digits)
    return value


def apply_tiered_cost_rules(
    monthly_ingredient_base: float, daily_orders: float, platform_fee_rate: float
) -> Tuple[float, float, List[str]]:
    """Apply tiered cost structures.

    Returns (ingredient discount rate, effective platform fee rate, applied rule descriptions).
    """
    applied: List[str] = []
    discount = 0.0
    for threshold, rate in INGREDIENT_BULK_TIERS:
        if monthly_ingredient_base >= threshold:
            discount = rate
            applied.append(
                f"Bulk purchasing: {rate:.0%} ingredient discount "
                f"(monthly ingredient spend >= {threshold:,.0f} CNY)"
            )
            break
    fee_rate = platform_fee_rate
    if daily_orders >= DELIVERY_SUBSIDY_ORDER_THRESHOLD:
        fee_rate = platform_fee_rate * (1.0 - DELIVERY_SUBSIDY_REDUCTION)
        applied.append(
            f"Delivery subsidy: platform fee reduced by {DELIVERY_SUBSIDY_REDUCTION:.0%} "
            f"(daily orders >= {DELIVERY_SUBSIDY_ORDER_THRESHOLD})"
        )
    return discount, fee_rate, applied


def financial_model(params: Mapping[str, float]) -> Dict[str, Any]:
    """Compute monthly financials from a parameter set.

    Required keys: daily_orders, price, ingredient_cost_ratio, packaging_cost_ratio,
    commission_rate, platform_fee_rate, monthly_rent, monthly_labor_cost,
    monthly_marketing_cost, initial_investment.
    """
    orders = max(0.0, float(params["daily_orders"]))
    price = max(0.0, float(params["price"]))
    ingredient_ratio = max(0.0, float(params["ingredient_cost_ratio"]))
    packaging_ratio = max(0.0, float(params["packaging_cost_ratio"]))
    commission_rate = max(0.0, float(params["commission_rate"]))
    platform_fee = max(0.0, float(params["platform_fee_rate"]))
    rent = max(0.0, float(params["monthly_rent"]))
    labor = max(0.0, float(params["monthly_labor_cost"]))
    marketing = max(0.0, float(params["monthly_marketing_cost"]))
    investment = max(0.0, float(params["initial_investment"]))

    revenue = orders * price * DAYS_PER_MONTH
    discount, platform_rate, applied = apply_tiered_cost_rules(
        revenue * ingredient_ratio, orders, platform_fee
    )
    effective_ingredient_ratio = ingredient_ratio * (1.0 - discount)
    variable_ratio = effective_ingredient_ratio + packaging_ratio + commission_rate + platform_rate

    ingredient_cost = revenue * effective_ingredient_ratio
    packaging_cost = revenue * packaging_ratio
    commission_cost = revenue * commission_rate
    platform_cost = revenue * platform_rate
    variable_cost = ingredient_cost + packaging_cost + commission_cost + platform_cost

    depreciation = investment / DEPRECIATION_MONTHS
    fixed_cost = rent + labor + marketing + depreciation

    gross_profit = revenue - ingredient_cost - packaging_cost
    gross_margin = gross_profit / revenue if revenue > 0 else 0.0
    net_profit = revenue - variable_cost - fixed_cost

    unit_contribution = price * (1.0 - variable_ratio)
    contribution_ratio = 1.0 - variable_ratio
    payback = investment / net_profit if net_profit > 0 else float("inf")
    break_even_orders = (
        fixed_cost / (unit_contribution * DAYS_PER_MONTH) if unit_contribution > 0 else float("inf")
    )

    return {
        "daily_orders": orders,
        "price": price,
        "monthly_revenue": revenue,
        "monthly_ingredient_cost": ingredient_cost,
        "monthly_packaging_cost": packaging_cost,
        "monthly_commission": commission_cost,
        "monthly_platform_fee": platform_cost,
        "monthly_variable_cost": variable_cost,
        "monthly_depreciation": depreciation,
        "monthly_rent": rent,
        "monthly_labor_cost": labor,
        "monthly_marketing_cost": marketing,
        "monthly_fixed_cost": fixed_cost,
        "gross_profit_margin": gross_margin,
        "net_profit": net_profit,
        "payback_period_months": payback,
        "unit_contribution": unit_contribution,
        "contribution_margin_ratio": contribution_ratio,
        "variable_cost_ratio": variable_ratio,
        "break_even_daily_orders": break_even_orders,
        "applied_tiered_rules": applied,
    }


def _base_params(project: Project, orders: float, price: float) -> Dict[str, float]:
    return {
        "daily_orders": orders,
        "price": price,
        "ingredient_cost_ratio": project.ingredient_cost_ratio,
        "packaging_cost_ratio": project.packaging_cost_ratio,
        "commission_rate": project.commission_rate,
        "platform_fee_rate": project.platform_fee_rate,
        "monthly_rent": project.monthly_rent,
        "monthly_labor_cost": project.monthly_labor_cost,
        "monthly_marketing_cost": project.monthly_marketing_cost,
        "initial_investment": project.initial_investment,
    }


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Analyse cost structure and profitability for the predicted order volume.

    Returned keys include "predicted_daily_orders", "avg_item_price" (the customer
    unit price after platform subsidy used in calculations), "gross_profit_margin"
    (fraction), "net_profit" (CNY per month), and "payback_period_months"
    (float('inf') when the store never pays back). No value is None.
    """
    orders = float(prediction_results.get("predicted_daily_orders", prediction_results.get("daily_orders", 0.0)))
    price = float(prediction_results.get("customer_unit_price", project.avg_item_price))
    model = financial_model(_base_params(project, orders, price))

    result: Dict[str, Any] = {
        "predicted_daily_orders": round(orders, 2),
        "avg_item_price": round(price, 2),
        "gross_profit_margin": round(model["gross_profit_margin"], 4),
        "net_profit": round(model["net_profit"], 2),
        "payback_period_months": _round_value(model["payback_period_months"], 2),
    }
    for key, value in model.items():
        if key in result:
            continue
        if key == "applied_tiered_rules":
            result[key] = list(value)
        else:
            result[key] = _round_value(value, 4 if key == "contribution_margin_ratio" or key == "variable_cost_ratio" else 2)
    result["prediction_results"] = dict(prediction_results)
    return result


def _build_suggestions(project: Project, model: Dict[str, Any]) -> List[str]:
    revenue = model["monthly_revenue"]
    if revenue <= 0:
        return [
            "Projected revenue is zero: verify exposure, conversion and pricing inputs "
            "before making any operational change."
        ]

    areas: List[Tuple[float, str]] = []

    def add(severity: float, text: str) -> None:
        if severity > 1.0:
            areas.append((severity, text))

    food_ratio = (model["monthly_ingredient_cost"] + model["monthly_packaging_cost"]) / revenue
    bench = BENCHMARK_RATIOS["food_and_packaging"]
    add(
        food_ratio / bench,
        f"Food and packaging cost is {food_ratio:.1%} of revenue (benchmark {bench:.0%}): "
        "negotiate bulk purchasing, standardise portions and reduce waste.",
    )

    rent_ratio = project.monthly_rent / revenue
    bench = BENCHMARK_RATIOS["rent"]
    add(
        rent_ratio / bench,
        f"Rent is {rent_ratio:.1%} of revenue (benchmark {bench:.0%}): renegotiate the lease "
        "or improve sales density.",
    )

    labor_ratio = project.monthly_labor_cost / revenue
    bench = BENCHMARK_RATIOS["labor"]
    add(
        labor_ratio / bench,
        f"Labor cost is {labor_ratio:.1%} of revenue (benchmark {bench:.0%}): optimise "
        "scheduling around peak hours and cross-train core staff.",
    )

    marketing_ratio = project.monthly_marketing_cost / revenue
    bench = BENCHMARK_RATIOS["marketing"]
    add(
        marketing_ratio / bench,
        f"Marketing spend is {marketing_ratio:.1%} of revenue (benchmark {bench:.0%}): "
        "shift promotion budget toward high-conversion channels.",
    )

    platform_ratio = (model["monthly_commission"] + model["monthly_platform_fee"]) / revenue
    bench = BENCHMARK_RATIOS["platform_and_commission"]
    add(
        platform_ratio / bench,
        f"Commission and platform fees are {platform_ratio:.1%} of revenue (benchmark {bench:.0%}): "
        "use platform membership and delivery subsidy thresholds.",
    )

    payback = model["payback_period_months"]
    if math.isfinite(payback):
        add(
            payback / TARGET_PAYBACK_MONTHS,
            f"Payback period is {payback:.1f} months (target {TARGET_PAYBACK_MONTHS:.0f}): "
            "reduce initial investment or lift margins.",
        )
    else:
        add(
            3.0,
            "The store never pays back under current assumptions: reduce initial investment "
            "or raise daily orders and average price.",
        )

    break_even = model["break_even_daily_orders"]
    orders = model["daily_orders"]
    if math.isfinite(break_even):
        if orders > 0:
            add(
                break_even / orders,
                f"Break-even needs {break_even:.1f} orders/day versus a forecast of {orders:.1f}: "
                "increase traffic or average ticket size.",
            )
    else:
        add(3.0, "Unit contribution is not positive: review pricing and variable cost ratios.")

    if len(project.categories) < 3:
        add(
            1.2,
            "The category mix is narrow: add complementary categories to lift in-store conversion.",
        )

    areas.sort(key=lambda item: item[0], reverse=True)
    if not areas:
        return ["All monitored metrics are within industry benchmarks; keep monitoring monthly."]
    count = min(MAX_SUGGESTIONS, len(areas))
    return [text for _, text in areas[:count]]


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank the factors affecting monthly net profit and generate improvement suggestions.

    Each factor is raised by 10%; the absolute change in monthly net profit is the impact.
    Returns {"sensitivity_analysis": [(factor name, impact), ...] sorted descending,
             "suggestions": [str, ...]}.
    """
    orders = float(analysis_results.get("predicted_daily_orders", analysis_results.get("daily_orders", 0.0)))
    price = float(analysis_results.get("avg_item_price", project.avg_item_price))
    base = _base_params(project, orders, price)
    model = financial_model(base)
    base_net = model["net_profit"]

    impacts: List[Tuple[str, float]] = []
    for name, key in SENSITIVITY_FACTORS:
        perturbed = dict(base)
        perturbed[key] = base[key] * (1.0 + SENSITIVITY_STEP)
        new_net = financial_model(perturbed)["net_profit"]
        impacts.append((name, round(abs(new_net - base_net), 2)))
    impacts.sort(key=lambda item: item[1], reverse=True)

    return {
        "sensitivity_analysis": impacts,
        "suggestions": _build_suggestions(project, model),
    }
