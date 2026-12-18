"""Model evaluation: prediction errors, sensitivity and latent-period studies."""

import logging
import math

import numpy as np

from config import HOLDOUT_RATIO, SEIR_DEFAULTS, SIR_DEFAULTS
from io_utils import write_csv, write_text
from models.common import peak_summary
from models.seir_model import SEIRModel
from models.sir_model import SIRModel
from parameter_estimation import estimate_all, simulate_model

logger = logging.getLogger(__name__)

SENSITIVITY_FACTORS = (0.8, 0.9, 1.1, 1.2)
SENSITIVE_MODELS = (
    ("SEIR", SEIRModel, SEIR_DEFAULTS, ("beta", "sigma", "gamma", "r")),
    ("SIR", SIRModel, SIR_DEFAULTS, ("beta", "gamma")),
)


def mse(observed, predicted):
    """Mean squared error between two equal-length series."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError("observed and predicted series differ in length")
    return float(np.mean((obs - pred) ** 2))


def mae(observed, predicted):
    """Mean absolute error between two equal-length series."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError("observed and predicted series differ in length")
    return float(np.mean(np.abs(obs - pred)))


def _fmt(value):
    """Format a metric, using n/a for missing values."""
    if value is None or not math.isfinite(value):
        return "n/a"
    return f"{value:.6g}"


def compare_models(arrays, population, output_path,
                   holdout_ratio=HOLDOUT_RATIO):
    """Compare SI, SIR and SEIR by hold-out forecast error.

    Models are fitted on the first ``holdout_ratio`` of the series and then
    simulated forward from the state at the split point; MSE and MAE are
    computed on the remaining days for the active infections (I) and, where
    the model has it, the removed compartment (R).
    Returns a dict with ``rows``, ``best`` and ``lines``.
    """
    n_days = arrays["I"].size
    split = int(round(n_days * holdout_ratio))
    split = min(max(split, 10), n_days - 2)
    train = {key: value[:split] for key, value in arrays.items()}
    test = {key: value[split:] for key, value in arrays.items()}
    fits = estimate_all(train, population)

    initial = {"E": test["E"][0], "I": test["I"][0], "R": test["R"][0]}
    days = test["I"].size - 1
    rows = []
    for name in ("SI", "SIR", "SEIR"):
        fit = fits.get(name)
        row = {"model": name, "mse_I": None, "mae_I": None,
               "mse_R": None, "mae_R": None}
        if fit is None:
            rows.append(row)
            continue
        try:
            pred = simulate_model(name, fit["parameters"], population,
                                  initial, days)
        except ValueError as exc:
            logger.error("Forecast for %s failed: %s", name, exc)
            rows.append(row)
            continue
        row["mse_I"] = mse(test["I"], pred["I"])
        row["mae_I"] = mae(test["I"], pred["I"])
        if "R" in pred:
            row["mse_R"] = mse(test["R"], pred["R"])
            row["mae_R"] = mae(test["R"], pred["R"])
        rows.append(row)

    scored = [row for row in rows if row["mse_I"] is not None]
    best = min(scored, key=lambda row: row["mse_I"])["model"] if scored else None

    lines = [
        "Model prediction accuracy (hold-out forecast)",
        f"Training days: {split}, test days: {n_days - split}",
        f"{'model':<8}{'MSE(I)':>16}{'MAE(I)':>14}{'MSE(R)':>16}{'MAE(R)':>14}",
    ]
    for row in rows:
        lines.append(f"{row['model']:<8}{_fmt(row['mse_I']):>16}"
                     f"{_fmt(row['mae_I']):>14}{_fmt(row['mse_R']):>16}"
                     f"{_fmt(row['mae_R']):>14}")
    lines.append(f"Best model by MSE(I): {best}")
    write_text(output_path, lines)
    return {"rows": rows, "best": best, "lines": lines}


def _scenario_metrics(model_cls, config):
    """Run one scenario and return peak, final size and R0."""
    model = model_cls(config)
    out = model.run_simulation()
    peak, peak_day = peak_summary(out["I"])
    return {
        "peak_infected": peak,
        "peak_day": float(peak_day),
        "final_size": float(model.N - out["S"][-1]),
        "R0": float(model.basic_reproduction_number()),
    }


def _elasticity(base_value, low_value, high_value, relative_span):
    """Central-difference elasticity of an output with respect to a parameter.

    ``relative_span`` is (p_high - p_low) / p_base.
    """
    if base_value == 0 or relative_span == 0:
        return float("nan")
    return ((high_value - low_value) / base_value) / relative_span


