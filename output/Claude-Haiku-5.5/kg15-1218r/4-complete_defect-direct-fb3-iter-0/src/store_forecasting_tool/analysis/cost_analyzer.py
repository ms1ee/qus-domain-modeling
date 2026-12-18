"""Cost structure, contribution margin, profit, break-even and sensitivity analysis."""

from __future__ import annotations

import math
from dataclasses import replace

from ..core.project_models import DAYS_PER_MONTH, DEPRECIATION_MONTHS, MONTHS_PER_YEAR, Project
from .prediction_engine import predict_daily_orders

# (threshold, discount/rebate rate); the first threshold reached applies.
INGREDIENT_BULK_TIERS = ((6000.0, 0.05), (3000.0, 0.02))  # monthly orders >= threshold
PLATFORM_FEE_SUBSIDY_TIERS = ((150000.0, 0.20), (80000.0, 0.10))  # monthly revenue >= threshold

CATEGORY_COST_FACTORS = {"staple": 1.0, "side": 0.8, "beverage": 0.5, "dessert": 0.9}
GROSS_MARGIN_BENCHMARK = (0.55, 0.75)
PAYBACK_HORIZON_MONTHS = 24.0
MIN_SAFETY_MARGIN = 0.20
RENT_RATIO_LIMIT = 0.15
LABOR_RATIO_LIMIT = 0.30

SENSITIVITY_STEP = 0.10
SENSITIVITY_FIELDS = (
    "avg_item_price",
    "daily_customers",
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
    "subsidy_rate",
    "price_elasticity",
    "category_influence",
)
RATE_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "subsidy_rate",
)


def _tier_rate(value: float, tiers) -> float:
    for threshold, rate in tiers:
        if value >= threshold:
            return rate
    return 0.0


def _payback_months(investment: float, monthly_net_profit: float) -> float:
    if investment <= 0:
        return 0.0
    if monthly_net_profit > 0:
        return investment / monthly_net_profit
    return math.inf


def compute_cost_structure(project: Project, daily_orders: float, unit_price: float) -> dict:
    """Split revenue and costs into fixed and variable parts, monthly basis."""
    monthly_orders = max(0.0, daily_orders) * DAYS_PER_MONTH
    revenue = monthly_orders * unit_price

    ingredient_discount = _tier_rate(monthly_orders, INGREDIENT_BULK_TIERS)
    platform_rebate = _tier_rate(revenue, PLATFORM_FEE_SUBSIDY_TIERS)

    ingredient = revenue * project.ingredient_cost_ratio * (1.0 - ingredient_discount)
    packaging = revenue * project.packaging_cost_ratio
    commission = revenue * project.commission_rate
    platform_fee = revenue * project.platform_fee_rate * (1.0 - platform_rebate)
    variable = ingredient + packaging + commission + platform_fee

    rent = project.monthly_rent
    labor = project.monthly_labor_cost
    marketing = project.monthly_marketing_cost
    depreciation = project.initial_investment / DEPRECIATION_MONTHS
    fixed = rent + labor + marketing + depreciation

    gross_profit = revenue - ingredient - packaging
    gross_margin = gross_profit / revenue if revenue > 0 else 0.0
    contribution = revenue - variable
    net_profit = contribution - fixed

    ratio_sum = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    nominal_variable_per_order = unit_price * ratio_sum
    if monthly_orders > 0:
        unit_contribution = contribution / monthly_orders
        variable_per_order = variable / monthly_orders
    else:
        unit_contribution = unit_price - nominal_variable_per_order
        variable_per_order = nominal_variable_per_order

    if unit_contribution > 0:
        break_even_daily = fixed / unit_contribution / DAYS_PER_MONTH
    else:
        break_even_daily = math.inf

    return {
        "monthly_orders": monthly_orders,
        "monthly_revenue": revenue,
        "ingredient_discount": ingredient_discount,
        "platform_rebate": platform_rebate,
        "ingredient_cost": ingredient,
        "packaging_cost": packaging,
        "commission_cost": commission,
        "platform_fee_cost": platform_fee,
        "monthly_variable_costs": variable,
        "rent": rent,
        "labor_cost": labor,
        "marketing_cost": marketing,
        "depreciation": depreciation,
        "monthly_fixed_costs": fixed,
        "gross_profit": gross_profit,
        "gross_profit_margin": gross_margin,
        "contribution_margin": contribution,
        "unit_contribution": unit_contribution,
        "variable_cost_per_order": variable_per_order,
        "break_even_daily_orders": break_even_daily,
        "net_profit": net_profit,
        "ratio_sum": ratio_sum,
    }


