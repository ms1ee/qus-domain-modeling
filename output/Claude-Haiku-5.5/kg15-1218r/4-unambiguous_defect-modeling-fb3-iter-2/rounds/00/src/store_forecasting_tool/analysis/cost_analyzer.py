"""Cost structure, contribution margin, break-even, profit and sensitivity analysis."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Iterable

from ..core.project_models import Project
from ..core.validation import BENCHMARKS
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
NO_PAYBACK = -1.0  # sentinel: the store never pays back / no break-even exists
MAX_SUGGESTIONS = 5
SENSITIVITY_STEP = 0.10
SENSITIVITY_FACTORS: tuple[str, ...] = (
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
)


@dataclass(frozen=True)
class TieredCostRule:
    """Discount applied to a cost once a monthly threshold is reached."""

    threshold: float
    discount_rate: float


# Ingredient discounts for bulk purchasing at higher monthly revenue.
INGREDIENT_TIERS: tuple[TieredCostRule, ...] = (
    TieredCostRule(threshold=300000.0, discount_rate=0.05),
    TieredCostRule(threshold=150000.0, discount_rate=0.03),
)
# Delivery platform fee subsidy once monthly revenue reaches the threshold.
PLATFORM_FEE_TIERS: tuple[TieredCostRule, ...] = (
    TieredCostRule(threshold=200000.0, discount_rate=0.10),
)


def _tier_discount(rules: Iterable[TieredCostRule], value: float) -> float:
    for rule in sorted(rules, key=lambda item: item.threshold, reverse=True):
        if value >= rule.threshold:
            return rule.discount_rate
    return 0.0


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Compute fixed/variable cost structure, margins, profit and payback period.

    All monetary values are CNY; margins are fractions in [0, 1].
    ``net_profit`` is the monthly net profit. ``payback_period_months`` equals
    ``NO_PAYBACK`` (-1.0) when the store never pays back.
    """
    price = float(prediction_results.get("customer_unit_price", project.avg_item_price))
    daily_orders = float(prediction_results.get("average_daily_orders", 0.0))
    monthly_orders = daily_orders * DAYS_PER_MONTH
    monthly_revenue = price * monthly_orders

    ingredient_discount = _tier_discount(INGREDIENT_TIERS, monthly_revenue)
    platform_discount = _tier_discount(PLATFORM_FEE_TIERS, monthly_revenue)

    ingredient_per_order = price * float(project.ingredient_cost_ratio) * (1.0 - ingredient_discount)
    packaging_per_order = price * float(project.packaging_cost_ratio)
    commission_per_order = price * float(project.commission_rate)
    platform_per_order = price * float(project.platform_fee_rate) * (1.0 - platform_discount)
    variable_per_order = (
        ingredient_per_order + packaging_per_order + commission_per_order + platform_per_order
    )
    unit_contribution = price - variable_per_order

    depreciation = float(project.initial_investment) / DEPRECIATION_MONTHS
    fixed_breakdown = {
        "rent": float(project.monthly_rent),
        "core_labor": float(project.monthly_labor_cost),
        "marketing": float(project.monthly_marketing_cost),
        "equipment_depreciation": depreciation,
    }
    monthly_fixed = sum(fixed_breakdown.values())
    monthly_variable = variable_per_order * monthly_orders
    gross_profit = monthly_revenue - (ingredient_per_order + packaging_per_order) * monthly_orders
    gross_profit_margin = gross_profit / monthly_revenue if monthly_revenue > 0 else 0.0

    net_profit = unit_contribution * monthly_orders - monthly_fixed
    if float(project.initial_investment) <= 0:
        payback = 0.0
    elif net_profit > 0:
        payback = float(project.initial_investment) / net_profit
    else:
        payback = NO_PAYBACK

    if unit_contribution > 0:
        break_even_daily = monthly_fixed / (unit_contribution * DAYS_PER_MONTH)
    else:
        break_even_daily = NO_PAYBACK

    proportions = project.category_proportions()
    category_contributions = {
        name: round(unit_contribution * share, 4) for name, share in proportions.items()
    }

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": price,
        "gross_profit_margin": float(gross_profit_margin),
        "net_profit": float(net_profit),
        "payback_period_months": float(payback),
        "monthly_revenue": float(monthly_revenue),
        "monthly_variable_costs": float(monthly_variable),
        "monthly_fixed_costs": float(monthly_fixed),
        "fixed_cost_breakdown": {k: float(v) for k, v in fixed_breakdown.items()},
        "variable_cost_per_order": float(variable_per_order),
        "unit_contribution": float(unit_contribution),
        "category_contributions": category_contributions,
        "break_even_daily_orders": float(break_even_daily),
        "ingredient_discount": float(ingredient_discount),
        "platform_fee_discount": float(platform_discount),
    }


