"""Parameter sensitivity analysis for the SIR and SEIR models."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from config import DEFAULT_SEIR_CONFIG, DEFAULT_SIR_CONFIG, merge_config
from file_utils import write_text
from models.seir_model import SEIRModel
from models.sir_model import SIRModel

MODEL_SPECS = {
    "SIR": {
        "model": SIRModel,
        "defaults": DEFAULT_SIR_CONFIG,
        "parameters": ("beta", "gamma"),
    },
    "SEIR": {
        "model": SEIRModel,
        "defaults": DEFAULT_SEIR_CONFIG,
        "parameters": ("beta", "sigma", "gamma"),
    },
}

SENSITIVITY_METRICS = ("peak_infected", "final_attack_rate")


def _run_and_summarise(model_cls, cfg: dict) -> dict:
    """Run a model and extract output metrics."""
    model = model_cls(cfg)
    result = model.run_simulation()
    infected = result["I"]
    peak = int(np.argmax(infected))
    population = float(model.N)
    return {
        "peak_infected": float(infected[peak]),
        "peak_day": peak,
        "final_attack_rate": float((population - result["S"][-1]) / population),
        "final_recovered": float(result["R"][-1]),
        "R0_basic": float(cfg["beta"]) / float(cfg["gamma"]),
    }


def _relative_sensitivity(plus: float, minus: float, base: float, delta: float) -> float:
    """Normalised sensitivity index S = (dY/Y) / (dp/p) from a central difference."""
    if abs(base) < 1e-12:
        return float("nan")
    return (plus - minus) / (2.0 * delta * base)


def run_sensitivity_analysis(
    perturbation: float = 0.1,
    models=None,
    overrides: dict | None = None,
) -> list:
    """Perturb each rate parameter by +/- ``perturbation`` and record output changes.

    Returns
    -------
    list of dict
        One row per (model, parameter, perturbation case).
    """
    if not 0.0 < float(perturbation) < 1.0:
        raise ValueError("perturbation must lie in (0, 1)")
    perturbation = float(perturbation)
    models = list(MODEL_SPECS) if models is None else list(models)
    overrides = overrides or {}
    rows = []
    for model_name in models:
        if model_name not in MODEL_SPECS:
            raise ValueError(f"unknown model {model_name!r}")
        spec = MODEL_SPECS[model_name]
        base_cfg = merge_config(spec["defaults"], overrides.get(model_name))
        base_out = _run_and_summarise(spec["model"], base_cfg)
        for parameter in spec["parameters"]:
            plus_cfg = dict(base_cfg)
            minus_cfg = dict(base_cfg)
            plus_cfg[parameter] = base_cfg[parameter] * (1.0 + perturbation)
            minus_cfg[parameter] = base_cfg[parameter] * (1.0 - perturbation)
            plus_out = _run_and_summarise(spec["model"], plus_cfg)
            minus_out = _run_and_summarise(spec["model"], minus_cfg)
            sensitivity = {
                metric: _relative_sensitivity(
                    plus_out[metric], minus_out[metric], base_out[metric], perturbation
                )
                for metric in SENSITIVITY_METRICS
            }
            cases = (
                ("-perturbation", 1.0 - perturbation, minus_cfg, minus_out),
                ("baseline", 1.0, base_cfg, base_out),
                ("+perturbation", 1.0 + perturbation, plus_cfg, plus_out),
            )
            for label, factor, cfg, out in cases:
                rows.append(
                    {
                        "model": model_name,
                        "parameter": parameter,
                        "case": label,
                        "perturbation": perturbation,
                        "value": float(base_cfg[parameter] * factor),
                        "R0_basic": out["R0_basic"],
                        "peak_infected": out["peak_infected"],
                        "peak_day": out["peak_day"],
                        "final_attack_rate": out["final_attack_rate"],
                        "final_recovered": out["final_recovered"],
                        "sensitivity_peak_infected": sensitivity["peak_infected"],
                        "sensitivity_final_attack_rate": sensitivity["final_attack_rate"],
                    }
                )
    return rows


def write_sensitivity_csv(rows: list, path) -> Path:
    """Save the sensitivity rows as CSV."""
    if not rows:
        raise ValueError("no sensitivity rows to write")
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(target, index=False, float_format="%.6g")
    return target


def write_sensitivity_summary(rows: list, path) -> None:
    """Write a text summary ranking parameters by their influence on the outputs."""
    if not rows:
        raise ValueError("no sensitivity rows to summarise")
    perturbation = rows[0]["perturbation"]
    lines = [
        "Sensitivity analysis summary",
        f"Each rate parameter was perturbed by +/-{perturbation:.0%} (one at a time).",
        "Normalised index S = (dY/Y)/(dp/p); |S| near 0 means little influence, "
        "|S| near 1 means proportional influence.",
        "",
    ]
    models = []
    for row in rows:
        if row["model"] not in models:
            models.append(row["model"])
    for model in models:
        lines.append(f"Model: {model}")
        parameters = []
        for row in rows:
            if row["model"] == model and row["parameter"] not in parameters:
                parameters.append(row["parameter"])
        ranking = []
        for parameter in parameters:
            base_row = next(
                r for r in rows
                if r["model"] == model and r["parameter"] == parameter and r["case"] == "baseline"
            )
            s_peak = base_row["sensitivity_peak_infected"]
            s_attack = base_row["sensitivity_final_attack_rate"]
            ranking.append((parameter, s_peak, s_attack))
            lines.append(
                f"  {parameter}: S(peak infected) = {_fmt(s_peak)}, "
                f"S(final attack rate) = {_fmt(s_attack)}"
            )
        ordered = sorted(ranking, key=lambda item: -abs(_nan_to_zero(item[2])))
        if ordered:
            lines.append(
                f"  Most influential parameter on final attack rate: {ordered[0][0]}"
            )
        lines.append("")
    write_text(path, "\n".join(lines))


def _fmt(value: float) -> str:
    return "nan" if value != value else f"{value:.4f}"


def _nan_to_zero(value: float) -> float:
    return 0.0 if value != value else value
