"""Cost structure, contribution margin, break-even and sensitivity analysis."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, Sequence, Tuple

from ..core.benchmarks import get_benchmark
from ..core.project_models import SENSITIVITY_PARAMETERS, Project
from .prediction_engine import run_forecast

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
SCENARIO_RATIOS = (0.5, 0.75, 1.0, 1.25, 1.5)
INF = float("inf")


@dataclass(frozen=True)
class TieredCostRule:
    """A cost tier that applies once monthly orders reach the threshold."""

    threshold: float
    discount_rate: float
    description: str


INGREDIENT_TIERS: Tuple[TieredCostRule, ...] = (
    TieredCostRule(6000, 0.03, "Bulk ingredient purchasing (>= 6,000 orders/month): 3% ingredient discount"),
    TieredCostRule(9000, 0.06, "Bulk ingredient purchasing (>= 9,000 orders/month): 6% ingredient discount"),
)

PLATFORM_FEE_TIERS: Tuple[TieredCostRule, ...] = (
    TieredCostRule(8000, 0.15, "Delivery platform subsidy (>= 8,000 orders/month): 15% reduction of platform fee"),
)

CATEGORY_PRICE_INDEX: Dict[str, float] = {
    "drink": 0.5,
    "beverage": 0.5,
    "dessert": 0.7,
    "snack": 0.8,
    "side": 0.7,
    "meal": 1.2,
    "main": 1.2,
    "set": 1.4,
    "combo": 1.4,
}


def _safe_div(numerator: float, denominator: float, default: float = 0.0) -> float:
    return numerator / denominator if denominator else default


def _select_tier(rules: Sequence[TieredCostRule], monthly_orders: float) -> Tuple[float, str]:
    rate = 0.0
    note = ""
    for rule in sorted(rules, key=lambda r: r.threshold):
        if monthly_orders >= rule.threshold:
            rate = rule.discount_rate
            note = rule.description
    return rate, note


def _category_price_index(name: str) -> float:
    lowered = name.lower()
    for key, index in CATEGORY_PRICE_INDEX.items():
        if key in lowered:
            return index
    return 1.0


def _economics(project: Project, daily_orders: float, effective_price: float) -> Dict[str, Any]:
    """Monthly economics for a given daily order volume."""
    monthly_orders = daily_orders * DAYS_PER_MONTH
    ing_disc, ing_note = _select_tier(INGREDIENT_TIERS, monthly_orders)
    fee_disc, fee_note = _select_tier(PLATFORM_FEE_TIERS, monthly_orders)
    tier_notes = [note for note in (ing_note, fee_note) if note]

    list_price = project.avg_item_price
    unit_food = list_price * project.ingredient_cost_ratio * (1.0 - ing_disc)
    unit_pack = list_price * project.packaging_cost_ratio
    unit_commission = effective_price * project.commission_rate
    unit_platform = effective_price * project.platform_fee_rate * (1.0 - fee_disc)
    unit_variable = unit_food + unit_pack + unit_commission + unit_platform
    unit_contribution = effective_price - unit_variable

    monthly_revenue = monthly_orders * effective_price
    monthly_variable = monthly_orders * unit_variable
    monthly_gross = monthly_orders * (effective_price - unit_food - unit_pack)
    depreciation = project.initial_investment / DEPRECIATION_MONTHS
    monthly_fixed = (
        project.monthly_rent
        + project.monthly_labor_cost
        + project.monthly_marketing_cost
        + depreciation
    )
    net_profit = monthly_revenue - monthly_variable - monthly_fixed
    cash_flow = net_profit + depreciation

    if project.initial_investment <= 0:
        payback = 0.0
    elif cash_flow > 0:
        payback = project.initial_investment / cash_flow
    else:
        payback = INF

    if unit_contribution > 0:
        be_monthly = monthly_fixed / unit_contribution
        be_daily = be_monthly / DAYS_PER_MONTH
        be_revenue = be_monthly * effective_price
    else:
        be_monthly = INF
        be_daily = INF
        be_revenue = INF

    variable_rate = project.commission_rate + project.platform_fee_rate * (1.0 - fee_disc)
    category_rows: List[Dict[str, Any]] = []
    for cat_name, share in project.categories.items():
        index = _category_price_index(cat_name)
        price = effective_price * index
        cost = list_price * index * (project.ingredient_cost_ratio * (1.0 - ing_disc) + project.packaging_cost_ratio)
        contribution = price * (1.0 - variable_rate) - cost
        category_rows.append(
            {
                "name": cat_name,
                "proportion": share,
                "unit_price": price,
                "unit_contribution": contribution,
                "contribution_margin_rate": _safe_div(contribution, price),
            }
        )

    return {
        "daily_orders": daily_orders,
        "monthly_orders": monthly_orders,
        "monthly_revenue": monthly_revenue,
        "monthly_variable_cost": monthly_variable,
        "monthly_fixed_cost": monthly_fixed,
        "depreciation_monthly": depreciation,
        "monthly_gross_profit": monthly_gross,
        "gross_profit_margin": _safe_div(monthly_gross, monthly_revenue),
        "net_profit": net_profit,
        "net_profit_margin": _safe_div(net_profit, monthly_revenue),
        "cash_flow_monthly": cash_flow,
        "payback_period_months": payback,
        "unit_food_cost": unit_food,
        "unit_packaging_cost": unit_pack,
        "unit_commission": unit_commission,
        "unit_platform_fee": unit_platform,
        "unit_variable_cost": unit_variable,
        "unit_contribution": unit_contribution,
        "contribution_margin_rate": _safe_div(unit_contribution, effective_price),
        "break_even_monthly_orders": be_monthly,
        "break_even_daily_orders": be_daily,
        "break_even_revenue": be_revenue,
        "tier_notes": tier_notes,
        "category_contributions": category_rows,
    }


def analyze_costs_and_profits(project: Project, prediction_results: Mapping[str, Any]) -> Dict[str, Any]:
    """Compute KPIs, cost structure, break-even and volume scenarios.

    Required keys: predicted_daily_orders, avg_item_price, gross_profit_margin,
    net_profit, payback_period_months. No value is None; a store that never
    pays back gets ``float('inf')`` as its payback period.
    """
    daily = float(prediction_results["predicted_daily_orders"])
    effective_price = float(prediction_results.get("effective_price", project.avg_item_price))
    econ = _economics(project, daily, effective_price)

    scenarios: List[Dict[str, Any]] = []
    for ratio in SCENARIO_RATIOS:
        scenario_econ = _economics(project, daily * ratio, effective_price)
        scenarios.append(
            {
                "volume_ratio": ratio,
                "daily_orders": daily * ratio,
                "monthly_revenue": scenario_econ["monthly_revenue"],
                "total_cost": scenario_econ["monthly_variable_cost"] + scenario_econ["monthly_fixed_cost"],
                "net_profit": scenario_econ["net_profit"],
            }
        )

    result: Dict[str, Any] = {
        "predicted_daily_orders": daily,
        "avg_item_price": effective_price,
        "list_price": project.avg_item_price,
        "gross_profit_margin": econ["gross_profit_margin"],
        "net_profit": econ["net_profit"],
        "payback_period_months": econ["payback_period_months"],
        "scenarios": scenarios,
    }
    result.update(econ)
    for key in (
        "exposure_rate",
        "store_conversion_rate",
        "order_conversion_rate",
        "forecast_settings",
        "period_averages",
        "volume_curve",
    ):
        if key in prediction_results:
            result[key] = prediction_results[key]
    return result


def _net_profit(project: Project, settings: Mapping[str, Any]) -> float:
    prediction = run_forecast(project, **dict(settings))
    return float(analyze_costs_and_profits(project, prediction)["net_profit"])


def _ratio(numerator: float, denominator: float) -> float:
    if denominator <= 0:
        return INF if numerator > 0 else 0.0
    return numerator / denominator


def _pct(value: float) -> str:
    return f"{value * 100:.1f}%" if math.isfinite(value) else "N/A"


def _build_suggestions(project: Project, results: Mapping[str, Any]) -> List[str]:
    revenue = float(results.get("monthly_revenue", 0.0))
    gross_margin = float(results.get("gross_profit_margin", 0.0))
    payback = float(results.get("payback_period_months", INF))
    daily = float(results.get("predicted_daily_orders", 0.0))
    be_daily = float(results.get("break_even_daily_orders", INF))

    candidates: List[Tuple[str, str]] = []

    bm_gm = get_benchmark("gross_profit_margin")
    if gross_margin < bm_gm:
        candidates.append((
            "Cost Structure",
            f"gross profit margin is {_pct(gross_margin)}, below the {bm_gm * 100:.0f}% benchmark. "
            "Tighten portioning and ingredient waste control to lift gross margin.",
        ))

    bm_ing = get_benchmark("ingredient_cost_ratio")
    if project.ingredient_cost_ratio > bm_ing:
        candidates.append((
            "Procurement",
            f"ingredient cost ratio is {_pct(project.ingredient_cost_ratio)} against a "
            f"{bm_ing * 100:.0f}% benchmark. Negotiate volume-based supplier pricing to reach the bulk purchasing tiers.",
        ))

    rent_ratio = _ratio(project.monthly_rent, revenue)
    bm_rent = get_benchmark("rent_to_revenue")
    if rent_ratio > bm_rent:
        candidates.append((
            "Occupancy",
            f"rent consumes {_pct(rent_ratio)} of revenue (benchmark {bm_rent * 100:.0f}%). "
            "Renegotiate lease terms or prioritise sites with higher passing traffic.",
        ))

    labor_ratio = _ratio(project.monthly_labor_cost, revenue)
    bm_labor = get_benchmark("labor_to_revenue")
    if labor_ratio > bm_labor:
        candidates.append((
            "Staffing",
            f"labour cost is {_pct(labor_ratio)} of revenue (benchmark {bm_labor * 100:.0f}%). "
            "Align shift schedules with the weekday, weekend and holiday volume curves.",
        ))

    channel_rate = project.commission_rate + project.platform_fee_rate
    bm_channel = get_benchmark("channel_fee_rate")
    if channel_rate > bm_channel:
        candidates.append((
            "Channel Mix",
            f"commission and platform fees total {_pct(channel_rate)} of price. "
            "Shift part of the volume to direct ordering and membership channels.",
        ))

    bm_payback = get_benchmark("payback_period_months")
    if payback > bm_payback:
        payback_text = "not reached" if not math.isfinite(payback) else f"{payback:.1f} months"
        candidates.append((
            "Capital Efficiency",
            f"payback period is {payback_text} against a {bm_payback:.0f}-month benchmark. "
            "Review the initial investment scope or raise contribution per order.",
        ))

    if be_daily > daily or (math.isfinite(be_daily) and daily < be_daily * 1.2):
        candidates.append((
            "Traffic & Conversion",
            f"predicted {daily:.1f} orders/day is close to or below the break-even level of "
            f"{be_daily:.1f}. Invest in exposure (platform placement, local promotions) and merchandising.",
        ))

    bm_mkt = get_benchmark("marketing_to_revenue")
    marketing_ratio = _ratio(project.monthly_marketing_cost, revenue)
    if marketing_ratio > bm_mkt:
        candidates.append((
            "Marketing Efficiency",
            f"marketing spend is {_pct(marketing_ratio)} of revenue (benchmark {bm_mkt * 100:.0f}%). "
            "Concentrate spend on channels with measurable order conversion.",
        ))

    bm_conv = get_benchmark("conversion_rate")
    if project.conversion_rate < bm_conv:
        candidates.append((
            "Conversion",
            f"order conversion rate is {_pct(project.conversion_rate)}, below the {bm_conv * 100:.0f}% benchmark. "
            "Improve menu photography, combo design and price-value presentation.",
        ))

    suggestions = [f"{area}: {text}" for area, text in candidates[:5]]

    generic = [
        ("Product Mix", "review category proportions and promote high-contribution categories to lift unit contribution."),
        ("Pricing", "test modest price increases on high-contribution items and cap platform subsidies to protect margin."),
        ("Operations", "track weekend and holiday peaks in the daily volume curve and align inventory and staffing with them."),
    ]
    for area, text in generic:
        if len(suggestions) >= 3:
            break
        suggestions.append(f"{area}: {text}")
    return suggestions[:5]


def perform_sensitivity_analysis(project: Project, analysis_results: Mapping[str, Any]) -> Dict[str, Any]:
    """Rank parameters by the swing in monthly net profit caused by a +/-10% change.

    Returns:
        {
          "suggestions": list[str]  (3-5 improvement suggestions),
          "sensitivity_analysis": list[(factor name, impact)] sorted by impact, descending
                                  (impact = net profit swing in CNY per month)
        }
    """
    settings = dict(analysis_results.get("forecast_settings") or {})

    rows: List[Tuple[str, float]] = []
    for name in SENSITIVITY_PARAMETERS:
        base_value = float(getattr(project, name))
        delta = abs(base_value) * 0.10 if base_value else 0.01
        up = project.with_changes(**{name: base_value + delta})
        down = project.with_changes(**{name: max(0.0, base_value - delta)})
        swing = abs(_net_profit(up, settings) - _net_profit(down, settings))
        rows.append((name, round(swing, 2)))
    rows.sort(key=lambda row: row[1], reverse=True)

    return {
        "suggestions": _build_suggestions(project, analysis_results),
        "sensitivity_analysis": rows,
    }
