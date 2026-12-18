"""Prediction accuracy, parameter sensitivity and latent-period comparisons."""

import numpy as np
import pandas as pd

from data_processing import write_text_file
from models.seir_model import SEIRModel
from parameter_estimation import simulate_fitted

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma")
SENSITIVITY_METRICS = ("peak_infected", "final_recovered")


def mse(observed, predicted):
    """Mean squared error."""
    diff = np.asarray(predicted, dtype=float) - np.asarray(observed, dtype=float)
    return float(np.mean(diff ** 2)) if diff.size else float("nan")


def mae(observed, predicted):
    """Mean absolute error."""
    diff = np.asarray(predicted, dtype=float) - np.asarray(observed, dtype=float)
    return float(np.mean(np.abs(diff))) if diff.size else float("nan")


def evaluate_model_predictions(estimator, observed, split_ratio=0.8):
    """Fit SI, SIR and SEIR on the first part of the data and test on the rest.

    ``observed`` is a dict with arrays "E", "I", "R" of equal length.
    Returns a dict with "rows" (one per model), "split_index" and "n".
    """
    e_obs = np.asarray(observed["E"], dtype=float)
    i_obs = np.asarray(observed["I"], dtype=float)
    r_obs = np.asarray(observed["R"], dtype=float)
    n = len(i_obs)
    if n < 6:
        raise ValueError("at least 6 observations are needed for evaluation")
    if not 0.0 < split_ratio < 1.0:
        raise ValueError("split_ratio must lie in (0, 1)")
    k = min(max(int(n * split_ratio), 3), n - 2)

    fits = {
        "SI": estimator.fit_si(i_obs[:k]),
        "SIR": estimator.fit_sir(i_obs[:k], r_obs[:k]),
        "SEIR": estimator.fit_seir(e_obs[:k], i_obs[:k], r_obs[:k]),
    }
    rows = []
    for name, fit in fits.items():
        sim = simulate_fitted(name, fit["params"], estimator.population,
                              fit["initial"], n - 1, estimator.dt)
        pred = np.asarray(sim["I"], dtype=float)
        rows.append({
            "model": name,
            "params": ", ".join(f"{p}={v:.5g}" for p, v in fit["params"].items()),
            "in_sample_mse": mse(i_obs[:k], pred[:k]),
            "in_sample_mae": mae(i_obs[:k], pred[:k]),
            "out_sample_mse": mse(i_obs[k:], pred[k:]),
            "out_sample_mae": mae(i_obs[k:], pred[k:]),
        })
    return {"rows": rows, "split_index": k, "n": n}


def write_model_comparison(path, evaluation):
    """Write the model comparison table and the best model conclusion."""
    rows = evaluation["rows"]
    lines = [
        "Model prediction accuracy comparison (I series)",
        "=" * 60,
        f"Observations = {evaluation['n']}, training days = {evaluation['split_index']}",
        "",
        f"{'model':<6} {'in_MSE':>12} {'in_MAE':>10} {'out_MSE':>12} {'out_MAE':>10}  params",
    ]
    for row in rows:
        lines.append(f"{row['model']:<6} {row['in_sample_mse']:>12.2f} "
                     f"{row['in_sample_mae']:>10.2f} {row['out_sample_mse']:>12.2f} "
                     f"{row['out_sample_mae']:>10.2f}  {row['params']}")
    finite = [r for r in rows if np.isfinite(r["out_sample_mse"])]
    if finite:
        best = min(finite, key=lambda r: r["out_sample_mse"])
        lines.append("")
        lines.append(f"Conclusion: best out-of-sample accuracy is {best['model']} "
                     f"(MSE = {best['out_sample_mse']:.2f}, MAE = {best['out_sample_mae']:.2f}).")
    return write_text_file(path, "\n".join(lines) + "\n")


def _seir_metrics(config):
    """Run an SEIR configuration and return summary metrics."""
    result = SEIRModel(config).run_simulation()
    infected = result["I"]
    return {
        "peak_infected": float(infected.max()),
        "peak_day": int(np.argmax(infected)),
        "final_recovered": float(result["R"][-1]),
        "r0_basic": float(result["R0_basic"]),
    }


