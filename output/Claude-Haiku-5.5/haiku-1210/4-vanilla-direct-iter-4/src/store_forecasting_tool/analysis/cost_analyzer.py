"""Cost structure, contribution margin, break-even, payback and sensitivity analysis."""

from __future__ import annotations

import math
from typing import Any, Callable, Dict, List, Tuple

from ..core.project_models import Project
from .prediction_engine import customer_unit_price, predict_daily_orders

# Tiered cost structures: (minimum daily orders, rate).
INGREDIENT_TIERS: Tuple[Tuple[float, float], ...] = ((500.0, 0.06), (300.0, 0.03))  # bulk purchase discount
PLATFORM_FEE_TIERS: Tuple[Tuple[float, float], ...] = ((500.0, 0.15), (300.0, 0.08))  # platform fee rebate

# Relative menu price index by category (default 1.0 for unknown categories).
CATEGORY_PRICE_INDEX: Dict[str, float] = {
    "staple": 0.80,
    "main": 1.00,
    "set_meal": 1.30,
    "snack": 0.60,
    "dessert": 0.70,
    "drink": 0.50,
}

GROSS_MARGIN_BENCHMARK = 0.55
LABOR_RATIO_BENCHMARK = 0.25
RENT_RATIO_BENCHMARK = 0.12
PLATFORM_COST_BENCHMARK = 0.25
PAYBACK_BENCHMARK_MONTHS = 24.0
SENSITIVITY_STEP = 0.10


def _key(text: str) -> str:
    return str(text).strip().lower().replace(" ", "_").replace("-", "_")


def _tier_rate(volume: float, tiers: Tuple[Tuple[float, float], ...]) -> float:
    for threshold, rate in tiers:
        if volume >= threshold:
            return rate
    return 0.0


def _economics(params: Dict[str, float]) -> Dict[str, float]:
    """Monthly economics for a set of parameters (used by analysis and sensitivity)."""
    orders = float(params["orders_per_day"])
    price = float(params["unit_price"])
    base_price = float(params["cost_base_price"])
    days = float(params["operating_days"])

    ingredient_discount = _tier_rate(orders, INGREDIENT_TIERS)
    platform_rebate = _tier_rate(orders, PLATFORM_FEE_TIERS)

    ingredient = base_price * params["ingredient_cost_ratio"] * (1.0 - ingredient_discount)
    packaging = base_price * params["packaging_cost_ratio"]
    commission = price * params["commission_rate"]
    platform_fee = price * params["platform_fee_rate"] * (1.0 - platform_rebate)
    variable_per_order = ingredient + packaging + commission + platform_fee
    contribution_per_order = price - variable_per_order

    monthly_revenue = orders * price * days
    monthly_cogs = orders * (ingredient + packaging) * days
    gross_profit = monthly_revenue - monthly_cogs
    monthly_variable = orders * variable_per_order * days

    rent = float(params["monthly_rent"])
    labor = float(params["monthly_labor_cost"])
    marketing = float(params["monthly_marketing_cost"])
    depreciation = float(params["monthly_depreciation"])
    fixed = rent + labor + marketing + depreciation

    net_profit = monthly_revenue - monthly_variable - fixed
    gross_margin = gross_profit / monthly_revenue if monthly_revenue > 0 else 0.0
    net_margin = net_profit / monthly_revenue if monthly_revenue > 0 else 0.0

    if contribution_per_order > 0 and days > 0:
        break_even = fixed / (contribution_per_order * days)
    else:
        break_even = math.inf

    return {
        "ingredient_cost_per_order": ingredient,
        "packaging_cost_per_order": packaging,
        "commission_per_order": commission,
        "platform_fee_per_order": platform_fee,
        "variable_cost_per_order": variable_per_order,
        "contribution_per_order": contribution_per_order,
        "contribution_margin_ratio": contribution_per_order / price if price > 0 else 0.0,
        "monthly_revenue": monthly_revenue,
        "gross_profit": gross_profit,
        "gross_profit_margin": gross_margin,
        "monthly_variable_cost": monthly_variable,
        "monthly_fixed_cost": fixed,
        "net_profit": net_profit,
        "net_profit_margin": net_margin,
        "break_even_orders_per_day": break_even,
        "ingredient_discount_rate": ingredient_discount,
        "platform_rebate_rate": platform_rebate,
    }


def _payback_months(initial_investment: float, net_profit: float) -> float:
    """Payback in months; infinity when the store never pays back."""
    if net_profit <= 0:
        return math.inf
    if initial_investment <= 0:
        return 0.0
    return initial_investment / net_profit


