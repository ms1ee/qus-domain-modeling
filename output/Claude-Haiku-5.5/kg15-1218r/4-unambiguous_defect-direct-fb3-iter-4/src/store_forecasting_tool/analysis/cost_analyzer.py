"""Cost structure, contribution margin, break-even and sensitivity analysis."""

from __future__ import annotations

from typing import Any, Dict, List, Sequence, Tuple

from ..core.project_models import Project, normalize_key

DAYS_PER_MONTH = 30
EQUIPMENT_SHARE_OF_INVESTMENT = 0.5
DEPRECIATION_YEARS = 3
NEVER_PAYS_BACK_MONTHS = 999.0
UNREACHABLE_BREAK_EVEN_DAILY_ORDERS = 999999.0
SENSITIVITY_STEP = 0.10
MAX_SUGGESTIONS = 5
PAYBACK_TARGET_MONTHS = 24.0

# (monthly order threshold, ingredient discount) - bulk purchasing tiers
INGREDIENT_DISCOUNT_TIERS: Tuple[Tuple[float, float], ...] = ((6000.0, 0.03), (9000.0, 0.06))
# (monthly order threshold, platform fee reduction in rate points) - delivery subsidy tiers
PLATFORM_FEE_RELIEF_TIERS: Tuple[Tuple[float, float], ...] = ((7500.0, 0.01),)

# category -> (price index, ingredient cost index) relative to the store average
CATEGORY_PROFILES: Dict[str, Tuple[float, float]] = {
    "set_meal": (1.2, 1.0),
    "drink": (0.4, 0.6),
    "snack": (0.5, 0.9),
    "dessert": (0.6, 0.8),
}

SENSITIVITY_FACTORS: Tuple[Tuple[str, str], ...] = (
    ("orders_daily", "Daily order volume"),
    ("unit_price", "Customer unit price"),
    ("ingredient_cost_ratio", "Ingredient cost ratio"),
    ("packaging_cost_ratio", "Packaging cost ratio"),
    ("commission_rate", "Commission rate"),
    ("platform_fee_rate", "Platform fee rate"),
    ("monthly_rent", "Monthly rent"),
    ("monthly_labor_cost", "Monthly labor cost"),
    ("monthly_marketing_cost", "Monthly marketing cost"),
    ("initial_investment", "Initial investment"),
)


def _tier_value(volume: float, tiers: Sequence[Tuple[float, float]]) -> float:
    result = 0.0
    for threshold, value in sorted(tiers):
        if volume >= threshold:
            result = value
    return result


def build_inputs(project: Project, daily_orders: float, unit_price: float) -> Dict[str, float]:
    """Collect the numeric inputs of the financial model."""
    return {
        "orders_daily": float(daily_orders),
        "unit_price": float(unit_price),
        "ingredient_cost_ratio": float(project.ingredient_cost_ratio),
        "packaging_cost_ratio": float(project.packaging_cost_ratio),
        "commission_rate": float(project.commission_rate),
        "platform_fee_rate": float(project.platform_fee_rate),
        "monthly_rent": float(project.monthly_rent),
        "monthly_labor_cost": float(project.monthly_labor_cost),
        "monthly_marketing_cost": float(project.monthly_marketing_cost),
        "initial_investment": float(project.initial_investment),
    }


