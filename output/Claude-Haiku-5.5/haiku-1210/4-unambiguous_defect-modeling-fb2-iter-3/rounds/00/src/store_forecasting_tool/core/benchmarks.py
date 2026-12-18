"""Industry benchmark values and indicator comparison."""

from __future__ import annotations

from typing import Any, Dict, List

from .project_models import BenchmarkValue, PerformanceIndicator, Project

INDUSTRY_NAME = "Chain restaurant (industry average)"

BENCHMARKS: Dict[str, BenchmarkValue] = {
    "gross_profit_margin": BenchmarkValue("gross_profit_margin", 0.60, INDUSTRY_NAME),
    "conversion_rate": BenchmarkValue("conversion_rate", 0.25, INDUSTRY_NAME),
    "ingredient_cost_ratio": BenchmarkValue("ingredient_cost_ratio", 0.32, INDUSTRY_NAME),
    "packaging_cost_ratio": BenchmarkValue("packaging_cost_ratio", 0.05, INDUSTRY_NAME),
    "labor_cost_ratio": BenchmarkValue("labor_cost_ratio", 0.25, INDUSTRY_NAME),
    "rent_cost_ratio": BenchmarkValue("rent_cost_ratio", 0.10, INDUSTRY_NAME),
    "payback_period_months": BenchmarkValue("payback_period_months", 24.0, INDUSTRY_NAME),
}


def compare_indicators(project: Project, analysis_results: Dict[str, Any]) -> List[PerformanceIndicator]:
    """Build key performance indicators, each linked to its benchmark when available."""
    revenue = float(analysis_results.get("monthly_revenue", 0.0))
    labor_ratio = project.monthly_labor_cost / revenue if revenue > 0 else 0.0
    rent_ratio = project.monthly_rent / revenue if revenue > 0 else 0.0

    indicators = [
        PerformanceIndicator(
            "Average daily orders",
            float(analysis_results.get("predicted_daily_orders", 0.0)),
            "orders/day",
        ),
        PerformanceIndicator(
            "Customer unit price",
            float(analysis_results.get("customer_unit_price",
                                       project.avg_item_price * (1 - project.platform_subsidy_rate))),
            "currency/order",
        ),
        PerformanceIndicator(
            "Gross profit margin",
            float(analysis_results.get("gross_profit_margin", 0.0)),
            "ratio",
            BENCHMARKS["gross_profit_margin"],
        ),
        PerformanceIndicator(
            "Net profit",
            float(analysis_results.get("net_profit", 0.0)),
            "currency/month",
        ),
        PerformanceIndicator(
            "Payback period",
            float(analysis_results.get("payback_period_months", 0.0)),
            "months",
            BENCHMARKS["payback_period_months"],
        ),
        PerformanceIndicator(
            "Conversion rate",
            project.conversion_rate,
            "ratio",
            BENCHMARKS["conversion_rate"],
        ),
        PerformanceIndicator(
            "Labor cost ratio",
            labor_ratio,
            "ratio of revenue",
            BENCHMARKS["labor_cost_ratio"],
        ),
        PerformanceIndicator(
            "Rent cost ratio",
            rent_ratio,
            "ratio of revenue",
            BENCHMARKS["rent_cost_ratio"],
        ),
    ]
    return indicators
