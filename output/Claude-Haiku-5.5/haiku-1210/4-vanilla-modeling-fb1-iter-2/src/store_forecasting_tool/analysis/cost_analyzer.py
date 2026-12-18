"""Cost structure, contribution margin, break-even and sensitivity analysis."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Tuple

from ..core.project_models import PROJECT_FIELDS, Project
from ..core.validation import get_benchmark
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
NEVER_PAYBACK_MONTHS = 999.0
UNREACHABLE_DAILY_ORDERS = 9_999_999.0
SCENARIO_STEPS = 12
SENSITIVITY_SHIFT = 0.10

FIXED_COMPONENTS = ("rent", "labor", "marketing", "depreciation")
VARIABLE_COMPONENTS = ("ingredient", "packaging", "commission", "platform_fee")


@dataclass(frozen=True)
class TieredCostRule:
    """Volume-tiered cost rule: discount applies once monthly orders reach the threshold."""

    threshold: float
    discount_rate: float
    applies_to: str


TIERED_COST_RULES = (
    TieredCostRule(threshold=3000.0, discount_rate=0.03, applies_to="ingredient_cost_ratio"),
    TieredCostRule(threshold=6000.0, discount_rate=0.06, applies_to="ingredient_cost_ratio"),
    TieredCostRule(threshold=5000.0, discount_rate=0.02, applies_to="platform_fee_rate"),
)

SENSITIVITY_FACTORS = (
    ("avg_item_price", "Average item price"),
    ("daily_customers", "Daily passing customers"),
    ("conversion_rate", "In-store conversion rate"),
    ("ingredient_cost_ratio", "Ingredient cost ratio"),
    ("packaging_cost_ratio", "Packaging cost ratio"),
    ("commission_rate", "Platform commission rate"),
    ("platform_fee_rate", "Platform fee rate"),
    ("monthly_rent", "Monthly rent"),
    ("monthly_labor_cost", "Monthly labor cost"),
    ("monthly_marketing_cost", "Monthly marketing cost"),
    ("platform_subsidy_rate", "Platform subsidy rate"),
    ("price_elasticity_coefficient", "Price elasticity coefficient"),
    ("category_influence_factor", "Category influence factor"),
)


def _effective_rate(project: Project, monthly_orders: float, field: str) -> float:
    """Apply the best tier discount reached by the monthly order volume."""
    discount = 0.0
    for rule in TIERED_COST_RULES:
        if rule.applies_to == field and monthly_orders >= rule.threshold:
            discount = max(discount, rule.discount_rate)
    return float(getattr(project, field)) * (1.0 - discount)


def _monthly_model(project: Project, daily_orders: float) -> Dict[str, Any]:
    subsidy = project.forecast_model.platform_subsidy_rate
    unit_price = project.avg_item_price * (1.0 - subsidy)
    monthly_orders = daily_orders * DAYS_PER_MONTH

    ingredient_rate = _effective_rate(project, monthly_orders, "ingredient_cost_ratio")
    platform_rate = _effective_rate(project, monthly_orders, "platform_fee_rate")

    per_order = {
        "ingredient": unit_price * ingredient_rate,
        "packaging": unit_price * project.packaging_cost_ratio,
        "commission": unit_price * project.commission_rate,
        "platform_fee": unit_price * platform_rate,
    }
    variable_per_order = sum(per_order.values())
    monthly_revenue = monthly_orders * unit_price

    components: Dict[str, float] = {key: monthly_orders * value for key, value in per_order.items()}
    components["rent"] = project.monthly_rent
    components["labor"] = project.monthly_labor_cost
    components["marketing"] = project.monthly_marketing_cost
    components["depreciation"] = project.initial_investment / DEPRECIATION_MONTHS

    fixed_total = sum(components[key] for key in FIXED_COMPONENTS)
    variable_total = sum(components[key] for key in VARIABLE_COMPONENTS)
    net_profit = monthly_revenue - variable_total - fixed_total

    cogs = components["ingredient"] + components["packaging"]
    gross_profit = monthly_revenue - cogs
    gross_margin = gross_profit / monthly_revenue if monthly_revenue > 0 else 0.0

    return {
        "unit_price": unit_price,
        "monthly_orders": monthly_orders,
        "monthly_revenue": monthly_revenue,
        "variable_cost_per_order": variable_per_order,
        "contribution_per_order": unit_price - variable_per_order,
        "monthly_cost_components": components,
        "fixed_total": fixed_total,
        "variable_total": variable_total,
        "net_profit": net_profit,
        "gross_profit": gross_profit,
        "gross_margin": gross_margin,
        "effective_ingredient_cost_ratio": ingredient_rate,
        "effective_platform_fee_rate": platform_rate,
    }


def _scenarios(model: Dict[str, Any], daily_orders: float, break_even_daily: float) -> List[Dict[str, float]]:
    unit_price = model["unit_price"]
    variable_per_order = model["variable_cost_per_order"]
    fixed_total = model["fixed_total"]

    top = daily_orders * 2.0
    if break_even_daily < UNREACHABLE_DAILY_ORDERS:
        top = max(top, break_even_daily * 1.5)
    top = max(top, 1.0)

    scenarios: List[Dict[str, float]] = []
    for step in range(SCENARIO_STEPS + 1):
        volume = top * step / SCENARIO_STEPS
        monthly_orders = volume * DAYS_PER_MONTH
        revenue = monthly_orders * unit_price
        total_cost = monthly_orders * variable_per_order + fixed_total
        scenarios.append(
            {
                "order_volume": round(volume, 2),
                "revenue": revenue,
                "total_cost": total_cost,
                "profit": revenue - total_cost,
            }
        )
    return scenarios


def _category_shares(project: Project) -> Dict[str, float]:
    total = sum(max(value, 0.0) for value in project.categories.values())
    if total <= 0:
        return {"General": 1.0}
    return {name: max(value, 0.0) / total for name, value in project.categories.items()}


def analyze_costs_and_profits(project: Project, prediction_results: Dict) -> Dict:
    """Cost structure, profitability, payback and break-even analysis for a forecast."""
    daily_orders = float(prediction_results["predicted_daily_orders"])
    model = _monthly_model(project, daily_orders)

    contribution = model["contribution_per_order"]
    unit_price = model["unit_price"]
    if contribution > 0:
        break_even_daily = model["fixed_total"] / contribution / DAYS_PER_MONTH
    else:
        break_even_daily = UNREACHABLE_DAILY_ORDERS
    break_even_daily = float(break_even_daily)

    net_profit = model["net_profit"]
    if net_profit > 0:
        if project.initial_investment > 0:
            payback = min(project.initial_investment / net_profit, NEVER_PAYBACK_MONTHS)
        else:
            payback = 0.0
    else:
        payback = NEVER_PAYBACK_MONTHS

    contribution_margin_rate = contribution / unit_price if unit_price > 0 else 0.0
    category_rows = [
        {
            "category": name,
            "share": share,
            "monthly_contribution": model["monthly_orders"] * share * contribution,
            "unit_contribution": contribution,
            "contribution_margin_rate": contribution_margin_rate,
        }
        for name, share in _category_shares(project).items()
    ]

    fixed_breakdown = {key: model["monthly_cost_components"][key] for key in FIXED_COMPONENTS}
    variable_breakdown = {key: model["monthly_cost_components"][key] for key in VARIABLE_COMPONENTS}

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": unit_price,
        "list_item_price": project.avg_item_price,
        "gross_profit_margin": float(model["gross_margin"]),
        "net_profit": float(net_profit),
        "payback_period_months": float(payback),
        "monthly_revenue": float(model["monthly_revenue"]),
        "monthly_gross_profit": float(model["gross_profit"]),
        "monthly_variable_cost": float(model["variable_total"]),
        "monthly_fixed_cost": float(model["fixed_total"]),
        "fixed_cost_breakdown": fixed_breakdown,
        "variable_cost_breakdown": variable_breakdown,
        "monthly_cost_components": dict(model["monthly_cost_components"]),
        "variable_cost_per_order": float(model["variable_cost_per_order"]),
        "contribution_per_order": float(contribution),
        "contribution_margin_rate": float(contribution_margin_rate),
        "category_contribution": category_rows,
        "effective_ingredient_cost_ratio": float(model["effective_ingredient_cost_ratio"]),
        "effective_platform_fee_rate": float(model["effective_platform_fee_rate"]),
        "break_even_daily_orders": break_even_daily,
        "break_even_monthly_revenue": float(break_even_daily * DAYS_PER_MONTH * unit_price),
        "break_even_scenarios": _scenarios(model, daily_orders, break_even_daily),
        "initial_investment": float(project.initial_investment),
    }


def _perturb(project: Project, field: str, factor: float) -> Project:
    if field in PROJECT_FIELDS:
        return project.copy_with(**{field: getattr(project, field) * factor})
    clone = project.copy_with()
    setattr(clone.forecast_model, field, getattr(clone.forecast_model, field) * factor)
    return clone


def _monthly_profit(project: Project) -> float:
    prediction = predict_daily_orders(project)
    return analyze_costs_and_profits(project, prediction)["net_profit"]


def _build_suggestions(
    project: Project,
    results: Dict[str, Any],
    ranking: List[Tuple[str, float]],
) -> List[str]:
    suggestions: List[str] = []
    revenue = float(results.get("monthly_revenue", 0.0))

    ingredient_benchmark = get_benchmark("ingredient_cost_ratio").benchmark_value
    if project.ingredient_cost_ratio > ingredient_benchmark:
        suggestions.append(
            f"Ingredient cost ratio {project.ingredient_cost_ratio:.1%} is above the "
            f"{ingredient_benchmark:.0%} benchmark: renegotiate supplier prices and consolidate "
            "purchasing to reach the bulk-purchase discount tiers."
        )

    conversion_benchmark = get_benchmark("conversion_rate").benchmark_value
    if project.conversion_rate < conversion_benchmark:
        suggestions.append(
            f"In-store conversion {project.conversion_rate:.1%} is below the "
            f"{conversion_benchmark:.0%} benchmark: strengthen menu-category match and in-store promotion."
        )

    channel_cost = project.commission_rate + project.platform_fee_rate
    if channel_cost > 0.25:
        suggestions.append(
            f"Platform commission and fees total {channel_cost:.1%} of price: grow private-domain "
            "and direct ordering to reduce channel dependence."
        )

    if revenue > 0:
        rent_share = project.monthly_rent / revenue
        labor_share = project.monthly_labor_cost / revenue
        if rent_share > 0.15:
            suggestions.append(
                f"Rent takes {rent_share:.1%} of revenue: negotiate rent steps or relocate to a "
                "lower-cost frontage."
            )
        if labor_share > 0.25:
            suggestions.append(
                f"Labor takes {labor_share:.1%} of revenue: align shift schedules with peak "
                "demand windows to reduce idle staffing."
            )

    payback_benchmark = get_benchmark("payback_period_months").benchmark_value
    if results.get("payback_period_months", NEVER_PAYBACK_MONTHS) > payback_benchmark:
        suggestions.append(
            f"Payback period exceeds the {payback_benchmark:.0f}-month benchmark: review the "
            "initial investment or raise order volume before committing capital."
        )

    if results.get("net_profit", 0.0) <= 0:
        suggestions.append(
            "Monthly net profit is not positive: prioritise volume growth and cost reduction "
            "before opening."
        )

    for label, impact in ranking[:2]:
        suggestions.append(
            f"Manage {label.lower()} closely: a 10% change moves monthly net profit by about "
            f"{impact:,.0f}."
        )

    fillers = [
        "Introduce off-peak promotions to lift utilisation in the 10:00-11:00 and 14:00-16:00 windows.",
        "Shift part-time labor toward the 11:00-13:00 and 17:00-19:00 peaks to cut idle labor cost.",
        "Review marketing spend against order uplift every month and drop channels with weak returns.",
        "Pre-stock ingredients ahead of weekend and holiday demand uplift to avoid stock-outs.",
    ]

    unique: List[str] = []
    for item in suggestions:
        if item not in unique:
            unique.append(item)
    for filler in fillers:
        if len(unique) >= 3:
            break
        if filler not in unique:
            unique.append(filler)
    return unique[:5]


def perform_sensitivity_analysis(project: Project, analysis_results: Dict) -> Dict:
    """One-at-a-time sensitivity of monthly net profit to +/-10% changes in each driver."""
    ranking: List[Tuple[str, float]] = []
    for field, label in SENSITIVITY_FACTORS:
        low_profit = _monthly_profit(_perturb(project, field, 1.0 - SENSITIVITY_SHIFT))
        high_profit = _monthly_profit(_perturb(project, field, 1.0 + SENSITIVITY_SHIFT))
        impact = abs(high_profit - low_profit) / 2.0
        ranking.append((label, float(impact)))

    ranking.sort(key=lambda item: item[1], reverse=True)
    suggestions = _build_suggestions(project, analysis_results, ranking)
    return {"suggestions": suggestions, "sensitivity_analysis": ranking}
