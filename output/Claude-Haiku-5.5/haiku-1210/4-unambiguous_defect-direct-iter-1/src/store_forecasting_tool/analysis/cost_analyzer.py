"""Cost structure, contribution margin, break-even, payback, sensitivity and suggestions."""

from __future__ import annotations

from typing import Any

from ..core.project_models import BENCHMARKS, Project
from .prediction_engine import category_balance, predict_daily_orders

DAYS_PER_MONTH = 30
UNRECOVERABLE = -1.0

# (monthly revenue threshold, multiplier) – bulk purchasing discount on ingredients
INGREDIENT_TIERS: tuple[tuple[float, float], ...] = (
    (0.0, 1.00),
    (150_000.0, 0.97),
    (300_000.0, 0.94),
)
# (monthly order threshold, multiplier) – delivery subsidy on platform fees
PLATFORM_FEE_TIERS: tuple[tuple[float, float], ...] = (
    (0.0, 1.00),
    (3_000.0, 0.90),
    (6_000.0, 0.80),
)

CATEGORY_COST_INDEX = {
    "drink": 0.6,
    "beverage": 0.6,
    "dessert": 0.8,
    "snack": 0.8,
    "staple": 0.9,
    "main": 1.1,
    "meat": 1.2,
    "seafood": 1.3,
}

GROSS_MARGIN_BENCHMARK = 65.0
RENT_RATIO_BENCHMARK = (0.08, 0.15)
LABOR_RATIO_BENCHMARK = (0.20, 0.30)
MARKETING_RATIO_BENCHMARK = (0.03, 0.08)
CHANNEL_RATIO_LIMIT = 0.25
PAYBACK_BENCHMARK_MONTHS = 36.0
BREAK_EVEN_SAFETY_LIMIT = 0.8
CATEGORY_BALANCE_BENCHMARK = 0.6
SUBSIDY_LIMIT = 0.10
MAX_SUGGESTIONS = 5
SENSITIVITY_STEP = 0.10

# (parameter key, display label)
SENSITIVITY_FACTORS: tuple[tuple[str, str], ...] = (
    ("daily_orders", "Daily order volume"),
    ("unit_price", "Customer unit price"),
    ("ingredient_cost_ratio", "Ingredient cost ratio"),
    ("packaging_cost_ratio", "Packaging cost ratio"),
    ("commission_rate", "Commission rate"),
    ("platform_fee_rate", "Platform fee rate"),
    ("monthly_rent", "Monthly rent"),
    ("monthly_labor_cost", "Monthly labor cost"),
    ("monthly_marketing_cost", "Monthly marketing cost"),
    ("initial_investment", "Initial investment"),
)


def _tier_multiplier(value: float, tiers: tuple[tuple[float, float], ...]) -> float:
    multiplier = tiers[0][1]
    for threshold, mult in tiers:
        if value >= threshold:
            multiplier = mult
    return multiplier