def _evaluate(project: Project) -> dict:
    prediction = predict_daily_orders(project)
    return analyze_costs_and_profits(project, prediction)


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank factors by their effect on monthly net profit of a +10% change.

    Returns ``{"suggestions": [str, ...], "sensitivity_analysis": [(factor, impact), ...]}``
    where impact is the change of monthly net profit (CNY) and the list is sorted by
    absolute impact in descending order.
    """
    base_net = float(analysis_results["net_profit"])
    impacts: list[tuple[str, float]] = []
    for factor in SENSITIVITY_FACTORS:
        original = float(getattr(project, factor))
        if original == 0:
            impacts.append((factor, 0.0))
            continue
        changed = replace(project, **{factor: original * (1.0 + SENSITIVITY_STEP)})
        new_net = float(_evaluate(changed)["net_profit"])
        impacts.append((factor, round(new_net - base_net, 2)))

    ranked = sorted(impacts, key=lambda item: abs(item[1]), reverse=True)
    suggestions = _build_suggestions(project, analysis_results, ranked)
    return {"suggestions": suggestions, "sensitivity_analysis": ranked}


def _build_suggestions(project: Project, results: dict, ranked: list[tuple[str, float]]) -> list[str]:
    candidates: list[str] = []

    gross_margin = float(results["gross_profit_margin"])
    if gross_margin < BENCHMARKS["gross_profit_margin"]:
        candidates.append(
            f"Gross profit margin {gross_margin:.1%} is below the {BENCHMARKS['gross_profit_margin']:.0%} "
            "benchmark: renegotiate supplier prices or revise menu pricing."
        )

    if float(project.ingredient_cost_ratio) > BENCHMARKS["ingredient_cost_ratio"]:
        candidates.append(
            f"Ingredient cost ratio {float(project.ingredient_cost_ratio):.1%} exceeds the "
            f"{BENCHMARKS['ingredient_cost_ratio']:.0%} benchmark: tighten portioning and bulk purchasing."
        )

    revenue = float(results["monthly_revenue"])
    if revenue > 0:
        rent_ratio = float(project.monthly_rent) / revenue
        if rent_ratio > BENCHMARKS["rent_cost_ratio"]:
            candidates.append(
                f"Rent takes {rent_ratio:.1%} of revenue (benchmark {BENCHMARKS['rent_cost_ratio']:.0%}): "
                "review the lease or improve sales density."
            )
        labor_ratio = float(project.monthly_labor_cost) / revenue
        if labor_ratio > BENCHMARKS["labor_cost_ratio"]:
            candidates.append(
                f"Core labor takes {labor_ratio:.1%} of revenue (benchmark {BENCHMARKS['labor_cost_ratio']:.0%}): "
                "optimise scheduling and peak-hour staffing."
            )

    payback = float(results["payback_period_months"])
    if payback == NO_PAYBACK:
        candidates.append("The store never pays back under current assumptions: revisit the business model.")
    elif payback > BENCHMARKS["payback_period_months"]:
        candidates.append(
            f"Payback period {payback:.1f} months exceeds the {BENCHMARKS['payback_period_months']:.0f}-month "
            "benchmark: reduce initial investment or raise contribution."
        )

    if float(project.conversion_rate) < BENCHMARKS["conversion_rate"]:
        candidates.append(
            f"In-store conversion {float(project.conversion_rate):.1%} is below the "
            f"{BENCHMARKS['conversion_rate']:.0%} benchmark: improve storefront display and promotions."
        )

    break_even = float(results["break_even_daily_orders"])
    predicted = float(results["predicted_daily_orders"])
    if break_even == NO_PAYBACK:
        candidates.append("Unit contribution is not positive: no break-even volume exists; cut variable costs.")
    elif predicted < break_even * 1.2:
        candidates.append(
            f"Forecast {predicted:.1f} orders/day leaves little margin above break-even "
            f"({break_even:.1f} orders/day): build volume through marketing."
        )

    if ranked:
        top_factor = ranked[0][0]
        candidates.append(
            f"Monthly net profit is most sensitive to '{top_factor}': monitor and control it closely."
        )

    if not candidates:
        candidates.append(
            "All key metrics meet benchmarks: maintain operations and monitor performance monthly."
        )
    return candidates[:MAX_SUGGESTIONS]
