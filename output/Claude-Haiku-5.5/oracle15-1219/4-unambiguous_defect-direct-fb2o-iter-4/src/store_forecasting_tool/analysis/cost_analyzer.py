"""Cost structure, contribution margin, break-even, payback and sensitivity analysis."""

from __future__ import annotations

from ..core.benchmarks import evaluate_benchmarks, format_metric
from ..core.project_models import Project
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
PAYBACK_CAP_MONTHS = 999.0
BREAK_EVEN_CAP_ORDERS = 99999.0
# (minimum daily orders, ingredient cost discount) for bulk purchasing tiers.
INGREDIENT_DISCOUNT_TIERS: tuple[tuple[float, float], ...] = ((500.0, 0.06), (300.0, 0.03))
# (minimum monthly revenue, reduction of the platform fee rate) for delivery subsidy tiers.
PLATFORM_SUBSIDY_TIERS: tuple[tuple[float, float], ...] = ((300000.0, 0.01),)
# Relative ingredient intensity of product categories (keyword match, default 1.0).
CATEGORY_INGREDIENT_INTENSITY: dict[str, float] = {
    "seafood": 1.35,
    "meat": 1.30,
    "beef": 1.30,
    "hotpot": 1.20,
    "noodle": 0.80,
    "rice": 0.75,
    "staple": 0.80,
    "dessert": 0.80,
    "snack": 0.90,
    "drink": 0.50,
    "beverage": 0.50,
}
SENSITIVITY_FACTORS: tuple[tuple[str, str], ...] = (
    ("Average item price", "avg_item_price"),
    ("Daily customers (exposure)", "daily_customers"),
    ("Order conversion rate", "conversion_rate"),
    ("Ingredient cost ratio", "ingredient_cost_ratio"),
    ("Packaging cost ratio", "packaging_cost_ratio"),
    ("Platform commission rate", "commission_rate"),
    ("Platform service fee rate", "platform_fee_rate"),
    ("Monthly rent", "monthly_rent"),
    ("Monthly labor cost", "monthly_labor_cost"),
    ("Monthly marketing cost", "monthly_marketing_cost"),
    ("Platform subsidy rate", "scenario.platform_subsidy_rate"),
    ("Price elasticity", "scenario.price_elasticity"),
    ("Category influence factor", "scenario.category_influence_factor"),
)
SENSITIVITY_STEP = 0.10
MAX_SUGGESTIONS = 5


def _safe_div(numerator: float, denominator: float, default: float = 0.0) -> float:
    return numerator / denominator if abs(denominator) > 1e-12 else default


def _ingredient_discount(daily_orders: float) -> float:
    for threshold, discount in INGREDIENT_DISCOUNT_TIERS:
        if daily_orders >= threshold:
            return discount
    return 0.0


def _platform_reduction(monthly_revenue: float) -> float:
    for threshold, reduction in PLATFORM_SUBSIDY_TIERS:
        if monthly_revenue >= threshold:
            return reduction
    return 0.0


def _category_intensity(name: str) -> float:
    lowered = str(name).lower()
    for keyword, intensity in CATEGORY_INGREDIENT_INTENSITY.items():
        if keyword in lowered:
            return intensity
    return 1.0