def _ratio(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator > 0 else 0.0


def _cost_index(category_name: str) -> float:
    lowered = category_name.lower()
    for key, index in CATEGORY_COST_INDEX.items():
        if key in lowered:
            return index
    return 1.0


def _base_params(project: Project, daily_orders: float, unit_price: float) -> dict[str, float]:
    return {
        "daily_orders": float(daily_orders),
        "unit_price": float(unit_price),
        "ingredient_cost_ratio": project.ingredient_cost_ratio,
        "packaging_cost_ratio": project.packaging_cost_ratio,
        "commission_rate": project.commission_rate,
        "platform_fee_rate": project.platform_fee_rate,
        "monthly_rent": project.monthly_rent,
        "monthly_labor_cost": project.monthly_labor_cost,
        "monthly_marketing_cost": project.monthly_marketing_cost,
        "initial_investment": project.initial_investment,
    }


def _economics(p: dict[str, float], depreciation_months: int) -> dict[str, float]:
    price = p["unit_price"]
    monthly_orders = p["daily_orders"] * DAYS_PER_MONTH
    monthly_revenue = monthly_orders * price

    ingredient_mult = _tier_multiplier(monthly_revenue, INGREDIENT_TIERS)
    platform_mult = _tier_multiplier(monthly_orders, PLATFORM_FEE_TIERS)

    ingredient_per_order = price * p["ingredient_cost_ratio"] * ingredient_mult
    packaging_per_order = price * p["packaging_cost_ratio"]
    commission_per_order = price * p["commission_rate"]
    platform_per_order = price * p["platform_fee_rate"] * platform_mult
    variable_per_order = (
        ingredient_per_order + packaging_per_order + commission_per_order + platform_per_order
    )
    contribution = price - variable_per_order

    depreciation = p["initial_investment"] / max(depreciation_months, 1)
    monthly_rent = p["monthly_rent"]
    monthly_labor = p["monthly_labor_cost"]
    monthly_marketing = p["monthly_marketing_cost"]
    fixed_total = monthly_rent + monthly_labor + monthly_marketing + depreciation

    monthly_ingredient = monthly_orders * ingredient_per_order
    monthly_packaging = monthly_orders * packaging_per_order
    monthly_commission = monthly_orders * commission_per_order
    monthly_platform = monthly_orders * platform_per_order
    monthly_variable = monthly_ingredient + monthly_packaging + monthly_commission + monthly_platform

    gross_profit = monthly_revenue - monthly_ingredient - monthly_packaging
    net_profit = monthly_revenue - monthly_variable - fixed_total

    return {
        "monthly_orders": monthly_orders,
        "monthly_revenue": monthly_revenue,
        "monthly_ingredient_cost": monthly_ingredient,
        "monthly_packaging_cost": monthly_packaging,
        "monthly_commission": monthly_commission,
        "monthly_platform_fee": monthly_platform,
        "monthly_variable_costs": monthly_variable,
        "monthly_rent": monthly_rent,
        "monthly_labor_cost": monthly_labor,
        "monthly_marketing_cost": monthly_marketing,
        "monthly_depreciation": depreciation,
        "monthly_fixed_costs": fixed_total,
        "gross_profit": gross_profit,
        "net_profit": net_profit,
        "contribution_per_order": contribution,
        "variable_per_order": variable_per_order,
        "ingredient_tier_multiplier": ingredient_mult,
        "platform_fee_tier_multiplier": platform_mult,
        "ingredient_ratio_effective": p["ingredient_cost_ratio"] * ingredient_mult,
        "platform_rate_effective": p["platform_fee_rate"] * platform_mult,
    }


def analyze_costs_and_profits(project: Project, prediction_results: dict | None) -> dict[str, Any]:
    """Compute KPIs, cost structure, contribution, break-even and payback for a project."""
    if prediction_results is None:
        prediction_results = predict_daily_orders(project)

    daily_orders = float(prediction_results["predicted_daily_orders"])
    unit_price = float(
        prediction_results.get(
            "customer_unit_price",
            project.avg_item_price * (1.0 - project.platform_subsidy_rate),
        )
    )
    params = _base_params(project, daily_orders, unit_price)
    econ = _economics(params, project.depreciation_months)

    revenue = econ["monthly_revenue"]
    contribution = econ["contribution_per_order"]
    fixed_total = econ["monthly_fixed_costs"]
    net_profit = econ["net_profit"]

    if contribution > 0:
        break_even = fixed_total / (contribution * DAYS_PER_MONTH)
    else:
        break_even = UNRECOVERABLE

    if project.initial_investment <= 0:
        payback = 0.0
    elif net_profit > 0:
        payback = project.initial_investment / net_profit
    else:
        payback = UNRECOVERABLE

    gross_margin_pct = _ratio(econ["gross_profit"], revenue) * 100.0

    category_contribution: dict[str, dict[str, float]] = {}
    for cname, share in project.categories.items():
        index = _cost_index(cname)
        cat_variable = unit_price * (
            params["ingredient_cost_ratio"] * econ["ingredient_tier_multiplier"] * index
            + params["packaging_cost_ratio"]
            + params["commission_rate"]
            + econ["platform_rate_effective"]
        )
        category_contribution[cname] = {
            "share": float(share),
            "unit_contribution": unit_price - cat_variable,
        }

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": unit_price,
        "list_price": project.avg_item_price,
        "gross_profit_margin": gross_margin_pct,
        "net_profit": net_profit,
        "payback_period_months": payback,
        "monthly_orders": econ["monthly_orders"],
        "monthly_revenue": revenue,
        "monthly_variable_costs": econ["monthly_variable_costs"],
        "monthly_fixed_costs": fixed_total,
        "monthly_ingredient_cost": econ["monthly_ingredient_cost"],
        "monthly_packaging_cost": econ["monthly_packaging_cost"],
        "monthly_commission": econ["monthly_commission"],
        "monthly_platform_fee": econ["monthly_platform_fee"],
        "monthly_rent": econ["monthly_rent"],
        "monthly_labor_cost": econ["monthly_labor_cost"],
        "monthly_marketing_cost": econ["monthly_marketing_cost"],
        "monthly_depreciation": econ["monthly_depreciation"],
        "contribution_per_order": contribution,
        "contribution_margin_pct": _ratio(contribution, unit_price) * 100.0,
        "break_even_daily_orders": break_even,
        "ingredient_tier_multiplier": econ["ingredient_tier_multiplier"],
        "platform_fee_tier_multiplier": econ["platform_fee_tier_multiplier"],
        "category_contribution": category_contribution,
        "cost_classification": {
            "fixed": ["monthly_rent", "monthly_labor_cost", "monthly_marketing_cost", "monthly_depreciation"],
            "variable": ["ingredient", "packaging", "commission", "platform_fee"],
        },
        "rent_ratio": _ratio(econ["monthly_rent"], revenue),
        "labor_ratio": _ratio(econ["monthly_labor_cost"], revenue),
        "marketing_ratio": _ratio(econ["monthly_marketing_cost"], revenue),
        "channel_cost_ratio": _ratio(econ["monthly_commission"] + econ["monthly_platform_fee"], revenue),
        "payback_benchmark_months": PAYBACK_BENCHMARK_MONTHS,
    }


