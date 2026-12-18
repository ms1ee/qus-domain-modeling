"""Sensitivity analysis and latent-period (incubation infectiousness) comparison."""

import os
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel
from report import write_text_file

LEVELS = (-1.0, -0.5, 0.0, 0.5, 1.0)


@dataclass
class SensitivityResult:
    """Output of one SEIR run with a perturbed parameter."""

    parameter_name: str
    parameter_value: float
    relative_change: float
    peak_infected: float
    final_recovered: float
    output_metric: float = 0.0
    elasticity: float = float("nan")


@dataclass
class SensitivityAnalysis:
    """One-at-a-time sensitivity of the SEIR peak infection to a parameter."""

    parameter_name: str
    variation_range: float = 0.2

    def run(self, base_config):
        """Vary the parameter by -range, -range/2, 0, +range/2, +range (relative)."""
        base_model = SEIRModel(base_config)
        base_value = float(getattr(base_model, self.parameter_name))
        if base_value == 0:
            raise ValueError(f"cannot analyse zero-valued parameter {self.parameter_name}")
        results = []
        base_peak = None
        for level in LEVELS:
            relative = level * self.variation_range
            value = base_value * (1.0 + relative)
            cfg = dict(base_config)
            cfg[self.parameter_name] = value
            out = SEIRModel(cfg).run_simulation()
            peak = float(np.max(out["I"]))
            results.append(SensitivityResult(
                parameter_name=self.parameter_name,
                parameter_value=value,
                relative_change=relative,
                peak_infected=peak,
                final_recovered=float(out["R"][-1]),
                output_metric=peak,
            ))
            if level == 0.0:
                base_peak = peak
        for item in results:
            if item.relative_change == 0 or base_peak in (None, 0):
                item.elasticity = 0.0
            else:
                item.elasticity = ((item.output_metric / base_peak) - 1.0) / item.relative_change
        return results


def write_sensitivity_outputs(csv_path, summary_path, results_by_parameter, variation_range):
    """Write the CSV table and a text summary ranking parameters by |elasticity|."""
    rows = []
    for name, results in results_by_parameter.items():
        for item in results:
            rows.append({
                "parameter": name,
                "relative_change": item.relative_change,
                "parameter_value": item.parameter_value,
                "peak_infected": item.peak_infected,
                "final_recovered": item.final_recovered,
                "elasticity_of_peak": item.elasticity,
            })
    directory = os.path.dirname(os.path.abspath(csv_path))
    os.makedirs(directory, exist_ok=True)
    frame = pd.DataFrame(rows)
    frame.to_csv(csv_path, index=False)

    ranking = []
    for name, results in results_by_parameter.items():
        elasticities = [r.elasticity for r in results if np.isfinite(r.elasticity)]
        mean_abs = float(np.mean(np.abs(elasticities))) if elasticities else float("nan")
        ranking.append((name, mean_abs))
    ranking.sort(key=lambda item: -(item[1] if np.isfinite(item[1]) else -1.0))
    lines = [
        "Sensitivity analysis of SEIR peak infected count",
        f"Variation range: +/-{variation_range * 100:.0f}% (levels -100%, -50%, 0, +50%, +100% of range)",
        "",
        "Parameters ranked by mean |elasticity| (higher = more influential):",
    ]
    for rank, (name, value) in enumerate(ranking, start=1):
        lines.append(f"  {rank}. {name}: mean |elasticity| = {value:.4f}")
    write_text_file(summary_path, "\n".join(lines) + "\n")
    return csv_path, summary_path


@dataclass
class LatentPeriodComparison:
    """Comparison of SEIR models with and without infectious incubation."""

    peak_difference: float
    conclusion: str
    peak_without: float = 0.0
    peak_with: float = 0.0
    final_without: float = 0.0
    final_with: float = 0.0
    peak_day_without: int = 0
    peak_day_with: int = 0


def compare_latent_infectiousness(base_config, factor=None):
    """Run the SEIR model without and with infectious incubation and compare peaks."""
    cfg_without = dict(base_config, latent_infectiousness=False)
    cfg_with = dict(base_config, latent_infectiousness=True)
    if factor is not None:
        cfg_with["latent_infectiousness_factor"] = factor
    without = SEIRModel(cfg_without).run_simulation()
    with_latent = SEIRModel(cfg_with).run_simulation()
    peak_without = float(np.max(without["I"]))
    peak_with = float(np.max(with_latent["I"]))
    difference = peak_with - peak_without
    relative = 100.0 * difference / peak_without if peak_without > 0 else float("nan")
    if abs(difference) < 1e-6:
        conclusion = "Infectiousness during the incubation period has no effect on the peak."
    elif difference > 0:
        conclusion = (f"Infectiousness during the incubation period increases the peak by "
                      f"{difference:.1f} individuals ({relative:.1f}%).")
    else:
        conclusion = (f"Infectiousness during the incubation period decreases the peak by "
                      f"{-difference:.1f} individuals ({relative:.1f}%).")
    return LatentPeriodComparison(
        peak_difference=difference,
        conclusion=conclusion,
        peak_without=peak_without,
        peak_with=peak_with,
        final_without=float(without["R"][-1]),
        final_with=float(with_latent["R"][-1]),
        peak_day_without=int(np.argmax(without["I"])),
        peak_day_with=int(np.argmax(with_latent["I"])),
    )


def write_latent_comparison(path, comparison):
    """Write the latent period comparison text file."""
    lines = [
        "Latent (incubation) period infectiousness comparison",
        "",
        f"Without infectious incubation: peak I = {comparison.peak_without:.2f} "
        f"on day {comparison.peak_day_without}; final R = {comparison.final_without:.2f}",
        f"With infectious incubation:    peak I = {comparison.peak_with:.2f} "
        f"on day {comparison.peak_day_with}; final R = {comparison.final_with:.2f}",
        f"Peak difference (with - without): {comparison.peak_difference:.2f}",
        "",
        f"Conclusion: {comparison.conclusion}",
    ]
    write_text_file(path, "\n".join(lines) + "\n")
    return path