def compute_financials(inputs: Dict[str, float]) -> Dict[str, Any]:
    """Compute monthly financial metrics from the model inputs."""
    daily = max(float(inputs["orders_daily"]), 0.0)
    price = max(float(inputs["unit_price"]), 0.0)
    investment = max(float(inputs["initial_investment"]), 0.0)

    monthly_orders = daily * DAYS_PER_MONTH
    discount = _tier_value(monthly_orders, INGREDIENT_DISCOUNT_TIERS)
    fee_relief = _tier_value(monthly_orders, PLATFORM_FEE_RELIEF_TIERS)

    ingredient_ratio = float(inputs["ingredient_cost_ratio"]) * (1.0 - discount)
    packaging_ratio = float(inputs["packaging_cost_ratio"])
    commission_ratio = float(inputs["commission_rate"])
    platform_ratio = max(float(inputs["platform_fee_rate"]) - fee_relief, 0.0)

    ingredient_per_order = ingredient_ratio * price
    packaging_per_order = packaging_ratio * price
    commission_per_order = commission_ratio * price
    platform_per_order = platform_ratio * price
    variable_per_order = (
        ingredient_per_order + packaging_per_order + commission_per_order + platform_per_order
    )
    contribution_per_order = price - variable_per_order

    monthly_revenue = monthly_orders * price
    depreciation = investment * EQUIPMENT_SHARE_OF_INVESTMENT / (DEPRECIATION_YEARS * 12)
    rent = float(inputs["monthly_rent"])
    labor = float(inputs["monthly_labor_cost"])
    marketing = float(inputs["monthly_marketing_cost"])
    fixed_costs = rent + labor + marketing + depreciation

    monthly_contribution = monthly_orders * contribution_per_order
    net_profit = monthly_contribution - fixed_costs

    gross_profit = monthly_revenue - monthly_orders * (ingredient_per_order + packaging_per_order)
    gross_margin = gross_profit / monthly_revenue if monthly_revenue > 0 else 0.0
    net_margin = net_profit / monthly_revenue if monthly_revenue > 0 else 0.0
    contribution_ratio = contribution_per_order / price if price > 0 else 0.0

    if contribution_per_order > 0:
        break_even_daily = min(
            fixed_costs / contribution_per_order / DAYS_PER_MONTH,
            UNREACHABLE_BREAK_EVEN_DAILY_ORDERS,
        )
    else:
        break_even_daily = UNREACHABLE_BREAK_EVEN_DAILY_ORDERS

    if investment <= 0:
        payback = 0.0
    elif net_profit > 0:
        payback = min(investment / net_profit, NEVER_PAYS_BACK_MONTHS)
    else:
        payback = NEVER_PAYS_BACK_MONTHS

    return {
        "monthly_orders": monthly_orders,
        "monthly_revenue": monthly_revenue,
        "ingredient_tier_discount": discount,
        "platform_fee_relief": fee_relief,
        "cost_breakdown": {
            "ingredient": monthly_orders * ingredient_per_order,
            "packaging": monthly_orders * packaging_per_order,
            "commission": monthly_orders * commission_per_order,
            "platform_fee": monthly_orders * platform_per_order,
            "rent": rent,
            "labor": labor,
            "marketing": marketing,
            "depreciation": depreciation,
        },
        "variable_cost_per_order": variable_per_order,
        "contribution_margin_per_order": contribution_per_order,
        "contribution_margin_ratio": contribution_ratio,
        "fixed_costs_monthly": fixed_costs,
        "gross_profit_margin": gross_margin,
        "net_profit": net_profit,
        "net_margin": net_margin,
        "payback_period_months": payback,
        "break_even_daily_orders": break_even_daily,
    }


