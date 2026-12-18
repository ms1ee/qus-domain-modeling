"""Cost structure, contribution margin, profit, payback, break-even and sensitivity analysis."""
from __future__ import annotations

from typing import Dict, List, Tuple

from ..config import (
    DAYS_PER_MONTH,
    DEPRECIATION_YEARS,
    MAX_BREAK_EVEN_ORDERS,
    MAX_PAYBACK_MONTHS,
)
from ..core.project_models import Project
from .prediction_engine import category_weight

# Tiered cost structure: (minimum daily orders, ingredient cost multiplier).
INGREDIENT_TIERS = [(500.0, 0.90), (300.0, 0.95)]
# Delivery subsidy: platform fee rebate once monthly revenue reaches the threshold.
DELIVERY_SUBSIDY_THRESHOLD = 300000.0
DELIVERY_SUBSIDY_FACTOR = 0.85

GROSS_MARGIN_BENCHMARK = 0.60
PAYBACK_BENCHMARK_MONTHS = 24.0
SENSITIVITY_STEP = 0.10

PASSTHROUGH_KEYS = (
    "location_factor",
    "exposure",
    "category_match_score",
    "category_influence",
    "in_store_conversion",
    "order_conversion",
    "platform_subsidy_rate",
    "price_elasticity",
    "demand_multiplier",
    "original_avg_item_price",
    "predicted_monthly_orders",
    "fluctuation_curve",
)

# Factor label -> compute_financials input key.
SENSITIVITY_FACTORS = {
    "Average item price": "unit_price",
    "Daily order volume": "daily_orders",
    "Ingredient cost ratio": "ingredient_ratio",
    "Packaging cost ratio": "packaging_ratio",
    "Commission rate": "commission_rate",
    "Platform fee rate": "platform_fee_rate",
    "Monthly rent": "monthly_rent",
    "Monthly labor cost": "monthly_labor_cost",
    "Monthly marketing cost": "monthly_marketing_cost",
}


def ingredient_tier_factor(daily_orders: float) -> float:
    for threshold, factor in INGREDIENT_TIERS:
        if daily_orders >= threshold:
            return factor
    return 1.0


