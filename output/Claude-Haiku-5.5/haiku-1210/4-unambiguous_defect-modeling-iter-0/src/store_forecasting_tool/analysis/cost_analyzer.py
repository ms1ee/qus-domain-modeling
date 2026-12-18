"""Cost structure, profitability, break-even and sensitivity analysis."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Tuple

from ..core.benchmarks import BENCHMARKS, benchmark_gap, meets_benchmark
from ..core.project_models import Project
from .prediction_engine import predict_daily_orders

OPERATING_DAYS_PER_MONTH = 30
DEPRECIATION_YEARS = 5
MONTHS_PER_YEAR = 12
CHANNEL_COST_LIMIT = 0.25
MAX_SUGGESTIONS = 5
SENSITIVITY_PERTURBATION = 0.10

SENSITIVITY_FACTORS = (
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
    "platform_subsidy_rate",
    "price_elasticity",
)

# Fixed versus variable classification of the main expense categories.
COST_CLASSIFICATION = {
    "rent": "fixed",
    "depreciation": "fixed",
    "labor": "fixed",
    "marketing": "fixed",
    "ingredient": "variable",
    "packaging": "variable",
    "commission": "variable",
    "platform_fee": "variable",
}


@dataclass(frozen=True)
class TieredCostRule:
    rule_id: str
    cost_item: str
    threshold_value: float
    discount_rate: float
    description: str


TIERED_COST_RULES: Tuple[TieredCostRule, ...] = (
    TieredCostRule("ING-T1", "ingredient", 150000.0, 0.03,
                   "Ingredient bulk purchase discount at monthly revenue >= 150,000"),
    TieredCostRule("ING-T2", "ingredient", 300000.0, 0.05,
                   "Ingredient bulk purchase discount at monthly revenue >= 300,000"),
    TieredCostRule("DLV-T1", "platform_fee", 200000.0, 0.10,
                   "Delivery platform fee subsidy at monthly revenue >= 200,000"),
)


def applicable_discount(monthly_revenue: float, cost_item: str) -> Tuple[float, List[str]]:
    """Return the highest discount reached for a cost item and the rule ids applied."""
    best = 0.0
    rule_ids: List[str] = []
    for rule in TIERED_COST_RULES:
        if rule.cost_item == cost_item and monthly_revenue >= rule.threshold_value:
            rule_ids.append(rule.rule_id)
            best = max(best, rule.discount_rate)
    return best, rule_ids


def _ratio(part: float, whole: float) -> float:
    return part / whole if whole > 0 else 0.0


def _monthly_financials(project: Project, daily_orders: float) -> Dict[str, float]:
    price = float(project.avg_item_price)
    daily_revenue = daily_orders * price
    monthly_revenue = daily_revenue * OPERATING_DAYS_PER_MONTH

    ingredient_discount, _ = applicable_discount(monthly_revenue, "ingredient")
    delivery_discount, _ = applicable_discount(monthly_revenue, "platform_fee")

    ingredient = monthly_revenue * project.ingredient_cost_ratio * (1.0 - ingredient_discount)
    packaging = monthly_revenue * project.packaging_cost_ratio
    commission = monthly_revenue * project.commission_rate
    platform_fee = monthly_revenue * project.platform_fee_rate * (1.0 - delivery_discount)
    rent = float(project.monthly_rent)
    labor = float(project.monthly_labor_cost)
    marketing = float(project.monthly_marketing_cost)
    depreciation = float(project.initial_investment) / (DEPRECIATION_YEARS * MONTHS_PER_YEAR)

    cogs = ingredient + packaging
    variable = cogs + commission + platform_fee
    fixed = rent + labor + marketing + depreciation
    gross_profit = monthly_revenue - cogs
    contribution = monthly_revenue - variable
    net = contribution - fixed

    return {
        "daily_revenue": daily_revenue,
        "monthly_revenue": monthly_revenue,
        "ingredient_cost_monthly": ingredient,
        "packaging_cost_monthly": packaging,
        "commission_monthly": commission,
        "platform_fee_monthly": platform_fee,
        "rent_monthly": rent,
        "labor_monthly": labor,
        "marketing_monthly": marketing,
        "depreciation_monthly": depreciation,
        "variable_costs_monthly": variable,
        "fixed_costs_monthly": fixed,
        "gross_profit_monthly": gross_profit,
        "contribution_monthly": contribution,
        "net_profit": net,
        "ingredient_discount": ingredient_discount,
        "platform_fee_discount": delivery_discount,
    }


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Compute cost structure, margins, net profit, payback and break-even."""
    orders = float(prediction_results.get("predicted_daily_orders", 0.0))
    price = float(project.avg_item_price)
    fin = _monthly_financials(project, orders)

    revenue = fin["monthly_revenue"]
    monthly_orders = orders * OPERATING_DAYS_PER_MONTH
    gross_margin = _ratio(fin["gross_profit_monthly"], revenue)
    net_margin = _ratio(fin["net_profit"], revenue)
    variable_per_order = _ratio(fin["variable_costs_monthly"], monthly_orders)
    unit_contribution = price - variable_per_order

    if revenue > 0:
        cm_ratio = fin["contribution_monthly"] / revenue
    else:
        cm_ratio = 1.0 - (
            project.ingredient_cost_ratio
            + project.packaging_cost_ratio
            + project.commission_rate
            + project.platform_fee_rate
        )

    investment = float(project.initial_investment)
    if investment <= 0:
        payback = 0.0
    elif fin["net_profit"] > 0:
        payback = investment / fin["net_profit"]
    else:
        payback = math.inf

    if cm_ratio > 0:
        break_even_revenue = fin["fixed_costs_monthly"] / cm_ratio
    else:
        break_even_revenue = math.inf
    if price > 0 and math.isfinite(break_even_revenue):
        break_even_orders = break_even_revenue / (price * OPERATING_DAYS_PER_MONTH)
    else:
        break_even_orders = math.inf

    category_contribution: Dict[str, Dict[str, float]] = {}
    for name, ratio in (project.categories or {}).items():
        factor = project.category_influence_factors.get(name, 1.0) * project.category_influence_factor
        category_price = price * factor
        category_contribution[name] = {
            "order_share": float(ratio),
            "unit_price": category_price,
            "unit_contribution": category_price * cm_ratio,
        }

    return {
        "predicted_daily_orders": orders,
        "avg_item_price": price,
        "effective_unit_price": float(prediction_results.get(
            "effective_unit_price", project.avg_item_price)),
        "daily_revenue": fin["daily_revenue"],
        "monthly_revenue": revenue,
        "gross_profit_margin": gross_margin,
        "gross_profit_monthly": fin["gross_profit_monthly"],
        "net_profit": fin["net_profit"],
        "net_profit_margin": net_margin,
        "payback_period_months": payback,
        "unit_contribution": unit_contribution,
        "contribution_margin_ratio": cm_ratio,
        "variable_cost_per_order": variable_per_order,
        "variable_costs_monthly": fin["variable_costs_monthly"],
        "fixed_costs_monthly": fin["fixed_costs_monthly"],
        "ingredient_cost_monthly": fin["ingredient_cost_monthly"],
        "packaging_cost_monthly": fin["packaging_cost_monthly"],
        "commission_monthly": fin["commission_monthly"],
        "platform_fee_monthly": fin["platform_fee_monthly"],
        "rent_monthly": fin["rent_monthly"],
        "labor_monthly": fin["labor_monthly"],
        "marketing_monthly": fin["marketing_monthly"],
        "depreciation_monthly": fin["depreciation_monthly"],
        "applied_tier_discounts": {
            "ingredient": fin["ingredient_discount"],
            "platform_fee": fin["platform_fee_discount"],
        },
        "cost_classification": dict(COST_CLASSIFICATION),
        "break_even_daily_orders": break_even_orders,
        "break_even_monthly_revenue": break_even_revenue,
        "category_contribution": category_contribution,
    }


