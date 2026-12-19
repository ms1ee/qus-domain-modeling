"""Model evaluation: sensitivity analysis, prediction errors, latent-period and
isolation comparisons, spatial isolation study and consistency checks."""

from __future__ import annotations

import logging
import math
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple, Union

import numpy as np
import pandas as pd

from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import predict_seir, predict_sir

logger = logging.getLogger(__name__)

SIR_BASE_CONFIG: Dict[str, Any] = {
    "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": None, "I0": 1, "R0": 0,
    "days": 100, "dt": 0.1,
}
SEIR_BASE_CONFIG: Dict[str, Any] = {
    "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20,
    "S0": None, "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 0.1,
    "latent_infectiousness": 0.0,
}
SENSITIVITY_FACTORS: Tuple[float, ...] = (0.8, 0.9, 1.0, 1.1, 1.2)


def _write_lines(path: Union[str, Path], lines: Sequence[str]) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def _fmt(value: Any) -> str:
    number = float(value)
    if math.isinf(number):
        return "inf"
    if math.isnan(number):
        return "nan"
    return f"{number:.6g}"


def epidemic_metrics(result: Dict[str, np.ndarray], N: float) -> Dict[str, float]:
    """Peak infectious count, peak day and final attack rate of a run."""
    infected = result["I"]
    peak_day = int(np.argmax(infected))
    return {
        "peak_infected": float(infected[peak_day]),
        "peak_day": peak_day,
        "final_attack_rate": float((N - result["S"][-1]) / N),
    }


def check_consistency(result: Dict[str, np.ndarray], keys: Sequence[str],
                      expected_total: float, tol: float = 1e-6
                      ) -> Tuple[bool, float]:
    """Check that compartments sum to the expected total and are non-negative.

    Returns ``(ok, max_deviation)``.
    """
    total = np.zeros_like(result[keys[0]], dtype=float)
    for key in keys:
        total += np.asarray(result[key], dtype=float)
        if np.any(np.asarray(result[key]) < -1e-9):
            logger.warning("Negative values found in compartment %s", key)
            return False, float("inf")
    deviation = float(np.max(np.abs(total - expected_total)))
    return deviation <= tol * max(1.0, expected_total), deviation


def run_sensitivity_analysis(csv_path: Union[str, Path],
                             summary_path: Union[str, Path],
                             factors: Sequence[float] = SENSITIVITY_FACTORS
                             ) -> Dict[str, Any]:
    """One-at-a-time sensitivity analysis for SIR and SEIR parameters.

    Each parameter is scaled by ``factors``; peak infections, peak day and final
    attack rate are recorded. The sensitivity index is
    (dPeak / Peak_base) / (d factor), computed between the smallest and largest
    factor.
    """
    rows = []
    specs = [("SIR", SIR_BASE_CONFIG, ("beta", "gamma"), SIRModel),
             ("SEIR", SEIR_BASE_CONFIG, ("beta", "sigma", "gamma", "r"),
              SEIRModel)]
    for name, base, params, cls in specs:
        for param in params:
            for factor in factors:
                cfg = dict(base)
                cfg[param] = base[param] * factor
                result = cls(cfg).run_simulation()
                metrics = epidemic_metrics(result, base["N"])
                rows.append({"model": name, "parameter": param,
                             "factor": factor, "value": cfg[param], **metrics})

    table = pd.DataFrame(rows)
    csv_path = Path(csv_path)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(csv_path, index=False)

    indices: Dict[str, float] = {}
    for (model_name, param), group in table.groupby(["model", "parameter"]):
        group = group.sort_values("factor")
        low, high = group.iloc[0], group.iloc[-1]
        base_rows = group[np.isclose(group["factor"], 1.0)]
        base_peak = float(base_rows.iloc[0]["peak_infected"]) if len(
            base_rows) else float("nan")
        span = float(high["factor"] - low["factor"])
        if base_peak > 0 and span > 0:
            index = ((high["peak_infected"] - low["peak_infected"])
                     / base_peak) / span
        else:
            index = float("nan")
        indices[f"{model_name}.{param}"] = float(index)

    finite = {k: abs(v) for k, v in indices.items() if np.isfinite(v)}
    most_sensitive = max(finite, key=finite.get) if finite else "n/a"

    lines = ["Sensitivity analysis summary (one-at-a-time, peak infections)",
             f"Scaling factors: {', '.join(str(f) for f in factors)}", ""]
    for key, value in indices.items():
        lines.append(f"  {key}: normalised sensitivity index = {_fmt(value)}")
    lines.append("")
    lines.append(f"Most sensitive parameter: {most_sensitive}")
    _write_lines(summary_path, lines)
    return {"table": table, "indices": indices,
            "most_sensitive": most_sensitive}


