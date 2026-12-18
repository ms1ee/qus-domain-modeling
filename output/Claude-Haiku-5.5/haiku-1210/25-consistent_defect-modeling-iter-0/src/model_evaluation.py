"""Prediction error metrics, model comparison, sensitivity and latent-period analysis."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd

from data_management import write_lines, write_dataframe_csv
from models.seir_model import SEIRModel

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "r")


class PredictionError:
    """Mean squared error and mean absolute error of one prediction."""

    def __init__(self, mse: float, mae: float) -> None:
        self.mse = float(mse)
        self.mae = float(mae)

    def __repr__(self) -> str:
        return f"PredictionError(mse={self.mse:.4g}, mae={self.mae:.4g})"


def compute_prediction_error(observed, predicted) -> PredictionError:
    """Return MSE and MAE between observed and predicted series."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError(f"shape mismatch: observed {obs.shape} vs predicted {pred.shape}")
    if obs.size == 0:
        raise ValueError("cannot compute errors on empty series")
    diff = pred - obs
    return PredictionError(float(np.mean(diff ** 2)), float(np.mean(np.abs(diff))))


class ModelEvaluator:
    """Compares prediction accuracy of several models against observations."""

    BASELINE = "Persistence baseline"

    def __init__(self, observed: dict, predictions: dict) -> None:
        self.observed = {k: np.asarray(v, dtype=float) for k, v in observed.items()}
        self.predictions = predictions
        self.errors: dict[str, dict[str, PredictionError]] = {}

    def evaluate(self) -> dict:
        """Compute MSE and MAE for every model and observed variable."""
        self.errors = {}
        for model, variables in self.predictions.items():
            for var, series in variables.items():
                if var not in self.observed:
                    continue
                self.errors.setdefault(model, {})[var] = compute_prediction_error(
                    self.observed[var], series
                )
        for var, series in self.observed.items():
            if series.size < 2:
                continue
            persistence = np.concatenate([[series[0]], series[:-1]])
            self.errors.setdefault(self.BASELINE, {})[var] = compute_prediction_error(
                series, persistence
            )
        return self.errors

    def best_model(self, variable: str = "I") -> str | None:
        """Model with the lowest MSE for ``variable``."""
        candidates = {
            model: errs[variable].mse
            for model, errs in self.errors.items()
            if variable in errs and self.BASELINE != model
        }
        if not candidates:
            return None
        return min(candidates, key=candidates.get)

    def write_comparison(self, path) -> Path:
        """Write the model comparison table to a text file."""
        lines = ["Model prediction accuracy (in-sample, daily values)", ""]
        lines.append(f"{'model':<24}{'variable':<10}{'MSE':>18}{'MAE':>18}")
        for model, variables in self.errors.items():
            for var, err in variables.items():
                lines.append(f"{model:<24}{var:<10}{err.mse:>18.4f}{err.mae:>18.4f}")
        lines.append("")
        best = self.best_model("I")
        if best is not None:
            lines.append(f"Best model for infectious series (lowest MSE): {best}")
        lines.append("Lower MSE/MAE indicates better agreement with the observed data.")
        return write_lines(lines, path)


# ------------------------------------------------------------------ sensitivity
def seir_metrics(result: dict, population: float) -> dict:
    """Summary metrics of one SEIR run."""
    infectious = result["I"]
    peak_index = int(np.argmax(infectious))
    return {
        "peak_infectious": float(infectious.max()),
        "peak_day": peak_index,
        "final_recovered": float(result["R"][-1]),
        "final_susceptible": float(result["S"][-1]),
        "attack_rate": float((population - result["S"][-1]) / population),
        "R0": float(result.get("R0_basic", math.nan)),
    }


def _percent_change(value: float, base: float) -> float:
    if base == 0 or not math.isfinite(base):
        return math.nan
    return (value / base - 1.0) * 100.0


