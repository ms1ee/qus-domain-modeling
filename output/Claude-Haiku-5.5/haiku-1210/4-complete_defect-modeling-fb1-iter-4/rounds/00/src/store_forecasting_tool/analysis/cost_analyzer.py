"""Cost structure, contribution margin, break-even and sensitivity analysis.

Monetary model (monthly, DAYS_PER_MONTH days):
  revenue          = customer unit price * daily orders * days
  variable costs   = revenue * (ingredient + packaging + commission + platform fee)
                     with tiered discounts applied when order thresholds are reached
  fixed costs      = rent + core labor + marketing + initial investment / depreciation months
  net profit       = revenue - variable costs - fixed costs
"""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

from ..config import (
    BENCHMARKS,
    CATEGORY_PRICE_INDEX,
    DAYS_PER_MONTH,
    DEPRECIATION_MONTHS,
    SENSITIVITY_STEP,
)
from ..core.project_models import Project

SENSITIVITY_FACTORS: Tuple[Tuple[str, str, str], ...] = (
    ("Daily order volume", "base", "orders"),
    ("Customer unit price", "base", "price"),
    ("Ingredient cost ratio", "raw", "ingredient"),
    ("Packaging cost ratio", "raw", "packaging"),
    ("Commission rate", "raw", "commission"),
    ("Platform fee rate", "raw", "platform_fee"),
    ("Monthly rent", "fixed", "rent"),
    ("Monthly labor cost", "fixed", "labor"),
    ("Monthly marketing cost", "fixed", "marketing"),
    ("Initial investment", "fixed", "initial_investment"),
)


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, float(value)))


def _make_context(project: Project, orders: float, price: float) -> Dict[str, Any]:
    return {
        "orders": max(float(orders), 0.0),
        "price": max(float(price), 0.0),
        "raw": {
            "ingredient": float(project.ingredient_cost_ratio),
            "packaging": float(project.packaging_cost_ratio),
            "commission": float(project.commission_rate),
            "platform_fee": float(project.platform_fee_rate),
        },
        "fixed": {
            "rent": float(project.monthly_rent),
            "labor": float(project.monthly_labor_cost),
            "marketing": float(project.monthly_marketing_cost),
            "initial_investment": float(project.initial_investment),
        },
    }


def _context_from_results(project: Project, analysis_results: Dict[str, Any]) -> Dict[str, Any]:
    orders = analysis_results.get("predicted_daily_orders", 0.0)
    price = analysis_results.get("avg_item_price", project.avg_item_price)
    return _make_context(project, orders, price)


def _scaled_context(ctx: Dict[str, Any], section: str, key: str, factor: float) -> Dict[str, Any]:
    new = {
        "orders": ctx["orders"],
        "price": ctx["price"],
        "raw": dict(ctx["raw"]),
        "fixed": dict(ctx["fixed"]),
    }
    if section == "base":
        new[key] = new[key] * factor
    else:
        new[section][key] = new[section][key] * factor
    return new


def _variable_ratios(project: Project, ctx: Dict[str, Any]) -> Dict[str, float]:
    """Cost ratios after applying tiered cost rules for the current order volume."""
    raw = ctx["raw"]
    ingredient = raw["ingredient"]
    platform = raw["platform_fee"]
    best: Dict[str, Any] = {}
    for rule in project.tiered_cost_rules:
        if ctx["orders"] >= rule.threshold:
            current = best.get(rule.cost_item)
            if current is None or rule.threshold > current.threshold:
                best[rule.cost_item] = rule
    if "ingredient" in best:
        ingredient *= 1.0 - _clamp(best["ingredient"].discount_rate)
    if "delivery" in best:
        platform *= 1.0 - _clamp(best["delivery"].discount_rate)
    return {
        "ingredient": ingredient,
        "packaging": raw["packaging"],
        "commission": raw["commission"],
        "platform_fee": platform,
    }


def _monthly_metrics(project: Project, ctx: Dict[str, Any]) -> Dict[str, float]:
    ratios = _variable_ratios(project, ctx)
    cogs_rate = ratios["ingredient"] + ratios["packaging"]
    variable_rate = _clamp(
        ratios["ingredient"] + ratios["packaging"] + ratios["commission"] + ratios["platform_fee"]
    )
    orders = ctx["orders"]
    price = ctx["price"]
    fixed = ctx["fixed"]

    revenue = price * orders * DAYS_PER_MONTH
    gross_profit = revenue * (1.0 - cogs_rate)
    variable_cost = revenue * variable_rate
    contribution = revenue - variable_cost
    depreciation = fixed["initial_investment"] / DEPRECIATION_MONTHS
    fixed_cost = fixed["rent"] + fixed["labor"] + fixed["marketing"] + depreciation
    net_profit = contribution - fixed_cost
    unit_contribution = price * (1.0 - variable_rate)

    return {
        "revenue": revenue,
        "gross_profit": gross_profit,
        "gross_profit_margin": gross_profit / revenue if revenue > 0 else 0.0,
        "variable_cost": variable_cost,
        "variable_cost_rate": variable_rate,
        "contribution": contribution,
        "contribution_margin_rate": 1.0 - variable_rate,
        "fixed_cost": fixed_cost,
        "depreciation": depreciation,
        "net_profit": net_profit,
        "net_profit_margin": net_profit / revenue if revenue > 0 else 0.0,
        "unit_contribution": unit_contribution,
    }


