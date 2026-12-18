"""Industry benchmark values for critical store metrics."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict


@dataclass
class Benchmark:
    """Industry reference value plus the plausible valid range for a metric."""

    metric_name: str
    industry_value: float
    min_valid_value: float
    max_valid_value: float

    def is_within_valid_range(self, value: float) -> bool:
        return self.min_valid_value <= value <= self.max_valid_value


BENCHMARKS: Dict[str, Benchmark] = {
    "ingredient_cost_ratio": Benchmark("ingredient_cost_ratio", 0.30, 0.15, 0.50),
    "packaging_cost_ratio": Benchmark("packaging_cost_ratio", 0.05, 0.01, 0.15),
    "conversion_rate": Benchmark("conversion_rate", 0.35, 0.10, 0.80),
    "commission_rate": Benchmark("commission_rate", 0.18, 0.00, 0.30),
    "platform_fee_rate": Benchmark("platform_fee_rate", 0.06, 0.00, 0.20),
    "gross_profit_margin": Benchmark("gross_profit_margin", 0.65, 0.40, 0.85),
    "payback_period_months": Benchmark("payback_period_months", 18.0, 6.0, 48.0),
}


def get_benchmark(metric_name: str) -> Benchmark:
    """Return the benchmark for a metric; raises KeyError if unknown."""
    return BENCHMARKS[metric_name]
