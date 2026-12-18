"""Cost structure, contribution margin, profitability, break-even and sensitivity analysis."""

from __future__ import annotations

import math

from ..core.project_models import Project

DELIVERY_SUBSIDY_THRESHOLD = 300000.0  # monthly revenue needed to unlock the delivery subsidy
DELIVERY_SUBSIDY_RATE = 0.02  # platform reimbursement as a share of revenue once unlocked
# Tiered ingredient purchasing discounts: (minimum average daily orders, discount rate)
INGREDIENT_DISCOUNT_TIERS: tuple[tuple[float, float], ...] = ((500.0, 0.10), (300.0, 0.05))
SENSITIVITY_STEP = 0.10

SENSITIVITY_FACTORS: tuple[tuple[str, str], ...] = (
    ("Daily orders", "daily_orders"),
    ("Average item price", "unit_price"),
    ("Ingredient cost ratio", "ingredient_cost_ratio"),
    ("Packaging cost ratio", "packaging_cost_ratio"),
    ("Commission rate", "commission_rate"),
    ("Platform fee rate", "platform_fee_rate"),
    ("Monthly rent", "monthly_rent"),
    ("Monthly labor cost", "monthly_labor_cost"),
    ("Monthly marketing cost", "monthly_marketing_cost"),
    ("Equipment depreciation", "monthly_depreciation"),
)


def ingredient_discount_rate(daily_orders: float) -> float:
    """Tiered ingredient discount earned by bulk purchasing volume."""
    for threshold, rate in INGREDIENT_DISCOUNT_TIERS:
        if daily_orders >= threshold:
            return rate
    return 0.0


def monthly_depreciation(project: Project) -> float:
    """Straight-line monthly equipment depreciation of the initial investment."""
    return project.initial_investment / float(project.depreciation_months)


