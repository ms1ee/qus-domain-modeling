"""Cost structure, profitability, break-even and sensitivity analysis."""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Tuple

from ..core.project_models import Project
from ..core.validators import BENCHMARKS
from .model_config import ModelSettings

MAX_PAYBACK_MONTHS = 999.0
BREAK_EVEN_UNREACHABLE = 999999.0
SENSITIVITY_STEP = 0.10
MAX_SUGGESTIONS = 5
MATERIAL_GAP = 0.10

# Tiered cost structures: (threshold, multiplier applied to the cost ratio).
# Ingredient bulk purchasing: threshold on monthly revenue.
INGREDIENT_BULK_TIERS: Tuple[Tuple[float, float], ...] = (
    (0.0, 1.00),
    (100000.0, 0.97),
    (200000.0, 0.94),
)
# Delivery subsidy: threshold on daily orders, reduces platform fee.
DELIVERY_SUBSIDY_TIERS: Tuple[Tuple[float, float], ...] = (
    (0.0, 1.00),
    (300.0, 0.80),
    (600.0, 0.65),
)

# Relative price index by product category keyword (used for category unit contribution).
CATEGORY_PRICE_INDEX: Dict[str, float] = {
    "main": 1.2,
    "meal": 1.2,
    "set": 1.3,
    "rice": 1.0,
    "drink": 0.6,
    "beverage": 0.6,
    "dessert": 0.8,
    "snack": 0.7,
    "side": 0.7,
}

SENSITIVITY_FACTORS: Tuple[Tuple[str, str], ...] = (
    ("Daily order volume", "daily_orders"),
    ("Customer unit price", "unit_price"),
    ("Ingredient cost ratio", "ingredient_ratio"),
    ("Packaging cost ratio", "packaging_ratio"),
    ("Commission rate", "commission_rate"),
    ("Platform fee rate", "platform_fee_rate"),
    ("Monthly rent", "monthly_rent"),
    ("Monthly labor cost", "monthly_labor"),
    ("Monthly marketing cost", "monthly_marketing"),
)


def _tier_multiplier(value: float, tiers: Tuple[Tuple[float, float], ...]) -> float:
    multiplier = tiers[0][1]
    for threshold, tier_multiplier in tiers:
        if value >= threshold:
            multiplier = tier_multiplier
    return multiplier


def _category_price_index(name: str) -> float:
    lowered = str(name).lower()
    for keyword, index in CATEGORY_PRICE_INDEX.items():
        if keyword in lowered:
            return index
    return 1.0


def _build_inputs(project: Project, daily_orders: float, unit_price: float) -> Dict[str, float]:
    return {
        "daily_orders": float(daily_orders),
        "unit_price": float(unit_price),
        "ingredient_ratio": float(project.ingredient_cost_ratio),
        "packaging_ratio": float(project.packaging_cost_ratio),
        "commission_rate": float(project.commission_rate),
        "platform_fee_rate": float(project.platform_fee_rate),
        "monthly_rent": float(project.monthly_rent),
        "monthly_labor": float(project.monthly_labor_cost),
        "monthly_marketing": float(project.monthly_marketing_cost),
        "initial_investment": float(project.initial_investment),
    }