def run_sensitivity_analysis(csv_path, summary_path):
    """Vary each parameter by the factors in SENSITIVITY_FACTORS.

    Writes all scenarios to ``csv_path`` and the normalised sensitivity
    indices (elasticities) to ``summary_path``.  Returns the summary lines.
    """
    header = ["model", "parameter", "base_value", "factor", "value",
              "peak_infected", "peak_day", "final_size", "basic_R0"]
    rows = []
    indices = []
    low, high = min(SENSITIVITY_FACTORS), max(SENSITIVITY_FACTORS)
    for name, model_cls, defaults, params in SENSITIVE_MODELS:
        base = _scenario_metrics(model_cls, dict(defaults))
        for pname in params:
            base_value = float(defaults[pname])
            scenario = {}
            for factor in SENSITIVITY_FACTORS:
                cfg = dict(defaults)
                cfg[pname] = base_value * factor
                try:
                    metrics = _scenario_metrics(model_cls, cfg)
                except ValueError as exc:
                    logger.warning("Scenario %s %s x%.2f rejected: %s",
                                   name, pname, factor, exc)
                    continue
                scenario[factor] = metrics
                rows.append([name, pname, base_value, factor, cfg[pname],
                             metrics["peak_infected"], metrics["peak_day"],
                             metrics["final_size"], metrics["R0"]])
            lo, hi = scenario.get(low), scenario.get(high)
            if lo is None or hi is None:
                indices.append((name, pname, "n/a", "n/a", "insufficient data"))
                continue
            span = (high - low)
            peak_index = _elasticity(base["peak_infected"],
                                     lo["peak_infected"],
                                     hi["peak_infected"], span)
            size_index = _elasticity(base["final_size"], lo["final_size"],
                                     hi["final_size"], span)
            indices.append((name, pname, peak_index, size_index, ""))

    write_csv(csv_path, header, rows)

    lines = ["Sensitivity analysis summary",
             f"Factors applied to base values: {SENSITIVITY_FACTORS}",
             "Elasticity = (relative change of output) / (relative change of "
             "parameter), central difference between factors "
             f"{low} and {high}.",
             ""]
    ranked = sorted(indices, key=lambda item: -abs(item[2])
                    if isinstance(item[2], float) and math.isfinite(item[2])
                    else 0.0)
    lines.append(f"{'model':<6}{'parameter':<10}{'E(peak I)':>14}"
                 f"{'E(final size)':>16}  note")
    for name, pname, peak_index, size_index, note in ranked:
        lines.append(f"{name:<6}{pname:<10}{_fmt(peak_index):>14}"
                     f"{_fmt(size_index):>16}  {note}")
    if ranked and isinstance(ranked[0][2], float):
        lines.append("")
        lines.append(f"Most influential parameter on peak infections: "
                     f"{ranked[0][0]} {ranked[0][1]}")
    write_text(summary_path, lines)
    return lines


def compare_latent_infectiousness(output_path, kappas=(0.0, 0.5, 1.0)):
    """Compare SEIR outcomes when exposed individuals are infectious.

    ``kappa`` is the relative infectiousness of exposed individuals.  kappa=0
    is the standard SEIR model.  Returns the report lines.
    """
    rows = []
    for kappa in kappas:
        cfg = dict(SEIR_DEFAULTS)
        cfg["latent_infectiousness"] = kappa
        model = SEIRModel(cfg)
        out = model.run_simulation()
        peak, peak_day = peak_summary(out["I"])
        rows.append({"kappa": kappa, "peak_I": peak, "peak_day": peak_day,
                     "final_size": float(model.N - out["S"][-1]),
                     "R0": out["R0_basic"]})
    baseline = rows[0]
    lines = ["Latent-period infectiousness comparison (SEIR)",
             "kappa = relative infectiousness of exposed individuals",
             "",
             f"{'kappa':>6}{'peak I':>12}{'peak day':>10}{'final size':>14}"
             f"{'R0':>8}{'peak change %':>16}{'final change %':>16}"]
    for row in rows:
        peak_change = _pct_change(baseline["peak_I"], row["peak_I"])
        final_change = _pct_change(baseline["final_size"], row["final_size"])
        lines.append(f"{row['kappa']:>6.2f}{row['peak_I']:>12.1f}"
                     f"{row['peak_day']:>10d}{row['final_size']:>14.1f}"
                     f"{row['R0']:>8.3f}{peak_change:>16.2f}"
                     f"{final_change:>16.2f}")
    write_text(output_path, lines)
    return lines


def _pct_change(base, value):
    """Percentage change relative to ``base`` (nan if base is zero)."""
    if base == 0:
        return float("nan")
    return 100.0 * (value - base) / base