def _category_contributions(project: Project, unit_price: float) -> dict:
    result = {}
    for name in project.categories:
        factor = CATEGORY_COST_FACTORS.get(name.lower(), 1.0)
        variable_ratio = (
            project.ingredient_cost_ratio * factor
            + project.packaging_cost_ratio
            + project.commission_rate
            + project.platform_fee_rate
        )
        result[name] = unit_price * (1.0 - variable_ratio)
    return result


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Compute KPIs: orders, unit price, margins, net profit and payback."""
    daily_orders = float(prediction_results["predicted_daily_orders"])
    unit_price = float(prediction_results["customer_unit_price"])
    structure = compute_cost_structure(project, daily_orders, unit_price)
    payback = _payback_months(project.initial_investment, structure["net_profit"])

    cost_breakdown = {
        "ingredient": {"type": "variable", "monthly": structure["ingredient_cost"]},
        "packaging": {"type": "variable", "monthly": structure["packaging_cost"]},
        "commission": {"type": "variable", "monthly": structure["commission_cost"]},
        "platform_fee": {"type": "variable", "monthly": structure["platform_fee_cost"]},
        "rent": {"type": "fixed", "monthly": structure["rent"]},
        "labor": {"type": "fixed", "monthly": structure["labor_cost"]},
        "marketing": {"type": "fixed", "monthly": structure["marketing_cost"]},
        "depreciation": {"type": "fixed", "monthly": structure["depreciation"]},
    }

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": unit_price,
        "gross_profit_margin": structure["gross_profit_margin"],
        "net_profit": structure["net_profit"],
        "payback_period_months": payback,
        "annual_net_profit": structure["net_profit"] * MONTHS_PER_YEAR,
        "monthly_orders": structure["monthly_orders"],
        "monthly_revenue": structure["monthly_revenue"],
        "monthly_variable_costs": structure["monthly_variable_costs"],
        "monthly_fixed_costs": structure["monthly_fixed_costs"],
        "gross_profit": structure["gross_profit"],
        "contribution_margin": structure["contribution_margin"],
        "unit_contribution": structure["unit_contribution"],
        "variable_cost_per_order": structure["variable_cost_per_order"],
        "break_even_daily_orders": structure["break_even_daily_orders"],
        "ingredient_discount": structure["ingredient_discount"],
        "platform_rebate": structure["platform_rebate"],
        "cost_breakdown": cost_breakdown,
        "category_contribution": _category_contributions(project, unit_price),
        "category_ratios": dict(project.categories),
    }


def _evaluate_net_profit(project: Project) -> float:
    prediction = predict_daily_orders(project)
    return float(analyze_costs_and_profits(project, prediction)["net_profit"])


def _perturb(project: Project, field_name: str) -> Project:
    new_value = getattr(project, field_name) * (1.0 + SENSITIVITY_STEP)
    if field_name in RATE_FIELDS:
        new_value = min(new_value, 1.0)
    return replace(project, **{field_name: new_value})


def _build_suggestions(project: Project, results: dict, impacts: list) -> list[str]:
    tips: list[str] = []
    net = float(results.get("net_profit", 0.0))
    payback = float(results.get("payback_period_months", math.inf))
    gross_margin = float(results.get("gross_profit_margin", 0.0))
    daily = float(results.get("predicted_daily_orders", 0.0))
    breakeven = float(results.get("break_even_daily_orders", math.inf))
    revenue = float(results.get("monthly_revenue", 0.0))

    if net < 0:
        tips.append(
            "Monthly net profit is negative: reduce fixed costs or raise order volume "
            "before committing the investment."
        )
    elif not math.isfinite(payback) or payback > PAYBACK_HORIZON_MONTHS:
        tips.append(
            f"Payback period exceeds {PAYBACK_HORIZON_MONTHS:.0f} months: consider a lower "
            "initial investment or a cheaper lease."
        )

    if daily > 0 and math.isfinite(breakeven):
        safety = (daily - breakeven) / daily
        if safety < MIN_SAFETY_MARGIN:
            tips.append(
                f"Margin of safety is {safety:.1%}, below {MIN_SAFETY_MARGIN:.0%}: the store "
                "has little buffer against a drop in order volume."
            )

    low, high = GROSS_MARGIN_BENCHMARK
    if gross_margin < low:
        tips.append(
            f"Gross profit margin {gross_margin:.1%} is below the {low:.0%} benchmark: "
            "review menu pricing and portion costs."
        )

    if project.ingredient_cost_ratio > 0.35:
        tips.append("Ingredient cost ratio is above 35%: negotiate bulk purchasing or re-engineer recipes.")
    if project.commission_rate > 0.20:
        tips.append("Delivery commission is above 20%: shift volume toward direct channels.")
    if project.subsidy_rate > 0.10:
        tips.append("Platform subsidy above 10% erodes unit price: cap subsidy participation.")

    if revenue > 0:
        rent_ratio = project.monthly_rent / revenue
        if rent_ratio > RENT_RATIO_LIMIT:
            tips.append(f"Rent takes {rent_ratio:.1%} of revenue (limit {RENT_RATIO_LIMIT:.0%}): renegotiate or relocate.")
        labor_ratio = project.monthly_labor_cost / revenue
        if labor_ratio > LABOR_RATIO_LIMIT:
            tips.append(f"Labor takes {labor_ratio:.1%} of revenue (limit {LABOR_RATIO_LIMIT:.0%}): optimise staffing rosters.")

    if impacts:
        top_name, top_impact = impacts[0]
        tips.append(
            f"Most sensitive factor: {top_name} (net profit change {top_impact:+,.2f} "
            f"for a {SENSITIVITY_STEP:.0%} change). Monitor it closely."
        )

    if not tips:
        tips.append("Key indicators are within acceptable ranges; proceed while monitoring sensitivities.")
    return tips


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank factors by the monthly net profit change caused by a +10% change."""
    base_net_profit = _evaluate_net_profit(project)
    impacts: list[tuple[str, float]] = []
    for field_name in SENSITIVITY_FIELDS:
        perturbed = _perturb(project, field_name)
        impact = _evaluate_net_profit(perturbed) - base_net_profit
        impacts.append((field_name, float(impact)))
    impacts.sort(key=lambda pair: abs(pair[1]), reverse=True)
    suggestions = _build_suggestions(project, analysis_results, impacts)
    return {"suggestions": suggestions, "sensitivity_analysis": impacts}