def _financials(inputs: Dict[str, float], settings: ModelSettings) -> Dict[str, float]:
    """Monthly financial model shared by the analysis and sensitivity analysis."""
    days = float(settings.days_per_month)
    daily = max(0.0, inputs["daily_orders"])
    price = max(0.0, inputs["unit_price"])

    monthly_orders = daily * days
    revenue = monthly_orders * price

    ingredient_multiplier = _tier_multiplier(revenue, INGREDIENT_BULK_TIERS)
    platform_multiplier = _tier_multiplier(daily, DELIVERY_SUBSIDY_TIERS)
    ingredient_rate = inputs["ingredient_ratio"] * ingredient_multiplier
    platform_rate = inputs["platform_fee_rate"] * platform_multiplier
    packaging_rate = inputs["packaging_ratio"]
    commission_rate = inputs["commission_rate"]

    ingredient_cost = revenue * ingredient_rate
    packaging_cost = revenue * packaging_rate
    commission_cost = revenue * commission_rate
    platform_cost = revenue * platform_rate
    variable_cost = ingredient_cost + packaging_cost + commission_cost + platform_cost
    variable_ratio = ingredient_rate + packaging_rate + commission_rate + platform_rate

    depreciation = inputs["initial_investment"] / max(1, settings.depreciation_months)
    rent = inputs["monthly_rent"]
    labor = inputs["monthly_labor"]
    marketing = inputs["monthly_marketing"]
    cash_fixed = rent + labor + marketing
    total_fixed = cash_fixed + depreciation

    gross_profit = revenue - ingredient_cost - packaging_cost
    cash_profit = revenue - variable_cost - cash_fixed
    net_profit = cash_profit - depreciation

    unit_contribution = price * (1.0 - variable_ratio)
    if unit_contribution > 0:
        break_even = total_fixed / (unit_contribution * days)
    else:
        break_even = BREAK_EVEN_UNREACHABLE
    break_even = min(break_even, BREAK_EVEN_UNREACHABLE)

    investment = inputs["initial_investment"]
    if investment <= 0:
        payback = 0.0
    elif cash_profit > 0:
        payback = min(investment / cash_profit, MAX_PAYBACK_MONTHS)
    else:
        payback = MAX_PAYBACK_MONTHS

    return {
        "monthly_orders": monthly_orders,
        "monthly_revenue": revenue,
        "ingredient_cost": ingredient_cost,
        "packaging_cost": packaging_cost,
        "commission_cost": commission_cost,
        "platform_cost": platform_cost,
        "variable_cost": variable_cost,
        "variable_ratio": variable_ratio,
        "depreciation": depreciation,
        "rent": rent,
        "labor": labor,
        "marketing": marketing,
        "cash_fixed": cash_fixed,
        "total_fixed": total_fixed,
        "gross_profit": gross_profit,
        "cash_profit": cash_profit,
        "net_profit": net_profit,
        "unit_contribution": unit_contribution,
        "break_even_daily_orders": break_even,
        "payback_months": payback,
        "ingredient_multiplier": ingredient_multiplier,
        "platform_multiplier": platform_multiplier,
    }


def _gap_above(value: float, high: float) -> float:
    return (value - high) / high if high > 0 else value


def _gap_below(value: float, low: float) -> float:
    return (low - value) / low if low > 0 else 0.0


