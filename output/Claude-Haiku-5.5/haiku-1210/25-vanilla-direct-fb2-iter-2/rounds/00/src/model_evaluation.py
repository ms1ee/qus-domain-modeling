"""Model evaluation: prediction errors, sensitivity analysis, latent-period comparison
and report/consistency helpers."""
import logging
import os

import numpy as np
import pandas as pd

from config import SEIR_DEFAULTS, SIR_DEFAULTS
from models.common import merge_config
from models.seir_model import SEIRModel
from models.sir_model import SIRModel

logger = logging.getLogger(__name__)


def write_lines(path, lines):
    """Write a list of text lines to a file, creating directories as needed."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return path


# ---------------------------------------------------------------------------
# Prediction error metrics
# ---------------------------------------------------------------------------
def _align(observed, predicted):
    obs = np.asarray(observed, dtype=float).ravel()
    pred = np.asarray(predicted, dtype=float).ravel()
    if obs.shape != pred.shape:
        raise ValueError(f"observed and predicted lengths differ: {obs.size} vs {pred.size}")
    if obs.size == 0:
        raise ValueError("cannot compute errors on empty arrays")
    if not (np.all(np.isfinite(obs)) and np.all(np.isfinite(pred))):
        raise ValueError("observed or predicted values contain non-finite numbers")
    return obs, pred


def mean_squared_error(observed, predicted):
    """Mean squared error."""
    obs, pred = _align(observed, predicted)
    return float(np.mean((obs - pred) ** 2))


def mean_absolute_error(observed, predicted):
    """Mean absolute error."""
    obs, pred = _align(observed, predicted)
    return float(np.mean(np.abs(obs - pred)))


def evaluate_predictions(observed, predictions):
    """Compute MSE, RMSE and MAE for each named prediction series.

    predictions: dict {name: array}. Returns dict {name: {"MSE", "RMSE", "MAE"}}.
    """
    scores = {}
    for name, pred in predictions.items():
        mse = mean_squared_error(observed, pred)
        scores[name] = {"MSE": mse, "RMSE": float(np.sqrt(mse)),
                        "MAE": mean_absolute_error(observed, pred)}
    return scores


def persistence_forecast(observed):
    """One-day-ahead naive forecast: previous day's value (day 0 repeats itself)."""
    obs = np.asarray(observed, dtype=float).ravel()
    return np.concatenate([[obs[0]], obs[:-1]])


def write_model_comparison(path, scores, observed_name="active infectious (I)"):
    """Write prediction error table and the best model by MSE."""
    best = min(scores, key=lambda name: scores[name]["MSE"])
    lines = [
        "Model prediction comparison",
        "=" * 60,
        f"Observed series: {observed_name}",
        "",
        f"{'Model':<22}{'MSE':>16}{'RMSE':>16}{'MAE':>16}",
    ]
    for name, sc in scores.items():
        lines.append(f"{name:<22}{sc['MSE']:>16.4f}{sc['RMSE']:>16.4f}{sc['MAE']:>16.4f}")
    lines += [
        "",
        f"Most accurate model (lowest MSE): {best}",
    ]
    write_lines(path, lines)
    return best


# ---------------------------------------------------------------------------
# Result consistency checks
# ---------------------------------------------------------------------------
def check_conservation(result, N, keys, tol=1e-3):
    """Check that the sum of the given compartments stays at N and values are non-negative.

    Returns (ok, max_relative_deviation).
    """
    total = np.sum([np.asarray(result[k], dtype=float) for k in keys], axis=0)
    max_dev = float(np.max(np.abs(total - N)) / N)
    non_negative = all(np.all(np.asarray(result[k]) >= -1e-9) for k in keys)
    ok = max_dev <= tol and non_negative
    if not ok:
        logger.warning("Consistency check failed for %s: max relative deviation %.2e",
                       keys, max_dev)
    return ok, max_dev


# ---------------------------------------------------------------------------
# Sensitivity analysis
# ---------------------------------------------------------------------------
def _sir_outputs(config):
    model = SIRModel(config)
    res = model.run_simulation()
    I, R = res["I"], res["R"]
    return {"peak_infected": float(I.max()), "peak_day": int(np.argmax(I)),
            "final_size_fraction": float(R[-1] / model.N),
            "R0": float(model.basic_reproduction_number)}


def _seir_outputs(config):
    model = SEIRModel(config)
    res = model.run_simulation()
    I, R = res["I"], res["R"]
    return {"peak_infected": float(I.max()), "peak_day": int(np.argmax(I)),
            "final_size_fraction": float(R[-1] / model.N),
            "R0": float(res["R0_basic"])}


SENSITIVITY_SPECS = {
    "SIR": {"defaults": SIR_DEFAULTS, "params": ("beta", "gamma"), "runner": _sir_outputs},
    "SEIR": {"defaults": SEIR_DEFAULTS, "params": ("beta", "sigma", "gamma", "r"),
             "runner": _seir_outputs},
}


