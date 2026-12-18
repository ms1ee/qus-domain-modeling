"""Model evaluation: MSE/MAE comparison, parameter sensitivity and latent-period study."""

import logging
import math

import numpy as np
import pandas as pd

from config import write_text_lines
from models.seir_model import SEIRModel

logger = logging.getLogger(__name__)


def summarize_epidemic(time, infected, recovered=None):
    """Peak infected count, the day of the peak and (optionally) the final recovered count."""
    infected = np.asarray(infected, dtype=float)
    time = np.asarray(time, dtype=float)
    peak_index = int(np.argmax(infected))
    summary = {"peak_infected": float(infected[peak_index]),
               "peak_day": float(time[peak_index])}
    if recovered is not None:
        summary["final_recovered"] = float(np.asarray(recovered, dtype=float)[-1])
    return summary


def _relative_change(new, base):
    if base == 0:
        return float("nan")
    return (new - base) / base


class ModelEvaluator:
    """Computes mean squared error and mean absolute error of model predictions."""

    def __init__(self):
        self.mse = float("nan")
        self.mae = float("nan")

    @staticmethod
    def _prepare(observed, predicted):
        obs = np.asarray(observed, dtype=float).ravel()
        pred = np.asarray(predicted, dtype=float).ravel()
        if obs.size == 0 or obs.shape != pred.shape:
            raise ValueError(f"observed and predicted must be non-empty arrays of equal length, "
                             f"got {obs.size} and {pred.size}")
        if not (np.all(np.isfinite(obs)) and np.all(np.isfinite(pred))):
            raise ValueError("observed or predicted values contain non-finite numbers")
        return obs, pred

    @classmethod
    def mean_squared_error(cls, observed, predicted):
        obs, pred = cls._prepare(observed, predicted)
        return float(np.mean((obs - pred) ** 2))

    @classmethod
    def mean_absolute_error(cls, observed, predicted):
        obs, pred = cls._prepare(observed, predicted)
        return float(np.mean(np.abs(obs - pred)))

    def evaluate(self, observed, predicted):
        """Compute and store MSE and MAE; returns (mse, mae)."""
        self.mse = self.mean_squared_error(observed, predicted)
        self.mae = self.mean_absolute_error(observed, predicted)
        return self.mse, self.mae

    def compare(self, observed_by_variable, predictions_by_model):
        """Compare models per variable.

        observed_by_variable: {"I": array, "R": array}
        predictions_by_model: {"SIR": {"I": array, "R": array}, ...}
        Returns rows sorted by variable and then by MSE.
        """
        rows = []
        for variable, observed in observed_by_variable.items():
            for model, predictions in predictions_by_model.items():
                if variable not in predictions:
                    continue
                try:
                    mse, mae = self.evaluate(observed, predictions[variable])
                except ValueError as exc:
                    logger.warning("Cannot evaluate %s for %s: %s", model, variable, exc)
                    continue
                rows.append({"model": model, "variable": variable, "mse": mse, "mae": mae})
        rows.sort(key=lambda row: (row["variable"], row["mse"]))
        return rows

    @staticmethod
    def write_comparison(path, rows, notes=()):
        """Write output/results/model_comparison.txt."""
        lines = ["Model prediction comparison (MSE and MAE against observed data)", "=" * 72,
                 f"{'Model':<10}{'Variable':<12}{'MSE':>24}{'MAE':>24}"]
        for row in rows:
            lines.append(f"{row['model']:<10}{row['variable']:<12}"
                         f"{row['mse']:>24.6g}{row['mae']:>24.6g}")
        lines.append("")
        variables = sorted({row["variable"] for row in rows})
        for variable in variables:
            best = min((r for r in rows if r["variable"] == variable), key=lambda r: r["mse"])
            lines.append(f"Best model for {variable} (lowest MSE): {best['model']}")
        for note in notes:
            lines.append(note)
        write_text_lines(path, lines)
        return path


