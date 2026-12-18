"""Model evaluation: sensitivity analysis, prediction error metrics,
latent-period comparison and spatial isolation strategy comparison."""

import math

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel

SENSITIVITY_FACTORS = (0.5, 0.75, 1.0, 1.25, 1.5)

ISOLATION_STRATEGIES = {
    "no_isolation": (0.0, 0.0),
    "exposed_isolation_only": (1.0 / 5.0, 0.0),
    "infectious_isolation_only": (0.0, 1.0 / 3.0),
    "combined_isolation": (1.0 / 5.0, 1.0 / 3.0),
}


# ------------------------------------------------------------------ error metrics
def mse(observed, predicted):
    """Mean squared error between two equal-length sequences."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    return float(np.mean((obs - pred) ** 2))


def mae(observed, predicted):
    """Mean absolute error between two equal-length sequences."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    return float(np.mean(np.abs(obs - pred)))


def build_comparison_rows(observed, predictions):
    """Compute MSE and MAE of every model for every observed variable.

    observed: {"I": array, "R": array}; predictions: {model_name: {"I": array, ...}}.
    """
    rows = []
    for model, preds in predictions.items():
        for variable, obs in observed.items():
            if variable not in preds:
                continue
            o = np.asarray(obs, dtype=float)
            p = np.asarray(preds[variable], dtype=float)
            n = min(o.size, p.size)
            rows.append({"model": model, "variable": variable,
                         "MSE": mse(o[:n], p[:n]), "MAE": mae(o[:n], p[:n])})
    return rows


def write_model_comparison(rows, path, notes=None):
    """Write the model comparison table and a ranking per variable."""
    lines = ["Model prediction accuracy comparison (in-sample, daily data)",
             "MSE and MAE are computed against observed daily values.", ""]
    header = "{:<32} {:<10} {:>16} {:>14}".format("model", "variable", "MSE", "MAE")
    lines.append(header)
    lines.append("-" * len(header))
    for row in rows:
        lines.append("{:<32} {:<10} {:>16.6g} {:>14.6g}".format(
            row["model"], row["variable"], row["MSE"], row["MAE"]))
    lines.append("")
    lines.append("Ranking by MSE (best first):")
    for variable in sorted({row["variable"] for row in rows}):
        ranked = sorted([r for r in rows if r["variable"] == variable], key=lambda r: r["MSE"])
        lines.append("  {}: {}".format(variable, " < ".join(r["model"] for r in ranked)))
    if notes:
        lines.append("")
        lines.extend(notes)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return lines


# --------------------------------------------------------------- sensitivity
def _epidemic_metrics(result, N):
    I = np.asarray(result["I"], dtype=float)
    t = np.asarray(result["time"], dtype=float)
    peak = int(np.argmax(I))
    return {
        "peak_infected": float(I[peak]),
        "peak_day": float(t[peak]),
        "final_size_fraction": float((N - result["S"][-1]) / N),
    }


