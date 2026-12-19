"""Model evaluation: prediction errors, sensitivity, latent-period and isolation analysis."""

import logging
import os
from dataclasses import dataclass

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel
from models.spatial_brownian_model import IsolationStrategy, SpatialBrownianModel
from reporting import format_table, write_text_file

logger = logging.getLogger(__name__)


@dataclass
class PredictionError:
    """Error metrics of one model against observations."""

    model_name: str
    mse: float
    mae: float


class ModelEvaluator:
    """Computes MSE and MAE between observed and predicted series."""

    metric_names = ["MSE", "MAE"]

    def compute_errors(self, model_name, observed, predicted):
        obs = np.asarray(observed, dtype=float)
        pred = np.asarray(predicted, dtype=float)
        if obs.shape != pred.shape:
            raise ValueError(f"shape mismatch: observed {obs.shape} vs predicted {pred.shape}")
        mask = np.isfinite(obs) & np.isfinite(pred)
        if not mask.any():
            raise ValueError("no finite overlapping values to evaluate")
        diff = obs[mask] - pred[mask]
        return PredictionError(model_name=model_name,
                               mse=float(np.mean(diff ** 2)),
                               mae=float(np.mean(np.abs(diff))))


class ModelComparison:
    """Compares several models' predictions against the same observations."""

    def __init__(self, comparison_name="prediction_accuracy", output_file=None):
        self.comparison_name = comparison_name
        self.output_file = output_file

    def run(self, observed, predictions, observed_label="active infections I(t)"):
        """Return PredictionError list sorted by MSE and write the comparison file."""
        evaluator = ModelEvaluator()
        errors = [evaluator.compute_errors(name, observed, pred)
                  for name, pred in predictions.items()]
        errors.sort(key=lambda e: e.mse)
        if self.output_file:
            rows = [(e.model_name, e.mse, e.mae) for e in errors]
            lines = [f"Model prediction accuracy ({self.comparison_name})",
                     f"observed series: {observed_label}",
                     "Sorted by MSE (smallest first)", ""]
            lines.extend(format_table(["model", "MSE", "MAE"], rows))
            if errors:
                lines.append("")
                lines.append(f"conclusion: {errors[0].model_name} has the best fit "
                             f"(MSE={errors[0].mse:.6g}, MAE={errors[0].mae:.6g})")
            write_text_file(self.output_file, lines)
        return errors


class SensitivityAnalysis:
    """One-at-a-time sensitivity analysis of the SEIR model.

    Each parameter is perturbed by -r, -r/2, 0, +r/2, +r (relative). Output
    metrics are the peak infectious count, peak day, final attack ratio and R0.
    """

    def __init__(self, parameter_names, perturbation_range, output_file,
                 summary_file, base_config=None):
        self.parameter_names = list(parameter_names)
        self.perturbation_range = float(perturbation_range)
        if self.perturbation_range <= 0:
            raise ValueError("perturbation_range must be positive")
        self.output_file = output_file
        self.summary_file = summary_file
        self.base_config = dict(base_config or {})

    @staticmethod
    def _metrics(config):
        model = SEIRModel(config)
        res = model.run_simulation()
        peak_day = int(np.argmax(res["I"]))
        return {
            "peak_infected": float(res["I"][peak_day]),
            "peak_day": peak_day,
            "final_size": float(res["R"][-1] / model.N),
            "basic_reproduction_number": float(res["R0_basic"]),
        }

    def run(self):
        """Run the analysis, write the CSV and the summary, return the DataFrame."""
        r = self.perturbation_range
        steps = [-r, -r / 2.0, 0.0, r / 2.0, r]
        rows = []
        for name in self.parameter_names:
            if name not in self.base_config:
                logger.warning("sensitivity parameter %s not in configuration", name)
                continue
            base_value = float(self.base_config[name])
            for step in steps:
                cfg = dict(self.base_config)
                cfg[name] = base_value * (1.0 + step)
                try:
                    metrics = self._metrics(cfg)
                except ValueError as exc:
                    logger.warning("sensitivity run %s=%.4g skipped: %s", name, cfg[name], exc)
                    continue
                row = {"parameter": name, "perturbation": step,
                       "parameter_value": cfg[name]}
                row.update(metrics)
                rows.append(row)
        df = pd.DataFrame(rows)
        os.makedirs(os.path.dirname(self.output_file), exist_ok=True)
        df.to_csv(self.output_file, index=False, float_format="%.6f")
        self._write_summary(df)
        return df

    def _write_summary(self, df):
        lines = ["Sensitivity analysis summary (SEIR model)",
                 f"perturbation range: +/-{self.perturbation_range * 100:.0f}%", ""]
        rows = []
        for name in self.parameter_names:
            sub = df[df["parameter"] == name]
            if sub.empty:
                continue
            base = sub[np.isclose(sub["perturbation"], 0.0)]
            plus = sub[np.isclose(sub["perturbation"], self.perturbation_range)]
            minus = sub[np.isclose(sub["perturbation"], -self.perturbation_range)]
            if base.empty or plus.empty or minus.empty:
                continue
            span = 2.0 * self.perturbation_range
            elasticity = {}
            for metric in ("peak_infected", "final_size"):
                b = float(base[metric].iloc[0])
                p_hi = float(plus[metric].iloc[0])
                p_lo = float(minus[metric].iloc[0])
                elasticity[metric] = ((p_hi - p_lo) / b) / span if b != 0 else 0.0
            rows.append((name, elasticity["peak_infected"], elasticity["final_size"]))
        rows.sort(key=lambda row: abs(row[1]), reverse=True)
        lines.extend(format_table(["parameter", "elasticity_peak", "elasticity_final_size"],
                                  rows))
        lines.append("")
        if rows:
            lines.append(f"most influential parameter on peak infections: {rows[0][0]}")
        write_text_file(self.summary_file, lines)
        return rows


