"""Model prediction accuracy, parameter sensitivity and latent-period studies."""

import logging

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from utils import ensure_dirs, write_text

logger = logging.getLogger(__name__)


def mse(observed, predicted):
    """Mean squared error."""
    return float(np.mean((np.asarray(observed) - np.asarray(predicted)) ** 2))


def mae(observed, predicted):
    """Mean absolute error."""
    return float(np.mean(np.abs(np.asarray(observed) - np.asarray(predicted))))


def compare_models(compartments, estimates, population, out_path, backup_dir=None):
    """Compare fitted SI, SIR and SEIR predictions against observed compartments.

    Returns {model: {compartment: {"mse": x, "mae": y}}}.
    """
    days = len(compartments) - 1
    observed = {c: compartments[c].to_numpy(dtype=float) for c in ("S", "E", "I", "R")}
    I0 = max(observed["I"][0], 1.0)
    R0 = max(observed["R"][0], 0.0)
    E0 = max(observed["E"][0], 0.0)
    predictions = {}

    est = estimates.get("SI", {})
    if "beta" in est:
        pred = SIModel({
            "N": population, "beta": est["beta"], "r": 1.0,
            "S0": population - I0, "I0": I0, "days": days, "dt": 0.1,
        }).run_simulation()
        predictions["SI"] = {"I": pred["I"]}

    est = estimates.get("SIR", {})
    if "beta" in est:
        pred = SIRModel({
            "N": population, "beta": est["beta"], "gamma": est["gamma"],
            "S0": population - I0 - R0, "I0": I0, "R0": R0, "days": days, "dt": 0.1,
        }).run_simulation()
        predictions["SIR"] = {"I": pred["I"], "R": pred["R"]}

    est = estimates.get("SEIR", {})
    if "beta" in est:
        pred = SEIRModel({
            "N": population, "beta": est["beta"], "sigma": est["sigma"],
            "gamma": est["gamma"], "r": 1.0, "S0": population - E0 - I0 - R0,
            "E0": E0, "I0": I0, "R0": R0, "days": days, "dt": 0.1,
        }).run_simulation()
        predictions["SEIR"] = {"E": pred["E"], "I": pred["I"], "R": pred["R"]}

    metrics = {}
    for model_name, series in predictions.items():
        metrics[model_name] = {}
        for compartment, predicted in series.items():
            metrics[model_name][compartment] = {
                "mse": mse(observed[compartment], predicted),
                "mae": mae(observed[compartment], predicted),
            }

    lines = [
        "Model prediction accuracy comparison (Hubei COVID-19, daily compartments)",
        f"Population N = {population:g}; observation days = {len(compartments)}",
        "Note: the SEIR beta is fitted with r = 1, so beta is the effective coefficient.",
        "",
        f"{'Model':<8}{'Compartment':<13}{'MSE':>24}{'MAE':>22}",
    ]
    for model_name, series in metrics.items():
        for compartment, values in series.items():
            lines.append(f"{model_name:<8}{compartment:<13}{values['mse']:>24.4e}"
                         f"{values['mae']:>22.4f}")

    if "I" in next(iter(metrics.values()), {}):
        ranking = sorted(
            ((name, series["I"]["mae"]) for name, series in metrics.items() if "I" in series),
            key=lambda item: item[1])
        lines.append("")
        lines.append("Ranking by MAE on active cases (best first):")
        for rank, (name, value) in enumerate(ranking, start=1):
            lines.append(f"  {rank}. {name}: MAE = {value:.4f}")
        lines.append(f"Best model on active cases: {ranking[0][0]}")
    write_text(out_path, "\n".join(lines) + "\n", backup_dir)
    return metrics


def _curve_metrics(result):
    infected = result["I"]
    peak_index = int(np.argmax(infected))
    return {
        "peak_infected": float(infected[peak_index]),
        "peak_day": peak_index,
        "final_recovered": float(result["R"][-1]),
    }