def _category_contribution(project: Project, unit_price: float) -> Dict[str, Dict[str, float]]:
    base_variable_ratio = project.ingredient_cost_ratio
    result: Dict[str, Dict[str, float]] = {}
    for name, share in project.categories.items():
        price_index, cost_index = CATEGORY_PROFILES.get(normalize_key(name), (1.0, 1.0))
        price = unit_price * price_index
        variable_ratio = (
            base_variable_ratio * cost_index
            + project.packaging_cost_ratio
            + project.commission_rate
            + project.platform_fee_rate
        )
        contribution_ratio = 1.0 - variable_ratio
        result[name] = {
            "share": round(float(share), 4),
            "unit_price": round(price, 2),
            "unit_contribution": round(price * contribution_ratio, 2),
            "contribution_margin_ratio": round(contribution_ratio, 4),
        }
    return result


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Analyse costs, margins, payback and break-even for the predicted volume."""
    daily = float(prediction_results["predicted_daily_orders"])
    unit_price = float(prediction_results.get("effective_unit_price", project.avg_item_price))
    inputs = build_inputs(project, daily, unit_price)
    financials = compute_financials(inputs)

    result: Dict[str, Any] = dict(financials)
    result["predicted_daily_orders"] = daily
    result["avg_item_price"] = unit_price
    result["category_contribution"] = _category_contribution(project, unit_price)
    result["fluctuation_curves"] = prediction_results.get("fluctuation_curves", {})
    return result


def _build_suggestions(inputs: Dict[str, float], fin: Dict[str, Any]) -> List[str]:
    revenue = fin["monthly_revenue"]
    checks: List[Tuple[float, str]] = []

    ingredient = inputs["ingredient_cost_ratio"]
    if ingredient > 0.35:
        checks.append((ingredient / 0.35 - 1.0,
                       f"Ingredient cost ratio {ingredient:.1%} is above the 35% benchmark: "
                       "renegotiate supplier prices, standardise portions and cut waste."))

    packaging = inputs["packaging_cost_ratio"]
    if packaging > 0.06:
        checks.append((packaging / 0.06 - 1.0,
                       f"Packaging cost ratio {packaging:.1%} is above the 6% benchmark: "
                       "switch to lower-cost packaging or bulk procurement."))

    channel = inputs["commission_rate"] + inputs["platform_fee_rate"]
    if channel > 0.25:
        checks.append((channel / 0.25 - 1.0,
                       f"Platform commission and fees total {channel:.1%}: grow private-domain "
                       "and self-pickup orders and negotiate platform rates."))

    if revenue > 0:
        rent_share = inputs["monthly_rent"] / revenue
        if rent_share > 0.12:
            checks.append((rent_share / 0.12 - 1.0,
                           f"Rent takes {rent_share:.1%} of revenue: review lease terms or "
                           "consider relocation or downsizing."))
        labor_share = inputs["monthly_labor_cost"] / revenue
        if labor_share > 0.25:
            checks.append((labor_share / 0.25 - 1.0,
                           f"Labor costs equal {labor_share:.1%} of revenue: optimise shift "
                           "scheduling around peak hours and cross-train staff."))
        marketing_share = inputs["monthly_marketing_cost"] / revenue
        if marketing_share > 0.05:
            checks.append((marketing_share / 0.05 - 1.0,
                           f"Marketing spend is {marketing_share:.1%} of revenue: shift toward "
                           "membership and repeat-purchase campaigns."))

    net_margin = fin["net_margin"]
    if fin["net_profit"] < 0 or net_margin < 0.08:
        checks.append((1.0 + max(0.08 - net_margin, 0.0) * 5.0,
                       f"Net margin is {net_margin:.1%} (target 8% or more): raise average "
                       "ticket size, reduce variable costs or increase order volume."))

    payback = fin["payback_period_months"]
    if payback >= NEVER_PAYS_BACK_MONTHS:
        checks.append((3.0, "The store does not pay back its investment within the model "
                            "horizon: revisit the investment size and profit drivers."))
    elif payback > PAYBACK_TARGET_MONTHS:
        checks.append((payback / PAYBACK_TARGET_MONTHS - 1.0,
                       f"Payback period of {payback:.1f} months exceeds the "
                       f"{PAYBACK_TARGET_MONTHS:.0f}-month target: reduce capex or lift profit."))

    daily = inputs["orders_daily"]
    break_even = fin["break_even_daily_orders"]
    if fin["contribution_margin_per_order"] <= 0:
        checks.append((3.0, "Unit contribution is not positive: raise prices or reduce "
                            "variable costs before expanding volume."))
    elif break_even < UNREACHABLE_BREAK_EVEN_DAILY_ORDERS and daily < 1.2 * break_even:
        checks.append((1.2 * break_even / max(daily, 1e-9) - 1.0,
                       f"Daily orders ({daily:.0f}) are within 20% of break-even "
                       f"({break_even:.0f}): increase traffic through exposure campaigns "
                       "and cross-selling."))

    checks.sort(key=lambda item: item[0], reverse=True)
    suggestions = [text for _, text in checks[:MAX_SUGGESTIONS]]
    if not suggestions:
        suggestions.append("No critical issues detected: keep monitoring cost ratios and "
                           "order volume monthly.")
    return suggestions


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank factors by their impact on monthly net profit (+10% change each)."""
    daily = float(analysis_results["predicted_daily_orders"])
    unit_price = float(analysis_results["avg_item_price"])
    inputs = build_inputs(project, daily, unit_price)
    base = compute_financials(inputs)
    base_net = base["net_profit"]

    impacts: List[Tuple[str, float]] = []
    for key, label in SENSITIVITY_FACTORS:
        perturbed = dict(inputs)
        perturbed[key] = perturbed[key] * (1.0 + SENSITIVITY_STEP)
        new_net = compute_financials(perturbed)["net_profit"]
        change = (new_net - base_net) / max(abs(base_net), 1.0) * 100.0
        impacts.append((f"{label} (+{SENSITIVITY_STEP:.0%})", round(change, 2)))
    impacts.sort(key=lambda item: abs(item[1]), reverse=True)

    return {
        "suggestions": _build_suggestions(inputs, base),
        "sensitivity_analysis": impacts,
    }
