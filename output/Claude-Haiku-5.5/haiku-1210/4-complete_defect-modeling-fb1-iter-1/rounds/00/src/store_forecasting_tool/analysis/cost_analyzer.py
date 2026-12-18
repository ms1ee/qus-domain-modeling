"""Cost structure, profitability, break-even and sensitivity analysis."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from ..core.project_models import Project
from ..core.validation import BENCHMARKS
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
NO_PAYBACK = -1.0
SENSITIVITY_STEP = 0.10


@dataclass(frozen=True)
class CostTier:
    """A tier of a tiered cost structure."""

    threshold_value: float
    discount_rate: float
    tier_description: str


INGREDIENT_DISCOUNT_TIERS: Tuple[CostTier, ...] = (
    CostTier(0.0, 0.0, "Standard purchasing"),
    CostTier(100000.0, 0.02, "Bulk purchasing: monthly revenue >= 100k CNY, 2% ingredient discount"),
    CostTier(200000.0, 0.04, "Bulk purchasing: monthly revenue >= 200k CNY, 4% ingredient discount"),
)

DELIVERY_SUBSIDY_TIERS: Tuple[CostTier, ...] = (
    CostTier(0.0, 0.0, "No delivery subsidy"),
    CostTier(3000.0, 0.005, "Delivery subsidy: monthly orders >= 3000, commission reduced by 0.5 pt"),
    CostTier(6000.0, 0.010, "Delivery subsidy: monthly orders >= 6000, commission reduced by 1.0 pt"),
)

SENSITIVITY_FACTORS: Tuple[Tuple[str, str], ...] = (
    ("avg_item_price", "Average item price"),
    ("daily_customers", "Daily customer exposure"),
    ("conversion_rate", "In-store conversion rate"),
    ("subsidy_rate", "Platform subsidy rate"),
    ("ingredient_cost_ratio", "Ingredient cost ratio"),
    ("packaging_cost_ratio", "Packaging cost ratio"),
    ("commission_rate", "Commission rate"),
    ("platform_fee_rate", "Platform fee rate"),
    ("monthly_rent", "Monthly rent"),
    ("monthly_labor_cost", "Monthly labor cost"),
    ("monthly_marketing_cost", "Monthly marketing cost"),
)


def select_tier(tiers: Sequence[CostTier], value: float) -> CostTier:
    """Return the highest tier whose threshold is reached by ``value``."""
    chosen = tiers[0]
    for tier in tiers:
        if value >= tier.threshold_value:
            chosen = tier
    return chosen


def _round(value: float, digits: int = 2) -> float:
    return round(float(value), digits)


def analyze_costs_and_profits(project: Project, prediction_results: Mapping[str, Any]) -> Dict[str, Any]:
    """Compute monthly revenue, cost structure, profit, break-even and payback.

    ``avg_item_price`` in the result is the customer unit price after the
    platform subsidy, i.e. the price used for revenue.
    """
    daily_orders = max(0.0, float(prediction_results["predicted_daily_orders"]))
    unit_price = float(prediction_results.get(
        "customer_unit_price", project.avg_item_price * (1.0 - project.subsidy_rate)))
    monthly_orders = daily_orders * DAYS_PER_MONTH
    revenue = monthly_orders * unit_price

    ingredient_tier = select_tier(INGREDIENT_DISCOUNT_TIERS, revenue)
    delivery_tier = select_tier(DELIVERY_SUBSIDY_TIERS, monthly_orders)
    ingredient_ratio = project.ingredient_cost_ratio * (1.0 - ingredient_tier.discount_rate)
    commission_ratio = max(0.0, project.commission_rate - delivery_tier.discount_rate)
    packaging_ratio = project.packaging_cost_ratio
    platform_ratio = project.platform_fee_rate
    variable_ratio = ingredient_ratio + packaging_ratio + commission_ratio + platform_ratio

    ingredients = revenue * ingredient_ratio
    packaging = revenue * packaging_ratio
    commissions = revenue * commission_ratio
    platform_fees = revenue * platform_ratio
    rent = project.monthly_rent
    labor = project.monthly_labor_cost
    marketing = project.monthly_marketing_cost
    depreciation = project.initial_investment / DEPRECIATION_MONTHS

    variable_total = ingredients + packaging + commissions + platform_fees
    fixed_total = rent + labor + marketing + depreciation
    gross_profit = revenue - ingredients - packaging
    net_profit = revenue - variable_total - fixed_total

    def ratio_of_revenue(amount: float) -> float:
        return amount / revenue if revenue > 0 else 0.0

    unit_contribution = unit_price * (1.0 - variable_ratio)
    if unit_contribution > 0:
        break_even_daily = fixed_total / (DAYS_PER_MONTH * unit_contribution)
    else:
        break_even_daily = NO_PAYBACK
    if variable_ratio < 1.0:
        break_even_revenue = fixed_total / (1.0 - variable_ratio)
    else:
        break_even_revenue = NO_PAYBACK

    if project.initial_investment <= 0:
        payback = 0.0
        payback_status = "no upfront investment"
    elif net_profit > 0:
        payback = project.initial_investment / net_profit
        payback_status = "pays back"
    else:
        payback = NO_PAYBACK
        payback_status = "never pays back under current assumptions"

    cost_breakdown = {
        "ingredients": {"type": "variable", "amount": _round(ingredients)},
        "packaging": {"type": "variable", "amount": _round(packaging)},
        "commission": {"type": "variable", "amount": _round(commissions)},
        "platform_fee": {"type": "variable", "amount": _round(platform_fees)},
        "rent": {"type": "fixed", "amount": _round(rent)},
        "labor": {"type": "fixed", "amount": _round(labor)},
        "marketing": {"type": "fixed", "amount": _round(marketing)},
        "depreciation": {"type": "fixed", "amount": _round(depreciation)},
    }

    return {
        "predicted_daily_orders": _round(daily_orders),
        "avg_item_price": _round(unit_price),
        "menu_price": _round(project.avg_item_price),
        "gross_profit_margin": _round(ratio_of_revenue(gross_profit), 4),
        "net_profit": _round(net_profit),
        "payback_period_months": _round(payback),
        "payback_status": payback_status,
        "net_profit_margin": _round(ratio_of_revenue(net_profit), 4),
        "monthly_revenue": _round(revenue),
        "monthly_gross_profit": _round(gross_profit),
        "monthly_variable_costs": _round(variable_total),
        "monthly_fixed_costs": _round(fixed_total),
        "variable_cost_ratio": _round(variable_ratio, 4),
        "ingredient_cost_ratio": _round(ingredient_ratio, 4),
        "packaging_cost_ratio": _round(packaging_ratio, 4),
        "labor_cost_ratio": _round(ratio_of_revenue(labor), 4),
        "rent_cost_ratio": _round(ratio_of_revenue(rent), 4),
        "unit_contribution": _round(unit_contribution),
        "break_even_daily_orders": _round(break_even_daily),
        "break_even_revenue": _round(break_even_revenue),
        "ingredient_tier": ingredient_tier.tier_description,
        "delivery_tier": delivery_tier.tier_description,
        "cost_breakdown": cost_breakdown,
    }


def _shifted_project(project: Project, attribute: str) -> Optional[Project]:
    base_value = float(getattr(project, attribute))
    for factor in (1.0 + SENSITIVITY_STEP, 1.0 - SENSITIVITY_STEP):
        try:
            return replace(project, **{attribute: base_value * factor})
        except ValueError:
            continue
    return None


def _build_suggestions(project: Project, results: Mapping[str, Any],
                       ranked: Sequence[Tuple[str, float]]) -> List[str]:
    suggestions: List[str] = []
    net = float(results["net_profit"])
    payback = float(results["payback_period_months"])
    gross_margin = float(results["gross_profit_margin"])
    ingredient_ratio = float(results["ingredient_cost_ratio"])
    rent_ratio = float(results["rent_cost_ratio"])
    labor_ratio = float(results["labor_cost_ratio"])

    if net < 0:
        suggestions.append(
            f"Monthly net profit is negative ({net:,.0f} CNY): reduce fixed costs or raise order volume.")
    if results.get("payback_status") == "never pays back under current assumptions":
        suggestions.append("The initial investment is never recovered under current assumptions; "
                           "revisit pricing, rent and labor plans before committing capital.")
    elif payback > 24:
        suggestions.append(f"Payback period is {payback:.1f} months, longer than the 24-month benchmark.")

    gross_bench = BENCHMARKS["gross_profit_margin"].industry_value
    if gross_margin < gross_bench:
        suggestions.append(
            f"Gross profit margin {gross_margin:.1%} is below the {gross_bench:.0%} benchmark: "
            "renegotiate ingredient supply or review menu pricing.")
    ingredient_bench = BENCHMARKS["ingredient_cost_ratio"].industry_value
    if ingredient_ratio > ingredient_bench:
        suggestions.append(
            f"Ingredient cost ratio {ingredient_ratio:.1%} exceeds the {ingredient_bench:.0%} benchmark: "
            "consider bulk purchasing or menu cost engineering.")
    rent_bench = BENCHMARKS["rent_cost_ratio"].industry_value
    if rent_ratio > rent_bench:
        suggestions.append(f"Rent takes {rent_ratio:.1%} of revenue (benchmark {rent_bench:.0%}): "
                           "review the lease terms or location.")
    labor_bench = BENCHMARKS["labor_cost_ratio"].industry_value
    if labor_ratio > labor_bench:
        suggestions.append(f"Labor cost takes {labor_ratio:.1%} of revenue (benchmark {labor_bench:.0%}): "
                           "optimize staffing schedules by daypart.")
    if project.subsidy_rate > 0.10:
        suggestions.append(f"Platform subsidy rate of {project.subsidy_rate:.0%} erodes unit price; "
                           "negotiate a lower subsidy share.")
    if project.conversion_rate < 0.20:
        suggestions.append("In-store conversion is low; improve product mix and category match to lift orders.")
    if ranked and ranked[0][1] != 0:
        name, impact = ranked[0]
        suggestions.append(
            f"Net profit is most sensitive to {name}: a 10% change moves monthly net profit by "
            f"{impact:+,.0f} CNY. Prioritize managing this factor.")
    if not suggestions:
        suggestions.append("All key metrics meet the industry benchmarks; keep monitoring order volume monthly.")
    return suggestions


def perform_sensitivity_analysis(project: Project, analysis_results: Mapping[str, Any]) -> Dict[str, Any]:
    """Rank factors by the effect of a 10% change on monthly net profit.

    Returns ``{"suggestions": [...], "sensitivity_analysis": [(factor, impact), ...]}``
    where impact is the change in monthly net profit (CNY) and the list is sorted
    by absolute impact in descending order.
    """
    base_net = float(analysis_results["net_profit"])
    impacts: List[Tuple[str, float]] = []
    for attribute, label in SENSITIVITY_FACTORS:
        if float(getattr(project, attribute)) == 0:
            impacts.append((label, 0.0))
            continue
        variant = _shifted_project(project, attribute)
        if variant is None:
            continue
        variant_results = analyze_costs_and_profits(variant, predict_daily_orders(variant))
        impacts.append((label, _round(float(variant_results["net_profit"]) - base_net)))

    ranked = sorted(impacts, key=lambda item: abs(item[1]), reverse=True)
    return {
        "suggestions": _build_suggestions(project, analysis_results, ranked),
        "sensitivity_analysis": ranked,
    }