def _build_suggestions(project: Project, results: dict, ranking: List[Tuple[str, float]]) -> List[str]:
    """Data-driven improvement suggestions; the count adapts to the number of material gaps."""
    issues: List[Tuple[float, str]] = []
    revenue = float(results.get("monthly_revenue", 0.0))
    breakdown = results.get("cost_breakdown", {}) or {}

    gross_margin = float(results.get("gross_profit_margin", 0.0))
    low, _ = BENCHMARKS["gross_margin"]
    if gross_margin < low:
        issues.append((
            _gap_below(gross_margin, low),
            f"Gross profit margin is {gross_margin:.1%}, below the benchmark of {low:.0%}; "
            "renegotiate ingredient purchasing and tighten portion control.",
        ))

    def share(key: str) -> float:
        return float(breakdown.get(key, 0.0)) / revenue if revenue > 0 else 0.0

    revenue_checks = (
        ("labor", "labor_ratio", "Labor cost",
         "Optimise staffing schedules and cross-train core staff to lift productivity."),
        ("rent", "rent_ratio", "Rent",
         "Renegotiate the lease or review whether the location suits its revenue."),
        ("marketing", "marketing_ratio", "Marketing spend",
         "Shift promotional spend toward channels with higher conversion."),
    )
    for key, bench, label, tip in revenue_checks:
        value = share(key)
        _, high = BENCHMARKS[bench]
        if value > high:
            issues.append((
                _gap_above(value, high),
                f"{label} takes {value:.1%} of revenue (benchmark up to {high:.0%}). {tip}",
            ))

    raw_checks = (
        ("ingredient_cost_ratio", float(project.ingredient_cost_ratio), "Ingredient cost ratio",
         "Tighten bulk purchasing, reduce waste and standardise recipes."),
        ("packaging_cost_ratio", float(project.packaging_cost_ratio), "Packaging cost ratio",
         "Consolidate packaging suppliers and reduce over-packaging."),
        ("commission_rate", float(project.commission_rate), "Delivery commission rate",
         "Push direct ordering channels to lower third-party commissions."),
        ("platform_fee_rate", float(project.platform_fee_rate), "Platform fee rate",
         "Negotiate platform fee tiers or join subsidy programmes."),
    )
    for key, value, label, tip in raw_checks:
        _, high = BENCHMARKS[key]
        if value > high:
            issues.append((
                _gap_above(value, high),
                f"{label} is {value:.1%} (benchmark up to {high:.1%}). {tip}",
            ))

    payback = float(results.get("payback_period_months", MAX_PAYBACK_MONTHS))
    _, payback_high = BENCHMARKS["payback_months"]
    if payback > payback_high:
        issues.append((
            _gap_above(payback, payback_high),
            f"Payback period of {payback:.1f} months exceeds the {payback_high:.0f}-month benchmark; "
            "raise daily orders or reduce fixed costs to shorten recovery.",
        ))

    net_margin = float(results.get("net_margin", 0.0))
    low_net, _ = BENCHMARKS["net_margin"]
    if net_margin < low_net:
        issues.append((
            _gap_below(net_margin, low_net),
            f"Net profit margin is {net_margin:.1%}, below the {low_net:.0%} benchmark; "
            "review the highest-cost lines first.",
        ))

    safety = float(results.get("safety_margin_ratio", 0.0))
    low_safety, _ = BENCHMARKS["safety_margin"]
    if safety < low_safety:
        issues.append((
            _gap_below(safety, low_safety),
            f"Safety margin above break-even is only {safety:.1%}; "
            "volatility in traffic could cause losses, so build a buffer of demand.",
        ))

    material = [item for item in issues if item[0] >= MATERIAL_GAP]
    chosen = material if material else issues[:1]
    chosen = sorted(chosen, key=lambda item: item[0], reverse=True)[:MAX_SUGGESTIONS]

    suggestions = [message for _, message in chosen]
    if not issues:
        suggestions.append("All monitored metrics are within benchmark ranges; maintain the current operating strategy.")
    if ranking:
        top_name, top_value = ranking[0]
        suggestions.append(
            f"Profit is most sensitive to {top_name} (elasticity {top_value:+.2f}); "
            "prioritise monitoring this factor."
        )
    return suggestions