class LatentPeriodComparison:
    """Compares SEIR models with and without infectiousness in the latent period."""

    def __init__(self, output_file, base_config=None):
        self.output_file = output_file
        self.base_config = dict(base_config or {})
        self.peak_infected_difference = 0.0
        self.results = {}

    def run(self):
        """Run both variants, write the comparison file, return the result dict."""
        without_cfg = dict(self.base_config, infectious_in_latent_period=False)
        with_cfg = dict(self.base_config, infectious_in_latent_period=True)
        without = SEIRModel(without_cfg).run_simulation()
        with_latent = SEIRModel(with_cfg).run_simulation()

        def summarize(res):
            idx = int(np.argmax(res["I"]))
            return {"peak_infected": float(res["I"][idx]), "peak_day": idx,
                    "final_recovered": float(res["R"][-1]),
                    "R0_basic": float(res["R0_basic"])}

        self.results = {"without_latent": summarize(without),
                        "with_latent": summarize(with_latent)}
        self.peak_infected_difference = (self.results["with_latent"]["peak_infected"]
                                         - self.results["without_latent"]["peak_infected"])
        rows = [
            ("no infectiousness in latent period",
             self.results["without_latent"]["peak_infected"],
             self.results["without_latent"]["peak_day"],
             self.results["without_latent"]["final_recovered"],
             self.results["without_latent"]["R0_basic"]),
            ("infectious in latent period",
             self.results["with_latent"]["peak_infected"],
             self.results["with_latent"]["peak_day"],
             self.results["with_latent"]["final_recovered"],
             self.results["with_latent"]["R0_basic"]),
        ]
        lines = ["Latent-period infectiousness comparison (SEIR model)", ""]
        lines.extend(format_table(["variant", "peak_infected", "peak_day",
                                   "final_recovered", "R0_basic"], rows))
        lines.append("")
        lines.append(f"peak infected difference (with - without): "
                     f"{self.peak_infected_difference:.4f}")
        write_text_file(self.output_file, lines)
        return self.results


def default_isolation_strategies():
    """Strategies compared in the spatial model (PRD section 2.4)."""
    return [
        IsolationStrategy("no isolation", 0.0, 0.0, 14),
        IsolationStrategy("exposed isolation", 1.0 / 5.0, 0.0, 14),
        IsolationStrategy("infectious isolation", 0.0, 1.0 / 3.0, 14),
        IsolationStrategy("combined isolation", 1.0 / 5.0, 1.0 / 3.0, 14),
    ]


def run_isolation_strategy_analysis(base_config, output_file, strategies=None):
    """Simulate each isolation strategy and report the inhibition of the peak."""
    strategies = strategies or default_isolation_strategies()
    rows = []
    for strategy in strategies:
        model = SpatialBrownianModel(strategy.apply_to(base_config))
        res = model.run_simulation()
        peak_day = int(np.argmax(res["I"]))
        rows.append({
            "strategy": strategy.name,
            "peak_infected": float(res["I"][peak_day]),
            "peak_day": peak_day,
            "cumulative_infected": float(model.num_individuals - res["S"][-1]),
            "max_isolated": float(np.max(res["isolated"])),
        })
    baseline_peak = rows[0]["peak_infected"]
    for row in rows:
        row["peak_inhibition_pct"] = (100.0 * (1.0 - row["peak_infected"] / baseline_peak)
                                      if baseline_peak > 0 else 0.0)
    lines = ["Isolation strategy comparison (spatial Brownian model)",
             "the first row (no isolation) is the reference", ""]
    lines.extend(format_table(
        ["strategy", "peak_infected", "peak_day", "cumulative_infected",
         "max_isolated", "peak_inhibition_%"],
        [(r["strategy"], r["peak_infected"], r["peak_day"], r["cumulative_infected"],
          r["max_isolated"], r["peak_inhibition_pct"]) for r in rows]))
    write_text_file(output_file, lines)
    return rows
