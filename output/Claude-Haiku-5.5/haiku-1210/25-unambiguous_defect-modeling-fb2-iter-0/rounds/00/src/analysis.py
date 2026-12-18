"""Model evaluation: sensitivity analysis, prediction error, latent-period comparison, reporting."""

import logging
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULTS
from models.seir_model import SEIRModel
from validation import check_series, require_positive

logger = logging.getLogger(__name__)

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "contact_rate")


def _seir_config(base_config):
    cfg = dict(SEIR_DEFAULTS)
    cfg.update(base_config or {})
    return cfg


def summarize_seir(result, population):
    """Peak infection, peak day and final epidemic size of an SEIR run."""
    infected = result["I"]
    peak = int(np.argmax(infected))
    final = float(result["R"][-1])
    return {
        "peak_infected": float(infected[peak]),
        "peak_day": float(result["time"][peak]),
        "final_size": final,
        "final_size_fraction": final / float(population),
    }


def run_sensitivity(base_config, perturbation=0.10, csv_path=None, summary_path=None):
    """One-at-a-time sensitivity analysis of the SEIR model (+/- perturbation)."""
    if not 0.0 < perturbation < 1.0:
        raise ValueError("perturbation must lie in (0, 1)")
    cfg = _seir_config(base_config)
    base = summarize_seir(SEIRModel(cfg).run_simulation(), cfg["N"])
    rows = [dict(parameter="baseline", base_value=np.nan, perturbation_percent=0.0, **base)]
    indices = {}
    for name in SENSITIVITY_PARAMETERS:
        base_value = float(cfg[name])
        outcomes = {}
        for sign in (-1.0, 1.0):
            trial = dict(cfg)
            trial[name] = base_value * (1.0 + sign * perturbation)
            try:
                summary = summarize_seir(SEIRModel(trial).run_simulation(), trial["N"])
            except ValueError as exc:
                logger.warning("Skipping %s perturbation %+.0f%%: %s",
                               name, sign * perturbation * 100, exc)
                continue
            outcomes[sign] = summary
            rows.append({"parameter": name, "base_value": base_value,
                         "perturbation_percent": sign * perturbation * 100.0, **summary})
        indices[name] = {}
        for metric in ("peak_infected", "final_size"):
            if -1.0 in outcomes and 1.0 in outcomes and base[metric] != 0 and base_value != 0:
                rel_out = (outcomes[1.0][metric] - outcomes[-1.0][metric]) / base[metric]
                indices[name][metric] = rel_out / (2.0 * perturbation)
            else:
                indices[name][metric] = float("nan")

    if csv_path is not None:
        Path(csv_path).parent.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(rows).to_csv(csv_path, index=False)
    if summary_path is not None:
        lines = ["Sensitivity analysis of the SEIR model",
                 f"Perturbation: +/-{perturbation * 100:.0f}% one parameter at a time",
                 f"Baseline peak infected = {base['peak_infected']:.2f} on day {base['peak_day']:.0f}, "
                 f"final size = {base['final_size']:.2f}",
                 "",
                 "Normalised sensitivity indices (relative output change / relative input change)",
                 f"{'Parameter':<16}{'Peak infected':>16}{'Final size':>16}"]
        for name in SENSITIVITY_PARAMETERS:
            lines.append(f"{name:<16}{indices[name]['peak_infected']:>16.4f}"
                         f"{indices[name]['final_size']:>16.4f}")
        ranked = sorted(SENSITIVITY_PARAMETERS,
                        key=lambda n: -abs(np.nan_to_num(indices[n]["peak_infected"])))
        lines.append("")
        lines.append("Ranking by influence on peak infected: " + " > ".join(ranked))
        Path(summary_path).parent.mkdir(parents=True, exist_ok=True)
        Path(summary_path).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"baseline": base, "indices": indices, "rows": rows}


def compute_mse_mae(observed, predicted):
    """Mean squared error and mean absolute error between two equal-length series."""
    obs = check_series("observed", observed)
    pred = check_series("predicted", predicted)
    if obs.shape != pred.shape:
        raise ValueError("observed and predicted series must have the same length")
    err = pred - obs
    return float(np.mean(err ** 2)), float(np.mean(np.abs(err)))


