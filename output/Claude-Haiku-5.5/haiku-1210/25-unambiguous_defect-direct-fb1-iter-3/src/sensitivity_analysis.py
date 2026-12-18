"""One-at-a-time parameter sensitivity analysis of the SEIR model (PRD 2.5)."""

import logging

import numpy as np
import pandas as pd

from config import DEFAULT_CONFIG, RESULTS_DIR
from data_management import save_csv, write_text_mirrored
from models._common import merge_config
from models.seir_model import SEIRModel

LOGGER = logging.getLogger(__name__)


def seir_outputs(config):
    """Key outputs of one SEIR run: peak infections, peak day and final size."""
    model = SEIRModel(config)
    result = model.run_simulation()
    infected = result["I"]
    peak = int(np.argmax(infected))
    return {
        "peak_infected": float(infected[peak]),
        "peak_day": float(result["time"][peak]),
        "final_size": float(1.0 - result["S"][-1] / model.N),
        "R0_basic": float(result["R0_basic"]),
    }


def _index(value, base, factor):
    """Normalised sensitivity index: relative output change / relative input change."""
    if factor == 1.0:
        return 0.0
    if base == 0:
        return float("nan")
    return ((value - base) / base) / (factor - 1.0)


def run_sensitivity(base_config=None, factors=None, parameters=None):
    """Perturb each parameter by the given factors and record the outputs.

    Returns a DataFrame with one row per (parameter, factor).
    """
    cfg = merge_config(DEFAULT_CONFIG["seir"], base_config)
    factors = list(factors or DEFAULT_CONFIG["sensitivity"]["factors"])
    parameters = list(parameters or DEFAULT_CONFIG["sensitivity"]["parameters"])
    base = seir_outputs(cfg)
    rows = []
    for name in parameters:
        if name not in cfg:
            LOGGER.warning("Unknown sensitivity parameter '%s' skipped", name)
            continue
        base_value = float(cfg[name])
        for factor in factors:
            trial = dict(cfg)
            trial[name] = base_value * float(factor)
            try:
                out = seir_outputs(trial)
            except ValueError as exc:
                LOGGER.warning("Skipping %s x %s: %s", name, factor, exc)
                continue
            rows.append({
                "parameter": name,
                "factor": float(factor),
                "value": trial[name],
                **out,
                "sensitivity_peak": _index(out["peak_infected"],
                                           base["peak_infected"], float(factor)),
                "sensitivity_final_size": _index(out["final_size"],
                                                 base["final_size"], float(factor)),
            })
    return pd.DataFrame(rows)


def summarize_sensitivity(frame):
    """Rank parameters by the mean absolute sensitivity index."""
    if frame.empty:
        return "No sensitivity results were produced."
    perturbed = frame[frame["factor"] != 1.0]
    summary = (perturbed.assign(abs_peak=perturbed["sensitivity_peak"].abs(),
                                abs_final=perturbed["sensitivity_final_size"].abs())
               .groupby("parameter")[["abs_peak", "abs_final"]]
               .mean()
               .sort_values("abs_peak", ascending=False))
    lines = ["Sensitivity analysis summary (one-at-a-time, SEIR model)",
             "=" * 60,
             "Mean absolute normalised sensitivity index over perturbed factors:"]
    for name, row in summary.iterrows():
        lines.append(f"  {name}: peak infections {row['abs_peak']:.4f}, "
                     f"final size {row['abs_final']:.4f}")
    if not summary.empty:
        lines.append("")
        lines.append(f"Most influential parameter on peak infections: "
                     f"{summary.index[0]}")
    return "\n".join(lines)


def save_sensitivity_outputs(frame, summary):
    """Save the CSV table and the text summary into the results folder."""
    csv_path = save_csv(frame, RESULTS_DIR / "sensitivity_analysis.csv")
    summary_path = write_text_mirrored(
        summary + "\n", [RESULTS_DIR / "sensitivity_analysis_summary.txt"])
    return csv_path, summary_path
