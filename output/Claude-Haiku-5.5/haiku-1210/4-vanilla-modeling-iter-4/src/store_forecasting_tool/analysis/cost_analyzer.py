"""Cost structure, profit, break-even and sensitivity analysis."""

from __future__ import annotations

import copy
from typing import Dict, List, Tuple

from ..core.project_models import TieredCostRule
from .prediction_engine import predict_daily_orders


DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
PERTURBATION = 0.10

INGREDIENT_TIER_RULES: List[TieredCostRule] = [
    TieredCostRule(150000.0, 0.03, "Monthly revenue >= 150,000: 3% ingredient discount from bulk purchasing"),
    TieredCostRule(300000.0, 0.06, "Monthly revenue >= 300,000: 6% ingredient discount from bulk purchasing"),
]
DELIVERY_SUBSIDY_TIER_RULES: List[TieredCostRule] = [
    TieredCostRule(3000.0, 0.20, "Monthly orders >= 3,000: 20% delivery subsidy on platform fees"),
    TieredCostRule(6000.0, 0.35, "Monthly orders >= 6,000: 35% delivery subsidy on platform fees"),
]

VARIABLE_COST_KEYS = ("ingredient", "packaging", "commission", "platform_fee")
FIXED_COST_KEYS = ("rent", "labor", "marketing", "depreciation")

COST_LABELS = {
    "ingredient": ("Ingredients", "variable", "materials"),
    "packaging": ("Packaging", "variable", "materials"),
    "commission": ("Commission", "variable", "channel"),
    "platform_fee": ("Platform fee", "variable", "channel"),
    "rent": ("Rent", "fixed", "occupancy"),
    "labor": ("Core personnel salaries", "fixed", "personnel"),
    "marketing": ("Promotional expenses", "fixed", "marketing"),
    "depreciation": ("Equipment depreciation", "fixed", "capital"),
}

# (attribute name, human-readable label) used for sensitivity analysis
SENSITIVITY_FACTORS: List[Tuple[str, str]] = [
    ("avg_item_price", "Average item price"),
    ("daily_customers", "Daily customer exposure"),
    ("conversion_rate", "Order conversion rate"),
    ("ingredient_cost_ratio", "Ingredient cost ratio"),
    ("packaging_cost_ratio", "Packaging cost ratio"),
    ("commission_rate", "Commission rate"),
    ("platform_fee_rate", "Platform fee rate"),
    ("monthly_rent", "Monthly rent"),
    ("monthly_labor_cost", "Monthly labor cost"),
    ("monthly_marketing_cost", "Monthly marketing cost"),
    ("platform_subsidy_rate", "Platform subsidy rate"),
    ("price_elasticity", "Price elasticity coefficient"),
    ("category_influence", "Category influence factor"),
]

INGREDIENT_BENCHMARK = 0.32
LABOR_BENCHMARK = 0.25
RENT_BENCHMARK = 0.10
CHANNEL_BENCHMARK = 0.25
NET_MARGIN_BENCHMARK = 0.10
PAYBACK_BENCHMARK = 24.0


def _tier_discount(rules: List[TieredCostRule], value: float) -> float:
    discount = 0.0
    for rule in sorted(rules, key=lambda r: r.threshold):
        if value >= rule.threshold:
            discount = rule.discount_rate
    return discount