class SensitivityAnalysis:
    """One-at-a-time sensitivity analysis of the SEIR model outputs."""

    def __init__(self, base_config, parameters, perturbation_ratio=0.1):
        if not 0.0 < perturbation_ratio < 1.0:
            raise ValueError("perturbation_ratio must lie in (0, 1)")
        for name in parameters:
            if name not in base_config:
                raise ValueError(f"Unknown sensitivity parameter '{name}'")
        self.base_config = dict(base_config)
        self.parameters = list(parameters)
        self.perturbation_ratio = float(perturbation_ratio)
        self.baseline = None
        self.rows = []

    @staticmethod
    def _simulate(config):
        out = SEIRModel(config).run_simulation()
        return summarize_epidemic(out["time"], out["I"], out["R"])

    def run(self):
        """Perturb each parameter by +/- the ratio and record output changes."""
        self.baseline = self._simulate(self.base_config)
        rows = []
        for name in self.parameters:
            base_value = float(self.base_config[name])
            for sign in (-1.0, 1.0):
                ratio = sign * self.perturbation_ratio
                value = base_value * (1.0 + ratio)
                config = dict(self.base_config)
                config[name] = value
                try:
                    perturbed = self._simulate(config)
                except ValueError as exc:
                    logger.warning("Sensitivity case %s %+.0f%% skipped: %s", name, ratio * 100, exc)
                    continue
                peak_change = _relative_change(perturbed["peak_infected"],
                                               self.baseline["peak_infected"])
                final_change = _relative_change(perturbed["final_recovered"],
                                                self.baseline["final_recovered"])
                elasticity = peak_change / ratio if not math.isnan(peak_change) else float("nan")
                rows.append({
                    "parameter_name": name,
                    "base_value": base_value,
                    "perturbed_value": value,
                    "perturbation_ratio": ratio,
                    "peak_infected": perturbed["peak_infected"],
                    "peak_day": perturbed["peak_day"],
                    "final_recovered": perturbed["final_recovered"],
                    "output_change": peak_change,
                    "final_recovered_change": final_change,
                    "elasticity": elasticity,
                })
        self.rows = rows
        return rows

    def write_csv(self, path):
        """Write results/sensitivity_analysis.csv."""
        if not self.rows:
            self.run()
        pd.DataFrame(self.rows).to_csv(path, index=False, float_format="%.6g")
        return path

    def write_summary(self, path):
        """Write results/sensitivity_analysis_summary.txt."""
        if not self.rows:
            self.run()
        lines = ["SEIR sensitivity analysis (peak infected and final epidemic size)", "=" * 72]
        base = self.baseline
        lines.append(f"Baseline: peak infected = {base['peak_infected']:.4g} on day "
                     f"{base['peak_day']:.0f}; final recovered = {base['final_recovered']:.4g}")
        lines.append(f"Perturbation ratio: +/-{self.perturbation_ratio:.0%}")
        lines.append("")
        ranking = []
        for name in self.parameters:
            elasticities = [abs(r["elasticity"]) for r in self.rows
                            if r["parameter_name"] == name and not math.isnan(r["elasticity"])]
            if elasticities:
                ranking.append((max(elasticities), name))
                lines.append(f"{name}: max |elasticity of peak infected| = {max(elasticities):.4g}")
        if ranking:
            ranking.sort(reverse=True)
            lines.append("")
            lines.append(f"Most influential parameter: {ranking[0][1]}")
        write_text_lines(path, lines)
        return path


def compare_latent_infectiousness(seir_config):
    """Run SEIR without and with transmission during the incubation (latent) period."""
    results = {}
    for flag, label in ((False, "without_latent_infectiousness"),
                        (True, "with_latent_infectiousness")):
        config = dict(seir_config)
        config["latent_infectiousness"] = flag
        out = SEIRModel(config).run_simulation()
        metrics = summarize_epidemic(out["time"], out["I"], out["R"])
        metrics["peak_exposed"] = float(np.max(out["E"]))
        metrics["R0_basic"] = float(out["R0_basic"])
        results[label] = metrics
    return results


def write_latent_comparison(path, results):
    """Write results/latent_period_comparison.txt."""
    without = results["without_latent_infectiousness"]
    with_latent = results["with_latent_infectiousness"]
    lines = ["Latent-period infectiousness comparison (SEIR model)", "=" * 72,
             f"{'Metric':<26}{'Without latent':>20}{'With latent':>20}{'Difference':>18}"]
    for key in ("peak_infected", "peak_day", "peak_exposed", "final_recovered"):
        a = without[key]
        b = with_latent[key]
        lines.append(f"{key:<26}{a:>20.4f}{b:>20.4f}{b - a:>18.4f}")
    lines.append("")
    direction = "increases" if with_latent["peak_infected"] > without["peak_infected"] else "does not increase"
    lines.append(f"Allowing infectiousness during the incubation period {direction} the peak "
                 f"number of infected individuals.")
    write_text_lines(path, lines)
    return path
