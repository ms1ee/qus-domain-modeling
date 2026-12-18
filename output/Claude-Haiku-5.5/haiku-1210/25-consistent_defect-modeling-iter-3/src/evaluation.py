"""Model evaluation: prediction accuracy, sensitivity analysis, latent-period
comparison, and isolation effect analysis for the deterministic and spatial models.
"""

import math

import numpy as np
import pandas as pd

from data_management import save_csv, write_text
from models import isolation_seir_model, seir_model, sir_model, si_model
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.sir_model import SIRModel
from models.si_model import SIModel
from models.spatial_brownian_model import SpatialBrownianModel


def mean_squared_error(observed, predicted):
    """Mean squared error over the overlapping length of the two series."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    n = min(len(obs), len(pred))
    return float(np.mean((obs[:n] - pred[:n]) ** 2))


def mean_absolute_error(observed, predicted):
    """Mean absolute error over the overlapping length of the two series."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    n = min(len(obs), len(pred))
    return float(np.mean(np.abs(obs[:n] - pred[:n])))


def compare_models(observed_cumulative, estimates):
    """Compute MSE and MAE of each fitted model against cumulative confirmed cases."""
    rows = []
    for name, fit in estimates.items():
        predicted = fit["predicted_confirmed"]
        mse = mean_squared_error(observed_cumulative, predicted)
        mae = mean_absolute_error(observed_cumulative, predicted)
        rows.append({
            "modelName": name,
            "mse": mse,
            "mae": mae,
            "rmse": math.sqrt(mse),
        })
    return rows


def write_model_comparison(rows, path):
    """Write the model comparison table and the best model by MSE."""
    lines = ["Model prediction accuracy (against cumulative confirmed cases)", ""]
    lines.append(f"{'model':<8}{'MSE':>18}{'MAE':>18}{'RMSE':>18}")
    for row in rows:
        lines.append(
            f"{row['modelName']:<8}{row['mse']:>18.4f}{row['mae']:>18.4f}{row['rmse']:>18.4f}"
        )
    if rows:
        best = min(rows, key=lambda r: r["mse"])
        lines.append("")
        lines.append(f"Best model by MSE: {best['modelName']}")
    return write_text(lines, path)


def _epidemic_metrics(model_cls, cfg):
    """Return (peak infectious, peak day, final infected) for a model configuration."""
    model = model_cls(cfg)
    result = model.run_simulation()
    infectious = np.asarray(result["I"], dtype=float)
    peak_day = int(np.argmax(infectious))
    final_infected = float(model.N - result["S"][-1])
    return float(infectious[peak_day]), peak_day, final_infected


def _sensitivity_cases():
    """Models and parameters included in the sensitivity analysis."""
    return {
        "SI": (SIModel, si_model.DEFAULT_CONFIG, ["beta", "r"]),
        "SIR": (SIRModel, sir_model.DEFAULT_CONFIG, ["beta", "gamma"]),
        "SEIR": (SEIRModel, seir_model.DEFAULT_CONFIG, ["beta", "sigma", "gamma", "r"]),
    }


def _pct_change(new, base):
    """Percentage change of new relative to base (NaN when base is 0)."""
    if base == 0:
        return float("nan")
    return (new - base) / base * 100.0


def run_sensitivity_analysis(csv_path, summary_path,
                             perturbations=(-0.2, -0.1, 0.1, 0.2)):
    """One-at-a-time sensitivity analysis of peak infectious and final infected.

    Writes one CSV row per model, parameter and perturbation, plus a summary
    text file with normalised sensitivity indices (central difference at +/-10%).
    """
    rows = []
    summary = ["Sensitivity analysis summary", ""]
    for model_name, (model_cls, defaults, params) in _sensitivity_cases().items():
        base_peak, base_day, base_final = _epidemic_metrics(model_cls, defaults)
        summary.append(
            f"{model_name}: base peak infectious={base_peak:.2f} (day {base_day}), "
            f"final infected={base_final:.2f}"
        )
        for param in params:
            base_value = float(defaults[param])
            if base_value == 0:
                summary.append(f"  {param}: base value is 0, skipped")
                continue
            for pct in perturbations:
                cfg = dict(defaults)
                cfg[param] = base_value * (1.0 + pct)
                try:
                    peak, day, final = _epidemic_metrics(model_cls, cfg)
                except ValueError as exc:
                    summary.append(f"  {param} {pct:+.0%}: skipped ({exc})")
                    continue
                rows.append({
                    "model": model_name,
                    "parameter": param,
                    "base_value": base_value,
                    "perturbation_percent": pct * 100.0,
                    "perturbed_value": cfg[param],
                    "peak_infectious": peak,
                    "peak_day": day,
                    "final_infected": final,
                    "peak_change_pct": _pct_change(peak, base_peak),
                    "final_change_pct": _pct_change(final, base_final),
                })
            up = _epidemic_metrics(model_cls, {**defaults, param: base_value * 1.1})
            down = _epidemic_metrics(model_cls, {**defaults, param: base_value * 0.9})
            if base_peak > 0:
                index = (up[0] - down[0]) / (base_peak * 0.2)
            else:
                index = float("nan")
            summary.append(f"  {param}: normalised sensitivity index (peak) = {index:.4f}")
    frame = pd.DataFrame(rows, columns=[
        "model", "parameter", "base_value", "perturbation_percent", "perturbed_value",
        "peak_infectious", "peak_day", "final_infected", "peak_change_pct", "final_change_pct",
    ])
    save_csv(frame, csv_path)
    write_text(summary, summary_path)
    return {"lines": summary, "rows": rows}