def run_sensitivity_analysis(csv_path, summary_path, sir_config, seir_config):
    """Vary each rate by given factors and record its effect on epidemic outcomes.

    Writes a CSV with one row per (model, parameter, factor) and an elasticity
    of the final epidemic size. Returns the summary lines written to summary_path.
    """
    specs = [
        ("SIR", SIRModel, sir_config, ("beta", "gamma")),
        ("SEIR", SEIRModel, seir_config, ("beta", "sigma", "gamma")),
    ]
    rows = []
    for name, cls, base, params in specs:
        for param in params:
            base_metrics = None
            for factor in SENSITIVITY_FACTORS:
                cfg = dict(base)
                cfg[param] = base[param] * factor
                model = cls(cfg)
                result = model.run_simulation()
                metrics = _epidemic_metrics(result, base["N"])
                if factor == 1.0:
                    base_metrics = metrics
                r0 = result["R0_basic"] if "R0_basic" in result else \
                    model.basic_reproduction_number()
                rows.append({"model": name, "parameter": param, "factor": factor,
                             "value": cfg[param], "basic_R0": r0, **metrics})
            for row in rows:
                if row["model"] == name and row["parameter"] == param:
                    m0 = base_metrics["final_size_fraction"]
                    delta = row["factor"] - 1.0
                    if delta == 0 or m0 == 0:
                        row["elasticity_final_size"] = float("nan")
                    else:
                        change = (row["final_size_fraction"] - m0) / m0
                        row["elasticity_final_size"] = change / delta

    df = pd.DataFrame(rows)
    csv_path.parent.mkdir(parents=True, exist_ok=True) if hasattr(csv_path, "parent") else None
    df.to_csv(csv_path, index=False, float_format="%.6g")

    lines = ["Sensitivity analysis summary",
             "Elasticity = relative change of final epidemic size / relative parameter change.",
             ""]
    for name in ("SIR", "SEIR"):
        for param in [p for p in df.loc[df["model"] == name, "parameter"].unique()]:
            sub = df[(df["model"] == name) & (df["parameter"] == param)]
            elast = sub["elasticity_final_size"].dropna()
            mean_abs = float(np.mean(np.abs(elast))) if len(elast) else float("nan")
            peak_range = float(sub["peak_infected"].max() - sub["peak_infected"].min())
            lines.append("{} {}: mean |elasticity| = {:.4f}, peak infected range = {:.1f}".format(
                name, param, mean_abs, peak_range))
    best = df.dropna(subset=["elasticity_final_size"])
    if len(best):
        top = best.loc[best["elasticity_final_size"].abs().idxmax()]
        lines.append("")
        lines.append("Most influential single change: {} {} at factor {} (elasticity {:.3f})".format(
            top["model"], top["parameter"], top["factor"], top["elasticity_final_size"]))
    with open(summary_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return lines


# ------------------------------------------------------------ latent period
def run_latent_period_comparison(path, seir_config):
    """Compare SEIR without and with infectiousness during the incubation period."""
    scenarios = {
        "without_latent_infectiousness": dict(seir_config, e_infectiousness=0.0),
        "with_latent_infectiousness": dict(seir_config, e_infectiousness=1.0),
    }
    outcomes = {}
    for name, cfg in scenarios.items():
        model = SEIRModel(cfg)
        result = model.run_simulation()
        outcomes[name] = dict(_epidemic_metrics(result, cfg["N"]),
                              basic_R0=result["R0_basic"])
    a = outcomes["without_latent_infectiousness"]
    b = outcomes["with_latent_infectiousness"]
    lines = ["Latent period (incubation) infectiousness comparison",
             "SEIR model; E-state individuals infectious with weight 0 or 1.", ""]
    header = "{:<34} {:>12} {:>12} {:>16} {:>10}".format(
        "scenario", "peak_I", "peak_day", "final_size", "R0")
    lines.append(header)
    lines.append("-" * len(header))
    for name, out in outcomes.items():
        lines.append("{:<34} {:>12.1f} {:>12.1f} {:>16.4f} {:>10.3f}".format(
            name, out["peak_infected"], out["peak_day"],
            out["final_size_fraction"], out["basic_R0"]))
    lines.append("")
    lines.append("Difference (with - without): peak_I {:+.1f}, peak_day {:+.1f}, "
                 "final_size {:+.4f}, R0 {:+.3f}".format(
                     b["peak_infected"] - a["peak_infected"],
                     b["peak_day"] - a["peak_day"],
                     b["final_size_fraction"] - a["final_size_fraction"],
                     b["basic_R0"] - a["basic_R0"]))
    lines.append("Conclusion: latent infectiousness {} the epidemic size.".format(
        "increases" if b["final_size_fraction"] > a["final_size_fraction"] else "does not increase"))
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return lines, outcomes


# -------------------------------------------------------- spatial isolation
def run_isolation_strategy_analysis(path, base_config, seeds=(1, 2, 3)):
    """Compare isolation strategies on the spatial model, averaged over seeds.

    Returns a dict of per-strategy means and the summary lines written to path.
    """
    results = {}
    for name, (v1, v2) in ISOLATION_STRATEGIES.items():
        peaks, totals, isolated_days = [], [], []
        for seed in seeds:
            cfg = dict(base_config, v1=v1, v2=v2, seed=seed)
            model = SpatialBrownianModel(cfg)
            res = model.run_simulation()
            N = cfg["num_individuals"]
            peaks.append(float(np.max(res["I"])))
            totals.append(float(N - res["S"][-1]))
            isolated_days.append(float(np.sum(res["isolated"])) * model.dt)
        results[name] = {"v1": v1, "v2": v2,
                         "mean_peak_I": float(np.mean(peaks)),
                         "mean_total_infected": float(np.mean(totals)),
                         "mean_isolation_person_days": float(np.mean(isolated_days))}
    base_total = results["no_isolation"]["mean_total_infected"]
    lines = ["Spatial Brownian model: isolation strategy comparison",
             "Averages over seeds {}".format(list(seeds)), ""]
    header = "{:<28} {:>8} {:>8} {:>12} {:>14} {:>16} {:>12}".format(
        "strategy", "v1", "v2", "mean_peak_I", "mean_total", "isolation_pd", "reduction")
    lines.append(header)
    lines.append("-" * len(header))
    for name, out in results.items():
        reduction = (1.0 - out["mean_total_infected"] / base_total) if base_total > 0 else float("nan")
        out["reduction_vs_no_isolation"] = reduction
        lines.append("{:<28} {:>8.4f} {:>8.4f} {:>12.1f} {:>14.1f} {:>16.1f} {:>12.3f}".format(
            name, out["v1"], out["v2"], out["mean_peak_I"], out["mean_total_infected"],
            out["mean_isolation_person_days"], reduction))
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return results, lines


def is_finite(value):
    """Return True if value is a finite real number."""
    return isinstance(value, (int, float)) and math.isfinite(value)
