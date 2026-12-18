"""Model prediction accuracy, sensitivity and latent-period comparisons."""
from pathlib import Path

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel
from parameter_estimation import simulate_model

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma")
SENSITIVITY_FACTORS = (0.8, 0.9, 1.0, 1.1, 1.2)


def mse(observed, predicted):
    """Mean squared error."""
    observed = np.asarray(observed, dtype=float)
    predicted = np.asarray(predicted, dtype=float)
    return float(np.mean((observed - predicted) ** 2))


def mae(observed, predicted):
    """Mean absolute error."""
    observed = np.asarray(observed, dtype=float)
    predicted = np.asarray(predicted, dtype=float)
    return float(np.mean(np.abs(observed - predicted)))


def compare_models(data, fits, N, dt):
    """Compute MSE and MAE of each fitted model against the observed data.

    Returns a list of rows: {"model", "compartment", "MSE", "MAE"}.
    """
    rows = []
    for name, fit in fits.items():
        if fit is None:
            continue
        sim = simulate_model(name, fit["parameters"], data, N, dt)
        for key in ("I", "R"):
            if key in sim and key in data:
                rows.append({
                    "model": name,
                    "compartment": key,
                    "MSE": mse(data[key], sim[key]),
                    "MAE": mae(data[key], sim[key]),
                })
    return rows


def write_model_comparison(rows, path):
    """Write the model comparison table and the best model for I."""
    lines = ["Model prediction error comparison (in-sample, fitted parameters)",
             f"{'model':<8}{'compartment':<13}{'MSE':>18}{'MAE':>16}"]
    for row in rows:
        lines.append(f"{row['model']:<8}{row['compartment']:<13}"
                     f"{row['MSE']:>18.4f}{row['MAE']:>16.4f}")
    i_rows = [r for r in rows if r["compartment"] == "I"]
    if i_rows:
        best = min(i_rows, key=lambda r: r["MSE"])
        lines.append("")
        lines.append(f"Best model for infectious cases (lowest MSE): "
                     f"{best['model']}")
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target


def epidemic_metrics(sim, N):
    """Peak infected, peak day, final size and attack rate of a run."""
    infected = np.asarray(sim["I"], dtype=float)
    peak_index = int(np.argmax(infected))
    time_axis = sim.get("time", np.arange(infected.size))
    return {
        "peak_infected": float(infected[peak_index]),
        "peak_day": float(time_axis[peak_index]),
        "final_size": float(sim["R"][-1] / N),
        "attack_rate": float((N - sim["S"][-1]) / N),
    }


def _index_of(values, target):
    """Index of the value closest to target."""
    return int(np.argmin([abs(v - target) for v in values]))


def sensitivity_analysis(base_config, csv_path, summary_path,
                         parameters=SENSITIVITY_PARAMETERS,
                         factors=SENSITIVITY_FACTORS):
    """One-at-a-time sensitivity of the SEIR model to beta, sigma and gamma.

    Writes a CSV with metrics per parameter factor and a text summary with
    elasticities (relative output change per relative parameter change, from
    the +/-10% central difference). Returns a dict with elasticities and the
    most sensitive parameter for the final size.
    """
    N = float(base_config["N"])
    records = []
    elasticity = {}
    i_lo = _index_of(factors, 0.9)
    i_hi = _index_of(factors, 1.1)
    i_base = _index_of(factors, 1.0)
    for name in parameters:
        outputs = {"peak_infected": [], "final_size": []}
        for factor in factors:
            cfg = dict(base_config)
            cfg[name] = float(base_config[name]) * factor
            sim = SEIRModel(cfg).run_simulation()
            metrics = epidemic_metrics(sim, N)
            records.append({"parameter": name, "factor": factor,
                            "value": cfg[name], **metrics})
            for metric in outputs:
                outputs[metric].append(metrics[metric])
        elasticity[name] = {}
        for metric, values in outputs.items():
            base_value = values[i_base]
            if base_value == 0:
                elasticity[name][metric] = float("nan")
            else:
                delta = (values[i_hi] - values[i_lo]) / base_value
                elasticity[name][metric] = delta / (1.1 - 0.9)

    csv_target = Path(csv_path)
    csv_target.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(records).to_csv(csv_target, index=False)

    finals = {p: abs(np.nan_to_num(elasticity[p]["final_size"]))
              for p in parameters}
    most_sensitive = max(finals, key=finals.get)
    lines = ["Sensitivity analysis of the SEIR model",
             "Elasticity = relative change in output per relative change in "
             "parameter (central difference, +/-10%)", ""]
    for name in parameters:
        lines.append(f"{name}: peak_infected elasticity = "
                     f"{elasticity[name]['peak_infected']:.4f}, "
                     f"final_size elasticity = "
                     f"{elasticity[name]['final_size']:.4f}")
    lines.append("")
    lines.append(f"Most influential parameter on final size: {most_sensitive}")
    summary_target = Path(summary_path)
    summary_target.parent.mkdir(parents=True, exist_ok=True)
    summary_target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"elasticity": elasticity, "most_sensitive": most_sensitive}


def latent_period_comparison(base_config, path):
    """Compare SEIR runs where exposed people are non-infectious vs infectious.

    Returns a dict keyed by scenario name with the epidemic metrics.
    """
    N = float(base_config["N"])
    scenarios = {"latent_non_infectious": 0.0, "latent_infectious": 1.0}
    results = {}
    for label, epsilon in scenarios.items():
        cfg = dict(base_config)
        cfg["latent_infectiousness"] = epsilon
        sim = SEIRModel(cfg).run_simulation()
        results[label] = epidemic_metrics(sim, N)
    base = results["latent_non_infectious"]
    other = results["latent_infectious"]

    def pct(new, old):
        return (new - old) / old * 100.0 if old else float("nan")

    lines = ["Comparison of infectiousness during the incubation (latent) period",
             ""]
    for label, metrics in results.items():
        lines.append(f"{label}:")
        for key, value in metrics.items():
            lines.append(f"  {key} = {value:.6g}")
        lines.append("")
    lines.append("Relative change when exposed people are infectious:")
    for key in ("peak_infected", "final_size", "attack_rate"):
        lines.append(f"  {key}: {pct(other[key], base[key]):+.2f}%")
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return results