def _mse_mae(pred: np.ndarray, actual: np.ndarray) -> Tuple[float, float]:
    diff = np.asarray(pred, float) - np.asarray(actual, float)
    return float(np.mean(diff ** 2)), float(np.mean(np.abs(diff)))


def evaluate_predictions(obs: Dict[str, np.ndarray], split: int, N: float,
                         sir_fit: Dict[str, Any], seir_fit: Dict[str, Any],
                         output_path: Union[str, Path]) -> Dict[str, Any]:
    """Out-of-sample prediction comparison of SIR, SEIR and a persistence baseline.

    Models are initialised at day ``split - 1`` from the observations and
    predict days ``split`` to the end. MSE and MAE are reported per compartment.
    """
    total = len(obs["I"])
    if not 1 <= split < total - 1:
        raise ValueError("split must leave at least two days for prediction")
    t0 = split - 1
    horizon = total - t0 - 1
    sir_pred = predict_sir(sir_fit, obs["I"][t0], obs["R"][t0], N, horizon)
    seir_pred = predict_seir(seir_fit, obs["E"][t0], obs["I"][t0],
                             obs["R"][t0], N, horizon)
    actual = {k: obs[k][split:] for k in ("E", "I", "R")}
    predictions = {
        "SIR": {"I": sir_pred["I"][1:], "R": sir_pred["R"][1:]},
        "SEIR": {k: seir_pred[k][1:] for k in ("E", "I", "R")},
        "Persistence": {k: obs[k][t0:-1] for k in ("E", "I", "R")},
    }

    metrics: Dict[str, Dict[str, Tuple[float, float]]] = {}
    for model, pred in predictions.items():
        metrics[model] = {}
        for key, values in pred.items():
            metrics[model][key] = _mse_mae(values, actual[key])

    score = {m: float(np.mean([metrics[m][k][1] for k in ("I", "R")]))
             for m in metrics}
    best = min(score, key=score.get)

    lines = ["Model prediction accuracy (out-of-sample)",
             f"Training days 0-{split - 1}; prediction days {split}-{total - 1}",
             ""]
    for model in metrics:
        lines.append(model)
        for key, (mse, mae) in metrics[model].items():
            lines.append(f"  {key}: MSE = {_fmt(mse)}, MAE = {_fmt(mae)}")
        lines.append(f"  mean MAE(I,R) = {_fmt(score[model])}")
    lines += ["", f"Best model by mean MAE(I,R): {best}",
              "Conclusion: lower MSE/MAE indicates better prediction accuracy."]
    _write_lines(output_path, lines)
    return {"metrics": metrics, "score": score, "best_model": best}


