"""Sensitivity analysis, prediction error metrics and latent-period comparison."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel

logger = logging.getLogger(__name__)

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "r")


@dataclass
class PredictionError:
    """Prediction accuracy of one model against observations."""

    model_name: str
    mse: float
    mae: float


@dataclass
class LatentPeriodComparison:
    """Basic reproduction numbers with and without latent-period infectiousness."""

    baseline_r0: float
    latent_r0: float
    output_file_path: str


def _seir_metrics(result: dict) -> dict:
    """Summary metrics of an SEIR run."""
    peak_idx = int(np.argmax(result["I"]))
    return {
        "peak_infectious": float(result["I"][peak_idx]),
        "peak_day": peak_idx,
        "final_recovered": float(result["R"][-1]),
        "R0": float(result["R0_basic"]),
    }


def sensitivity_analysis(base_config, perturbations, csv_path, summary_path) -> pd.DataFrame:
    """One-at-a-time sensitivity of SEIR peak infections and final size.

    Each of beta, sigma, gamma and r is multiplied by (1 + p) for each perturbation p.

    Writes the full table to ``csv_path`` and a summary (normalised sensitivity indices
    from the +/-10% central difference) to ``summary_path``.
    """
    base_config = dict(base_config or {})
    base_model = SEIRModel(base_config)
    base_values = {"beta": base_model.beta, "sigma": base_model.sigma,
                   "gamma": base_model.gamma, "r": base_model.r}
    perts = sorted(set(float(p) for p in perturbations) | {0.0})
    rows = []
    for name in SENSITIVITY_PARAMETERS:
        for pert in perts:
            cfg = dict(base_config)
            value = base_values[name] * (1.0 + pert)
            cfg[name] = value
            try:
                result = SEIRModel(cfg).run_simulation()
            except ValueError as exc:
                logger.warning("Sensitivity run skipped (%s=%.4g): %s", name, value, exc)
                continue
            metrics = _seir_metrics(result)
            rows.append({"parameter": name, "perturbation": pert, "parameter_value": value,
                         **metrics})
    df = pd.DataFrame(rows)
    csv_path = Path(csv_path)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(csv_path, index=False)

    base_rows = df[df["perturbation"] == 0.0].set_index("parameter")
    lines = ["Sensitivity analysis summary (SEIR)", "=" * 36,
             "Normalised sensitivity index S = (dY/Y) / (dp/p), central difference +/-10%.", ""]
    indices = {}
    for name in SENSITIVITY_PARAMETERS:
        sub = df[df["parameter"] == name]
        up = sub[np.isclose(sub["perturbation"], 0.1)]
        down = sub[np.isclose(sub["perturbation"], -0.1)]
        if up.empty or down.empty:
            indices[name] = (float("nan"), float("nan"))
            continue
        base_peak = base_rows.loc[name, "peak_infectious"]
        base_final = base_rows.loc[name, "final_recovered"]
        denom_p = 0.2
        s_peak = (up["peak_infectious"].iloc[0] - down["peak_infectious"].iloc[0]) / (
            base_peak * denom_p) if base_peak else float("nan")
        s_final = (up["final_recovered"].iloc[0] - down["final_recovered"].iloc[0]) / (
            base_final * denom_p) if base_final else float("nan")
        indices[name] = (float(s_peak), float(s_final))
    for name, (s_peak, s_final) in indices.items():
        lines.append(f"{name:<8} S(peak)={s_peak:+.4f}  S(final size)={s_final:+.4f}")
    ranked = sorted((n for n in indices if np.isfinite(indices[n][0])),
                    key=lambda n: -abs(indices[n][0]))
    if ranked:
        lines.append("")
        lines.append("Most influential parameter on peak infections: " + ranked[0])
    Path(summary_path).write_text("\n".join(lines) + "\n", encoding="utf-8")
    logger.info("Sensitivity analysis written to %s", csv_path)
    return df


def compare_prediction_errors(observations: dict, predictions: dict) -> list:
    """MSE and MAE of each model's predictions over the compartments observed.

    Args:
        observations: compartment name -> observed array.
        predictions: model name -> dict(compartment name -> predicted array).
    """
    errors = []
    for model_name, pred in predictions.items():
        diffs = []
        for comp, obs in observations.items():
            if comp not in pred or len(pred[comp]) != len(obs):
                continue
            diffs.append(np.asarray(pred[comp], float) - np.asarray(obs, float))
        if not diffs:
            logger.warning("No comparable compartments for model %s", model_name)
            errors.append(PredictionError(model_name, float("nan"), float("nan")))
            continue
        d = np.concatenate(diffs)
        errors.append(PredictionError(model_name, float(np.mean(d ** 2)),
                                      float(np.mean(np.abs(d)))))
    return errors


def write_model_comparison(errors, path, notes=None) -> str:
    """Write MSE/MAE table, the best model by MSE and any extra notes."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["Model prediction error comparison", "=" * 33,
             f"{'Model':<16}{'MSE':>22}{'MAE':>22}"]
    for err in errors:
        lines.append(f"{err.model_name:<16}{err.mse:>22.6g}{err.mae:>22.6g}")
    valid = [e for e in errors if np.isfinite(e.mse)]
    if valid:
        best = min(valid, key=lambda e: e.mse)
        lines.append("")
        lines.append(f"Best model by MSE: {best.model_name}")
    for note in notes or []:
        lines.append(note)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(path)


def latent_period_comparison(seir_config, latent_infectiousness, output_path) -> LatentPeriodComparison:
    """Compare SEIR runs without and with infectiousness during the incubation period."""
    base = dict(seir_config or {})
    base["latent_infectiousness"] = 0.0
    baseline_model = SEIRModel(base)
    baseline = _seir_metrics(baseline_model.run_simulation())
    latent_cfg = dict(base, latent_infectiousness=float(latent_infectiousness))
    latent_model = SEIRModel(latent_cfg)
    latent = _seir_metrics(latent_model.run_simulation())

    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["Latent-period infectiousness comparison (SEIR)", "=" * 46,
             f"Latent-period infectiousness factor (with): {latent_infectiousness}", "",
             f"{'Metric':<22}{'Without latent':>18}{'With latent':>18}"]
    for key in ("R0", "peak_infectious", "peak_day", "final_recovered"):
        lines.append(f"{key:<22}{baseline[key]:>18.4f}{latent[key]:>18.4f}")
    lines.append("")
    lines.append("Infectiousness during the incubation period raises R0 by a factor "
                 f"of {latent['R0'] / baseline['R0']:.3f}."
                 if baseline["R0"] else "Baseline R0 is zero.")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    logger.info("Latent period comparison written to %s", path)
    return LatentPeriodComparison(float(baseline["R0"]), float(latent["R0"]), str(path))
