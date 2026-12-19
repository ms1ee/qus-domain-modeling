"""Cost structure, contribution margin, break-even and sensitivity analysis."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Tuple

from ..core.project_models import Project

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
INFINITE = float("inf")
DELIVERY_ORDER_THRESHOLD = 150
DELIVERY_FEE_DISCOUNT = 0.20
INGREDIENT_BULK_TIERS: Tuple[Tuple[float, float], ...] = (
    (300000.0, 0.10),
    (150000.0, 0.05),
)
SENSITIVITY_SHIFT = 0.10
MIN_SUGGESTIONS = 3
MAX_SUGGESTIONS = 5

# Fixed parameter entry order used for sensitivity factors.
SENSITIVITY_FACTORS: Tuple[Tuple[str, str], ...] = (
    ("Daily order volume", "daily_orders"),
    ("Average item price", "unit_price"),
    ("Ingredient cost ratio", "ingredient_cost_ratio"),
    ("Packaging cost ratio", "packaging_cost_ratio"),
    ("Commission rate", "commission_rate"),
    ("Platform fee rate", "platform_fee_rate"),
    ("Monthly rent", "monthly_rent"),
    ("Monthly labor cost", "monthly_labor_cost"),
    ("Monthly marketing cost", "monthly_marketing_cost"),
)


def ingredient_bulk_discount(monthly_revenue: float) -> float:
    """Tiered ingredient discount for bulk purchasing based on monthly revenue."""
    for threshold, rate in INGREDIENT_BULK_TIERS:
        if monthly_revenue >= threshold:
            return rate
    return 0.0


def delivery_discount_applies(daily_orders: float) -> bool:
    """Whether the delivery subsidy threshold is reached."""
    return daily_orders >= DELIVERY_ORDER_THRESHOLD


def effective_platform_fee_rate(platform_fee_rate: float, daily_orders: float) -> float:
    """Platform fee rate after the delivery subsidy tier."""
    if delivery_discount_applies(daily_orders):
        return platform_fee_rate * (1.0 - DELIVERY_FEE_DISCOUNT)
    return platform_fee_rate


def unit_variable_cost(
    unit_price: float,
    ingredient_cost_ratio: float,
    packaging_cost_ratio: float,
    commission_rate: float,
    platform_fee_rate: float,
    daily_orders: float,
) -> float:
    """Variable cost per order (ingredients, packaging, commission, platform fee)."""
    fee = effective_platform_fee_rate(platform_fee_rate, daily_orders)
    return unit_price * (
        ingredient_cost_ratio + packaging_cost_ratio + commission_rate + fee
    )


def monthly_financials(
    daily_orders: float,
    unit_price: float,
    ingredient_cost_ratio: float,
    packaging_cost_ratio: float,
    commission_rate: float,
    platform_fee_rate: float,
    monthly_rent: float,
    monthly_labor_cost: float,
    monthly_marketing_cost: float,
    monthly_depreciation: float = 0.0,
) -> Dict[str, float]:
    """Monthly income statement for given operating assumptions."""
    monthly_orders = daily_orders * DAYS_PER_MONTH
    revenue = monthly_orders * unit_price

    discount = ingredient_bulk_discount(revenue)
    ingredient = revenue * ingredient_cost_ratio * (1.0 - discount)
    packaging = revenue * packaging_cost_ratio
    commission = revenue * commission_rate
    platform = revenue * effective_platform_fee_rate(platform_fee_rate, daily_orders)
    variable = ingredient + packaging + commission + platform

    fixed_operating = monthly_rent + monthly_labor_cost + monthly_marketing_cost
    fixed = fixed_operating + monthly_depreciation

    gross_profit = revenue - ingredient - packaging
    contribution = revenue - variable
    net_profit = contribution - fixed
    gross_margin = gross_profit / revenue if revenue > 0 else 0.0

    return {
        "monthly_orders": monthly_orders,
        "revenue": revenue,
        "ingredient_cost": ingredient,
        "packaging_cost": packaging,
        "commission_cost": commission,
        "platform_fee": platform,
        "variable_costs": variable,
        "gross_profit": gross_profit,
        "gross_profit_margin": gross_margin,
        "contribution": contribution,
        "fixed_costs": fixed,
        "monthly_rent": monthly_rent,
        "monthly_labor_cost": monthly_labor_cost,
        "monthly_marketing_cost": monthly_marketing_cost,
        "monthly_depreciation": monthly_depreciation,
        "net_profit": net_profit,
        "ingredient_discount": discount,
    }


def _depreciation(project: Project) -> float:
    return project.initial_investment / DEPRECIATION_MONTHS


def _unit_price(project: Project, results: Dict[str, Any]) -> float:
    return float(results.get("effective_unit_price",
                             results.get("avg_item_price", project.avg_item_price)))


def analyze_costs_and_profits(
    project: Project, prediction_results: Dict[str, Any]
) -> Dict[str, Any]:
    """Analyse costs, profit, payback and break-even.

    Returns the prediction results merged with the financial analysis.
    Payback uses cash flow (net profit plus depreciation). If the store never
    pays back, ``payback_period_months`` is ``float('inf')``.
    """
    daily_orders = float(prediction_results["predicted_daily_orders"])
    unit_price = _unit_price(project, prediction_results)
    depreciation = _depreciation(project)

    financials = monthly_financials(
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
    )

    unit_cost = unit_variable_cost(
        unit_price,
        project.ingredient_cost_ratio,
        project.packaging_cost_ratio,
        project.commission_rate,
        project.platform_fee_rate,
        daily_orders,
    )
    unit_contribution = unit_price - unit_cost
    contribution_ratio = unit_contribution / unit_price if unit_price > 0 else 0.0

    fixed_monthly = financials["fixed_costs"]
    if unit_contribution > 0:
        be_monthly_orders = fixed_monthly / unit_contribution
        be_daily_orders = be_monthly_orders / DAYS_PER_MONTH
        be_revenue = be_monthly_orders * unit_price
    else:
        be_monthly_orders = INFINITE
        be_daily_orders = INFINITE
        be_revenue = INFINITE

    investment = project.initial_investment
    cash_flow = financials["net_profit"] + depreciation
    if investment <= 0:
        payback_months = 0.0
    elif cash_flow > 0:
        payback_months = investment / cash_flow
    else:
        payback_months = INFINITE

    cost_structure: List[Dict[str, Any]] = [
        {"name": "Rent", "behavior": "fixed", "monthly_amount": project.monthly_rent},
        {"name": "Core personnel salaries", "behavior": "fixed",
         "monthly_amount": project.monthly_labor_cost},
        {"name": "Promotional expenses", "behavior": "fixed",
         "monthly_amount": project.monthly_marketing_cost},
        {"name": "Equipment depreciation", "behavior": "fixed",
         "monthly_amount": depreciation},
        {"name": "Ingredients", "behavior": "variable",
         "monthly_amount": financials["ingredient_cost"]},
        {"name": "Packaging", "behavior": "variable",
         "monthly_amount": financials["packaging_cost"]},
        {"name": "Commissions", "behavior": "variable",
         "monthly_amount": financials["commission_cost"]},
        {"name": "Platform fees", "behavior": "variable",
         "monthly_amount": financials["platform_fee"]},
    ]

    total_share = sum(project.categories.values())
    category_contributions: Dict[str, Dict[str, float]] = {}
    for category, proportion in project.categories.items():
        share = proportion / total_share if total_share > 0 else 0.0
        category_contributions[category] = {
            "proportion": proportion,
            "unit_contribution": unit_contribution,
            "monthly_contribution": financials["contribution"] * share,
        }

    result: Dict[str, Any] = dict(prediction_results)
    result.update({
        "predicted_daily_orders": daily_orders,
        "avg_item_price": unit_price,
        "gross_profit_margin": financials["gross_profit_margin"],
        "net_profit": financials["net_profit"],
        "payback_period_months": payback_months,
        "initial_investment": investment,
        "monthly_depreciation": depreciation,
        "monthly_revenue": financials["revenue"],
        "monthly_gross_profit": financials["gross_profit"],
        "monthly_contribution": financials["contribution"],
        "monthly_variable_costs": financials["variable_costs"],
        "monthly_fixed_costs": fixed_monthly,
        "monthly_ingredient_cost": financials["ingredient_cost"],
        "monthly_packaging_cost": financials["packaging_cost"],
        "monthly_commission": financials["commission_cost"],
        "monthly_platform_fee": financials["platform_fee"],
        "monthly_rent": project.monthly_rent,
        "monthly_labor_cost": project.monthly_labor_cost,
        "monthly_marketing_cost": project.monthly_marketing_cost,
        "ingredient_bulk_discount": financials["ingredient_discount"],
        "delivery_fee_discount_applied": delivery_discount_applies(daily_orders),
        "unit_variable_cost": unit_cost,
        "unit_contribution": unit_contribution,
        "contribution_margin_ratio": contribution_ratio,
        "break_even_orders_per_day": be_daily_orders,
        "break_even_orders_per_month": be_monthly_orders,
        "break_even_revenue_monthly": be_revenue,
        "cost_structure": cost_structure,
        "category_contributions": category_contributions,
    })
    return result


def _net_profit_for(inputs: Dict[str, float]) -> float:
    return monthly_financials(**inputs)["net_profit"]


def _base_inputs(project: Project, results: Dict[str, Any]) -> Dict[str, float]:
    return {
        "daily_orders": float(results["predicted_daily_orders"]),
        "unit_price": _unit_price(project, results),
        "ingredient_cost_ratio": project.ingredient_cost_ratio,
        "packaging_cost_ratio": project.packaging_cost_ratio,
        "commission_rate": project.commission_rate,
        "platform_fee_rate": project.platform_fee_rate,
        "monthly_rent": project.monthly_rent,
        "monthly_labor_cost": project.monthly_labor_cost,
        "monthly_marketing_cost": project.monthly_marketing_cost,
        "monthly_depreciation": _depreciation(project),
    }


def _build_suggestions(
    project: Project,
    results: Dict[str, Any],
    sensitivity: List[Tuple[str, float]],
) -> List[str]:
    inputs = _base_inputs(project, results)
    financials = monthly_financials(**inputs)
    revenue = financials["revenue"]
    gross_margin = float(results.get("gross_profit_margin",
                                     financials["gross_profit_margin"]))
    payback = float(results.get("payback_period_months", INFINITE))
    daily_orders = inputs["daily_orders"]

    def ratio(amount: float) -> float:
        return amount / revenue if revenue > 0 else 0.0

    candidates: List[str] = []
    if revenue > 0 and gross_margin < 0.65:
        candidates.append(
            f"[Gross margin] Gross profit margin is {gross_margin:.1%}, below the 65% "
            "benchmark. Renegotiate supplier contracts and tighten portioning to "
            "reduce ingredient and packaging costs."
        )
    if project.ingredient_cost_ratio > 0.30:
        candidates.append(
            f"[Procurement] Ingredient cost ratio is {project.ingredient_cost_ratio:.0%}, "
            "above the ~30% benchmark. Consolidate purchasing to unlock bulk tiers "
            "(5% discount at 150k monthly revenue, 10% at 300k)."
        )
    rent_ratio = ratio(project.monthly_rent)
    if rent_ratio > 0.08:
        candidates.append(
            f"[Rent] Rent takes {rent_ratio:.1%} of revenue against an 8% benchmark. "
            "Negotiate lease terms or review the site location."
        )
    labor_ratio = ratio(project.monthly_labor_cost)
    if labor_ratio > 0.25:
        candidates.append(
            f"[Labor] Labor cost is {labor_ratio:.1%} of revenue. Align shift "
            "scheduling with the weekday and weekend hourly peaks."
        )
    delivery_ratio = ratio(financials["commission_cost"] + financials["platform_fee"])
    if delivery_ratio > 0.25:
        candidates.append(
            f"[Channel costs] Commissions and platform fees consume {delivery_ratio:.1%} "
            "of revenue. Promote direct ordering and aim for the 150 orders/day "
            "delivery subsidy threshold."
        )
    marketing_ratio = ratio(project.monthly_marketing_cost)
    if marketing_ratio > 0.05:
        candidates.append(
            f"[Marketing] Promotional spending is {marketing_ratio:.1%} of revenue. "
            "Shift spend toward channels with measurable order conversion."
        )
    if not math.isfinite(payback) or payback > 24:
        candidates.append(
            "[Payback] Payback period exceeds the 24-month target. Prioritise order "
            "volume growth and reduce the initial investment where possible."
        )
    if daily_orders < 100:
        candidates.append(
            f"[Volume] Forecast daily orders are {daily_orders:.0f}. Improve exposure "
            "through local promotion and improve order conversion with menu bundles."
        )
    if sensitivity:
        top_name, top_impact = max(sensitivity, key=lambda item: item[1])
        candidates.append(
            f"[Sensitivity] {top_name} is the most sensitive profit driver (monthly "
            f"net profit swing of {top_impact:,.0f} within ±10%). Monitor it closely."
        )

    fallbacks = [
        "[Menu] Review the category mix to lift average item price and order conversion.",
        "[Staffing] Track weekday and weekend hourly order curves to match staffing to demand.",
        "[Planning] Re-run the forecast each quarter to keep feasibility assumptions current.",
        "[Governance] Record actual orders and costs monthly to validate forecast inputs.",
    ]
    suggestions = candidates[:MAX_SUGGESTIONS]
    for item in fallbacks:
        if len(suggestions) >= MIN_SUGGESTIONS:
            break
        suggestions.append(item)
    return suggestions[:MAX_SUGGESTIONS]


def perform_sensitivity_analysis(
    project: Project, analysis_results: Dict[str, Any]
) -> Dict[str, Any]:
    """Evaluate how each operating parameter affects monthly net profit.

    Each parameter is moved by ±10% while others stay fixed. The impact degree
    is the absolute swing in monthly net profit. ``sensitivity_analysis`` is the
    sensitivity ranking: (factor name, impact) pairs sorted by degree of impact,
    highest first. The fixed parameter entry order is available through
    ``SENSITIVITY_FACTORS``.
    """
    base = _base_inputs(project, analysis_results)
    sensitivity: List[Tuple[str, float]] = []
    for label, key in SENSITIVITY_FACTORS:
        low = dict(base)
        high = dict(base)
        low[key] = base[key] * (1.0 - SENSITIVITY_SHIFT)
        high[key] = base[key] * (1.0 + SENSITIVITY_SHIFT)
        impact = abs(_net_profit_for(high) - _net_profit_for(low))
        sensitivity.append((label, float(impact)))

    sensitivity.sort(key=lambda item: item[1], reverse=True)
    suggestions = _build_suggestions(project, analysis_results, sensitivity)
    return {
        "suggestions": suggestions,
        "sensitivity_analysis": sensitivity,
    }
