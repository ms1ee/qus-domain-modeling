"""Model evaluation: sensitivity analysis, prediction errors and latent-period comparison."""

import numpy as np

from models.seir_model import SEIRModel
from utils import save_csv, write_lines


def mean_squared_error(observed, predicted):
    """MSE over the overlapping part of two series."""
    obs, pred = _align(observed, predicted)
    return float(np.mean((obs - pred) ** 2))


def mean_absolute_error(observed, predicted):
    """MAE over the overlapping part of two series."""
    obs, pred = _align(observed, predicted)
    return float(np.mean(np.abs(obs - pred)))


def _align(observed, predicted):
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    n = min(obs.size, pred.size)
    if n == 0:
        raise ValueError("cannot compare empty series")
    return obs[:n], pred[:n]


def peak_metrics(series):
    """Return (peak value, day of peak) of a series."""
    idx = int(np.argmax(series))
    return float(series[idx]), idx


def run_sensitivity_analysis(seir_config,
                             parameters=("beta", "sigma", "gamma", "r"),
                             changes=(-0.2, -0.1, 0.0, 0.1, 0.2)):
    """Vary each parameter by relative changes and record the effect on outcomes.

    Returns (rows, elasticities) where elasticities maps each parameter to the
    normalised sensitivity of the epidemic peak (central difference of +-10%).
    """
    base_cfg = dict(SEIRModel.DEFAULT_CONFIG)
    base_cfg.update(seir_config)
    rows, elasticities = [], {}
    for name in parameters:
        base_value = float(base_cfg[name])
        peaks = {}
        for change in changes:
            cfg = dict(base_cfg)
            cfg[name] = base_value * (1.0 + change)
            res = SEIRModel(cfg).run_simulation()
            peak, peak_day = peak_metrics(res["I"])
            rows.append([name, change, cfg[name], peak, peak_day,
                         float(res["R"][-1]), res["R0_basic"]])
            peaks[change] = peak
        base_peak = peaks[0.0]
        if base_peak > 0 and 0.1 in peaks and -0.1 in peaks:
            elasticities[name] = (peaks[0.1] - peaks[-0.1]) / (0.2 * base_peak)
        else:
            elasticities[name] = 0.0
    return rows, elasticities


def write_sensitivity_results(csv_path, summary_path, rows, elasticities):
    """Save the sensitivity table (CSV) and a ranked summary (text)."""
    save_csv(csv_path,
             ["parameter", "relative_change", "value", "peak_infected", "peak_day",
              "final_recovered", "R0"],
             rows)
    ranking = sorted(elasticities.items(), key=lambda kv: abs(kv[1]), reverse=True)
    lines = ["Sensitivity analysis summary (SEIR model)",
             "Elasticity of peak infections: relative change in peak per relative change in parameter",
             ""]
    for name, value in ranking:
        lines.append(f"  {name:<6} elasticity = {value:+.4f}")
    if ranking:
        lines += ["", f"Most influential parameter: {ranking[0][0]}"]
    write_lines(summary_path, lines)
    return ranking


def compare_predictions(observed_I, predictions):
    """Compute MSE and MAE of each model's infectious prediction against observations.

    predictions: dict mapping model name to predicted I array.
    Returns dict name -> {"MSE": ..., "MAE": ...}.
    """
    return {name: {"MSE": mean_squared_error(observed_I, pred),
                   "MAE": mean_absolute_error(observed_I, pred)}
            for name, pred in predictions.items()}


def write_model_comparison(path, metrics, n_points, notes=None):
    """Write the prediction-accuracy comparison to a text file."""
    lines = ["Model prediction accuracy (infectious compartment vs observed data)",
             f"Number of compared days: {n_points}", ""]
    best = None
    for name, vals in metrics.items():
        lines.append(f"{name}: MSE = {vals['MSE']:.4f}, MAE = {vals['MAE']:.4f}")
        if best is None or vals["MSE"] < metrics[best]["MSE"]:
            best = name
    if best is not None:
        lines += ["", f"Best model by MSE: {best}"]
    if notes:
        lines += [""] + list(notes)
    return write_lines(path, lines)


def latent_period_comparison(seir_config, observed_I=None):
    """Compare SEIR with and without infectiousness during the incubation period.

    Returns a dict with the two scenario summaries. If observed_I is given,
    MSE/MAE against the observed infectious series are included.
    """
    base_cfg = dict(SEIRModel.DEFAULT_CONFIG)
    base_cfg.update(seir_config)
    scenarios = {}
    for label, k in (("no latent infectiousness", 0.0),
                     ("with latent infectiousness", 1.0)):
        cfg = dict(base_cfg, latent_infectivity=k)
        res = SEIRModel(cfg).run_simulation()
        peak, peak_day = peak_metrics(res["I"])
        entry = {"peak_I": peak, "peak_day": peak_day,
                 "final_R": float(res["R"][-1]), "R0": res["R0_basic"],
                 "I": res["I"]}
        if observed_I is not None:
            entry["MSE"] = mean_squared_error(observed_I, res["I"])
            entry["MAE"] = mean_absolute_error(observed_I, res["I"])
        scenarios[label] = entry
    return scenarios


def write_latent_period_comparison(path, scenarios):
    """Write the latent-period comparison to a text file."""
    lines = ["Latent-period infectiousness comparison (SEIR model)", ""]
    for label, e in scenarios.items():
        lines.append(f"{label}:")
        lines.append(f"  peak infectious = {e['peak_I']:.2f} at day {e['peak_day']}")
        lines.append(f"  final recovered = {e['final_R']:.2f}")
        lines.append(f"  R0 = {e['R0']:.4f}")
        if "MSE" in e:
            lines.append(f"  MSE vs observed = {e['MSE']:.4f}, MAE = {e['MAE']:.4f}")
        lines.append("")
    names = list(scenarios)
    if len(names) == 2:
        diff = scenarios[names[1]]["peak_I"] - scenarios[names[0]]["peak_I"]
        lines.append(f"Peak difference (latent infectious - not infectious): {diff:+.2f}")
    return write_lines(path, lines)
