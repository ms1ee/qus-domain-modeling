"""One-at-a-time parameter sensitivity analysis of the SEIR model."""

import logging

import numpy as np
import pandas as pd

from io_utils import write_text
from model_comparison import epidemic_metrics
from models.seir_model import SEIRModel
from validation import check_positive

logger = logging.getLogger(__name__)

DEFAULT_PARAMETERS = ("beta", "sigma", "gamma", "r")


class SensitivityAnalysis:
    """Vary each parameter over ±variation_range and record the outputs."""

    def __init__(self, variation_range=0.2, steps=5):
        self.variation_range = check_positive("variation_range", variation_range)
        if self.variation_range >= 1.0:
            raise ValueError("variation_range must be smaller than 1")
        self.steps = int(check_positive("steps", steps))
        if self.steps < 3:
            raise ValueError("steps must be at least 3")
        self.base_metrics = None

    def run(self, base_config, parameters=DEFAULT_PARAMETERS):
        """Run the sensitivity sweep and return a DataFrame of results."""
        base_output = SEIRModel(base_config).run_simulation()
        self.base_metrics = epidemic_metrics(base_output)
        self.base_metrics["R0"] = base_output["R0_basic"]
        factors = np.linspace(1.0 - self.variation_range, 1.0 + self.variation_range, self.steps)
        rows = []
        for name in parameters:
            if name not in base_config:
                raise ValueError(f"unknown sensitivity parameter: {name}")
            base_value = float(base_config[name])
            for factor in factors:
                config = dict(base_config)
                config[name] = base_value * factor
                try:
                    output = SEIRModel(config).run_simulation()
                except ValueError as exc:
                    logger.warning("Skipping %s x%.2f: %s", name, factor, exc)
                    continue
                metrics = epidemic_metrics(output)
                rows.append({
                    "parameter": name,
                    "factor": round(float(factor), 4),
                    "parameter_value": base_value * factor,
                    "peak_infectious": metrics["peak_infectious"],
                    "peak_day": metrics["peak_day"],
                    "final_recovered": metrics["final_recovered"],
                    "final_size": metrics["final_size"],
                    "basic_reproduction_number": output["R0_basic"],
                })
        return pd.DataFrame(rows)

    def summarize(self, frame):
        """Produce elasticity-based summary lines ranked by influence on the peak."""
        base = self.base_metrics or {}
        lines = [
            "Sensitivity analysis summary (SEIR, one-at-a-time)",
            "=" * 60,
            f"Variation range: +/-{self.variation_range * 100:.0f}%, steps: {self.steps}",
            f"Base R0: {base.get('R0', float('nan')):.4f}",
            f"Base peak infectious: {base.get('peak_infectious', float('nan')):.2f}",
            f"Base final size: {base.get('final_size', float('nan')):.2f}",
            "",
            "Elasticity = relative change of output / relative change of parameter",
            "",
        ]
        ranking = []
        for name in frame["parameter"].unique():
            sub = frame[frame["parameter"] == name].sort_values("factor")
            low, high = sub.iloc[0], sub.iloc[-1]
            base_value = float(low["parameter_value"]) / float(low["factor"])
            rel_param = (float(high["parameter_value"]) - float(low["parameter_value"])) / base_value
            peak_base = base.get("peak_infectious", 0.0)
            size_base = base.get("final_size", 0.0)
            rel_peak = ((sub["peak_infectious"].max() - sub["peak_infectious"].min()) / peak_base
                        if peak_base else float("nan"))
            rel_size = ((sub["final_size"].max() - sub["final_size"].min()) / size_base
                        if size_base else float("nan"))
            elasticity_peak = abs(rel_peak / rel_param) if rel_param else float("nan")
            elasticity_size = abs(rel_size / rel_param) if rel_param else float("nan")
            ranking.append((name, elasticity_peak, elasticity_size))
        for name, e_peak, e_size in sorted(ranking, key=lambda t: -np.nan_to_num(t[1])):
            lines.append(f"{name:<8} elasticity(peak) = {e_peak:.4f}   "
                         f"elasticity(final size) = {e_size:.4f}")
        if ranking:
            most = max(ranking, key=lambda t: np.nan_to_num(t[1]))[0]
            lines.append("")
            lines.append(f"Most influential parameter on the epidemic peak: {most}")
        return lines

    def save(self, frame, csv_path, summary_path, summary_lines):
        """Write the CSV table and the summary text file."""
        csv_directory = csv_path
        frame.to_csv(csv_directory, index=False)
        write_text(summary_path, summary_lines)
        logger.info("Sensitivity results written to %s and %s", csv_path, summary_path)
        return csv_path, summary_path