def analyze_costs_and_profits(
    project: Project,
    prediction_results: dict,
    settings: Optional[ModelSettings] = None,
) -> dict:
    """Analyse cost structure, profitability and break-even for the predicted volume."""
    settings = settings or ModelSettings()
    daily = float(prediction_results.get("predicted_daily_orders", 0.0))
    effective_price = float(
        prediction_results.get(
            "effective_unit_price",
            float(project.avg_item_price) * (1.0 - settings.subsidy_rate),
        )
    )

    fin = _financials(_build_inputs(project, daily, effective_price), settings)
    revenue = fin["monthly_revenue"]

    gross_margin = fin["gross_profit"] / revenue if revenue > 0 else 0.0
    net_margin = fin["net_profit"] / revenue if revenue > 0 else 0.0
    unit_contribution = fin["unit_contribution"]
    contribution_ratio = unit_contribution / effective_price if effective_price > 0 else 0.0

    break_even = fin["break_even_daily_orders"]
    if daily > 0 and break_even < BREAK_EVEN_UNREACHABLE:
        safety_margin = (daily - break_even) / daily
    else:
        safety_margin = 0.0

    investment = float(project.initial_investment)
    if investment <= 0:
        payback_status = "no upfront investment"
    elif fin["payback_months"] >= MAX_PAYBACK_MONTHS:
        payback_status = "does not pay back within the planning horizon"
    else:
        payback_status = f"pays back in {fin['payback_months']:.1f} months"

    total_ratio = sum(max(0.0, float(v)) for v in project.categories.values()) or 1.0
    category_contribution: Dict[str, dict] = {}
    days = float(settings.days_per_month)
    for name, ratio in project.categories.items():
        share = max(0.0, float(ratio)) / total_ratio
        category_price = effective_price * _category_price_index(name)
        category_unit = category_price * (1.0 - fin["variable_ratio"])
        category_contribution[str(name)] = {
            "ratio": share,
            "unit_price": category_price,
            "unit_contribution": category_unit,
            "monthly_contribution": daily * share * days * category_unit,
        }

    return {
        "predicted_daily_orders": daily,
        "avg_item_price": effective_price,
        "list_item_price": float(project.avg_item_price),
        "monthly_orders": fin["monthly_orders"],
        "monthly_revenue": revenue,
        "monthly_gross_profit": fin["gross_profit"],
        "gross_profit_margin": gross_margin,
        "monthly_variable_cost": fin["variable_cost"],
        "monthly_fixed_cost": fin["cash_fixed"],
        "monthly_depreciation": fin["depreciation"],
        "total_monthly_fixed_cost": fin["total_fixed"],
        "monthly_cash_profit": fin["cash_profit"],
        "net_profit": fin["net_profit"],
        "net_margin": net_margin,
        "payback_period_months": fin["payback_months"],
        "payback_status": payback_status,
        "unit_contribution": unit_contribution,
        "contribution_margin_ratio": contribution_ratio,
        "variable_cost_ratio": fin["variable_ratio"],
        "break_even_daily_orders": break_even,
        "safety_margin_ratio": safety_margin,
        "days_per_month": int(settings.days_per_month),
        "cost_breakdown": {
            "ingredient": fin["ingredient_cost"],
            "packaging": fin["packaging_cost"],
            "commission": fin["commission_cost"],
            "platform_fee": fin["platform_cost"],
            "rent": fin["rent"],
            "labor": fin["labor"],
            "marketing": fin["marketing"],
            "depreciation": fin["depreciation"],
        },
        "tier_multipliers": {
            "ingredient_cost": fin["ingredient_multiplier"],
            "platform_fee": fin["platform_multiplier"],
        },
        "category_contribution": category_contribution,
    }


def perform_sensitivity_analysis(
    project: Project,
    analysis_results: dict,
    settings: Optional[ModelSettings] = None,
) -> dict:
    """Rank factors by profit elasticity and generate improvement suggestions.

    Elasticity = relative change in net profit per relative change in the factor,
    estimated by moving each factor +/-10% around the base case.
    """
    settings = settings or ModelSettings()
    daily = float(analysis_results.get("predicted_daily_orders", 0.0))
    price = float(
        analysis_results.get(
            "avg_item_price",
            float(project.avg_item_price) * (1.0 - settings.subsidy_rate),
        )
    )
    base_inputs = _build_inputs(project, daily, price)
    base_net = _financials(base_inputs, settings)["net_profit"]
    scale = max(abs(base_net), 1.0)

    ranking: List[Tuple[str, float]] = []
    for label, key in SENSITIVITY_FACTORS:
        up_inputs = dict(base_inputs)
        down_inputs = dict(base_inputs)
        up_inputs[key] = base_inputs[key] * (1.0 + SENSITIVITY_STEP)
        down_inputs[key] = base_inputs[key] * (1.0 - SENSITIVITY_STEP)
        net_up = _financials(up_inputs, settings)["net_profit"]
        net_down = _financials(down_inputs, settings)["net_profit"]
        elasticity = (net_up - net_down) / (2.0 * SENSITIVITY_STEP * scale)
        if math.isnan(elasticity) or math.isinf(elasticity):
            elasticity = 0.0
        ranking.append((label, round(float(elasticity), 4)))

    ranking.sort(key=lambda item: abs(item[1]), reverse=True)
    suggestions = _build_suggestions(project, analysis_results, ranking)

    return {
        "sensitivity_analysis": ranking,
        "suggestions": suggestions,
    }