def build_economic_params(project: Project, prediction_results: Dict[str, Any]) -> Dict[str, float]:
    """Assemble the economic parameter set from a project and its forecast."""
    return {
        "orders_per_day": float(prediction_results["predicted_daily_orders"]),
        "unit_price": float(prediction_results.get("customer_unit_price", customer_unit_price(project))),
        "cost_base_price": float(project.avg_item_price),
        "ingredient_cost_ratio": float(project.ingredient_cost_ratio),
        "packaging_cost_ratio": float(project.packaging_cost_ratio),
        "commission_rate": float(project.commission_rate),
        "platform_fee_rate": float(project.platform_fee_rate),
        "monthly_rent": float(project.monthly_rent),
        "monthly_labor_cost": float(project.monthly_labor_cost),
        "monthly_marketing_cost": float(project.monthly_marketing_cost),
        "monthly_depreciation": float(project.monthly_depreciation),
        "operating_days": float(project.operating_days),
    }


def _category_contributions(project: Project, params: Dict[str, float]) -> Dict[str, float]:
    """Unit contribution per category, using category price indices."""
    result: Dict[str, float] = {}
    for name in project.categories:
        index = CATEGORY_PRICE_INDEX.get(_key(name), 1.0)
        base_price = project.avg_item_price * index
        price = base_price * (1.0 - project.platform_subsidy_rate)
        cat_params = dict(params, cost_base_price=base_price, unit_price=price)
        result[name] = _economics(cat_params)["contribution_per_order"]
    return result


def analyze_costs_and_profits(project: Project, prediction_results: Dict[str, Any]) -> Dict[str, Any]:
    """Analyze costs, margins, profit, payback and break-even for a project."""
    params = build_economic_params(project, prediction_results)
    econ = _economics(params)
    payback = _payback_months(project.initial_investment, econ["net_profit"])
    revenue = econ["monthly_revenue"]
    labor_share = params["monthly_labor_cost"] / revenue if revenue > 0 else math.inf
    rent_share = params["monthly_rent"] / revenue if revenue > 0 else math.inf

    return {
        "predicted_daily_orders": params["orders_per_day"],
        "avg_item_price": project.avg_item_price,
        "customer_unit_price": params["unit_price"],
        "gross_profit_margin": econ["gross_profit_margin"],
        "gross_profit": econ["gross_profit"],
        "net_profit": econ["net_profit"],
        "net_profit_margin": econ["net_profit_margin"],
        "payback_period_months": payback,
        "initial_investment": project.initial_investment,
        "operating_days": params["operating_days"],
        "monthly_revenue": econ["monthly_revenue"],
        "monthly_variable_cost": econ["monthly_variable_cost"],
        "monthly_fixed_cost": econ["monthly_fixed_cost"],
        "fixed_cost_breakdown": {
            "rent": params["monthly_rent"],
            "labor": params["monthly_labor_cost"],
            "marketing": params["monthly_marketing_cost"],
            "depreciation": params["monthly_depreciation"],
        },
        "cost_structure_per_order": {
            "ingredient": econ["ingredient_cost_per_order"],
            "packaging": econ["packaging_cost_per_order"],
            "commission": econ["commission_per_order"],
            "platform_fee": econ["platform_fee_per_order"],
        },
        "variable_cost_per_order": econ["variable_cost_per_order"],
        "contribution_per_order": econ["contribution_per_order"],
        "contribution_margin_ratio": econ["contribution_margin_ratio"],
        "category_contribution": _category_contributions(project, params),
        "break_even_orders_per_day": econ["break_even_orders_per_day"],
        "ingredient_discount_rate": econ["ingredient_discount_rate"],
        "platform_rebate_rate": econ["platform_rebate_rate"],
        "labor_revenue_ratio": labor_share,
        "rent_revenue_ratio": rent_share,
        "economic_params": params,
    }


def compute_break_even_curve(analysis_results: Dict[str, Any], points: int = 50) -> Dict[str, Any]:
    """Revenue and total cost curves against daily order volume."""
    params = analysis_results["economic_params"]
    econ = _economics(params)
    price = params["unit_price"]
    days = params["operating_days"]
    variable = econ["variable_cost_per_order"]
    fixed = econ["monthly_fixed_cost"]
    break_even = econ["break_even_orders_per_day"]
    current = params["orders_per_day"]

    upper_candidates = [current * 2.0, 10.0]
    if math.isfinite(break_even):
        upper_candidates.append(break_even * 1.5)
    upper = max(upper_candidates)
    step = upper / points if points > 0 else upper

    orders = [step * i for i in range(points + 1)]
    revenue = [q * price * days for q in orders]
    total_cost = [fixed + q * variable * days for q in orders]
    return {
        "orders": orders,
        "revenue": revenue,
        "total_cost": total_cost,
        "break_even_orders_per_day": break_even,
        "current_orders": current,
    }


def _apply_price(params: Dict[str, float], mult: float) -> Dict[str, float]:
    updated = dict(params)
    updated["cost_base_price"] *= mult
    updated["unit_price"] *= mult
    return updated


def _apply_key(key: str) -> Callable[[Dict[str, float], float], Dict[str, float]]:
    def apply(params: Dict[str, float], mult: float) -> Dict[str, float]:
        updated = dict(params)
        updated[key] *= mult
        return updated
    return apply


