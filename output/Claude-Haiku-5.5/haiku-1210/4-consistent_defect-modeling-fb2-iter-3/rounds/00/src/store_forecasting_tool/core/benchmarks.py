"""Industry benchmark values for critical metrics."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List


@dataclass(frozen=True)
class Benchmark:
    metric_name: str
    min_value: float
    max_value: float
    benchmark_value: float


BENCHMARKS: Dict[str, Benchmark] = {
    b.metric_name: b
    for b in (
        Benchmark("ingredient_cost_ratio", 0.28, 0.38, 0.32),
        Benchmark("packaging_cost_ratio", 0.02, 0.08, 0.05),
        Benchmark("commission_rate", 0.10, 0.25, 0.18),
        Benchmark("platform_fee_rate", 0.0, 0.08, 0.03),
        Benchmark("conversion_rate", 0.10, 0.40, 0.25),
        Benchmark("subsidy_rate", 0.0, 0.15, 0.05),
        Benchmark("price_elasticity", 0.5, 3.0, 1.5),
    )
}


def benchmark_warnings(project) -> List[str]:
    """Return warnings for metrics outside their industry benchmark range."""
    warnings: List[str] = []
    for metric, bench in BENCHMARKS.items():
        value = float(getattr(project, metric))
        if value < bench.min_value or value > bench.max_value:
            warnings.append(
                f"{metric} = {value:g} is outside the industry range "
                f"[{bench.min_value:g}, {bench.max_value:g}] (benchmark {bench.benchmark_value:g})."
            )
    return warnings
