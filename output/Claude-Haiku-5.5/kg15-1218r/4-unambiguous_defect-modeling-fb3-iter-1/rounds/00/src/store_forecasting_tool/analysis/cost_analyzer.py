"""Cost structure, profitability, break-even and sensitivity analysis.

Conventions:
  * Monetary values are CNY per month unless the key says otherwise.
  * "gross_profit_margin" and "contribution_margin_ratio" are percentages.
  * "payback_period_months" is float('inf') when the store never pays back.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Tuple

from ..core.project_models import Project
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
SENSITIVITY_STEP = 0.10
MAX_SUGGESTIONS = 5
INF = float("inf")


@dataclass(frozen=True)
class TieredCostRule:
    """A discount applied when a monthly basis reaches a threshold."""

    basis: str  # "monthly_revenue" or "monthly_orders"
    threshold: float
    discount_rate: float
    description: str


INGREDIENT_BULK_TIERS: Tuple[TieredCostRule, ...] = (
    TieredCostRule("monthly_revenue", 150000.0, 0.03,
                   "Bulk purchasing: ingredient cost -3% at monthly revenue >= 150,000"),
    TieredCostRule("monthly_revenue", 300000.0, 0.05,
                   "Bulk purchasing: ingredient cost -5% at monthly revenue >= 300,000"),
)

DELIVERY_SUBSIDY_TIERS: Tuple[TieredCostRule, ...] = (
    TieredCostRule("monthly_orders", 6000.0, 0.20,
                   "Delivery subsidy: platform fee -20% at monthly orders >= 6,000"),
)

SENSITIVITY_FACTORS: Tuple[Tuple[str, str], ...] = (
    ("Average item price", "avg_item_price"),
    ("Daily customer traffic", "daily_customers"),
    ("In-store conversion rate", "conversion_rate"),
    ("Ingredient cost ratio", "ingredient_cost_ratio"),
    ("Packaging cost ratio", "packaging_cost_ratio"),
    ("Platform commission rate", "commission_rate"),
    ("Payment/service fee rate", "platform_fee_rate"),
    ("Monthly rent", "monthly_rent"),
    ("Monthly labor cost", "monthly_labor_cost"),
    ("Monthly marketing cost", "monthly_marketing_cost"),
    ("Platform subsidy rate", "subsidy_rate"),
    ("Price elasticity", "price_elasticity"),
    ("Category influence factor", "category_influence_factor"),
)


def _tier_discount(rules: Tuple[TieredCostRule, ...], basis_values: Dict[str, float]) -> float:
    best = 0.0
    for rule in rules:
        if basis_values.get(rule.basis, 0.0) >= rule.threshold:
            best = max(best, rule.discount_rate)
    return best


def _cost_model(project: Project, daily_orders: float, price: float) -> Dict[str, Any]:
    """Compute the monthly cost structure and profit figures."""
    monthly_orders = daily_orders * DAYS_PER_MONTH
    monthly_revenue = monthly_orders * price

    bulk_discount = _tier_discount(INGREDIENT_BULK_TIERS, {"monthly_revenue": monthly_revenue})
    delivery_discount = _tier_discount(DELIVERY_SUBSIDY_TIERS, {"monthly_orders": monthly_orders})

    ingredient_ratio = project.ingredient_cost_ratio * (1.0 - bulk_discount)
    packaging_ratio = project.packaging_cost_ratio
    commission_ratio = project.commission_rate
    platform_ratio = project.platform_fee_rate * (1.0 - delivery_discount)

    cogs_ratio = ingredient_ratio + packaging_ratio
    variable_ratio = cogs_ratio + commission_ratio + platform_ratio

    monthly_ingredients = monthly_revenue * ingredient_ratio
    monthly_packaging = monthly_revenue * packaging_ratio
    monthly_commission = monthly_revenue * commission_ratio
    monthly_platform = monthly_revenue * platform_ratio
    monthly_variable = monthly_ingredients + monthly_packaging + monthly_commission + monthly_platform

    monthly_gross_profit = monthly_revenue - monthly_ingredients - monthly_packaging
    gross_margin = (monthly_gross_profit / monthly_revenue * 100.0) if monthly_revenue > 0 else 0.0

    depreciation = project.initial_investment / DEPRECIATION_MONTHS
    monthly_fixed = (
        project.monthly_rent + project.monthly_labor_cost
        + project.monthly_marketing_cost + depreciation
    )
    net_profit = monthly_revenue - monthly_variable - monthly_fixed

    contribution_per_order = price * (1.0 - variable_ratio)
    contribution_ratio = (1.0 - variable_ratio) * 100.0
    if contribution_per_order > 0:
        break_even_monthly = monthly_fixed / contribution_per_order * DAYS_PER_MONTH / DAYS_PER_MONTH
        break_even_daily = monthly_fixed / (contribution_per_order * DAYS_PER_MONTH)
    else:
        break_even_monthly = INF
        break_even_daily = INF

    if project.initial_investment <= 0:
        payback = 0.0
    elif net_profit > 0:
        payback = project.initial_investment / net_profit
    else:
        payback = INF

    return {
        "monthly_orders": monthly_orders,
        "monthly_revenue": monthly_revenue,
        "monthly_ingredient_cost": monthly_ingredients,
        "monthly_packaging_cost": monthly_packaging,
        "monthly_commission": monthly_commission,
        "monthly_platform_fee": monthly_platform,
        "monthly_variable_cost": monthly_variable,
        "monthly_gross_profit": monthly_gross_profit,
        "gross_profit_margin": gross_margin,
        "monthly_rent": project.monthly_rent,
        "monthly_labor_cost": project.monthly_labor_cost,
        "monthly_marketing_cost": project.monthly_marketing_cost,
        "monthly_depreciation": depreciation,
        "monthly_fixed_cost": monthly_fixed,
        "net_profit": net_profit,
        "payback_period_months": payback,
        "variable_cost_ratio": variable_ratio,
        "effective_ingredient_cost_ratio": ingredient_ratio,
        "effective_platform_fee_rate": platform_ratio,
        "bulk_discount": bulk_discount,
        "delivery_discount": delivery_discount,
        "contribution_per_order": contribution_per_order,
        "contribution_margin_ratio": contribution_ratio,
        "break_even_monthly_orders": break_even_monthly,
        "break_even_daily_orders": break_even_daily,
    }


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Analyze costs, profit, payback and break-even for a forecast.

    Returns keys: predicted_daily_orders, avg_item_price, gross_profit_margin,
    net_profit, payback_period_months, plus cost structure and break-even details.
    """
    daily_orders = float(prediction_results["predicted_daily_orders"])
    price = float(prediction_results["avg_item_price"])
    model = _cost_model(project, daily_orders, price)

    category_unit_contribution = {
        name: model["contribution_per_order"] * float(share)
        for name, share in project.categories.items()
    }

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": price,
        "gross_profit_margin": model["gross_profit_margin"],
        "net_profit": model["net_profit"],
        "payback_period_months": model["payback_period_months"],
        "monthly_orders": model["monthly_orders"],
        "monthly_revenue": model["monthly_revenue"],
        "monthly_gross_profit": model["monthly_gross_profit"],
        "monthly_variable_cost": model["monthly_variable_cost"],
        "monthly_fixed_cost": model["monthly_fixed_cost"],
        "variable_costs": {
            "ingredients": model["monthly_ingredient_cost"],
            "packaging": model["monthly_packaging_cost"],
            "commission": model["monthly_commission"],
            "platform_fee": model["monthly_platform_fee"],
        },
        "fixed_costs": {
            "rent": model["monthly_rent"],
            "labor": model["monthly_labor_cost"],
            "marketing": model["monthly_marketing_cost"],
            "depreciation": model["monthly_depreciation"],
        },
        "variable_cost_ratio": model["variable_cost_ratio"],
        "effective_ingredient_cost_ratio": model["effective_ingredient_cost_ratio"],
        "effective_platform_fee_rate": model["effective_platform_fee_rate"],
        "bulk_discount": model["bulk_discount"],
        "delivery_discount": model["delivery_discount"],
        "contribution_per_order": model["contribution_per_order"],
        "contribution_margin_ratio": model["contribution_margin_ratio"],
        "category_unit_contribution": category_unit_contribution,
        "break_even_monthly_orders": model["break_even_monthly_orders"],
        "break_even_daily_orders": model["break_even_daily_orders"],
        "initial_investment": float(project.initial_investment),
    }