def run_sensitivity_analysis(base_config, multipliers, csv_path, summary_path):
    """One-at-a-time sensitivity analysis of the SEIR model.

    Each parameter in SENSITIVITY_PARAMETERS is scaled by ``multipliers``.
    Writes a CSV table and a summary with normalised elasticities computed
    from a +/-10% central difference. Returns (DataFrame, elasticities).
    """
    if not multipliers:
        raise ValueError("multipliers must not be empty")
    if any(float(m) <= 0 for m in multipliers):
        raise ValueError("multipliers must be positive")
    rows = []
    for param in SENSITIVITY_PARAMETERS:
        base_value = float(base_config[param])
        for mult in multipliers:
            cfg = dict(base_config)
            cfg[param] = base_value * float(mult)
            metrics = _seir_metrics(cfg)
            rows.append({"parameter": param, "multiplier": float(mult),
                         "value": cfg[param], **metrics})
    table = pd.DataFrame(rows)
    write_text_file(csv_path, "")  # ensure directory exists
    table.to_csv(csv_path, index=False)

    base_metrics = _seir_metrics(base_config)
    elasticities = {}
    for param in SENSITIVITY_PARAMETERS:
        base_value = float(base_config[param])
        low = _seir_metrics(dict(base_config, **{param: 0.9 * base_value}))
        high = _seir_metrics(dict(base_config, **{param: 1.1 * base_value}))
        elasticities[param] = {}
        for metric in SENSITIVITY_METRICS:
            denom = base_metrics[metric]
            if abs(denom) < 1e-12:
                elasticities[param][metric] = float("nan")
            else:
                elasticities[param][metric] = (high[metric] - low[metric]) / (0.2 * denom)

    lines = [
        "Sensitivity analysis summary (SEIR model)",
        "=" * 60,
        f"Baseline: peak infected = {base_metrics['peak_infected']:.2f}, "
        f"final recovered = {base_metrics['final_recovered']:.2f}, "
        f"R0 = {base_metrics['r0_basic']:.4f}",
        "",
        "Normalised elasticities (d ln(output) / d ln(parameter)):",
    ]
    for param, values in elasticities.items():
        lines.append(f"  {param}: peak_infected = {values['peak_infected']:.4f}, "
                     f"final_recovered = {values['final_recovered']:.4f}")
    lines.append("")
    lines.append("Rows with multiplier are stored in sensitivity_analysis.csv.")
    write_text_file(summary_path, "\n".join(lines) + "\n")
    return table, elasticities


def run_latent_period_comparison(base_config, epsilon_values, path):
    """Compare SEIR outcomes for different infectiousness during incubation.

    ``epsilon_values`` are relative infectiousness values of exposed individuals.
    The first value (normally 0.0) is the reference for relative changes.
    Returns the list of result rows.
    """
    rows = []
    for eps in epsilon_values:
        cfg = dict(base_config, latent_infectiousness=float(eps))
        metrics = _seir_metrics(cfg)
        rows.append({"epsilon": float(eps), **metrics})
    ref = rows[0]
    lines = [
        "Latent (incubation) period infectiousness comparison (SEIR model)",
        "=" * 60,
        f"{'epsilon':>8} {'R0':>8} {'peak_I':>12} {'peak_day':>9} {'final_R':>12} "
        f"{'dpeak_vs_ref(%)':>16} {'dfinal_vs_ref(%)':>17}",
    ]
    for row in rows:
        dpeak = _pct_change(row["peak_infected"], ref["peak_infected"])
        dfinal = _pct_change(row["final_recovered"], ref["final_recovered"])
        lines.append(f"{row['epsilon']:>8.3f} {row['r0_basic']:>8.4f} "
                     f"{row['peak_infected']:>12.2f} {row['peak_day']:>9d} "
                     f"{row['final_recovered']:>12.2f} {dpeak:>16.2f} {dfinal:>17.2f}")
    lines.append("")
    lines.append("epsilon = 0 corresponds to the standard model (exposed not infectious).")
    write_text_file(path, "\n".join(lines) + "\n")
    return rows


def _pct_change(value, reference):
    """Percentage change of value relative to reference."""
    if abs(reference) < 1e-12:
        return float("nan")
    return 100.0 * (value - reference) / reference