def calculate_cost_structure(project, daily_orders: float) -> dict:
    """Compute monthly revenue, fixed/variable costs and profit metrics."""
    price = float(project.avg_item_price)
    orders = max(0.0, float(daily_orders))
    monthly_orders = orders * DAYS_PER_MONTH
    monthly_revenue = monthly_orders * price

    ingredient_discount = _tier_discount(INGREDIENT_TIER_RULES, monthly_revenue)
    delivery_discount = _tier_discount(DELIVERY_SUBSIDY_TIER_RULES, monthly_orders)

    ingredient_ratio = float(project.ingredient_cost_ratio) * (1.0 - ingredient_discount)
    packaging_ratio = float(project.packaging_cost_ratio)
    commission_ratio = float(project.commission_rate)
    platform_ratio = float(project.platform_fee_rate) * (1.0 - delivery_discount)
    variable_ratio = ingredient_ratio + packaging_ratio + commission_ratio + platform_ratio

    investment = float(project.initial_investment)
    monthly_amounts = {
        "ingredient": monthly_revenue * ingredient_ratio,
        "packaging": monthly_revenue * packaging_ratio,
        "commission": monthly_revenue * commission_ratio,
        "platform_fee": monthly_revenue * platform_ratio,
        "rent": float(project.monthly_rent),
        "labor": float(project.monthly_labor_cost),
        "marketing": float(project.monthly_marketing_cost),
        "depreciation": investment / DEPRECIATION_MONTHS,
    }
    monthly_variable = sum(monthly_amounts[key] for key in VARIABLE_COST_KEYS)
    monthly_fixed = sum(monthly_amounts[key] for key in FIXED_COST_KEYS)
    net_profit = monthly_revenue - monthly_variable - monthly_fixed
    gross_profit = monthly_revenue - monthly_amounts["ingredient"] - monthly_amounts["packaging"]
    gross_margin = gross_profit / monthly_revenue if monthly_revenue > 0 else 0.0

    contribution_per_order = price * (1.0 - variable_ratio)
    if variable_ratio < 1.0 and contribution_per_order > 0:
        break_even_daily = monthly_fixed / (DAYS_PER_MONTH * contribution_per_order)
        break_even_revenue = monthly_fixed / (1.0 - variable_ratio)
    else:
        break_even_daily = -1.0
        break_even_revenue = -1.0

    if investment <= 0:
        payback = 0.0
    elif net_profit > 0:
        payback = investment / net_profit
    else:
        payback = -1.0

    cost_items = []
    for key in VARIABLE_COST_KEYS + FIXED_COST_KEYS:
        label, cost_type, category = COST_LABELS[key]
        cost_items.append(
            {"name": label, "amount": monthly_amounts[key], "cost_type": cost_type, "category": category}
        )

    return {
        "daily_orders": orders,
        "monthly_revenue": monthly_revenue,
        "daily_revenue": orders * price,
        "monthly_amounts": monthly_amounts,
        "cost_items": cost_items,
        "monthly_variable_costs": monthly_variable,
        "monthly_fixed_costs": monthly_fixed,
        "monthly_gross_profit": gross_profit,
        "gross_profit_margin": gross_margin,
        "monthly_net_profit": net_profit,
        "variable_cost_ratio": variable_ratio,
        "contribution_margin_per_order": contribution_per_order,
        "break_even_daily_orders": break_even_daily,
        "break_even_monthly_revenue": break_even_revenue,
        "payback_period_months": payback,
        "tier_discounts": {
            "ingredient_bulk_purchase": ingredient_discount,
            "delivery_subsidy": delivery_discount,
        },
    }


def analyze_costs_and_profits(project, prediction_results) -> dict:
    """Analyze costs, profits, payback and break-even from the forecast."""
    orders = float(prediction_results["predicted_daily_orders"])
    structure = calculate_cost_structure(project, orders)
    price = float(project.avg_item_price)
    monthly_revenue = structure["monthly_revenue"]
    net_profit = structure["monthly_net_profit"]
    net_margin = net_profit / monthly_revenue if monthly_revenue > 0 else 0.0

    contribution_by_category = {}
    for category, ratio in project.categories.items():
        contribution_by_category[category] = {
            "unit_contribution": structure["contribution_margin_per_order"],
            "share": float(ratio),
            "weighted_contribution": structure["contribution_margin_per_order"] * float(ratio),
        }

    forecast_details = {
        key: value for key, value in prediction_results.items() if key != "predicted_daily_orders"
    }

    return {
        "predicted_daily_orders": orders,
        "avg_item_price": price,
        "gross_profit_margin": structure["gross_profit_margin"],
        "net_profit": net_profit,
        "payback_period_months": structure["payback_period_months"],
        "net_profit_margin": net_margin,
        "annual_net_profit": net_profit * 12.0,
        "daily_revenue": structure["daily_revenue"],
        "monthly_revenue": monthly_revenue,
        "monthly_gross_profit": structure["monthly_gross_profit"],
        "monthly_variable_costs": structure["monthly_variable_costs"],
        "monthly_fixed_costs": structure["monthly_fixed_costs"],
        "monthly_amounts": structure["monthly_amounts"],
        "cost_items": structure["cost_items"],
        "variable_cost_ratio": structure["variable_cost_ratio"],
        "contribution_margin_per_order": structure["contribution_margin_per_order"],
        "contribution_by_category": contribution_by_category,
        "break_even_daily_orders": structure["break_even_daily_orders"],
        "break_even_monthly_revenue": structure["break_even_monthly_revenue"],
        "tier_discounts": structure["tier_discounts"],
        "forecast_details": forecast_details,
    }


def _evaluate_net_profit(project) -> float:
    prediction = predict_daily_orders(project)
    return float(analyze_costs_and_profits(project, prediction)["net_profit"])