def run_latent_period_comparison(output_path: Union[str, Path],
                                 factors: Sequence[float] = (0.0, 0.5, 1.0)
                                 ) -> List[Dict[str, float]]:
    """Compare SEIR runs where exposed individuals are infectious to degree k."""
    rows = []
    for k in factors:
        cfg = dict(SEIR_BASE_CONFIG, latent_infectiousness=k)
        result = SEIRModel(cfg).run_simulation()
        metrics = epidemic_metrics(result, cfg["N"])
        metrics["latent_infectiousness"] = float(k)
        metrics["peak_exposed"] = float(np.max(result["E"]))
        metrics["R0_basic"] = float(result["R0_basic"])
        rows.append(metrics)

    lines = ["Latent-period infectiousness comparison (SEIR, PRD parameters)",
             "k = relative infectiousness of exposed individuals (0 = standard SEIR)",
             ""]
    for row in rows:
        lines.append(
            f"k={_fmt(row['latent_infectiousness'])}: peak I={_fmt(row['peak_infected'])}"
            f" at day {int(row['peak_day'])}, peak E={_fmt(row['peak_exposed'])},"
            f" final attack rate={_fmt(row['final_attack_rate'])}")
    if len(rows) >= 2:
        base, other = rows[0], rows[-1]
        lines += ["",
                  f"Change in peak infections (k={_fmt(other['latent_infectiousness'])}"
                  f" vs k=0): {_fmt(other['peak_infected'] - base['peak_infected'])}",
                  f"Change in final attack rate: "
                  f"{_fmt(other['final_attack_rate'] - base['final_attack_rate'])}"]
    _write_lines(output_path, lines)
    return rows


def run_isolation_comparison(config: Dict[str, Any]) -> Tuple[
        Dict[str, Dict[str, np.ndarray]], Dict[str, float]]:
    """Run the isolation model with and without isolation measures.

    Without isolation: q = 0 (no susceptible isolation), alpha = 0 (no exposed
    isolation) and deltaI = 0 (no hospitalisation).
    """
    no_iso_cfg = dict(config, q=0.0, alpha=0.0, deltaI=0.0)
    runs: Dict[str, Dict[str, np.ndarray]] = {}
    for label, cfg in (("no_isolation", no_iso_cfg), ("isolation", dict(config))):
        model = IsolationSEIRModel(cfg)
        model.solve_ode()
        runs[label] = {name: np.asarray(getattr(model, name)).copy()
                       for name in ("time", "S", "E", "I", "Sq", "Eq", "H", "R")}
        runs[label]["N_total"] = float(model.N)

    summary = {}
    for label, run in runs.items():
        summary[f"peak_I_{label}"] = float(np.max(run["I"] + run["H"]))
        summary[f"cum_{label}"] = float(np.max(run["N_total"] - run["S"]
                                               - run["Sq"]))
    peak_red = 1.0 - summary["peak_I_isolation"] / max(
        summary["peak_I_no_isolation"], 1e-12)
    cum_red = 1.0 - summary["cum_isolation"] / max(
        summary["cum_no_isolation"], 1e-12)
    summary["peak_reduction"] = float(peak_red)
    summary["cumulative_reduction"] = float(cum_red)
    return runs, summary


def run_spatial_study(base_config: Dict[str, Any]) -> Dict[str, Any]:
    """Run the spatial model with and without isolation (same random seed)."""
    runs: Dict[str, Dict[str, Any]] = {}
    for label, enabled in (("isolation", True), ("no_isolation", False)):
        cfg = dict(base_config, isolation_enabled=enabled)
        model = SpatialBrownianModel(cfg)
        history = model.run_simulation()
        runs[label] = {"model": model, "history": history}

    n_total = float(base_config["num_individuals"])
    summary: Dict[str, float] = {}
    for label, run in runs.items():
        hist = run["history"]
        summary[f"peak_I_{label}"] = float(np.max(hist["I"]))
        summary[f"peak_day_{label}"] = float(np.argmax(hist["I"]))
        summary[f"attack_rate_{label}"] = float((n_total - hist["S"][-1])
                                                / n_total)
    summary["peak_reduction"] = 1.0 - summary["peak_I_isolation"] / max(
        summary["peak_I_no_isolation"], 1e-12)
    summary["attack_reduction"] = (summary["attack_rate_no_isolation"]
                                   - summary["attack_rate_isolation"])
    return {"isolation": runs["isolation"], "no_isolation": runs["no_isolation"],
            "summary": summary}