def break_even_daily_orders(project: Project, analysis_results: Dict[str, Any]) -> float:
    """Average daily orders needed to cover all fixed costs.

    Returns 0.0 when there are no fixed costs and -1.0 when each order loses money
    (break-even is unreachable).
    """
    ctx = _context_from_results(project, analysis_results)
    metrics = _monthly_metrics(project, ctx)
    if metrics["fixed_cost"] <= 0:
        return 0.0
    if metrics["unit_contribution"] <= 0:
        return -1.0
    return metrics["fixed_cost"] / (metrics["unit_contribution"] * DAYS_PER_MONTH)


def break_even_scenarios(project: Project, analysis_results: Dict[str, Any], steps: int = 10) -> List[Dict[str, float]]:
    """Monthly revenue and net profit across a range of daily order volumes."""
    ctx = _context_from_results(project, analysis_results)
    base_orders = ctx["orders"]
    break_even = break_even_daily_orders(project, analysis_results)
    upper = max(base_orders * 2.0, break_even * 1.5 if break_even > 0 else 0.0, 10.0)
    steps = max(int(steps), 1)
    rows: List[Dict[str, float]] = []
    for i in range(steps + 1):
        volume = upper * i / steps
        scenario = dict(ctx)
        scenario["orders"] = volume
        metrics = _monthly_metrics(project, scenario)
        rows.append(
            {
                "order_volume": round(volume, 2),
                "monthly_revenue": round(metrics["revenue"], 2),
                "monthly_net_profit": round(metrics["net_profit"], 2),
            }
        )
    return rows


def category_contribution_margins(project: Project, price: float) -> List[Dict[str, Any]]:
    """Unit contribution and contribution margin for each category."""
    ctx = _make_context(project, 0.0, price)
    ratios = _variable_ratios(project, ctx)
    variable_rate = _clamp(
        ratios["ingredient"] + ratios["packaging"] + ratios["commission"] + ratios["platform_fee"]
    )
    rows: List[Dict[str, Any]] = []
    for name, proportion in project.categories.items():
        index = CATEGORY_PRICE_INDEX.get(str(name).strip().lower(), 1.0)
        unit_price = price * index
        unit_contribution = unit_price * (1.0 - variable_rate)
        rows.append(
            {
                "category": name,
                "proportion": round(proportion, 4),
                "unit_price": round(unit_price, 2),
                "unit_contribution": round(unit_contribution, 2),
                "contribution_margin_rate": round(1.0 - variable_rate, 4),
            }
        )
    return rows