def _net_profit_of(project: Project) -> float:
    prediction = predict_daily_orders(project)
    return float(analyze_costs_and_profits(project, prediction)["net_profit"])


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank factors by profit swing for a +/-10% change, and build suggestions."""
    base_net = float(analysis_results.get("net_profit", _net_profit_of(project)))
    scale = max(abs(base_net), 1.0)

    rankings: List[Tuple[str, float]] = []
    for factor in SENSITIVITY_FACTORS:
        base_value = float(getattr(project, factor))
        if base_value == 0:
            rankings.append((factor, 0.0))
            continue
        low_project = project.copy_with(**{factor: base_value * (1 - SENSITIVITY_PERTURBATION)})
        high_project = project.copy_with(**{factor: base_value * (1 + SENSITIVITY_PERTURBATION)})
        swing = abs(_net_profit_of(high_project) - _net_profit_of(low_project))
        rankings.append((factor, round(swing / scale, 6)))
    rankings.sort(key=lambda item: item[1], reverse=True)

    suggestions = _build_suggestions(project, analysis_results, rankings)
    return {"suggestions": suggestions, "sensitivity_analysis": rankings}


def _build_suggestions(project: Project, results: dict, rankings: List[Tuple[str, float]]) -> List[str]:
    issues: List[Tuple[float, str]] = []

    def add(severity: float, text: str) -> None:
        issues.append((severity, text))

    revenue = float(results.get("monthly_revenue", 0.0))
    gross_margin = float(results.get("gross_profit_margin", 0.0))
    if not meets_benchmark("gross_profit_margin", gross_margin):
        add(benchmark_gap("gross_profit_margin", gross_margin),
            f"Gross margin {gross_margin:.1%} is below the {BENCHMARKS['gross_profit_margin'].reference_value:.0%} benchmark: "
            "renegotiate ingredient and packaging supply prices, reduce waste and tighten portion control.")

    labor_ratio = _ratio(float(results.get("labor_monthly", 0.0)), revenue)
    if not meets_benchmark("labor_cost_ratio", labor_ratio):
        add(benchmark_gap("labor_cost_ratio", labor_ratio),
            f"Labor cost is {labor_ratio:.1%} of revenue: optimize shift scheduling, cross-train staff and align headcount with peak hours.")

    rent_ratio = _ratio(float(results.get("rent_monthly", 0.0)), revenue)
    if not meets_benchmark("rent_cost_ratio", rent_ratio):
        add(benchmark_gap("rent_cost_ratio", rent_ratio),
            f"Rent is {rent_ratio:.1%} of revenue: renegotiate the lease or evaluate a relocation to a lower-cost location.")

    marketing_ratio = _ratio(float(results.get("marketing_monthly", 0.0)), revenue)
    if not meets_benchmark("marketing_cost_ratio", marketing_ratio):
        add(benchmark_gap("marketing_cost_ratio", marketing_ratio),
            f"Promotional spend is {marketing_ratio:.1%} of revenue: focus campaigns on high-conversion channels and cut low-return promotions.")

    channel_ratio = _ratio(
        float(results.get("commission_monthly", 0.0)) + float(results.get("platform_fee_monthly", 0.0)),
        revenue,
    )
    if channel_ratio > CHANNEL_COST_LIMIT:
        add(benchmark_gap("channel_cost_ratio", channel_ratio),
            f"Commission and platform fees take {channel_ratio:.1%} of revenue: negotiate rates or promote direct ordering channels.")

    payback = float(results.get("payback_period_months", math.inf))
    if not meets_benchmark("payback_period_months", payback):
        text = ("Investment does not pay back under current assumptions: reduce initial investment or lift order volume."
                if math.isinf(payback) else
                f"Payback period of {payback:.1f} months exceeds the 24-month benchmark: reduce capital expenditure or improve margins.")
        add(min(benchmark_gap("payback_period_months", payback), 10.0), text)

    net_profit = float(results.get("net_profit", 0.0))
    predicted = float(results.get("predicted_daily_orders", 0.0))
    break_even = float(results.get("break_even_daily_orders", math.inf))
    if net_profit < 0:
        add(5.0, f"The store loses money at {predicted:.1f} orders/day: raise traffic and conversion or reduce fixed costs.")
    elif math.isfinite(break_even) and predicted < break_even * 1.1:
        add(0.5, f"Safety margin over break-even is thin ({predicted:.1f} orders/day vs. break-even {break_even:.1f}).")

    if not meets_benchmark("conversion_rate", project.conversion_rate):
        add(benchmark_gap("conversion_rate", project.conversion_rate),
            f"In-store conversion of {project.conversion_rate:.1%} is below the benchmark: improve menu display, signage and service speed.")

    if rankings and rankings[0][1] > 0:
        top_factor = rankings[0][0]
        add(0.2, f"Most profit-sensitive driver is '{top_factor}': monitor and control it closely.")

    issues.sort(key=lambda item: item[0], reverse=True)
    selected = [text for _, text in issues[:MAX_SUGGESTIONS]]
    if not selected:
        selected = ["All key metrics meet industry benchmarks: maintain current operations and review monthly."]
    return selected
