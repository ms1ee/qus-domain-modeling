"""Cost structure, contribution margin, break-even, profit and sensitivity analysis."""

from __future__ import annotations

from ..core.project_models import Project, TieredCostRule, get_benchmark
from .prediction_engine import DAYS_PER_MONTH, effective_unit_price, predict_daily_orders

DEPRECIATION_MONTHS = 60
NEVER_PAYBACK_MONTHS = 999.0
NO_BREAK_EVEN_ORDERS = 99999.0
SCENARIO_MULTIPLIERS = (0.5, 0.6, 0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.3, 1.4, 1.5)
SENSITIVITY_SHIFT = 0.10
SENSITIVITY_FACTORS = (
    "avg_item_price",
    "daily_customers",
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
    "platform_subsidy_rate",
    "price_elasticity",
)

TIERED_COST_RULES: tuple[TieredCostRule, ...] = (
    TieredCostRule(
        threshold=9000,
        discount_rate=0.03,
        description="Bulk ingredient purchasing: 3% off ingredient cost at >= 9000 orders/month",
        cost_item="ingredient",
        basis="monthly_orders",
    ),
    TieredCostRule(
        threshold=150000,
        discount_rate=0.15,
        description="Delivery subsidy: 15% off platform service fee at >= CNY 150000 revenue/month",
        cost_item="platform_fee",
        basis="monthly_revenue",
    ),
)


