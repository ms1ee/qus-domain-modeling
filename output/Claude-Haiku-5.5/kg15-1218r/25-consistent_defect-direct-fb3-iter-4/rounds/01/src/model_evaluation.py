"""Model evaluation: prediction errors, sensitivity, latent-period study,
consistency checks and the analysis report."""

import logging
from pathlib import Path

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel
from models.sir_model import SIRModel

logger = logging.getLogger(__name__)

SENSITIVITY_FACTORS = (0.8, 0.9, 1.0, 1.1, 1.2)


def prediction_errors(observed, predicted):
    """Return MSE, MAE and the number of compared points.

    Pairs containing NaN are ignored. Raises ValueError if nothing remains.
    """
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    n = min(obs.size, pred.size)
    obs, pred = obs[:n], pred[:n]
    mask = np.isfinite(obs) & np.isfinite(pred)
    if not np.any(mask):
        raise ValueError("no finite pairs available for error computation")
    err = pred[mask] - obs[mask]
    return {"MSE": float(np.mean(err ** 2)),
            "MAE": float(np.mean(np.abs(err))),
            "n": int(mask.sum())}


def write_model_comparison(observed, predictions, path):
    """Compare named predictions of observed I(t) and write the results.

    ``predictions`` maps model name -> predicted array. Returns the dict of
    error metrics per model.
    """
    metrics = {name: prediction_errors(observed, pred)
               for name, pred in predictions.items()}
    ranking = sorted(metrics, key=lambda name: metrics[name]["MSE"])
    lines = ["Model comparison (prediction of active infected cases I(t))",
             "=" * 60]
    for name in ranking:
        m = metrics[name]
        lines.append(f"{name}: MSE = {m['MSE']:.4f}, MAE = {m['MAE']:.4f}, "
                     f"points = {m['n']}")
    if ranking:
        lines.append(f"Best model by MSE: {ranking[0]}")
    try:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")
    except OSError as exc:
        logger.error("Could not write %s: %s", path, exc)
    return metrics


def check_compartment_consistency(result, keys, population, tol=1e-6):
    """Check non-negativity and that the compartments sum to N.

    Returns True when all checks pass; logs a warning otherwise.
    """
    total = sum(np.asarray(result[key], dtype=float) for key in keys)
    ok_sum = bool(np.all(np.abs(total - population)
                         <= tol * max(1.0, population)))
    ok_nonneg = all(np.all(np.asarray(result[key]) >= -1e-9) for key in keys)
    if not ok_sum:
        logger.warning("Consistency check failed: compartments do not sum "
                       "to N=%s", population)
    if not ok_nonneg:
        logger.warning("Consistency check failed: negative compartment values")
    return ok_sum and ok_nonneg


def _run_named_model(model_name, config):
    """Run 'SIR' or 'SEIR' and return (result dict, basic reproduction no.)."""
    if model_name == "SIR":
        model = SIRModel(config)
        result = model.run_simulation()
        return result, model.basic_reproduction_number
    if model_name == "SEIR":
        model = SEIRModel(config)
        result = model.run_simulation()
        return result, result["R0_basic"]
    raise ValueError(f"unknown model name {model_name!r}")


def _outcome_metrics(result):
    """Summarise an epidemic curve: peak size, peak day, final size."""
    infected = result["I"]
    peak_idx = int(np.argmax(infected))
    return {"peak_I": float(infected[peak_idx]),
            "peak_day": float(result["time"][peak_idx]),
            "final_R": float(result["R"][-1])}


def run_sensitivity(model_name, base_config, parameters,
                    factors=SENSITIVITY_FACTORS):
    """One-at-a-time sensitivity analysis.

    Each parameter in ``parameters`` is multiplied by each factor; outcomes
    (peak infected, peak day, final recovered, R0) are recorded.
    Returns a pandas DataFrame.
    """
    rows = []
    for param in parameters:
        if param not in base_config:
            raise KeyError(f"parameter {param!r} not in base configuration")
        for factor in factors:
            cfg = dict(base_config)
            cfg[param] = base_config[param] * factor
            try:
                result, r0 = _run_named_model(model_name, cfg)
            except ValueError as exc:
                logger.warning("Sensitivity run skipped (%s=%s): %s",
                               param, cfg[param], exc)
                continue
            metrics = _outcome_metrics(result)
            rows.append({"model": model_name, "parameter": param,
                         "factor": factor, "value": cfg[param],
                         "R0": r0, **metrics})
    return pd.DataFrame(rows)


