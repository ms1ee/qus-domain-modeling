"""Cost structure analysis, profitability, break-even, sensitivity and suggestions."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..core.project_models import Project
from ..core.validation import BENCHMARKS
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
UNREACHABLE = -1.0  # sentinel: payback never reached / break-even not reachable
SENSITIVITY_SHIFT = 0.10

SENSITIVITY_FIELDS = (
    "avg_item_price",
    "daily_customers",
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
    "commission_rate",
    "platform_fee_rate",
    "initial_investment",
    "subsidy_rate",
    "price_elasticity",
    "category_influence_factor",
)


@dataclass(frozen=True)
class TieredCostRule:
    threshold_value: float
    discount_rate: float
    description: str


INGREDIENT_TIERS: Tuple[TieredCostRule, ...] = (
    TieredCostRule(300, 0.03, "Bulk ingredient purchasing: daily orders >= 300 give a 3% ingredient discount"),
    TieredCostRule(500, 0.06, "Bulk ingredient purchasing: daily orders >= 500 give a 6% ingredient discount"),
)
DELIVERY_SUBSIDY_TIERS: Tuple[TieredCostRule, ...] = (
    TieredCostRule(400, 0.10, "Delivery subsidy: daily orders >= 400 cut platform fees by 10%"),
)
CATEGORY_COST_ADJUSTMENTS = {"drink": 0.05, "beverage": 0.05, "dessert": 0.02}


def _safe_div(numerator: float, denominator: float) -> float:
    return float(numerator) / float(denominator) if denominator else 0.0


def _applicable_tier(rules: Sequence[TieredCostRule], daily_orders: float) -> Optional[TieredCostRule]:
    applicable = [r for r in rules if daily_orders >= r.threshold_value]
    return max(applicable, key=lambda r: r.threshold_value) if applicable else None


def _category_cost_adjustment(name: str) -> float:
    lower = name.lower()
    for keyword, adjustment in CATEGORY_COST_ADJUSTMENTS.items():
        if keyword in lower:
            return adjustment
    return 0.0


def _economics(project: Project, daily_orders: float) -> Dict[str, Any]:
    """Unit and monthly economics for a given daily order volume."""
    unit_price = project.avg_item_price * (1.0 - project.subsidy_rate)
    applied: List[str] = []

    ingredient_rate = project.ingredient_cost_ratio
    ingredient_tier = _applicable_tier(INGREDIENT_TIERS, daily_orders)
    if ingredient_tier is not None:
        ingredient_rate *= 1.0 - ingredient_tier.discount_rate
        applied.append(ingredient_tier.description)

    platform_rate = project.platform_fee_rate
    delivery_tier = _applicable_tier(DELIVERY_SUBSIDY_TIERS, daily_orders)
    if delivery_tier is not None:
        platform_rate *= 1.0 - delivery_tier.discount_rate
        applied.append(delivery_tier.description)

    packaging_rate = project.packaging_cost_ratio
    commission_rate = project.commission_rate
    variable_rate = ingredient_rate + packaging_rate + commission_rate + platform_rate
    cm_ratio = 1.0 - variable_rate
    unit_contribution = unit_price * cm_ratio

    monthly_orders = daily_orders * DAYS_PER_MONTH
    monthly_revenue = monthly_orders * unit_price
    monthly_variable = monthly_revenue * variable_rate
    depreciation = project.initial_investment / DEPRECIATION_MONTHS
    fixed = {
        "rent": project.monthly_rent,
        "labor": project.monthly_labor_cost,
        "marketing": project.monthly_marketing_cost,
        "depreciation": depreciation,
    }
    fixed_total = sum(fixed.values())
    net_profit = monthly_revenue - monthly_variable - fixed_total

    gross_margin = 1.0 - ingredient_rate - packaging_rate if unit_price > 0 else 0.0

    if project.initial_investment <= 0:
        payback = 0.0
    elif net_profit > 0:
        payback = project.initial_investment / net_profit
    else:
        payback = UNREACHABLE

    if unit_contribution > 0:
        break_even_orders = fixed_total / (unit_contribution * DAYS_PER_MONTH)
    else:
        break_even_orders = UNREACHABLE
    break_even_revenue = fixed_total / cm_ratio if cm_ratio > 0 else UNREACHABLE

    return {
        "unit_price": unit_price,
        "ingredient_rate": ingredient_rate,
        "packaging_rate": packaging_rate,
        "commission_rate": commission_rate,
        "platform_rate": platform_rate,
        "variable_rate": variable_rate,
        "cm_ratio": cm_ratio,
        "unit_contribution": unit_contribution,
        "monthly_revenue": monthly_revenue,
        "monthly_variable": monthly_variable,
        "fixed": fixed,
        "fixed_total": fixed_total,
        "net_profit": net_profit,
        "gross_margin": gross_margin,
        "payback": payback,
        "break_even_orders": break_even_orders,
        "break_even_revenue": break_even_revenue,
        "applied_tiers": applied,
    }


def _benchmark_rows(project: Project, econ: Dict[str, Any]) -> List[Dict[str, Any]]:
    revenue = econ["monthly_revenue"]
    fixed = econ["fixed"]
    rows: List[Dict[str, Any]] = []

    def add(metric: str, actual: float, higher_is_better: bool) -> None:
        bench = BENCHMARKS[metric].value
        if higher_is_better:
            assessment = "meets benchmark" if actual >= bench else "below benchmark"
        else:
            assessment = "within benchmark" if actual <= bench else "above benchmark"
        rows.append({"metric": metric, "actual": actual, "benchmark": bench, "assessment": assessment})

    add("ingredient_cost_ratio", econ["ingredient_rate"], False)
    add("packaging_cost_ratio", econ["packaging_rate"], False)
    add("commission_rate", econ["commission_rate"], False)
    add("platform_fee_rate", econ["platform_rate"], False)
    add("conversion_rate", project.conversion_rate, True)
    add("gross_profit_margin", econ["gross_margin"], True)
    add("labor_to_revenue", _safe_div(fixed["labor"], revenue), False)
    add("rent_to_revenue", _safe_div(fixed["rent"], revenue), False)
    add("marketing_to_revenue", _safe_div(fixed["marketing"], revenue), False)
    return rows


def analyze_costs_and_profits(project: Project, prediction_results: Dict[str, Any]) -> Dict[str, Any]:
    """Analyze cost structure, contribution margins, profit, payback and break-even.

    Monetary values are in CNY; ``net_profit`` is monthly. ``payback_period_months``
    is ``-1.0`` when the store never pays back under the current assumptions.
    """
    daily_orders = float(prediction_results["predicted_daily_orders"])
    econ = _economics(project, daily_orders)
    revenue = econ["monthly_revenue"]

    category_contribution = {}
    for name, ratio in project.categories.items():
        adjusted_cm = econ["cm_ratio"] - _category_cost_adjustment(name)
        category_contribution[name] = {
            "proportion": ratio,
            "unit_contribution": econ["unit_price"] * adjusted_cm,
            "contribution_margin_ratio": adjusted_cm,
        }

    variable_breakdown = {
        "ingredient": revenue * econ["ingredient_rate"],
        "packaging": revenue * econ["packaging_rate"],
        "commission": revenue * econ["commission_rate"],
        "platform_fee": revenue * econ["platform_rate"],
    }

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": project.avg_item_price,
        "customer_unit_price": econ["unit_price"],
        "gross_profit_margin": econ["gross_margin"],
        "net_profit": econ["net_profit"],
        "payback_period_months": econ["payback"],
        "monthly_revenue": revenue,
        "monthly_variable_costs": econ["monthly_variable"],
        "monthly_fixed_costs": econ["fixed_total"],
        "cost_structure": {"fixed": dict(econ["fixed"]), "variable": variable_breakdown},
        "unit_contribution": econ["unit_contribution"],
        "contribution_margin_ratio": econ["cm_ratio"],
        "category_contribution": category_contribution,
        "break_even_daily_orders": econ["break_even_orders"],
        "break_even_monthly_revenue": econ["break_even_revenue"],
        "applied_tiers": list(econ["applied_tiers"]),
        "subsidy_rate": project.subsidy_rate,
        "price_elasticity": project.price_elasticity,
        "category_influence_factor": project.category_influence_factor,
        "conversion_stages": list(prediction_results.get("conversion_stages", [])),
        "fluctuation_curves": prediction_results.get("fluctuation_curves", {}),
        "benchmark_comparison": _benchmark_rows(project, econ),
    }


def _net_profit_for(project: Project) -> float:
    prediction = predict_daily_orders(project)
    econ = _economics(project, prediction["predicted_daily_orders"])
    return float(econ["net_profit"])


def _build_suggestions(project: Project, analysis: Dict[str, Any]) -> List[str]:
    revenue = float(analysis.get("monthly_revenue", 0.0))
    gross = float(analysis.get("gross_profit_margin", 0.0))
    structure = analysis.get("cost_structure", {})
    fixed = structure.get("fixed", {})
    variable = structure.get("variable", {})
    labor_ratio = _safe_div(fixed.get("labor", 0.0), revenue)
    rent_ratio = _safe_div(fixed.get("rent", 0.0), revenue)
    marketing_ratio = _safe_div(fixed.get("marketing", 0.0), revenue)
    channel_ratio = _safe_div(variable.get("commission", 0.0) + variable.get("platform_fee", 0.0), revenue)
    payback = float(analysis.get("payback_period_months", UNREACHABLE))
    conversion = project.conversion_rate

    bench = {k: v.value for k, v in BENCHMARKS.items()}
    candidates: List[Tuple[float, str]] = []
    if gross < bench["gross_profit_margin"]:
        candidates.append((bench["gross_profit_margin"] - gross,
                           f"Gross profit margin is {gross:.1%}, below the {bench['gross_profit_margin']:.0%} benchmark: "
                           "renegotiate ingredient supply terms, tighten portion control and reduce waste."))
    if project.ingredient_cost_ratio > bench["ingredient_cost_ratio"]:
        candidates.append((project.ingredient_cost_ratio - bench["ingredient_cost_ratio"],
                           f"Ingredient cost ratio is {project.ingredient_cost_ratio:.1%} versus a "
                           f"{bench['ingredient_cost_ratio']:.0%} benchmark: consolidate purchasing and standardize recipes."))
    if labor_ratio > bench["labor_to_revenue"]:
        candidates.append((labor_ratio - bench["labor_to_revenue"],
                           f"Labor cost is {labor_ratio:.1%} of revenue (benchmark {bench['labor_to_revenue']:.0%}): "
                           "align shift scheduling with the daily order peaks and cross-train staff."))
    if rent_ratio > bench["rent_to_revenue"]:
        candidates.append((rent_ratio - bench["rent_to_revenue"],
                           f"Rent is {rent_ratio:.1%} of revenue (benchmark {bench['rent_to_revenue']:.0%}): "
                           "review lease terms or consider a smaller footprint for this location."))
    if channel_ratio > 0.24:
        candidates.append((channel_ratio - 0.24,
                           f"Delivery commission and platform fees absorb {channel_ratio:.1%} of revenue: "
                           "grow private-domain and membership ordering and negotiate platform rates."))
    if conversion < bench["conversion_rate"]:
        candidates.append((bench["conversion_rate"] - conversion,
                           f"In-store conversion is {conversion:.1%} versus a {bench['conversion_rate']:.0%} benchmark: "
                           "optimize menu layout, combo recommendations and storefront presentation."))
    if payback < 0:
        candidates.append((1.0, "The store does not pay back under current assumptions: lower the initial "
                                "investment, raise order volume or cut fixed costs before opening."))
    elif payback > 24:
        candidates.append((payback / 24.0 - 1.0,
                           f"Payback period is {payback:.1f} months (above 24): focus on volume growth and fixed-cost control."))
    if marketing_ratio > bench["marketing_to_revenue"]:
        candidates.append((marketing_ratio - bench["marketing_to_revenue"],
                           f"Marketing spend is {marketing_ratio:.1%} of revenue (benchmark {bench['marketing_to_revenue']:.0%}): "
                           "shift budget toward low-cost channels with measurable returns."))

    candidates.sort(key=lambda item: item[0], reverse=True)
    texts = [text for _, text in candidates]

    generic = [
        "Align weekend and holiday promotions with the forecasted fluctuation curve to smooth demand peaks.",
        f"Test platform subsidy rates between 3% and 8%; the volume gain must outweigh the price cut on contribution margin "
        f"(current subsidy {project.subsidy_rate:.0%}, elasticity {project.price_elasticity:.2f}).",
        "Expand high-contribution categories and review low-margin items each quarter.",
        "Re-run the sensitivity analysis monthly with actual order data to refine the forecast.",
    ]
    for text in generic:
        if len(texts) >= 3:
            break
        if text not in texts:
            texts.append(text)
    return texts[:5]


def perform_sensitivity_analysis(project: Project, analysis_results: Dict[str, Any]) -> Dict[str, Any]:
    """Rank parameters by impact on monthly net profit and build improvement suggestions.

    Each numeric parameter is shifted by -10% and +10%; the impact is the absolute
    change in monthly net profit between the two scenarios (CNY).
    """
    impacts: List[Tuple[str, float]] = []
    for field in SENSITIVITY_FIELDS:
        base = float(getattr(project, field))
        low = _net_profit_for(project.copy_with(**{field: base * (1.0 - SENSITIVITY_SHIFT)}))
        high = _net_profit_for(project.copy_with(**{field: base * (1.0 + SENSITIVITY_SHIFT)}))
        impacts.append((field, abs(high - low)))
    impacts.sort(key=lambda item: item[1], reverse=True)

    return {
        "suggestions": _build_suggestions(project, analysis_results),
        "sensitivity_analysis": [(name, float(value)) for name, value in impacts],
    }