def run_latent_period_comparison(settings, path):
    """Compare SEIR models without and with infectiousness during incubation."""
    base = dict(seir_model.DEFAULT_CONFIG)
    base.update(settings.get("seir", {}))
    lines = ["Latent period comparison (SEIR)", ""]
    header = (f"{'scenario':<34}{'infectious_in_incubation':>26}{'peak_I':>12}"
              f"{'peak_day':>10}{'final_size':>12}{'R0_basic':>10}")
    lines.append(header)
    rows = []
    for label, eps in (("no infectiousness in incubation", 0.0),
                       ("half infectiousness in incubation", 0.5),
                       ("full infectiousness in incubation", 1.0)):
        cfg = dict(base, exposed_infectiousness=eps)
        model = SEIRModel(cfg)
        result = model.run_simulation()
        infectious = result["I"]
        peak_day = int(np.argmax(infectious))
        final_size = float(model.N - result["S"][-1])
        row = {
            "scenario": label,
            "infectious_during_incubation": eps > 0,
            "exposed_infectiousness": eps,
            "peak_infectious": float(infectious[peak_day]),
            "peak_day": peak_day,
            "final_size": final_size,
            "R0_basic": float(result["R0_basic"]),
        }
        rows.append(row)
        lines.append(
            f"{label:<34}{str(row['infectious_during_incubation']):>26}"
            f"{row['peak_infectious']:>12.2f}{peak_day:>10d}{final_size:>12.2f}"
            f"{row['R0_basic']:>10.3f}"
        )
    if len(rows) >= 2:
        lines.append("")
        lines.append(
            "Peak change with incubation infectiousness: "
            f"{_pct_change(rows[-1]['peak_infectious'], rows[0]['peak_infectious']):+.2f}%"
        )
    write_text(lines, path)
    return {"lines": lines, "rows": rows}


def run_isolation_seir_comparison(settings):
    """Run the isolation SEIR model with and without isolation measures.

    The baseline switches off q, lambda_val, alpha, deltaI and deltaH and uses
    the standard recovery rate 0.1 for infectious individuals.
    """
    base = dict(isolation_seir_model.DEFAULT_CONFIG)
    base.update(settings.get("isolation_seir", {}))
    isolated = IsolationSEIRModel(base).solve_ode()
    baseline_cfg = dict(base, q=0.0, lambda_val=0.0, alpha=0.0, deltaI=0.0,
                        deltaH=0.0, gammaI=0.1)
    baseline = IsolationSEIRModel(baseline_cfg).solve_ode()
    lines = ["Isolation SEIR comparison", ""]
    for label, res in (("without isolation", baseline), ("with isolation", isolated)):
        peak = float(np.max(res["I"]))
        peak_day = int(np.argmax(res["I"]))
        total = res["E"] + res["Eq"] + res["I"] + res["H"] + res["R"]
        lines.append(
            f"{label}: peak infectious={peak:.2f} at day {peak_day}, "
            f"final cumulative infected={float(total[-1]):.2f}"
        )
    if float(np.max(baseline["I"])) > 0:
        reduction = 1.0 - float(np.max(isolated["I"])) / float(np.max(baseline["I"]))
        lines.append(f"Peak reduction due to isolation: {reduction:.2%}")
    return {"baseline": baseline, "isolated": isolated, "lines": lines}


def run_spatial_isolation_comparison(settings, frame_callback=None):
    """Run the spatial model with the configured isolation and without isolation.

    ``frame_callback(day, individuals)`` is called for day 0 before the run and
    for each recorded day during the isolated run.
    """
    model = SpatialBrownianModel(settings.get("spatial", {}))
    if frame_callback is not None:
        frame_callback(0, model.individuals)
    with_isolation = model.run_simulation(frame_callback=frame_callback)
    no_cfg = dict(settings.get("spatial", {}))
    no_cfg["v1"] = 0.0
    no_cfg["v2"] = 0.0
    without_isolation = SpatialBrownianModel(no_cfg).run_simulation()
    total = model.num_individuals
    lines = ["Spatial Brownian model: isolation inhibition analysis", ""]
    for label, res in (("with isolation", with_isolation),
                       ("without isolation", without_isolation)):
        peak = float(np.max(res["I"]))
        peak_day = int(np.argmax(res["I"]))
        final = float(total - res["S"][-1])
        lines.append(
            f"{label}: peak infectious={peak:.1f} at day {peak_day}, "
            f"cumulative infected={final:.1f} of {total}"
        )
    peak_without = float(np.max(without_isolation["I"]))
    if peak_without > 0:
        reduction = 1.0 - float(np.max(with_isolation["I"])) / peak_without
        lines.append(f"Peak infectious reduction due to isolation: {reduction:.2%}")
    return {
        "with_isolation": with_isolation,
        "without_isolation": without_isolation,
        "lines": lines,
    }
