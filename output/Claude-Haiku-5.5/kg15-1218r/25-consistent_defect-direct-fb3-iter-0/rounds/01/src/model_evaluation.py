"""Model evaluation: prediction errors, parameter sensitivity and latent-period comparison."""

import logging

import numpy as np
import pandas as pd

from data_management import save_csv, write_text
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from project_config import DEFAULT_MODEL_CONFIG

logger = logging.getLogger(__name__)

PREDICTION_DT = 0.1
SENSITIVITY_FACTORS = (0.5, 0.8, 1.0, 1.2, 1.5)
SENSITIVITY_PARAMETERS = {"SIR": ["beta", "gamma"], "SEIR": ["beta", "sigma", "gamma", "r"]}


def compute_errors(observed, predicted):
    """Mean squared error and mean absolute error over the overlapping window."""
    observed = np.asarray(observed, dtype=float)
    predicted = np.asarray(predicted, dtype=float)
    n = min(observed.size, predicted.size)
    diff = predicted[:n] - observed[:n]
    return {
        "MSE": float(np.mean(diff ** 2)) if n else float("nan"),
        "MAE": float(np.mean(np.abs(diff))) if n else float("nan"),
        "n_points": int(n),
    }


def _build_model(name, config):
    """Instantiate the model class for ``name``."""
    if name == "SI":
        return SIModel(config)
    if name == "SIR":
        return SIRModel(config)
    if name == "SEIR":
        return SEIRModel(config)
    raise ValueError(f"Unknown model '{name}'")


def _run_metrics(name, config):
    """Run one simulation and summarise peak infection, final size and R0."""
    model = _build_model(name, config)
    result = model.run_simulation()
    infected = result["I"]
    N = model.N
    if name == "SEIR":
        r0 = result["R0_basic"]
    else:
        r0 = model.basic_reproduction_number
    final_size = (N - result["S"][-1]) / N
    return {
        "peak_I": float(infected.max()),
        "peak_day": int(np.argmax(infected)),
        "final_size_fraction": float(final_size),
        "total_infected": float(final_size * N),
        "R0": float(r0),
    }


def _elasticity(base_value, new_value, relative_change):
    """Relative output change per relative parameter change (0 when undefined)."""
    if relative_change == 0 or base_value == 0:
        return 0.0
    return ((new_value - base_value) / base_value) / relative_change


def sensitivity_analysis(csv_path, summary_path, base_configs=None):
    """One-at-a-time sensitivity analysis of SIR and SEIR parameters.

    Each parameter is scaled by the factors in ``SENSITIVITY_FACTORS``. The CSV
    file records peak infection, peak day, final size and R0 for each run, and
    the elasticities of peak infection and final size. Returns the DataFrame.
    """
    base_configs = base_configs or DEFAULT_MODEL_CONFIG
    rows = []
    for model_name, parameters in SENSITIVITY_PARAMETERS.items():
        base_config = dict(base_configs[model_name.lower()])
        base = _run_metrics(model_name, base_config)
        for parameter in parameters:
            base_value = float(base_config[parameter])
            for factor in SENSITIVITY_FACTORS:
                config = dict(base_config)
                config[parameter] = base_value * factor
                metrics = _run_metrics(model_name, config)
                relative = factor - 1.0
                rows.append({
                    "model": model_name,
                    "parameter": parameter,
                    "factor": factor,
                    "parameter_value": base_value * factor,
                    "peak_I": metrics["peak_I"],
                    "peak_day": metrics["peak_day"],
                    "final_size_fraction": metrics["final_size_fraction"],
                    "R0": metrics["R0"],
                    "elasticity_peak_I": _elasticity(base["peak_I"], metrics["peak_I"], relative),
                    "elasticity_final_size": _elasticity(
                        base["final_size_fraction"], metrics["final_size_fraction"], relative),
                })
    df = pd.DataFrame(rows)
    save_csv(df, csv_path)

    lines = ["Sensitivity analysis summary", "=" * 60,
             "Method: one-at-a-time scaling of each parameter by "
             f"{', '.join(str(f) for f in SENSITIVITY_FACTORS)}.",
             "Elasticity = (relative change of output) / (relative change of parameter).",
             ""]
    for model_name, parameters in SENSITIVITY_PARAMETERS.items():
        lines.append(f"Model: {model_name}")
        subset = df[df["model"] == model_name]
        ranking = []
        for parameter in parameters:
            part = subset[subset["parameter"] == parameter]
            mean_abs = float(part["elasticity_peak_I"].abs().mean())
            ranking.append((mean_abs, parameter))
            lines.append(f"  {parameter}: mean |elasticity| of peak infection = {mean_abs:.4f}, "
                         f"final size elasticity = "
                         f"{float(part['elasticity_final_size'].abs().mean()):.4f}")
        most = max(ranking)[1]
        lines.append(f"  Most influential parameter on peak infection: {most}")
        lines.append("")
    write_text(summary_path, "\n".join(lines))
    return df