def _build_suggestions(project, analysis_results: dict, sensitivity: List[Tuple[str, float]]) -> List[str]:
    revenue = float(analysis_results.get("monthly_revenue", 0.0))
    amounts = analysis_results.get("monthly_amounts", {})

    def ratio_of(key: str) -> float:
        return float(amounts.get(key, 0.0)) / revenue if revenue > 0 else 0.0

    candidates: List[Tuple[str, str]] = []
    ingredient_ratio = ratio_of("ingredient")
    if ingredient_ratio > INGREDIENT_BENCHMARK:
        candidates.append((
            "Ingredient procurement",
            f"Ingredient cost is {ingredient_ratio * 100:.1f}% of revenue (benchmark "
            f"{INGREDIENT_BENCHMARK * 100:.0f}%). Negotiate bulk-purchase contracts and tighten "
            "portion control to reach the discount tiers.",
        ))
    labor_ratio = ratio_of("labor")
    if labor_ratio > LABOR_BENCHMARK:
        candidates.append((
            "Labor efficiency",
            f"Labor cost is {labor_ratio * 100:.1f}% of revenue (benchmark "
            f"{LABOR_BENCHMARK * 100:.0f}%). Optimize shift scheduling and peak-hour staffing.",
        ))
    rent_ratio = ratio_of("rent")
    if rent_ratio > RENT_BENCHMARK:
        candidates.append((
            "Rent and location",
            f"Rent is {rent_ratio * 100:.1f}% of revenue (benchmark {RENT_BENCHMARK * 100:.0f}%). "
            "Renegotiate the lease or consider a location with higher traffic per rent unit.",
        ))
    channel_ratio = ratio_of("commission") + ratio_of("platform_fee")
    if channel_ratio > CHANNEL_BENCHMARK:
        candidates.append((
            "Sales channel mix",
            f"Commission and platform fees take {channel_ratio * 100:.1f}% of revenue. Grow "
            "direct-ordering and membership channels to reduce channel dependency.",
        ))
    if float(project.conversion_rate) < 0.3:
        candidates.append((
            "Order conversion",
            f"Order conversion rate is {project.conversion_rate * 100:.1f}%. Improve menu "
            "presentation, recommendations and promotion to lift orders.",
        ))
    payback = float(analysis_results.get("payback_period_months", -1.0))
    if payback < 0 or payback > PAYBACK_BENCHMARK:
        candidates.append((
            "Investment recovery",
            "The initial investment is not recovered within the benchmark of "
            f"{PAYBACK_BENCHMARK:.0f} months. Reduce capital expenditure or raise daily volume.",
        ))
    gross_margin = float(analysis_results.get("net_profit_margin", 0.0))
    if gross_margin < NET_MARGIN_BENCHMARK:
        candidates.append((
            "Profitability",
            f"Net profit margin is {gross_margin * 100:.1f}% (benchmark "
            f"{NET_MARGIN_BENCHMARK * 100:.0f}%). Focus on margin-accretive categories and cost control.",
        ))
    for rank, (factor, impact) in enumerate(sensitivity[:3], start=1):
        candidates.append((
            f"Key sensitivity driver #{rank}",
            f"'{factor}' has the #{rank} impact on monthly net profit "
            f"(swing {impact:,.0f}). Assign clear ownership and monitor it weekly.",
        ))

    generic: List[Tuple[str, str]] = [
        ("Demand monitoring", "Track actual daily orders against the forecast and re-run the model monthly."),
        ("Pricing review", "Review pricing and subsidy levels against the elasticity assumption each quarter."),
        ("Category optimization", "Rebalance the category mix toward higher-contribution items."),
        ("Cost tiers", "Plan purchasing volumes to reach the ingredient and delivery subsidy tiers."),
    ]
    combined = candidates + generic
    suggestions = [f"[{area}] {description}" for area, description in combined[:5]]
    return suggestions


def perform_sensitivity_analysis(project, analysis_results) -> dict:
    """Rank factors by the swing in monthly net profit for a +/-10% change.

    Returns ``{"suggestions": [...], "sensitivity_analysis": [(name, impact), ...]}``
    with the sensitivity list sorted by impact, largest first.
    """
    sensitivity: List[Tuple[str, float]] = []
    for attribute, label in SENSITIVITY_FACTORS:
        base_value = float(getattr(project, attribute))
        high_project = copy.copy(project)
        low_project = copy.copy(project)
        setattr(high_project, attribute, base_value * (1.0 + PERTURBATION))
        setattr(low_project, attribute, base_value * (1.0 - PERTURBATION))
        net_high = _evaluate_net_profit(high_project)
        net_low = _evaluate_net_profit(low_project)
        sensitivity.append((label, float(abs(net_high - net_low))))

    sensitivity.sort(key=lambda item: item[1], reverse=True)
    suggestions = _build_suggestions(project, analysis_results, sensitivity)
    return {"suggestions": suggestions, "sensitivity_analysis": sensitivity}