def sensitivity_analysis(sir_cfg, seir_cfg, factors, csv_path, summary_path,
                         backup_dir=None):
    """One-at-a-time sensitivity of SIR and SEIR outputs to parameter scaling.

    Writes all runs to a CSV file and an elasticity summary to a text file.
    Returns {"Model.param": {"peak_infected": e, "final_recovered": e}} where
    e is the elasticity at the largest factor (relative output change divided
    by relative parameter change).
    """
    factors = sorted(set(float(f) for f in factors) | {1.0})
    specs = [
        ("SIR", SIRModel, sir_cfg, ["beta", "gamma"]),
        ("SEIR", SEIRModel, seir_cfg, ["beta", "sigma", "gamma", "r"]),
    ]
    rows = []
    for model_name, model_cls, base, params in specs:
        for param in params:
            for factor in factors:
                cfg = dict(base)
                cfg[param] = float(base[param]) * factor
                try:
                    model = model_cls(cfg)
                    result = model.run_simulation()
                except ValueError as exc:
                    logger.warning("Sensitivity run skipped (%s %s x%.2f): %s",
                                   model_name, param, factor, exc)
                    continue
                r0 = (result["R0_basic"] if "R0_basic" in result
                      else model.basic_reproduction_number)
                metrics = _curve_metrics(result)
                rows.append({
                    "model": model_name,
                    "parameter": param,
                    "factor": factor,
                    "parameter_value": cfg[param],
                    "R0": r0,
                    **metrics,
                })

    frame = pd.DataFrame(rows, columns=[
        "model", "parameter", "factor", "parameter_value", "R0",
        "peak_infected", "peak_day", "final_recovered"])
    ensure_dirs([_parent(csv_path)])
    frame.to_csv(csv_path, index=False)

    elasticities = {}
    lines = ["Sensitivity analysis summary (one-at-a-time parameter scaling)", "=" * 72,
             "Elasticity = (relative change of output) / (relative change of parameter)",
             f"evaluated at factor {max(factors):g}.", ""]
    for model_name, _, _, params in specs:
        for param in params:
            subset = frame[(frame["model"] == model_name) & (frame["parameter"] == param)]
            base_row = subset[subset["factor"] == 1.0]
            test_row = subset[subset["factor"] == max(factors)]
            if base_row.empty or test_row.empty:
                continue
            entry = {}
            for output in ("peak_infected", "final_recovered"):
                base_value = float(base_row[output].iloc[0])
                test_value = float(test_row[output].iloc[0])
                delta_param = max(factors) - 1.0
                if base_value == 0.0 or delta_param == 0.0:
                    entry[output] = float("nan")
                else:
                    entry[output] = ((test_value - base_value) / base_value) / delta_param
            elasticities[f"{model_name}.{param}"] = entry
            lines.append(
                f"{model_name}.{param}: peak_infected elasticity = "
                f"{entry['peak_infected']:.4f}, final_recovered elasticity = "
                f"{entry['final_recovered']:.4f}")

    ranked = sorted(elasticities.items(),
                    key=lambda item: abs(item[1]["peak_infected"])
                    if np.isfinite(item[1]["peak_infected"]) else -1.0, reverse=True)
    lines.append("")
    lines.append("Parameters ranked by influence on peak infections:")
    for rank, (name, entry) in enumerate(ranked, start=1):
        lines.append(f"  {rank}. {name} (|elasticity| = {abs(entry['peak_infected']):.4f})")
    write_text(summary_path, "\n".join(lines) + "\n", backup_dir)
    return elasticities


def latent_period_comparison(seir_cfg, latent_infectiousness, out_path, backup_dir=None):
    """Compare SEIR outcomes without and with infectiousness in the latent period.

    Returns a dict with 'baseline' and 'with_latent' metric dictionaries.
    """
    baseline_cfg = dict(seir_cfg, latent_infectiousness=0.0)
    latent_cfg = dict(seir_cfg, latent_infectiousness=float(latent_infectiousness))
    results = {}
    for label, cfg in (("baseline", baseline_cfg), ("with_latent", latent_cfg)):
        model = SEIRModel(cfg)
        result = model.run_simulation()
        metrics = _curve_metrics(result)
        metrics["R0"] = result["R0_basic"]
        metrics["total_infected"] = float(model.N - result["S"][-1])
        metrics["latent_infectiousness"] = cfg["latent_infectiousness"]
        results[label] = metrics

    lines = [
        "Latent-period infectiousness comparison (SEIR model)",
        "=" * 72,
        "baseline: exposed individuals are not infectious (latent_infectiousness = 0)",
        f"with_latent: exposed individuals transmit with relative infectiousness "
        f"{float(latent_infectiousness):g}",
        "",
        f"{'Scenario':<14}{'R0':>10}{'peak I':>14}{'peak day':>11}"
        f"{'final R':>14}{'total infected':>18}",
    ]
    for label in ("baseline", "with_latent"):
        m = results[label]
        lines.append(f"{label:<14}{m['R0']:>10.4f}{m['peak_infected']:>14.1f}"
                     f"{m['peak_day']:>11d}{m['final_recovered']:>14.1f}"
                     f"{m['total_infected']:>18.1f}")
    delta_peak = results["with_latent"]["peak_infected"] - results["baseline"]["peak_infected"]
    delta_total = results["with_latent"]["total_infected"] - results["baseline"]["total_infected"]
    lines.append("")
    lines.append(f"Change in peak infections: {delta_peak:+.1f}")
    lines.append(f"Change in total infections: {delta_total:+.1f}")
    lines.append("Latent-period transmission raises R0 and enlarges the epidemic.")
    write_text(out_path, "\n".join(lines) + "\n", backup_dir)
    return results


def _parent(path):
    import os
    return os.path.dirname(path) or "."