def sensitivity_summary(df):
    """Return text lines with elasticities (relative change of peak I per
    relative change of parameter, using factors 0.9 and 1.1)."""
    lines = ["Sensitivity analysis summary",
             "=" * 40,
             "Elasticity = (relative change of peak infected) / (relative "
             "change of parameter), factors 0.9 and 1.1", ""]
    if df.empty:
        lines.append("No sensitivity results were produced.")
        return lines
    for (model, param), group in df.groupby(["model", "parameter"]):
        base = group[np.isclose(group["factor"], 1.0)]
        low = group[np.isclose(group["factor"], 0.9)]
        high = group[np.isclose(group["factor"], 1.1)]
        if base.empty or low.empty or high.empty:
            continue
        peak0 = float(base["peak_I"].iloc[0])
        if peak0 == 0:
            elasticity = float("nan")
        else:
            delta = (float(high["peak_I"].iloc[0])
                     - float(low["peak_I"].iloc[0]))
            elasticity = (delta / peak0) / 0.2
        r0_low = float(low["R0"].iloc[0])
        r0_high = float(high["R0"].iloc[0])
        lines.append(f"{model} / {param}: peak-I elasticity = "
                     f"{elasticity:.4f}; R0 range over +/-10% = "
                     f"[{r0_low:.4f}, {r0_high:.4f}]")
    return lines


def write_sensitivity_outputs(df, csv_path, summary_path):
    """Save the sensitivity table (CSV) and its summary (text)."""
    try:
        Path(csv_path).parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(csv_path, index=False)
        with open(summary_path, "w", encoding="utf-8") as handle:
            handle.write("\n".join(sensitivity_summary(df)) + "\n")
        return True
    except OSError as exc:
        logger.error("Could not write sensitivity outputs: %s", exc)
        return False


def latent_period_comparison(base_config, path):
    """Compare SEIR models with different infectiousness during incubation.

    Scenarios: exposed people not infectious (eta = 0), half infectious
    (eta = 0.5) and as infectious as infected people (eta = 1).
    Returns a dict scenario -> metrics and writes the text file.
    """
    scenarios = {"no infectiousness in latent period": 0.0,
                 "half infectiousness in latent period": 0.5,
                 "full infectiousness in latent period": 1.0}
    results = {}
    for name, eta in scenarios.items():
        cfg = dict(base_config)
        cfg["exposed_infectiousness"] = eta
        model = SEIRModel(cfg)
        res = model.run_simulation()
        metrics = _outcome_metrics(res)
        metrics["total_infected"] = float(model.N - res["S"][-1])
        metrics["R0"] = float(res["R0_basic"])
        results[name] = metrics

    lines = ["Latent period infectiousness comparison (SEIR)", "=" * 50]
    for name, m in results.items():
        lines.append(f"{name}:")
        lines.append(f"  peak infected = {m['peak_I']:.2f} at day "
                     f"{m['peak_day']:.1f}")
        lines.append(f"  final recovered = {m['final_R']:.2f}")
        lines.append(f"  total infected = {m['total_infected']:.2f}")
    try:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")
    except OSError as exc:
        logger.error("Could not write %s: %s", path, exc)
    return results


def write_analysis_report(sections, path):
    """Write the analysis summary.

    ``sections`` is a list of (title, lines) tuples.
    """
    out = ["Analysis summary", "=" * 60, ""]
    for title, lines in sections:
        out.append(title)
        out.append("-" * len(title))
        out.extend(lines)
        out.append("")
    try:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("\n".join(out) + "\n")
        return True
    except OSError as exc:
        logger.error("Could not write analysis report: %s", exc)
        return False