def _economics(project: Project, daily_orders: float) -> dict:
    """Compute per-order and monthly economics for a given average daily order volume."""
    price = effective_unit_price(project)
    monthly_orders = daily_orders * DAYS_PER_MONTH
    monthly_revenue = monthly_orders * price

    applied: list[str] = []
    ingredient_discount = 0.0
    platform_discount = 0.0
    for rule in TIERED_COST_RULES:
        basis_value = monthly_orders if rule.basis == "monthly_orders" else monthly_revenue
        if basis_value < rule.threshold:
            continue
        applied.append(rule.description)
        if rule.cost_item == "ingredient":
            ingredient_discount = max(ingredient_discount, rule.discount_rate)
        elif rule.cost_item == "platform_fee":
            platform_discount = max(platform_discount, rule.discount_rate)

    ingredient_cost = price * project.ingredient_cost_ratio * (1.0 - ingredient_discount)
    packaging_cost = price * project.packaging_cost_ratio
    commission_cost = price * project.commission_rate
    platform_fee = price * project.platform_fee_rate * (1.0 - platform_discount)
    variable_per_order = ingredient_cost + packaging_cost + commission_cost + platform_fee
    unit_contribution = price - variable_per_order

    gross_profit_margin = (price - ingredient_cost - packaging_cost) / price if price > 0 else 0.0
    contribution_rate = unit_contribution / price if price > 0 else 0.0

    monthly_variable = monthly_orders * variable_per_order
    monthly_contribution = monthly_revenue - monthly_variable

    rent = project.monthly_rent
    labor = project.monthly_labor_cost
    marketing = project.monthly_marketing_cost
    fixed_operating = rent + labor + marketing
    depreciation = project.initial_investment / DEPRECIATION_MONTHS

    cash_profit = monthly_contribution - fixed_operating
    net_profit = cash_profit - depreciation

    if project.initial_investment <= 0:
        payback = 0.0
    elif cash_profit > 0:
        payback = min(project.initial_investment / cash_profit, NEVER_PAYBACK_MONTHS)
    else:
        payback = NEVER_PAYBACK_MONTHS

    if unit_contribution > 0:
        break_even_orders = (fixed_operating + depreciation) / (unit_contribution * DAYS_PER_MONTH)
    else:
        break_even_orders = NO_BREAK_EVEN_ORDERS

    return {
        "daily_orders": daily_orders,
        "monthly_orders": monthly_orders,
        "effective_unit_price": price,
        "variable_cost_per_order": {
            "ingredient": ingredient_cost,
            "packaging": packaging_cost,
            "commission": commission_cost,
            "platform_fee": platform_fee,
        },
        "unit_contribution": unit_contribution,
        "contribution_margin_rate": contribution_rate,
        "gross_profit_margin": gross_profit_margin,
        "monthly_revenue": monthly_revenue,
        "monthly_variable_cost": monthly_variable,
        "monthly_contribution": monthly_contribution,
        "monthly_fixed_cost": fixed_operating,
        "monthly_depreciation": depreciation,
        "monthly_cash_profit": cash_profit,
        "net_profit": net_profit,
        "payback_period_months": payback,
        "break_even_daily_orders": break_even_orders,
        "applied_tiered_rules": applied,
        "fixed_costs": {
            "rent": rent,
            "core_labor": labor,
            "marketing": marketing,
            "depreciation": depreciation,
        },
    }


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Analyse costs, margins, profit, payback and break-even scenarios.

    All monetary values are in CNY. ``net_profit`` is monthly net profit after
    depreciation. ``avg_item_price`` is the customer unit price after subsidy.
    """
    daily_orders = float(prediction_results["predicted_daily_orders"])
    economics = _economics(project, daily_orders)

    scenarios = []
    for multiplier in SCENARIO_MULTIPLIERS:
        orders = daily_orders * multiplier
        profit = _economics(project, orders)["net_profit"]
        scenarios.append([round(orders, 2), round(profit, 2)])

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": economics["effective_unit_price"],
        "list_price": project.avg_item_price,
        "gross_profit_margin": economics["gross_profit_margin"],
        "net_profit": economics["net_profit"],
        "annual_net_profit": economics["net_profit"] * 12,
        "payback_period_months": economics["payback_period_months"],
        "unit_contribution": economics["unit_contribution"],
        "contribution_margin_rate": economics["contribution_margin_rate"],
        "monthly_revenue": economics["monthly_revenue"],
        "monthly_variable_cost": economics["monthly_variable_cost"],
        "monthly_contribution": economics["monthly_contribution"],
        "monthly_fixed_cost": economics["monthly_fixed_cost"],
        "monthly_depreciation": economics["monthly_depreciation"],
        "monthly_cash_profit": economics["monthly_cash_profit"],
        "break_even_daily_orders": economics["break_even_daily_orders"],
        "variable_cost_per_order": economics["variable_cost_per_order"],
        "fixed_costs": economics["fixed_costs"],
        "applied_tiered_rules": economics["applied_tiered_rules"],
        "scenarios": scenarios,
    }


def _net_profit_with(project: Project, attribute: str, value: float) -> float:
    clone = project.copy()
    setattr(clone, attribute, value)
    forecast = predict_daily_orders(clone)
    return float(_economics(clone, forecast["predicted_daily_orders"])["net_profit"])


def _build_suggestions(project: Project, results: dict, ranking: list[tuple[str, float]]) -> list[str]:
    candidates: list[tuple[float, str]] = []
    issue_count = 0

    def over_ratio(value: float, benchmark: float) -> float:
        return (value - benchmark) / benchmark if benchmark > 0 else value

    ingredient_bench = get_benchmark("ingredient_cost_ratio")
    if project.ingredient_cost_ratio > ingredient_bench:
        candidates.append(
            (
                over_ratio(project.ingredient_cost_ratio, ingredient_bench),
                f"Ingredient cost ratio is {project.ingredient_cost_ratio:.0%} (benchmark "
                f"{ingredient_bench:.0%}): renegotiate supplier contracts, standardise portions "
                "and reduce waste.",
            )
        )
        issue_count += 1

    packaging_bench = get_benchmark("packaging_cost_ratio")
    if project.packaging_cost_ratio > packaging_bench:
        candidates.append(
            (
                over_ratio(project.packaging_cost_ratio, packaging_bench),
                f"Packaging cost ratio is {project.packaging_cost_ratio:.0%} (benchmark "
                f"{packaging_bench:.0%}): switch to lower-cost packaging or bulk-buy packaging.",
            )
        )
        issue_count += 1

    conversion_bench = get_benchmark("conversion_rate")
    if project.conversion_rate < conversion_bench:
        candidates.append(
            (
                over_ratio(conversion_bench, conversion_bench) * (conversion_bench - project.conversion_rate) / conversion_bench,
                f"In-store conversion rate is {project.conversion_rate:.0%} (benchmark "
                f"{conversion_bench:.0%}): improve menu display, combo offers and service speed.",
            )
        )
        issue_count += 1

    platform_bench = get_benchmark("platform_commission_ratio")
    platform_total = project.commission_rate + project.platform_fee_rate
    if platform_total > platform_bench:
        candidates.append(
            (
                over_ratio(platform_total, platform_bench),
                f"Commission plus service fee is {platform_total:.0%} (benchmark "
                f"{platform_bench:.0%}): shift more orders to direct channels and membership.",
            )
        )
        issue_count += 1

    revenue = float(results.get("monthly_revenue", 0.0))
    if revenue > 0:
        ratio_checks = (
            ("rent_cost_ratio", project.monthly_rent / revenue, "Rent takes {v:.0%} of revenue (benchmark {b:.0%}): renegotiate the lease or relocate to a lower-rent area."),
            ("labor_cost_ratio", project.monthly_labor_cost / revenue, "Core labor takes {v:.0%} of revenue (benchmark {b:.0%}): optimise scheduling and peak-hour staffing."),
            ("marketing_cost_ratio", project.monthly_marketing_cost / revenue, "Promotion spend takes {v:.0%} of revenue (benchmark {b:.0%}): focus on high-return campaigns."),
        )
        for metric, value, template in ratio_checks:
            benchmark = get_benchmark(metric)
            if value > benchmark:
                candidates.append((over_ratio(value, benchmark), template.format(v=value, b=benchmark)))
                issue_count += 1

    payback = float(results.get("payback_period_months", 0.0))
    payback_bench = get_benchmark("payback_period_months")
    if payback >= NEVER_PAYBACK_MONTHS:
        candidates.append((1.5, "The store does not pay back its investment under current assumptions: raise order volume or reduce fixed costs."))
        issue_count += 1
    elif payback > payback_bench:
        candidates.append((over_ratio(payback, payback_bench), f"Payback period is {payback:.1f} months (benchmark {payback_bench:.0f}): review the initial investment and fixed cost base."))
        issue_count += 1

    if float(results.get("net_profit", 0.0)) <= 0:
        candidates.append((2.0, "The store is loss-making each month: prioritise volume growth and cost cuts before expansion."))
        issue_count += 1

    for rank, (factor, swing) in enumerate(ranking[:2], start=1):
        candidates.append(
            (
                0.2 / rank,
                f"Keep {factor} under tight control: it is the #{rank} profit-sensitive factor "
                f"(a ±{SENSITIVITY_SHIFT:.0%} change swings monthly profit by CNY {swing:,.0f}).",
            )
        )

    candidates.sort(key=lambda item: item[0], reverse=True)
    if issue_count == 0:
        selected = ["Operating metrics are within benchmark ranges; maintain the current strategy."]
        selected += [text for _, text in candidates if text.startswith("Keep ")]
        return selected[:5]
    limit = min(5, issue_count + 2)
    return [text for _, text in candidates[:limit]]


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank profit drivers by the monthly net profit swing of a ±10% change, and suggest actions."""
    ranking: list[tuple[str, float]] = []
    for attribute in SENSITIVITY_FACTORS:
        base = float(getattr(project, attribute))
        low_profit = _net_profit_with(project, attribute, base * (1.0 - SENSITIVITY_SHIFT))
        high_profit = _net_profit_with(project, attribute, base * (1.0 + SENSITIVITY_SHIFT))
        ranking.append((attribute, round(abs(high_profit - low_profit), 2)))
    ranking.sort(key=lambda item: item[1], reverse=True)

    suggestions = _build_suggestions(project, analysis_results, ranking)
    return {
        "suggestions": suggestions,
        "sensitivity_analysis": ranking,
    }