def compute_monthly_economics(
    *,
    daily_orders: float,
    unit_price: float,
    ingredient_cost_ratio: float,
    packaging_cost_ratio: float,
    commission_rate: float,
    platform_fee_rate: float,
    monthly_rent: float,
    monthly_labor_cost: float,
    monthly_marketing_cost: float,
    monthly_depreciation: float,
    operating_days: float,
) -> dict:
    """Monthly P&L for given inputs. Fixed and variable costs are separated explicitly."""
    daily_orders = max(float(daily_orders), 0.0)
    monthly_orders = daily_orders * operating_days
    revenue = monthly_orders * unit_price

    discount = ingredient_discount_rate(daily_orders)
    effective_ingredient_ratio = ingredient_cost_ratio * (1.0 - discount)
    subsidy_rate = DELIVERY_SUBSIDY_RATE if revenue >= DELIVERY_SUBSIDY_THRESHOLD else 0.0

    ingredient_cost = revenue * effective_ingredient_ratio
    packaging_cost = revenue * packaging_cost_ratio
    commission_cost = revenue * commission_rate
    platform_fee_cost = revenue * platform_fee_rate
    subsidy_income = revenue * subsidy_rate

    variable_ratio = (
        effective_ingredient_ratio + packaging_cost_ratio + commission_rate + platform_fee_rate - subsidy_rate
    )
    variable_costs = revenue * variable_ratio
    gross_profit = revenue - ingredient_cost - packaging_cost
    gross_margin = gross_profit / revenue if revenue > 0 else 0.0
    contribution = revenue - variable_costs

    fixed = {
        "rent": monthly_rent,
        "labor": monthly_labor_cost,
        "marketing": monthly_marketing_cost,
        "equipment_depreciation": monthly_depreciation,
    }
    fixed_total = sum(fixed.values())
    net_profit = contribution - fixed_total

    return {
        "monthly_orders": monthly_orders,
        "monthly_revenue": revenue,
        "ingredient_discount_rate": discount,
        "ingredient_cost": ingredient_cost,
        "packaging_cost": packaging_cost,
        "commission_cost": commission_cost,
        "platform_fee_cost": platform_fee_cost,
        "delivery_subsidy_income": subsidy_income,
        "variable_cost_ratio": variable_ratio,
        "monthly_variable_costs": variable_costs,
        "monthly_gross_profit": gross_profit,
        "gross_profit_margin": gross_margin,
        "monthly_contribution": contribution,
        "monthly_fixed_costs": fixed_total,
        "fixed_cost_breakdown": fixed,
        "net_profit": net_profit,
    }


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Compute profitability KPIs from the forecast and the project's cost structure.

    Break-even and contribution figures use the variable cost ratio at the forecast
    volume; the tiered ingredient discount is therefore applied at that volume only.
    """
    daily_orders = float(prediction_results["predicted_daily_orders"])
    default_price = project.avg_item_price * (1.0 - project.platform_subsidy_rate)
    unit_price = float(prediction_results.get("customer_unit_price", default_price))
    depreciation = monthly_depreciation(project)
    days = float(project.operating_days_per_month)

    econ = compute_monthly_economics(
        daily_orders=daily_orders,
        unit_price=unit_price,
        ingredient_cost_ratio=project.ingredient_cost_ratio,
        packaging_cost_ratio=project.packaging_cost_ratio,
        commission_rate=project.commission_rate,
        platform_fee_rate=project.platform_fee_rate,
        monthly_rent=project.monthly_rent,
        monthly_labor_cost=project.monthly_labor_cost,
        monthly_marketing_cost=project.monthly_marketing_cost,
        monthly_depreciation=depreciation,
        operating_days=days,
    )

    variable_ratio = econ["variable_cost_ratio"]
    variable_per_order = unit_price * variable_ratio
    contribution_per_order = unit_price * (1.0 - variable_ratio)
    fixed_total = econ["monthly_fixed_costs"]

    if contribution_per_order > 0 and days > 0:
        break_even_daily = fixed_total / (contribution_per_order * days)
    else:
        break_even_daily = math.inf

    net_profit = econ["net_profit"]
    if project.initial_investment <= 0:
        payback = 0.0
    elif net_profit > 0:
        payback = project.initial_investment / net_profit
    else:
        payback = math.inf

    mix_contribution = {
        category: contribution_per_order * ratio for category, ratio in project.categories.items()
    }
    fixed_breakdown = econ["fixed_cost_breakdown"]
    variable_breakdown = {
        "ingredient": econ["ingredient_cost"],
        "packaging": econ["packaging_cost"],
        "commission": econ["commission_cost"],
        "platform_fee": econ["platform_fee_cost"],
        "delivery_subsidy_income": -econ["delivery_subsidy_income"],
    }

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": unit_price,
        "gross_profit_margin": econ["gross_profit_margin"],
        "net_profit": net_profit,
        "payback_period_months": payback,
        "monthly_orders": econ["monthly_orders"],
        "monthly_revenue": econ["monthly_revenue"],
        "monthly_gross_profit": econ["monthly_gross_profit"],
        "monthly_variable_costs": econ["monthly_variable_costs"],
        "monthly_fixed_costs": fixed_total,
        "monthly_contribution": econ["monthly_contribution"],
        "monthly_depreciation": depreciation,
        "monthly_rent": project.monthly_rent,
        "monthly_labor_cost": project.monthly_labor_cost,
        "monthly_marketing_cost": project.monthly_marketing_cost,
        "variable_cost_ratio": variable_ratio,
        "variable_cost_per_order": variable_per_order,
        "contribution_margin_per_order": contribution_per_order,
        "contribution_margin_ratio": 1.0 - variable_ratio,
        "category_unit_contribution": mix_contribution,
        "break_even_daily_orders": break_even_daily,
        "operating_days_per_month": days,
        "ingredient_discount_rate": econ["ingredient_discount_rate"],
        "delivery_subsidy_income": econ["delivery_subsidy_income"],
        "fixed_cost_breakdown": fixed_breakdown,
        "variable_cost_breakdown": variable_breakdown,
    }


def _base_inputs(project: Project, analysis_results: dict) -> dict:
    return {
        "daily_orders": float(analysis_results["predicted_daily_orders"]),
        "unit_price": float(analysis_results["avg_item_price"]),
        "ingredient_cost_ratio": project.ingredient_cost_ratio,
        "packaging_cost_ratio": project.packaging_cost_ratio,
        "commission_rate": project.commission_rate,
        "platform_fee_rate": project.platform_fee_rate,
        "monthly_rent": project.monthly_rent,
        "monthly_labor_cost": project.monthly_labor_cost,
        "monthly_marketing_cost": project.monthly_marketing_cost,
        "monthly_depreciation": float(
            analysis_results.get("monthly_depreciation", monthly_depreciation(project))
        ),
        "operating_days": float(
            analysis_results.get("operating_days_per_month", project.operating_days_per_month)
        ),
    }


def _net_profit_for(inputs: dict) -> float:
    return compute_monthly_economics(
        daily_orders=inputs["daily_orders"],
        unit_price=inputs["unit_price"],
        ingredient_cost_ratio=inputs["ingredient_cost_ratio"],
        packaging_cost_ratio=inputs["packaging_cost_ratio"],
        commission_rate=inputs["commission_rate"],
        platform_fee_rate=inputs["platform_fee_rate"],
        monthly_rent=inputs["monthly_rent"],
        monthly_labor_cost=inputs["monthly_labor_cost"],
        monthly_marketing_cost=inputs["monthly_marketing_cost"],
        monthly_depreciation=inputs["monthly_depreciation"],
        operating_days=inputs["operating_days"],
    )["net_profit"]


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """One-at-a-time sensitivity of monthly net profit to a +10% change in each driver.

    Each impact is the percentage change of net profit relative to |base net profit|
    (floored at 1 CNY to avoid division by zero). The list is sorted by absolute impact.
    """
    base = _base_inputs(project, analysis_results)
    base_net = _net_profit_for(base)
    denominator = max(abs(base_net), 1.0)

    sensitivities: list[tuple[str, float]] = []
    for label, key in SENSITIVITY_FACTORS:
        perturbed = dict(base)
        perturbed[key] = base[key] * (1.0 + SENSITIVITY_STEP)
        new_net = _net_profit_for(perturbed)
        impact = (new_net - base_net) / denominator * 100.0
        sensitivities.append((label, round(impact, 4)))
    sensitivities.sort(key=lambda pair: abs(pair[1]), reverse=True)

    suggestions: list[str] = []
    daily = base["daily_orders"]
    revenue = float(analysis_results.get("monthly_revenue", 0.0))
    payback = float(analysis_results.get("payback_period_months", math.inf))
    margin = float(analysis_results.get("gross_profit_margin", 0.0))
    break_even = float(analysis_results.get("break_even_daily_orders", math.inf))

    if base_net < 0:
        suggestions.append(
            f"Monthly net profit is negative ({base_net:,.0f} CNY): raise volume, price or cut fixed costs."
        )
    else:
        suggestions.append(f"Monthly net profit is positive ({base_net:,.0f} CNY).")

    if math.isfinite(break_even) and daily < break_even:
        suggestions.append(
            f"Forecast {daily:.0f} orders/day is below the break-even volume of {break_even:.0f} orders/day; "
            f"about {break_even - daily:.0f} more orders/day are needed."
        )
    if daily < INGREDIENT_DISCOUNT_TIERS[1][0]:
        suggestions.append(
            f"Reach {INGREDIENT_DISCOUNT_TIERS[1][0]:.0f} orders/day to unlock the "
            f"{INGREDIENT_DISCOUNT_TIERS[1][1]:.0%} ingredient bulk discount."
        )
    elif daily < INGREDIENT_DISCOUNT_TIERS[0][0]:
        suggestions.append(
            f"Reach {INGREDIENT_DISCOUNT_TIERS[0][0]:.0f} orders/day to unlock the "
            f"{INGREDIENT_DISCOUNT_TIERS[0][1]:.0%} ingredient bulk discount."
        )

    if math.isinf(payback):
        suggestions.append("The investment does not pay back under current assumptions; review pricing and costs.")
    elif payback > 24:
        suggestions.append(f"Payback period of {payback:.1f} months exceeds 24 months; consider lowering initial investment.")

    if margin < 0.6:
        suggestions.append(f"Gross profit margin of {margin:.1%} is below the 60% guideline; review ingredient and packaging costs.")
    if project.ingredient_cost_ratio > 0.35:
        suggestions.append("Ingredient cost ratio exceeds the 35% benchmark; renegotiate supplier contracts.")
    if revenue > 0 and base["monthly_rent"] / revenue > 0.15:
        suggestions.append("Rent exceeds 15% of monthly revenue; consider a lower-rent location or a higher sales volume.")

    if sensitivities:
        top_label, top_value = sensitivities[0]
        suggestions.append(
            f"Most sensitive driver: {top_label} (a +10% change moves net profit by {top_value:+.1f}%); "
            "prioritise managing it."
        )

    return {"suggestions": suggestions, "sensitivity_analysis": sensitivities}