SENSITIVITY_FACTORS: List[Tuple[str, Callable[[Dict[str, float], float], Dict[str, float]]]] = [
    ("Average item price", _apply_price),
    ("Daily order volume", _apply_key("orders_per_day")),
    ("Ingredient cost ratio", _apply_key("ingredient_cost_ratio")),
    ("Packaging cost ratio", _apply_key("packaging_cost_ratio")),
    ("Commission rate", _apply_key("commission_rate")),
    ("Platform fee rate", _apply_key("platform_fee_rate")),
    ("Monthly rent", _apply_key("monthly_rent")),
    ("Monthly labor cost", _apply_key("monthly_labor_cost")),
    ("Monthly marketing cost", _apply_key("monthly_marketing_cost")),
]


def _build_suggestions(
    project: Project,
    analysis_results: Dict[str, Any],
    ranking: List[Tuple[str, float]],
) -> List[str]:
    candidates: List[str] = []
    gross_margin = analysis_results["gross_profit_margin"]
    if gross_margin < GROSS_MARGIN_BENCHMARK:
        candidates.append(
            f"Gross margin is {gross_margin:.1%}, below the {GROSS_MARGIN_BENCHMARK:.0%} benchmark: "
            "tighten portion control, renegotiate supplier prices, or revise prices on high-cost items."
        )

    labor_ratio = analysis_results["labor_revenue_ratio"]
    if math.isfinite(labor_ratio) and labor_ratio > LABOR_RATIO_BENCHMARK:
        candidates.append(
            f"Labor cost is {labor_ratio:.1%} of revenue (benchmark {LABOR_RATIO_BENCHMARK:.0%}): "
            "align shift scheduling with the weekday, weekend and holiday demand curves."
        )

    rent_ratio = analysis_results["rent_revenue_ratio"]
    if math.isfinite(rent_ratio) and rent_ratio > RENT_RATIO_BENCHMARK:
        candidates.append(
            f"Rent is {rent_ratio:.1%} of revenue (benchmark {RENT_RATIO_BENCHMARK:.0%}): "
            "renegotiate the lease or evaluate a lower-cost location."
        )

    platform_cost = project.commission_rate + project.platform_fee_rate * (
        1.0 - analysis_results["platform_rebate_rate"]
    )
    if platform_cost > PLATFORM_COST_BENCHMARK:
        candidates.append(
            f"Platform commission and fees total {platform_cost:.1%} of price: push direct ordering "
            "channels and use volume tiers to earn fee rebates."
        )

    payback = analysis_results["payback_period_months"]
    if not math.isfinite(payback):
        candidates.append(
            "The store does not pay back under current assumptions: reduce fixed costs or "
            "raise contribution per order before committing the initial investment."
        )
    elif payback > PAYBACK_BENCHMARK_MONTHS:
        candidates.append(
            f"Payback is {payback:.1f} months, above the {PAYBACK_BENCHMARK_MONTHS:.0f}-month target: "
            "reduce initial investment or improve monthly net profit."
        )

    break_even = analysis_results["break_even_orders_per_day"]
    orders = analysis_results["predicted_daily_orders"]
    if math.isfinite(break_even) and orders < break_even * 1.2:
        candidates.append(
            f"Forecast volume ({orders:.1f} orders/day) is within 20% of break-even "
            f"({break_even:.1f} orders/day): build traffic through exposure and promotions."
        )

    if ranking:
        candidates.append(
            f"The most sensitive profit driver is '{ranking[0][0]}': monitor it weekly and set alert thresholds."
        )

    fallbacks = [
        "Concentrate promotion spend on weekend and holiday peaks, where the demand curve is highest.",
        "Grow higher-contribution categories in the menu mix to lift unit contribution.",
        "Review the platform subsidy rate: each extra point of subsidy trades margin for order volume.",
        "Compare actual orders with the forecast every month and recalibrate the conversion assumptions.",
    ]
    for item in fallbacks:
        if len(candidates) >= 5:
            break
        candidates.append(item)
    while len(candidates) < 3:
        candidates.append("Maintain current operating standards and review cost ratios quarterly.")
    return candidates[:5]


def perform_sensitivity_analysis(project: Project, analysis_results: Dict[str, Any]) -> Dict[str, Any]:
    """Rank profit drivers by impact and generate 3-5 improvement suggestions."""
    if "economic_params" in analysis_results:
        params = dict(analysis_results["economic_params"])
    else:
        params = build_economic_params(project, predict_daily_orders(project))

    ranking: List[Tuple[str, float]] = []
    for label, apply in SENSITIVITY_FACTORS:
        up = _economics(apply(params, 1.0 + SENSITIVITY_STEP))["net_profit"]
        down = _economics(apply(params, 1.0 - SENSITIVITY_STEP))["net_profit"]
        swing = abs(up - down) / 2.0
        ranking.append((label, float(swing)))
    ranking.sort(key=lambda item: item[1], reverse=True)

    suggestions = _build_suggestions(project, analysis_results, ranking)
    return {
        "suggestions": suggestions,
        "sensitivity_analysis": ranking,
    }