class SensitivityAnalyzer:
    """One-at-a-time sensitivity analysis of the SEIR model."""

    def __init__(
        self,
        base_params: dict,
        variations=(-0.2, -0.1, 0.1, 0.2),
        parameters=SENSITIVITY_PARAMETERS,
    ) -> None:
        self.base_params = dict(base_params)
        self.variations = tuple(float(v) for v in variations)
        self.parameters = tuple(parameters)
        self.table: pd.DataFrame | None = None
        self.elasticity: dict[str, float] = {}
        self.base_metrics: dict = {}

    def _run(self, params: dict) -> dict:
        result = SEIRModel(params).run_simulation()
        return seir_metrics(result, float(params["N"]))

    def _elasticity(self, name: str, base_value: float, base_peak: float) -> float:
        """Relative change of the peak infection per relative change of the parameter (+/-10%)."""
        if base_peak <= 0:
            return math.nan
        plus = dict(self.base_params)
        minus = dict(self.base_params)
        plus[name] = base_value * 1.1
        minus[name] = base_value * 0.9
        peak_plus = self._run(plus)["peak_infectious"]
        peak_minus = self._run(minus)["peak_infectious"]
        return (peak_plus - peak_minus) / base_peak / 0.2

    def run(self) -> pd.DataFrame:
        """Run the sensitivity grid and return the results table."""
        self.base_metrics = self._run(self.base_params)
        base_peak = self.base_metrics["peak_infectious"]
        base_attack = self.base_metrics["attack_rate"]
        rows = []
        for name in self.parameters:
            base_value = float(self.base_params[name])
            for variation in self.variations:
                params = dict(self.base_params)
                params[name] = base_value * (1.0 + variation)
                metrics = self._run(params)
                rows.append(
                    {
                        "parameter": name,
                        "variation_percent": round(variation * 100.0, 4),
                        "parameter_value": base_value * (1.0 + variation),
                        "peak_infectious": metrics["peak_infectious"],
                        "peak_day": metrics["peak_day"],
                        "final_recovered": metrics["final_recovered"],
                        "attack_rate": metrics["attack_rate"],
                        "R0": metrics["R0"],
                        "peak_change_percent": _percent_change(metrics["peak_infectious"], base_peak),
                        "attack_rate_change_percent": _percent_change(metrics["attack_rate"], base_attack),
                    }
                )
            self.elasticity[name] = self._elasticity(name, base_value, base_peak)
        self.table = pd.DataFrame(rows)
        return self.table

    def write_csv(self, path) -> Path:
        """Write sensitivity results as CSV."""
        if self.table is None:
            raise ValueError("run() must be called before writing results")
        return write_dataframe_csv(self.table, path)

    def write_summary(self, path) -> Path:
        """Write a text summary ranking parameters by influence."""
        lines = ["SEIR sensitivity analysis summary", ""]
        lines.append(
            f"Base peak infectious: {self.base_metrics.get('peak_infectious', math.nan):.2f}, "
            f"base attack rate: {self.base_metrics.get('attack_rate', math.nan):.4f}"
        )
        lines.append("Elasticity of peak infections (d ln peak / d ln parameter, +/-10%):")
        ranked = sorted(
            self.elasticity.items(),
            key=lambda item: abs(item[1]) if math.isfinite(item[1]) else -1.0,
            reverse=True,
        )
        for name, value in ranked:
            lines.append(f"  {name:<8} {value:+.4f}")
        if ranked and math.isfinite(ranked[0][1]):
            lines.append(f"Most influential parameter: {ranked[0][0]}")
        lines.append("")
        lines.append("Full results: results/sensitivity_analysis.csv")
        return write_lines(lines, path)


# ------------------------------------------------------------- latent period
def _latent_row(label: str, infectivity, result: dict, population: float) -> dict:
    metrics = seir_metrics(result, population)
    return {
        "scenario": label,
        "latent_infectivity": infectivity,
        "peak_infectious": metrics["peak_infectious"],
        "peak_day": metrics["peak_day"],
        "final_recovered": metrics["final_recovered"],
        "attack_rate": metrics["attack_rate"],
    }


def compare_latent_infectiousness(base_params: dict, levels=(0.25, 0.5, 1.0)) -> pd.DataFrame:
    """Compare SEIR without and with infectiousness during the incubation period."""
    population = float(base_params["N"])
    no_latent_cfg = dict(base_params)
    no_latent_cfg["includes_latent_infectiousness"] = False
    baseline = SEIRModel(no_latent_cfg).run_simulation()
    rows = [_latent_row("without latent infectiousness", None, baseline, population)]
    for level in levels:
        cfg = dict(base_params)
        cfg["includes_latent_infectiousness"] = True
        cfg["latent_infectivity"] = float(level)
        result = SEIRModel(cfg).run_simulation()
        rows.append(_latent_row("with latent infectiousness", float(level), result, population))
    table = pd.DataFrame(rows)
    base_peak = rows[0]["peak_infectious"]
    table["peak_change_percent"] = [_percent_change(v, base_peak) for v in table["peak_infectious"]]
    table["attack_rate_change_percent"] = [
        _percent_change(v, rows[0]["attack_rate"]) for v in table["attack_rate"]
    ]
    return table


def write_latent_comparison(table: pd.DataFrame, path) -> Path:
    """Write the latent-period comparison as a text table."""
    lines = [
        "Latent-period infectiousness comparison (SEIR)",
        "Row 1 is the baseline without infectiousness during the incubation period.",
        "",
        table.to_string(index=False, float_format=lambda v: f"{v:.4f}"),
        "",
    ]
    peak_row = table.iloc[1:]
    if not peak_row.empty:
        larger = bool((peak_row["peak_infectious"] > table.iloc[0]["peak_infectious"]).all())
        lines.append(
            "Latent infectiousness increases the peak infection level in all tested cases: "
            + ("yes" if larger else "no")
        )
    return write_lines(lines, path)