def compare_models(observed_I, observed_R, N, initial, estimates, output_path=None):
    """Compare fitted SI, SIR and SEIR models on the observed infectious series.

    ``initial`` is a dict with keys E0, I0 and R0 (initial conditions from data).
    Returns a dictionary with per-model errors and the best model by MSE.
    """
    observed_I = np.asarray(observed_I, dtype=float)
    days = int(observed_I.size - 1)
    E0 = float(initial["E0"])
    I0 = float(initial["I0"])
    R0 = float(initial["R0"])
    predictions = {}

    if "SI" in estimates:
        beta = estimates["SI"]["parameters"]["beta"]["value"]
        model = SIModel({"N": N, "beta": beta, "r": 1.0, "S0": N - I0, "I0": I0,
                         "days": days, "dt": PREDICTION_DT})
        predictions["SI"] = model.run_simulation()["I"]
    if "SIR" in estimates:
        params = estimates["SIR"]["parameters"]
        model = SIRModel({"N": N, "beta": params["beta"]["value"],
                          "gamma": params["gamma"]["value"], "S0": N - I0 - R0,
                          "I0": I0, "R0": R0, "days": days, "dt": PREDICTION_DT})
        predictions["SIR"] = model.run_simulation()["I"]
    if "SEIR" in estimates:
        params = estimates["SEIR"]["parameters"]
        model = SEIRModel({"N": N, "beta": params["beta"]["value"],
                           "sigma": params["sigma"]["value"],
                           "gamma": params["gamma"]["value"], "r": 1.0,
                           "S0": N - E0 - I0 - R0, "E0": E0, "I0": I0, "R0": R0,
                           "days": days, "dt": PREDICTION_DT})
        predictions["SEIR"] = model.run_simulation()["I"]

    rows = []
    for name, prediction in predictions.items():
        errors = compute_errors(observed_I, prediction)
        rows.append({"model": name, **errors})
    best = min(rows, key=lambda row: row["MSE"]) if rows else None

    lines = ["Model comparison (in-sample fit to active infectious cases I)", "=" * 60,
             f"Observation window: {observed_I.size} days", ""]
    lines.append(f"{'Model':<8}{'MSE':>18}{'MAE':>18}{'Points':>10}")
    for row in rows:
        lines.append(f"{row['model']:<8}{row['MSE']:>18.4f}{row['MAE']:>18.4f}{row['n_points']:>10d}")
    lines.append("")
    if best:
        lines.append(f"Best model by MSE: {best['model']}")
    if output_path is not None:
        write_text(output_path, "\n".join(lines) + "\n")
    return {"rows": rows, "best": best, "predictions": predictions}


def latent_period_comparison(config=None, output_path=None, epsilons=(0.0, 0.5, 1.0)):
    """Compare SEIR runs with different infectiousness during the incubation period.

    ``epsilon`` = 0 is the model without incubation-period infectiousness (baseline);
    other values give exposed individuals a fraction epsilon of the infectiousness of
    infectious individuals. Returns the list of result rows.
    """
    base = dict(DEFAULT_MODEL_CONFIG["seir"])
    base.update(config or {})
    rows = []
    for epsilon in epsilons:
        run_config = dict(base, epsilon=float(epsilon))
        metrics = _run_metrics("SEIR", run_config)
        label = ("no incubation-period infectiousness" if epsilon == 0
                 else f"incubation infectiousness epsilon={epsilon}")
        rows.append({"scenario": label, "epsilon": float(epsilon), **metrics})
    baseline = rows[0]
    for row in rows:
        row["peak_change_pct"] = ((row["peak_I"] - baseline["peak_I"]) / baseline["peak_I"] * 100.0
                                  if baseline["peak_I"] else 0.0)
        row["total_change_pct"] = (
            (row["total_infected"] - baseline["total_infected"]) / baseline["total_infected"] * 100.0
            if baseline["total_infected"] else 0.0)

    lines = ["Latent (incubation) period infectiousness comparison", "=" * 60,
             f"Base SEIR parameters: beta={run_config['beta']}, sigma={run_config['sigma']}, "
             f"gamma={run_config['gamma']}, r={run_config['r']}, days={run_config['days']}", ""]
    for row in rows:
        lines.append(f"Scenario: {row['scenario']}")
        lines.append(f"  R0 (basic) = {row['R0']:.4f}")
        lines.append(f"  Peak infectious = {row['peak_I']:.2f} on day {row['peak_day']}")
        lines.append(f"  Total infected (final size) = {row['total_infected']:.2f}")
        lines.append(f"  Change vs baseline: peak {row['peak_change_pct']:+.2f}%, "
                     f"total {row['total_change_pct']:+.2f}%")
        lines.append("")
    if output_path is not None:
        write_text(output_path, "\n".join(lines))
    return rows