def compute_financials(
    *,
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
) -> dict:
    """Compute monthly financial results from explicit inputs."""
    monthly_revenue = daily_orders * unit_price * DAYS_PER_MONTH

    tier = ingredient_tier_factor(daily_orders)
    effective_ingredient = ingredient_ratio * tier
    fee_factor = DELIVERY_SUBSIDY_FACTOR if monthly_revenue >= DELIVERY_SUBSIDY_THRESHOLD else 1.0
    effective_platform_fee = platform_fee_rate * fee_factor

    variable_ratio = effective_ingredient + packaging_ratio + commission_rate + effective_platform_fee
    variable_costs = monthly_revenue * variable_ratio
    cogs = monthly_revenue * (effective_ingredient + packaging_ratio)
    gross_profit = monthly_revenue - cogs
    gross_margin = gross_profit / monthly_revenue if monthly_revenue > 0 else 0.0

    depreciation = initial_investment / (DEPRECIATION_YEARS * 12)
    fixed_costs = monthly_rent + monthly_labor_cost + monthly_marketing_cost + depreciation
    net_profit = monthly_revenue - variable_costs - fixed_costs

    contribution_per_order = unit_price * (1.0 - variable_ratio)
    if fixed_costs <= 0:
        break_even_orders = 0.0
    elif contribution_per_order <= 0:
        break_even_orders = MAX_BREAK_EVEN_ORDERS
    else:
        break_even_orders = min(
            fixed_costs / (DAYS_PER_MONTH * contribution_per_order), MAX_BREAK_EVEN_ORDERS
        )

    if initial_investment <= 0:
        payback = 0.0
    elif net_profit > 0:
        payback = min(initial_investment / net_profit, MAX_PAYBACK_MONTHS)
    else:
        payback = MAX_PAYBACK_MONTHS

    return {
        "monthly_revenue": monthly_revenue,
        "variable_costs_monthly": variable_costs,
        "fixed_costs_monthly": fixed_costs,
        "depreciation_monthly": depreciation,
        "gross_profit_monthly": gross_profit,
        "gross_profit_margin": gross_margin,
        "net_profit": net_profit,
        "payback_period_months": payback,
        "variable_cost_ratio": variable_ratio,
        "contribution_per_order": contribution_per_order,
        "break_even_daily_orders": break_even_orders,
        "effective_ingredient_ratio": effective_ingredient,
        "effective_platform_fee_rate": effective_platform_fee,
        "ingredient_tier_factor": tier,
    }


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Analyse cost structure and profitability for the predicted order volume."""
    daily_orders = float(prediction_results["predicted_daily_orders"])
    unit_price = float(prediction_results.get("customer_unit_price", project.avg_item_price))

    fin = compute_financials(
        daily_orders=daily_orders,
        unit_price=unit_price,
        ingredient_ratio=project.ingredient_cost_ratio,
        packaging_ratio=project.packaging_cost_ratio,
        commission_rate=project.commission_rate,
        platform_fee_rate=project.platform_fee_rate,
        monthly_rent=project.monthly_rent,
        monthly_labor_cost=project.monthly_labor_cost,
        monthly_marketing_cost=project.monthly_marketing_cost,
        initial_investment=project.initial_investment,
    )

    category_contribution = {
        name: round(fin["contribution_per_order"] * ratio * category_weight(name), 4)
        for name, ratio in project.categories.items()
    }

    result = {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": unit_price,
        "gross_profit_margin": fin["gross_profit_margin"],
        "net_profit": fin["net_profit"],
        "payback_period_months": fin["payback_period_months"],
        "monthly_revenue": fin["monthly_revenue"],
        "monthly_variable_costs": fin["variable_costs_monthly"],
        "fixed_costs_monthly": fin["fixed_costs_monthly"],
        "depreciation_monthly": fin["depreciation_monthly"],
        "gross_profit_monthly": fin["gross_profit_monthly"],
        "variable_cost_ratio": fin["variable_cost_ratio"],
        "contribution_per_order": fin["contribution_per_order"],
        "break_even_daily_orders": fin["break_even_daily_orders"],
        "effective_ingredient_ratio": fin["effective_ingredient_ratio"],
        "effective_platform_fee_rate": fin["effective_platform_fee_rate"],
        "ingredient_tier_factor": fin["ingredient_tier_factor"],
        "category_unit_contribution": category_contribution,
        "platform_subsidy_rate": float(prediction_results.get("platform_subsidy_rate", project.platform_subsidy_rate)),
    }
    for key in PASSTHROUGH_KEYS:
        if key in prediction_results:
            result[key] = prediction_results[key]
    return result


def _base_inputs(project: Project, analysis: dict) -> Dict[str, float]:
    return {
        "daily_orders": float(analysis["predicted_daily_orders"]),
        "unit_price": float(analysis["avg_item_price"]),
        "ingredient_ratio": float(project.ingredient_cost_ratio),
        "packaging_ratio": float(project.packaging_cost_ratio),
        "commission_rate": float(project.commission_rate),
        "platform_fee_rate": float(project.platform_fee_rate),
        "monthly_rent": float(project.monthly_rent),
        "monthly_labor_cost": float(project.monthly_labor_cost),
        "monthly_marketing_cost": float(project.monthly_marketing_cost),
        "initial_investment": float(project.initial_investment),
    }


def _pct_change(new: float, old: float) -> float:
    if abs(old) < 1e-9:
        return round(new - old, 2)
    return round((new - old) / abs(old) * 100.0, 2)


def _build_suggestions(project: Project, analysis: dict, net_changes: List[Tuple[str, float]]) -> List[str]:
    suggestions: List[str] = []
    margin = float(analysis["gross_profit_margin"])
    if margin < GROSS_MARGIN_BENCHMARK:
        suggestions.append(
            f"Gross profit margin {margin * 100:.1f}% is below the "
            f"{GROSS_MARGIN_BENCHMARK * 100:.0f}% benchmark: negotiate bulk ingredient purchasing, "
            "tighten portion control or review menu pricing."
        )
    else:
        suggestions.append(
            f"Gross profit margin {margin * 100:.1f}% meets the "
            f"{GROSS_MARGIN_BENCHMARK * 100:.0f}% benchmark."
        )

    net = float(analysis["net_profit"])
    if net <= 0:
        suggestions.append(
            "Monthly net profit is not positive at current assumptions: reduce rent or labor "
            "costs, improve order volume or lower the platform subsidy."
        )

    payback = float(analysis["payback_period_months"])
    if payback >= MAX_PAYBACK_MONTHS:
        suggestions.append("The store does not pay back its initial investment under current assumptions.")
    elif payback > PAYBACK_BENCHMARK_MONTHS:
        suggestions.append(
            f"Payback period of {payback:.1f} months exceeds the {PAYBACK_BENCHMARK_MONTHS:.0f}-month "
            "target: consider cutting initial investment or raising profitability."
        )

    if analysis["break_even_daily_orders"] > analysis["predicted_daily_orders"]:
        suggestions.append(
            f"Predicted orders ({analysis['predicted_daily_orders']:.1f}/day) are below the break-even "
            f"volume ({analysis['break_even_daily_orders']:.1f}/day): improve exposure or conversion."
        )

    revenue = float(analysis["monthly_revenue"])
    if revenue > 0 and project.monthly_rent / revenue > 0.15:
        suggestions.append(
            f"Rent takes {project.monthly_rent / revenue * 100:.1f}% of revenue, above the 15% guideline."
        )

    if project.platform_subsidy_rate > 0.10:
        suggestions.append(
            f"Platform subsidy rate of {project.platform_subsidy_rate * 100:.1f}% erodes unit price; "
            "review subsidy participation."
        )

    if net_changes:
        top_label, top_pct = max(net_changes, key=lambda item: abs(item[1]))
        suggestions.append(
            f"Most sensitive factor: {top_label} (a {SENSITIVITY_STEP * 100:.0f}% change moves net profit "
            f"by {top_pct:+.2f}%); manage it closely."
        )
    return suggestions


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Run one-at-a-time sensitivity analysis and derive suggestions.

    Returns:
        "suggestions": list of recommendation strings.
        "sensitivity_analysis": (factor, % change in net profit for +10% factor) sorted by impact.
        "break_even_sensitivity": (factor, % change in break-even daily orders for +10% factor).
    """
    base = _base_inputs(project, analysis_results)
    base_fin = compute_financials(**base)
    base_net = base_fin["net_profit"]
    base_break_even = base_fin["break_even_daily_orders"]

    net_changes: List[Tuple[str, float]] = []
    break_even_changes: List[Tuple[str, float]] = []
    for label, key in SENSITIVITY_FACTORS.items():
        shifted = dict(base)
        shifted[key] = base[key] * (1.0 + SENSITIVITY_STEP)
        fin = compute_financials(**shifted)
        net_changes.append((label, _pct_change(fin["net_profit"], base_net)))
        break_even_changes.append((label, _pct_change(fin["break_even_daily_orders"], base_break_even)))

    net_changes.sort(key=lambda item: abs(item[1]), reverse=True)
    break_even_changes.sort(key=lambda item: abs(item[1]), reverse=True)

    return {
        "suggestions": _build_suggestions(project, analysis_results, net_changes),
        "sensitivity_analysis": net_changes,
        "break_even_sensitivity": break_even_changes,
    }