def _over(candidates: list[tuple[float, str]], value: float, limit: float, message: str) -> None:
    if value > limit:
        candidates.append(((value - limit) / max(abs(limit), 1e-9), message))


def _build_suggestions(project: Project, results: dict[str, Any]) -> list[str]:
    candidates: list[tuple[float, str]] = []
    gm = float(results.get("gross_profit_margin", 0.0))
    if gm < GROSS_MARGIN_BENCHMARK:
        candidates.append((
            (GROSS_MARGIN_BENCHMARK - gm) / GROSS_MARGIN_BENCHMARK,
            f"Gross profit margin {gm:.1f}% is below the {GROSS_MARGIN_BENCHMARK:.0f}% benchmark: "
            "renegotiate ingredient purchasing, re-price low-margin items and reduce waste.",
        ))

    ing_high = BENCHMARKS["ingredient_cost_ratio"][1]
    _over(candidates, project.ingredient_cost_ratio, ing_high,
          f"Ingredient cost ratio {project.ingredient_cost_ratio:.1%} exceeds the {ing_high:.0%} benchmark: "
          "use bulk purchasing and tighten portion control.")
    pack_high = BENCHMARKS["packaging_cost_ratio"][1]
    _over(candidates, project.packaging_cost_ratio, pack_high,
          f"Packaging cost ratio {project.packaging_cost_ratio:.1%} exceeds the {pack_high:.0%} benchmark: "
          "switch to lower-cost packaging or consolidate orders.")

    rent_ratio = float(results.get("rent_ratio", 0.0))
    _over(candidates, rent_ratio, RENT_RATIO_BENCHMARK[1],
          f"Rent accounts for {rent_ratio:.1%} of revenue (benchmark "
          f"{RENT_RATIO_BENCHMARK[0]:.0%}-{RENT_RATIO_BENCHMARK[1]:.0%}): renegotiate the lease or grow volume.")
    labor_ratio = float(results.get("labor_ratio", 0.0))
    _over(candidates, labor_ratio, LABOR_RATIO_BENCHMARK[1],
          f"Labor cost accounts for {labor_ratio:.1%} of revenue (benchmark "
          f"{LABOR_RATIO_BENCHMARK[0]:.0%}-{LABOR_RATIO_BENCHMARK[1]:.0%}): optimize scheduling and staffing.")
    marketing_ratio = float(results.get("marketing_ratio", 0.0))
    _over(candidates, marketing_ratio, MARKETING_RATIO_BENCHMARK[1],
          f"Marketing spend is {marketing_ratio:.1%} of revenue (benchmark up to "
          f"{MARKETING_RATIO_BENCHMARK[1]:.0%}): focus promotions on high-conversion channels.")
    channel_ratio = float(results.get("channel_cost_ratio", 0.0))
    _over(candidates, channel_ratio, CHANNEL_RATIO_LIMIT,
          f"Commission and platform fees take {channel_ratio:.1%} of revenue: grow private-domain orders "
          "and negotiate platform terms.")

    net = float(results.get("net_profit", 0.0))
    if net < 0:
        candidates.append((2.0, f"Projected net profit is negative ({net:,.0f} CNY/month): "
                                "the store is loss-making under current assumptions."))

    payback = float(results.get("payback_period_months", 0.0))
    if payback > PAYBACK_BENCHMARK_MONTHS:
        _over(candidates, payback, PAYBACK_BENCHMARK_MONTHS,
              f"Payback period of {payback:.1f} months exceeds the {PAYBACK_BENCHMARK_MONTHS:.0f}-month target: "
              "reduce initial investment or raise profitability.")

    be = float(results.get("break_even_daily_orders", 0.0))
    daily = float(results.get("predicted_daily_orders", 0.0))
    if be == UNRECOVERABLE:
        candidates.append((2.0, "Contribution per order is non-positive: the store cannot break even "
                                "at any volume; revise pricing or variable costs."))
    elif daily > 0 and be / daily > BREAK_EVEN_SAFETY_LIMIT:
        candidates.append(((be / daily - BREAK_EVEN_SAFETY_LIMIT) / BREAK_EVEN_SAFETY_LIMIT,
                           f"Break-even volume of {be:.0f} orders/day is {be / daily:.0%} of forecast volume: "
                           "the safety margin is thin, so protect traffic and conversion."))

    balance = category_balance(project.categories)
    if len(project.categories) > 1 and balance < CATEGORY_BALANCE_BENCHMARK:
        candidates.append(((CATEGORY_BALANCE_BENCHMARK - balance) / CATEGORY_BALANCE_BENCHMARK,
                           "Category mix is concentrated: diversify the menu to lift in-store conversion."))

    _over(candidates, project.platform_subsidy_rate, SUBSIDY_LIMIT,
          f"Platform subsidy rate {project.platform_subsidy_rate:.1%} exceeds {SUBSIDY_LIMIT:.0%}: "
          "limit subsidy depth to protect unit economics.")

    if not candidates:
        return ["All key indicators are within benchmark ranges; maintain current operations and monitor monthly."]
    candidates.sort(key=lambda item: item[0], reverse=True)
    count = min(len(candidates), MAX_SUGGESTIONS)
    return [text for _, text in candidates[:count]]


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict[str, Any]:
    """Rank factors by their effect on monthly net profit and generate optimization suggestions.

    sensitivity_analysis: list of (factor name, % change in net profit for a +10% change in the factor),
    sorted by absolute impact in descending order.
    """
    prediction = predict_daily_orders(project)
    complete = {**analyze_costs_and_profits(project, prediction), **analysis_results}

    daily = float(complete["predicted_daily_orders"])
    price = float(complete["avg_item_price"])
    base_params = _base_params(project, daily, price)
    base_net = _economics(base_params, project.depreciation_months)["net_profit"]
    denominator = abs(base_net) if abs(base_net) > 1e-9 else 1.0

    impacts: list[tuple[str, float]] = []
    for key, label in SENSITIVITY_FACTORS:
        scaled = dict(base_params)
        scaled[key] = scaled[key] * (1.0 + SENSITIVITY_STEP)
        new_net = _economics(scaled, project.depreciation_months)["net_profit"]
        impacts.append((label, round((new_net - base_net) / denominator * 100.0, 2)))
    impacts.sort(key=lambda item: abs(item[1]), reverse=True)

    return {
        "suggestions": _build_suggestions(project, complete),
        "sensitivity_analysis": impacts,
    }