def write_model_comparison(path, observed_I, observed_R, predictions):
    """Compare predictive accuracy of models against observed I and R (in-sample)."""
    obs_i = check_series("observed_I", observed_I)
    obs_r = check_series("observed_R", observed_R)
    candidates = dict(predictions)
    candidates["Naive persistence"] = {
        "I": np.concatenate([[obs_i[0]], obs_i[:-1]]),
        "R": np.concatenate([[obs_r[0]], obs_r[:-1]]),
    }
    rows = []
    for name, pred in candidates.items():
        mse_i, mae_i = compute_mse_mae(obs_i, pred["I"])
        mse_r, mae_r = compute_mse_mae(obs_r, pred["R"])
        rows.append({"model": name, "mse_I": mse_i, "mae_I": mae_i,
                     "mse_R": mse_r, "mae_R": mae_r,
                     "mse_combined": (mse_i + mse_r) / 2.0,
                     "mae_combined": (mae_i + mae_r) / 2.0})
    rows.sort(key=lambda r: r["mse_combined"])
    lines = ["Model comparison: prediction accuracy against Hubei observed data (in-sample)",
             f"{'Model':<22}{'MSE_I':>16}{'MAE_I':>16}{'MSE_R':>16}{'MAE_R':>16}"
             f"{'MSE_comb':>16}{'MAE_comb':>16}"]
    for r in rows:
        lines.append(f"{r['model']:<22}{r['mse_I']:>16.4g}{r['mae_I']:>16.4g}"
                     f"{r['mse_R']:>16.4g}{r['mae_R']:>16.4g}"
                     f"{r['mse_combined']:>16.4g}{r['mae_combined']:>16.4g}")
    lines.append("")
    lines.append(f"Best model (lowest combined MSE): {rows[0]['model']}")
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return rows


def run_latent_period_comparison(base_config, output_path):
    """Compare SEIR runs with and without infectiousness during the incubation period."""
    base = _seir_config(base_config)
    outcomes = {}
    for flag in (False, True):
        cfg = dict(base)
        cfg["latent_infectious"] = flag
        result = SEIRModel(cfg).run_simulation()
        outcomes["with" if flag else "without"] = summarize_seir(result, cfg["N"])
    without, with_ = outcomes["without"], outcomes["with"]
    lines = ["Latent-period (incubation) infectiousness comparison, SEIR model",
             f"{'Scenario':<34}{'Peak infected':>16}{'Peak day':>12}{'Final size':>16}"]
    lines.append(f"{'Exposed not infectious':<34}{without['peak_infected']:>16.2f}"
                 f"{without['peak_day']:>12.0f}{without['final_size']:>16.2f}")
    lines.append(f"{'Exposed infectious (weight f)':<34}{with_['peak_infected']:>16.2f}"
                 f"{with_['peak_day']:>12.0f}{with_['final_size']:>16.2f}")
    lines.append("")
    lines.append(f"Difference in peak infected: {with_['peak_infected'] - without['peak_infected']:+.2f}")
    lines.append(f"Difference in final size: {with_['final_size'] - without['final_size']:+.2f}")
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    Path(output_path).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"without": without, "with": with_, "outputFile": str(output_path)}


def write_spatial_comparison(path, rows):
    """Write the isolation-strategy comparison of the spatial model."""
    lines = ["Spatial Brownian model: isolation strategy comparison",
             f"{'Strategy':<28}{'v1':>8}{'v2':>8}{'Peak I':>10}{'Peak day':>10}{'Total infected':>16}"]
    for r in rows:
        lines.append(f"{r['strategy']:<28}{r['v1']:>8.3f}{r['v2']:>8.3f}"
                     f"{r['peak_infected']:>10.1f}{r['peak_day']:>10d}{r['total_infected']:>16.1f}")
    base = next((r for r in rows if r["strategy"] == "no isolation"), None)
    if base is not None:
        lines.append("")
        for r in rows:
            if r is base:
                continue
            reduction = 100.0 * (1.0 - r["total_infected"] / max(base["total_infected"], 1e-9))
            lines.append(f"{r['strategy']}: total infections change vs no isolation = {-reduction:+.1f}%")
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(path)


def write_analysis_report(path, sections, failures=None):
    """Write the brief analysis report. ``sections`` is a list of (title, lines)."""
    lines = ["ANALYSIS SUMMARY",
             f"Generated at: {datetime.now().isoformat(timespec='seconds')}",
             ""]
    if failures:
        lines.append("Steps that failed (see the log for details):")
        lines.extend(f"  - {name}" for name in failures)
        lines.append("")
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(body)
        lines.append("")
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(path)