def describe_payback(months: float) -> str:
    if months >= PAYBACK_CAP_MONTHS:
        return f"Not recovered within {PAYBACK_CAP_MONTHS:.0f} months"
    return f"{months:.1f} months"


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Compute the monthly cost structure, profit indicators and break-even figures.

    Monetary values are monthly unless stated otherwise. ``net_profit`` is the
    monthly net profit; ``payback_period_months`` is capped at 999 when the
    investment is never recovered.
    """
    orders = max(0.0, float(prediction_results["predicted_daily_orders"]))
    price = float(prediction_results.get("customer_unit_price", project.avg_item_price))
    monthly_orders = orders * DAYS_PER_MONTH
    monthly_revenue = monthly_orders * price
    tiers_applied: list[str] = []

    ingredient_discount = _ingredient_discount(orders)
    if ingredient_discount > 0:
        tiers_applied.append(f"Ingredient bulk-purchase discount {ingredient_discount:.0%}")
    platform_reduction = _platform_reduction(monthly_revenue)
    if platform_reduction > 0:
        tiers_applied.append(f"Delivery subsidy: platform fee reduced by {platform_reduction:.0%}")
    platform_rate = max(0.0, project.platform_fee_rate - platform_reduction)

    effective_ingredient_ratio = project.ingredient_cost_ratio * (1.0 - ingredient_discount)
    variable_breakdown = {
        "ingredient": monthly_revenue * effective_ingredient_ratio,
        "packaging": monthly_revenue * project.packaging_cost_ratio,
        "commission": monthly_revenue * project.commission_rate,
        "platform_fee": monthly_revenue * platform_rate,
    }
    variable_total = sum(variable_breakdown.values())

    fixed_breakdown = {
        "rent": project.monthly_rent,
        "labor": project.monthly_labor_cost,
        "marketing": project.monthly_marketing_cost,
        "depreciation": project.initial_investment / DEPRECIATION_MONTHS,
    }
    fixed_total = sum(fixed_breakdown.values())
    total_cost = variable_total + fixed_total

    gross_profit = monthly_revenue - variable_breakdown["ingredient"] - variable_breakdown["packaging"]
    gross_margin = _safe_div(gross_profit, monthly_revenue)
    net_profit = monthly_revenue - total_cost
    net_margin = _safe_div(net_profit, monthly_revenue)

    variable_ratio = (
        effective_ingredient_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + platform_rate
    )
    contribution_per_order = price * (1.0 - variable_ratio)
    if contribution_per_order > 1e-9:
        break_even = min(
            fixed_total / (DAYS_PER_MONTH * contribution_per_order), BREAK_EVEN_CAP_ORDERS
        )
    else:
        break_even = BREAK_EVEN_CAP_ORDERS
    margin_of_safety = max(-1.0, _safe_div(orders - break_even, orders, default=-1.0))

    if net_profit > 0:
        payback = min(project.initial_investment / net_profit, PAYBACK_CAP_MONTHS)
    else:
        payback = PAYBACK_CAP_MONTHS

    category_contributions: dict[str, dict[str, float]] = {}
    for name, share in project.categories.items():
        intensity = _category_intensity(name)
        cat_ingredient = project.ingredient_cost_ratio * (1.0 - ingredient_discount) * intensity
        cat_variable = cat_ingredient + project.packaging_cost_ratio + project.commission_rate + platform_rate
        unit_contribution = price * (1.0 - cat_variable)
        category_contributions[name] = {
            "order_share": share,
            "ingredient_intensity": intensity,
            "unit_contribution": unit_contribution,
            "monthly_contribution": monthly_orders * share * unit_contribution,
        }

    rent_ratio = _safe_div(project.monthly_rent, monthly_revenue)
    labor_ratio = _safe_div(project.monthly_labor_cost, monthly_revenue)
    marketing_ratio = _safe_div(project.monthly_marketing_cost, monthly_revenue)
    benchmark_metrics = {
        "ingredient_cost_ratio": _safe_div(variable_breakdown["ingredient"], monthly_revenue),
        "packaging_cost_ratio": _safe_div(variable_breakdown["packaging"], monthly_revenue),
        "commission_rate": project.commission_rate,
        "platform_fee_rate": platform_rate,
        "rent_cost_ratio": rent_ratio,
        "labor_cost_ratio": labor_ratio,
        "marketing_cost_ratio": marketing_ratio,
        "gross_profit_margin": gross_margin,
        "net_profit_margin": net_margin,
        "payback_period_months": payback,
        "margin_of_safety": margin_of_safety,
    }

    return {
        "predicted_daily_orders": orders,
        "avg_item_price": price,
        "monthly_orders": monthly_orders,
        "monthly_revenue": monthly_revenue,
        "gross_profit_margin": gross_margin,
        "gross_profit": gross_profit,
        "net_profit": net_profit,
        "net_profit_margin": net_margin,
        "payback_period_months": payback,
        "monthly_fixed_costs": fixed_total,
        "monthly_variable_costs": variable_total,
        "total_monthly_costs": total_cost,
        "fixed_cost_breakdown": fixed_breakdown,
        "variable_cost_breakdown": variable_breakdown,
        "contribution_per_order": contribution_per_order,
        "break_even_daily_orders": break_even,
        "margin_of_safety": margin_of_safety,
        "ingredient_discount": ingredient_discount,
        "platform_fee_reduction": platform_reduction,
        "category_unit_contributions": category_contributions,
        "benchmark_metrics": benchmark_metrics,
        "tiers_applied": tiers_applied,
    }


def _scale_attribute(project: Project, path: str, factor: float) -> None:
    if path.startswith("scenario."):
        key = path.split(".", 1)[1]
        project.scenario[key] = project.scenario[key] * factor
    else:
        setattr(project, path, getattr(project, path) * factor)


def _advice(issue: dict) -> str:
    metric = issue["metric"]
    value = format_metric(metric, issue["value"])
    bound = format_metric(metric, issue["high"] if issue["status"] == "above" else issue["low"])
    label = issue["label"]
    texts = {
        "ingredient_cost_ratio": "Renegotiate supplier contracts, use bulk purchasing and cut portion variance and waste.",
        "packaging_cost_ratio": "Standardise packaging specifications and switch to lower-cost suppliers.",
        "commission_rate": "Shift part of the traffic to private-domain channels to reduce platform commissions.",
        "platform_fee_rate": "Review platform fee agreements and use subsidy campaigns that offset fees.",
        "rent_cost_ratio": "Renegotiate the lease or evaluate a smaller footprint to lower rent per revenue.",
        "labor_cost_ratio": "Align staff scheduling with demand peaks and improve labor productivity.",
        "marketing_cost_ratio": "Focus marketing spend on the highest-return channels and campaigns.",
        "gross_profit_margin": "Review pricing and shift the menu mix toward higher-contribution categories.",
        "net_profit_margin": "Reduce fixed costs or raise order volume to improve the net profit margin.",
        "payback_period_months": "Shorten the payback period by raising volume or reducing the initial investment.",
        "margin_of_safety": "Raise order volume or cut fixed costs to widen the break-even safety margin.",
    }
    action = texts.get(metric, "Review this metric against its benchmark.")
    return f"{label} is {value} versus the benchmark {bound}. {action}"


def _build_suggestions(analysis_results: dict, swings: list[tuple[str, float]]) -> list[str]:
    evaluations = evaluate_benchmarks(analysis_results.get("benchmark_metrics", {}))
    adverse = [e for e in evaluations if e["adverse"]]
    adverse.sort(key=lambda e: e["deviation"], reverse=True)
    suggestions = [_advice(issue) for issue in adverse[:MAX_SUGGESTIONS]]
    if swings and swings[0][1] > 0:
        suggestions.append(
            f"Prioritise '{swings[0][0]}': it has the largest effect on monthly net profit "
            f"(swing {swings[0][1]:,.0f}); monitor and control this driver closely."
        )
    if not adverse:
        suggestions.append(
            "All benchmarked metrics are within industry ranges; keep the current operating "
            "structure and review the indicators monthly."
        )
    return suggestions


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank drivers by their effect on monthly net profit and build suggestions.

    Each factor is moved by +/-10% (one at a time); the swing in monthly net profit
    between the two cases is used as the sensitivity measure.
    """
    swings: list[tuple[str, float]] = []
    for label, path in SENSITIVITY_FACTORS:
        profits: list[float] = []
        for direction in (-1.0, 1.0):
            scenario_project = project.copy()
            _scale_attribute(scenario_project, path, 1.0 + direction * SENSITIVITY_STEP)
            prediction = predict_daily_orders(scenario_project)
            result = analyze_costs_and_profits(scenario_project, prediction)
            profits.append(result["net_profit"])
        swings.append((label, float(abs(profits[1] - profits[0]))))
    swings.sort(key=lambda item: item[1], reverse=True)

    return {
        "suggestions": _build_suggestions(analysis_results, swings),
        "sensitivity_analysis": swings,
    }