def _evaluate_net_profit(project: Project) -> float:
    return analyze_costs_and_profits(project, predict_daily_orders(project))["net_profit"]


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Measure how each factor affects net profit.

    Each factor is increased by 10%; the impact is the change in monthly net
    profit as a percentage of the base net profit (or monthly revenue when the
    base net profit is zero). Returns:
      "sensitivity_analysis": list of (factor name, impact %), sorted by |impact|
      "suggestions": list of improvement suggestion strings
    """
    base_net = float(analysis_results["net_profit"])
    if abs(base_net) > 1e-9:
        reference = abs(base_net)
    else:
        reference = max(float(analysis_results.get("monthly_revenue", 1.0)), 1.0)

    impacts: List[Tuple[str, float]] = []
    for label, attribute in SENSITIVITY_FACTORS:
        base_value = float(getattr(project, attribute))
        changed = project.clone(**{attribute: base_value * (1.0 + SENSITIVITY_STEP)})
        new_net = _evaluate_net_profit(changed)
        impacts.append((label, float((new_net - base_net) / reference * 100.0)))
    impacts.sort(key=lambda item: abs(item[1]), reverse=True)

    return {
        "sensitivity_analysis": impacts,
        "suggestions": _build_suggestions(project, analysis_results, impacts),
    }


def _build_suggestions(
    project: Project,
    results: dict,
    impacts: List[Tuple[str, float]],
) -> List[str]:
    candidates: List[Tuple[int, str]] = []
    revenue = float(results.get("monthly_revenue", 0.0))

    gross_margin = float(results["gross_profit_margin"])
    if gross_margin < 60.0:
        candidates.append((1,
            f"Gross profit margin is {gross_margin:.1f}% (benchmark >= 60%). Tighten portioning "
            "and purchasing to cut ingredient and packaging costs."))

    if revenue > 0:
        rent_share = project.monthly_rent / revenue * 100.0
        if rent_share > 10.0:
            candidates.append((2,
                f"Rent takes {rent_share:.1f}% of revenue (benchmark <= 10%). Review the lease "
                "terms or evaluate a relocation."))
        labor_share = project.monthly_labor_cost / revenue * 100.0
        if labor_share > 25.0:
            candidates.append((2,
                f"Labor takes {labor_share:.1f}% of revenue (benchmark <= 25%). Optimize shift "
                "scheduling and peak-hour staffing."))
        marketing_share = project.monthly_marketing_cost / revenue * 100.0
        if marketing_share > 8.0:
            candidates.append((3,
                f"Marketing takes {marketing_share:.1f}% of revenue (benchmark <= 8%). Shift spend "
                "toward high-return channels."))

    channel_fees = (project.commission_rate + float(results["effective_platform_fee_rate"])) * 100.0
    if channel_fees > 25.0:
        candidates.append((3,
            f"Platform commission and fees total {channel_fees:.1f}% of sales. Negotiate platform "
            "terms or grow owned-channel orders."))

    payback = float(results["payback_period_months"])
    if payback == INF or payback > 24.0:
        candidates.append((1,
            "Payback period exceeds 24 months or the store is loss-making. Raise daily orders "
            "or reduce fixed costs before committing the investment."))

    break_even = float(results["break_even_daily_orders"])
    predicted = float(results["predicted_daily_orders"])
    if break_even != INF and predicted < break_even * 1.2:
        margin = (predicted / break_even - 1.0) * 100.0 if break_even > 0 else 0.0
        candidates.append((2,
            f"Safety margin over break-even is only {margin:.1f}%. Build traffic and conversion "
            "to widen it."))

    categories = project.categories
    if len(categories) < 3 or (categories and max(categories.values()) > 0.6):
        candidates.append((4,
            "Category mix is concentrated. Expanding to a more balanced three-category structure "
            "reduces dependence on one product line."))

    if project.subsidy_rate > 0.10:
        candidates.append((3,
            f"Platform subsidy rate is {project.subsidy_rate * 100:.0f}%, which erodes the customer "
            "unit price. Limit subsidy depth to the volume it actually buys."))

    if impacts:
        top_name, top_impact = impacts[0]
        candidates.append((3,
            f"Most sensitive lever: {top_name} ({top_impact:+.1f}% net profit for a +10% change). "
            "Prioritize managing it."))

    candidates.sort(key=lambda item: item[0])
    suggestions = [text for _, text in candidates[:MAX_SUGGESTIONS]]
    if not suggestions:
        suggestions = [
            "Operating metrics are within benchmark ranges; maintain the current strategy and "
            "review monthly."
        ]
    return suggestions
