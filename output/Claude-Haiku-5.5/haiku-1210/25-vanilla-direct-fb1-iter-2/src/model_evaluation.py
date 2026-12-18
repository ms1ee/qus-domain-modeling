"""Model evaluation: error metrics, model comparison, sensitivity and latent-period studies."""

from pathlib import Path

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel
from models.sir_model import SIRModel

SENSITIVITY_FACTORS = (0.8, 0.9, 1.0, 1.1, 1.2)
SENSITIVITY_PARAMETERS = {"SIR": ("beta", "gamma"), "SEIR": ("beta", "sigma", "gamma", "r")}
LATENT_INFECTIOUSNESS_LEVELS = (0.0, 0.5, 1.0)


def compute_error_metrics(observed, predicted):
    """Return MSE and MAE between observed and predicted arrays (non-finite pairs ignored)."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError("observed and predicted arrays must have the same shape")
    mask = np.isfinite(obs) & np.isfinite(pred)
    if not mask.any():
        return {"MSE": float("nan"), "MAE": float("nan")}
    diff = obs[mask] - pred[mask]
    return {"MSE": float(np.mean(diff ** 2)), "MAE": float(np.mean(np.abs(diff)))}


def compare_models(observed, fits, path):
    """Compare fitted models on every observed series; writes model_comparison.txt.

    Returns a pandas DataFrame with columns model, series, MSE, MAE.
    """
    rows = []
    for fit in fits:
        for name, pred in fit["predictions"].items():
            if name not in observed:
                continue
            metrics = compute_error_metrics(observed[name], pred)
            rows.append({"model": fit["model"], "series": name,
                         "MSE": metrics["MSE"], "MAE": metrics["MAE"]})
    table = pd.DataFrame(rows)
    lines = ["Model comparison: prediction accuracy against observed data", "=" * 60]
    for series, group in table.groupby("series"):
        lines.append(f"Series: {series}")
        for _, row in group.iterrows():
            lines.append(f"  {row['model']:<6} MSE = {row['MSE']:.4e}   MAE = {row['MAE']:.4f}")
        if group["MAE"].notna().any():
            best = group.loc[group["MAE"].idxmin()]
            lines.append(f"  -> best model for {series}: {best['model']}")
        lines.append("")
    if not table.empty:
        ranking = table.groupby("model")["MAE"].mean().sort_values()
        lines.append("Overall ranking by mean MAE (lower is better):")
        for rank, (model, value) in enumerate(ranking.items(), start=1):
            lines.append(f"  {rank}. {model}: {value:.4f}")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return table


def run_sensitivity_analysis(sir_config, seir_config, factors=SENSITIVITY_FACTORS):
    """Vary each model parameter by the given multiplicative factors.

    Returns a DataFrame with peak infected, peak day, final recovered and R0.
    """
    rows = []
    for model_name, base in (("SIR", sir_config), ("SEIR", seir_config)):
        for param in SENSITIVITY_PARAMETERS[model_name]:
            for factor in factors:
                cfg = dict(base)
                cfg[param] = base[param] * factor
                if model_name == "SIR":
                    model = SIRModel(cfg)
                    result = model.run_simulation()
                    r0 = model.basic_reproduction_number()
                else:
                    model = SEIRModel(cfg)
                    result = model.run_simulation()
                    r0 = result["R0_basic"]
                peak_idx = int(np.argmax(result["I"]))
                rows.append({
                    "model": model_name,
                    "parameter": param,
                    "factor": factor,
                    "value": cfg[param],
                    "peak_infected": float(result["I"][peak_idx]),
                    "peak_day": float(result["time"][peak_idx]),
                    "final_recovered": float(result["R"][-1]),
                    "R0": float(r0),
                })
    return pd.DataFrame(rows)


def summarize_sensitivity(table):
    """Elasticities of peak infected and final size with respect to each parameter."""
    lines = ["Sensitivity analysis summary", "=" * 60,
             "Elasticity = relative change of output / relative change of parameter",
             "(central difference between the lowest and highest factor).", ""]
    for (model, param), group in table.groupby(["model", "parameter"]):
        group = group.sort_values("factor")
        lo, hi = group.iloc[0], group.iloc[-1]
        base_row = group.loc[np.isclose(group["factor"], 1.0)]
        if base_row.empty:
            continue
        base_row = base_row.iloc[0]
        d_factor = hi["factor"] - lo["factor"]
        elasticities = {}
        for column in ("peak_infected", "final_recovered"):
            base_val = base_row[column]
            if base_val == 0:
                elasticities[column] = float("nan")
            else:
                elasticities[column] = ((hi[column] - lo[column]) / base_val) / d_factor
        lines.append(
            f"{model} {param}: elasticity(peak infected) = {elasticities['peak_infected']:.3f}, "
            f"elasticity(final size) = {elasticities['final_recovered']:.3f}"
        )
    return "\n".join(lines) + "\n"


def write_sensitivity_outputs(table, csv_path, summary_path):
    """Write sensitivity CSV and summary text."""
    csv_path = Path(csv_path)
    summary_path = Path(summary_path)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(csv_path, index=False)
    summary_path.write_text(summarize_sensitivity(table), encoding="utf-8")
    return csv_path, summary_path


def latent_period_comparison(seir_config, path, levels=LATENT_INFECTIOUSNESS_LEVELS):
    """Compare SEIR outcomes with different infectiousness during the incubation period.

    ``levels`` are relative infectiousness values of exposed individuals; 0 means the
    incubation period is non-infectious (classic SEIR).  Writes latent_period_comparison.txt.
    """
    rows = []
    for level in levels:
        cfg = dict(seir_config, latent_infectiousness=level)
        model = SEIRModel(cfg)
        result = model.run_simulation()
        peak_idx = int(np.argmax(result["I"]))
        rows.append({
            "latent_infectiousness": level,
            "peak_infected": float(result["I"][peak_idx]),
            "peak_day": float(result["time"][peak_idx]),
            "total_infected": float(model.N - result["S"][-1]),
            "final_recovered": float(result["R"][-1]),
            "R0_basic": float(result["R0_basic"]),
        })
    baseline = rows[0]
    lines = ["Latent-period infectiousness comparison (SEIR)", "=" * 60]
    for row in rows:
        lines.append(f"Relative infectiousness during incubation = {row['latent_infectiousness']:.2f}")
        lines.append(f"  R0 (basic)          = {row['R0_basic']:.4f}")
        lines.append(f"  peak infected       = {row['peak_infected']:.2f} at day {row['peak_day']:.0f}")
        if baseline["peak_infected"] > 0:
            change = (row["peak_infected"] - baseline["peak_infected"]) / baseline["peak_infected"]
            lines.append(f"  peak change vs none = {change:+.2%}")
        lines.append(f"  total infected      = {row['total_infected']:.2f}")
        lines.append(f"  final recovered     = {row['final_recovered']:.2f}")
        lines.append("")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
    return rows


def summarize_isolation(baseline, isolated, population):
    """Quantify the effect of isolation on the infectious peak and total infections.

    ``baseline`` and ``isolated`` are result dicts from IsolationSEIRModel.solve_ode().
    """
    base_peak = float(np.max(baseline["I"]))
    iso_peak = float(np.max(isolated["I"]))
    base_total = float(population - baseline["S"][-1] - baseline["Sq"][-1])
    iso_total = float(population - isolated["S"][-1] - isolated["Sq"][-1])
    peak_reduction = (base_peak - iso_peak) / base_peak if base_peak > 0 else 0.0
    total_reduction = (base_total - iso_total) / base_total if base_total > 0 else 0.0
    return {
        "baseline_peak": base_peak,
        "isolated_peak": iso_peak,
        "peak_reduction": peak_reduction,
        "baseline_total": base_total,
        "isolated_total": iso_total,
        "total_reduction": total_reduction,
        "infections_averted": base_total - iso_total,
    }


def write_analysis_summary(sections, path):
    """Write the analysis report; ``sections`` is a list of (title, list_of_lines)."""
    lines = ["Analysis summary", "=" * 60, ""]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(body)
        lines.append("")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