def benchmark_metrics(project: Project, analysis_results: Dict[str, Any]) -> Dict[str, float]:
    """Metrics keyed to the industry benchmark names in config.BENCHMARKS."""
    ctx = _context_from_results(project, analysis_results)
    metrics = _monthly_metrics(project, ctx)
    ratios = _variable_ratios(project, ctx)
    revenue = metrics["revenue"]
    rent_ratio = ctx["fixed"]["rent"] / revenue if revenue > 0 else 0.0
    labor_ratio = ctx["fixed"]["labor"] / revenue if revenue > 0 else 0.0
    return {
        "gross_profit_margin": metrics["gross_profit_margin"],
        "net_profit_margin": metrics["net_profit_margin"],
        "ingredient_cost_ratio": ratios["ingredient"],
        "packaging_cost_ratio": ratios["packaging"],
        "conversion_rate": float(project.conversion_rate),
        "rent_cost_ratio": rent_ratio,
        "labor_cost_ratio": labor_ratio,
        "commission_and_platform_ratio": ratios["commission"] + ratios["platform_fee"],
        "payback_period_months": float(analysis_results.get("payback_period_months", -1.0)),
    }


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Compute monthly profit indicators from the forecast results."""
    orders_raw = prediction_results.get("daily_orders", prediction_results.get("predicted_daily_orders", 0.0))
    orders = float(orders_raw or 0.0)
    price = float(prediction_results.get("customer_unit_price", project.avg_item_price))

    ctx = _make_context(project, orders, price)
    metrics = _monthly_metrics(project, ctx)
    net_profit = metrics["net_profit"]
    initial = float(project.initial_investment)

    if net_profit <= 0:
        payback = -1.0
    elif initial <= 0:
        payback = 0.0
    else:
        payback = initial / net_profit

    break_even = break_even_daily_orders(project, {"predicted_daily_orders": orders, "avg_item_price": price})

    return {
        "predicted_daily_orders": orders,
        "avg_item_price": price,
        "gross_profit_margin": metrics["gross_profit_margin"],
        "net_profit": net_profit,
        "payback_period_months": payback,
        "monthly_revenue": metrics["revenue"],
        "monthly_gross_profit": metrics["gross_profit"],
        "monthly_variable_cost": metrics["variable_cost"],
        "monthly_contribution": metrics["contribution"],
        "monthly_fixed_cost": metrics["fixed_cost"],
        "unit_contribution": metrics["unit_contribution"],
        "contribution_margin_rate": metrics["contribution_margin_rate"],
        "net_profit_margin": metrics["net_profit_margin"],
        "break_even_daily_orders": break_even,
        "category_contributions": category_contribution_margins(project, price),
    }


def _build_suggestions(
    project: Project,
    analysis_results: Dict[str, Any],
    metrics: Dict[str, float],
    bench: Dict[str, float],
    ranking: List[Tuple[str, float]],
    break_even: float,
) -> List[str]:
    issues: List[str] = []
    net = metrics["net_profit"]
    if net < 0:
        issues.append(
            f"Monthly net profit is negative ({net:,.0f}); review pricing, daily volume and the fixed cost base before opening."
        )

    payback = float(analysis_results.get("payback_period_months", -1.0))
    if payback < 0:
        issues.append("The store never pays back its initial investment under current assumptions.")
    elif payback > BENCHMARKS["payback_period_months"]:
        issues.append(
            f"Payback period of {payback:.1f} months exceeds the {BENCHMARKS['payback_period_months']:.0f}-month benchmark."
        )

    if bench["gross_profit_margin"] < BENCHMARKS["gross_profit_margin"]:
        issues.append(
            f"Gross profit margin {bench['gross_profit_margin']:.1%} is below the {BENCHMARKS['gross_profit_margin']:.0%} benchmark; "
            "negotiate bulk ingredient discounts or revise menu pricing."
        )
    if bench["ingredient_cost_ratio"] > BENCHMARKS["ingredient_cost_ratio"]:
        issues.append(
            f"Ingredient cost ratio {bench['ingredient_cost_ratio']:.1%} exceeds the {BENCHMARKS['ingredient_cost_ratio']:.0%} benchmark; "
            "tighten portion control and supplier pricing."
        )
    if bench["packaging_cost_ratio"] > BENCHMARKS["packaging_cost_ratio"]:
        issues.append("Packaging cost is above the benchmark; consider standardised, lower-cost packaging.")
    if bench["rent_cost_ratio"] > BENCHMARKS["rent_cost_ratio"]:
        issues.append(
            f"Rent takes {bench['rent_cost_ratio']:.1%} of revenue (benchmark {BENCHMARKS['rent_cost_ratio']:.0%}); "
            "renegotiate the lease or target a higher-traffic location."
        )
    if bench["labor_cost_ratio"] > BENCHMARKS["labor_cost_ratio"]:
        issues.append(
            f"Labor cost is {bench['labor_cost_ratio']:.1%} of revenue (benchmark {BENCHMARKS['labor_cost_ratio']:.0%}); "
            "optimise staffing schedules for the volume fluctuation curve."
        )
    if bench["commission_and_platform_ratio"] > BENCHMARKS["commission_and_platform_ratio"]:
        issues.append(
            "Commission and platform fees are above the benchmark; push direct ordering channels and negotiate rates."
        )
    if bench["conversion_rate"] < BENCHMARKS["conversion_rate"]:
        issues.append(
            f"In-store conversion {bench['conversion_rate']:.1%} is below the {BENCHMARKS['conversion_rate']:.0%} benchmark; "
            "improve signage, menu mix and promotions."
        )
    if break_even < 0:
        issues.append("Each order loses money at current cost levels; break-even is unreachable.")
    elif break_even > 0 and analysis_results.get("predicted_daily_orders", 0.0) < break_even:
        issues.append(
            f"Forecast volume is below the break-even of {break_even:.1f} orders per day."
        )

    suggestions: List[str] = list(issues)
    if not issues:
        suggestions.append(
            "All key metrics meet the industry benchmarks; proceed with the planned rollout while monitoring the top sensitivity drivers."
        )
    if ranking:
        top_name, top_value = ranking[0]
        suggestions.append(
            f"Most sensitive factor: {top_name} (a +{SENSITIVITY_STEP:.0%} change moves monthly net profit by {top_value:,.0f}); manage it closely."
        )
    return suggestions


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank factors by their impact on monthly net profit and build suggestions."""
    ctx = _context_from_results(project, analysis_results)
    base_metrics = _monthly_metrics(project, ctx)
    base_net = base_metrics["net_profit"]

    ranking: List[Tuple[str, float]] = []
    for label, section, key in SENSITIVITY_FACTORS:
        scaled = _scaled_context(ctx, section, key, 1.0 + SENSITIVITY_STEP)
        up_net = _monthly_metrics(project, scaled)["net_profit"]
        ranking.append((label, round(up_net - base_net, 2)))
    ranking.sort(key=lambda item: abs(item[1]), reverse=True)

    bench = benchmark_metrics(project, analysis_results)
    break_even = break_even_daily_orders(project, analysis_results)
    suggestions = _build_suggestions(project, analysis_results, base_metrics, bench, ranking, break_even)
    return {
        "suggestions": suggestions,
        "sensitivity_analysis": ranking,
    }
