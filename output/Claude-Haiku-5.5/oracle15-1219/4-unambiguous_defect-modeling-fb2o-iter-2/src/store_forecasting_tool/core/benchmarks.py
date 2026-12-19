"""Industry-standard benchmark values for critical metrics."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class BenchmarkValue:
    metricName: str
    minValue: float
    maxValue: float
    industryAverage: float


BENCHMARKS: dict[str, BenchmarkValue] = {
    bench.metricName: bench
    for bench in (
        BenchmarkValue("conversion_rate", 0.20, 0.50, 0.35),
        BenchmarkValue("ingredient_cost_ratio", 0.25, 0.38, 0.30),
        BenchmarkValue("packaging_cost_ratio", 0.02, 0.08, 0.05),
        BenchmarkValue("commission_rate", 0.05, 0.25, 0.15),
        BenchmarkValue("platform_fee_rate", 0.00, 0.06, 0.03),
    )
}


def check_benchmarks(values: dict[str, float]) -> list[str]:
    """Compare values against industry benchmark ranges and describe deviations."""
    messages: list[str] = []
    for name, bench in BENCHMARKS.items():
        if name not in values:
            continue
        value = float(values[name])
        if value < bench.minValue:
            messages.append(
                f"{name} {value:.1%} is below the industry range "
                f"({bench.minValue:.1%}-{bench.maxValue:.1%}, average {bench.industryAverage:.1%})."
            )
        elif value > bench.maxValue:
            messages.append(
                f"{name} {value:.1%} is above the industry range "
                f"({bench.minValue:.1%}-{bench.maxValue:.1%}, average {bench.industryAverage:.1%})."
            )
    return messages