def run_sensitivity_analysis(variations=(-0.2, -0.1, 0.0, 0.1, 0.2)):
    """Vary each parameter by the given relative changes and record model outputs.

    Returns a DataFrame with columns model, parameter, change_pct, parameter_value,
    peak_infected, peak_day, final_size_fraction, R0.
    """
    rows = []
    for model_name, spec in SENSITIVITY_SPECS.items():
        for param in spec["params"]:
            base_value = spec["defaults"][param]
            for change in variations:
                cfg = merge_config(spec["defaults"], None)
                cfg[param] = base_value * (1.0 + change)
                try:
                    out = spec["runner"](cfg)
                except ValueError as exc:
                    logger.warning("Sensitivity case skipped (%s %s %+.0f%%): %s",
                                   model_name, param, change * 100, exc)
                    continue
                rows.append({"model": model_name, "parameter": param,
                             "change_pct": change * 100.0,
                             "parameter_value": cfg[param], **out})
    return pd.DataFrame(rows)


def write_sensitivity_summary(df, path):
    """Summarise sensitivity as the elasticity of peak infections (+/-10% central difference)."""
    lines = [
        "Sensitivity analysis summary",
        "=" * 60,
        "Elasticity = relative change of peak infections per relative change of parameter",
        "(central difference between -10% and +10%).",
        "",
    ]
    if df.empty:
        lines.append("No valid sensitivity cases were computed.")
    else:
        for model_name, group in df.groupby("model", sort=False):
            lines.append(f"{model_name} model")
            for param, sub in group.groupby("parameter", sort=False):
                base = sub[np.abs(sub["change_pct"]) < 1e-9]["peak_infected"]
                up = sub[np.abs(sub["change_pct"] - 10.0) < 1e-9]["peak_infected"]
                down = sub[np.abs(sub["change_pct"] + 10.0) < 1e-9]["peak_infected"]
                if len(base) and len(up) and len(down) and base.iloc[0] > 0:
                    elasticity = (up.iloc[0] - down.iloc[0]) / base.iloc[0] / 0.2
                    lines.append(f"  {param:<8} elasticity of peak infections = {elasticity:+.4f}")
                else:
                    lines.append(f"  {param:<8} elasticity unavailable")
            lines.append("")
        numeric = df[df["change_pct"].abs() < 1e-9]
        lines.append(f"Baseline runs recorded: {len(numeric)}")
    write_lines(path, lines)
    return path


# ---------------------------------------------------------------------------
# Latent-period infectiousness comparison
# ---------------------------------------------------------------------------
def compare_latent_infectiousness(seir_config=None, latent_infectivity=0.5):
    """Compare SEIR without (factor 0) and with (factor latent_infectivity) infectiousness
    during the incubation period. Returns a dict with metrics for both scenarios."""
    base = merge_config(SEIR_DEFAULTS, seir_config)
    results = {}
    for label, factor in (("without_latent_infectivity", 0.0),
                          ("with_latent_infectivity", float(latent_infectivity))):
        model = SEIRModel(dict(base, latent_infectivity=factor))
        res = model.run_simulation()
        I = res["I"]
        results[label] = {
            "latent_infectivity": factor,
            "peak_infected": float(I.max()),
            "peak_day": int(np.argmax(I)),
            "final_size": float(model.N - res["S"][-1]),
            "final_size_fraction": float((model.N - res["S"][-1]) / model.N),
            "R0_basic": float(res["R0_basic"]),
        }
    return results


def write_latent_comparison(path, comparison):
    """Write the latent-period comparison file."""
    lines = ["Latent-period infectiousness comparison", "=" * 60]
    for label, data in comparison.items():
        lines += [
            f"{label}:",
            f"  latent infectivity factor : {data['latent_infectivity']:.3f}",
            f"  peak infectious count     : {data['peak_infected']:.2f} (day {data['peak_day']})",
            f"  total infected            : {data['final_size']:.2f} "
            f"({data['final_size_fraction'] * 100:.2f}% of population)",
            f"  basic reproduction number : {data['R0_basic']:.4f}",
            "",
        ]
    w = comparison["with_latent_infectivity"]
    wo = comparison["without_latent_infectivity"]
    lines.append(
        f"Including incubation-period infectiousness changes the peak by "
        f"{w['peak_infected'] - wo['peak_infected']:+.2f} individuals and the total "
        f"infected count by {w['final_size'] - wo['final_size']:+.2f}.")
    write_lines(path, lines)
    return path


# ---------------------------------------------------------------------------
# Analysis report
# ---------------------------------------------------------------------------
def write_analysis_summary(path, sections):
    """Write the analysis summary. sections: list of (title, list_of_lines)."""
    lines = ["Analysis summary", "=" * 60, ""]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(body if body else ["(no data)"])
        lines.append("")
    write_lines(path, lines)
    return path
