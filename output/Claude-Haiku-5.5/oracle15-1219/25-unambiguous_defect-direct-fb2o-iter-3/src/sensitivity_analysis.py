"""One-at-a-time parameter sensitivity analysis of the SEIR model."""

import logging

import numpy as np
import pandas as pd

from file_utils import ensure_dir, write_lines
from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULTS
from models.seir_model import SEIRModel

logger = logging.getLogger(__name__)

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "r")
PERTURBATION_FACTORS = (0.8, 0.9, 1.0, 1.1, 1.2)


def _run_metrics(config):
    """Run the SEIR model and summarise the epidemic."""
    model = SEIRModel(config)
    result = model.run_simulation()
    infected = result["I"]
    peak_idx = int(np.argmax(infected))
    return {
        "peak_infected": float(infected[peak_idx]),
        "peak_day": float(result["time"][peak_idx]),
        "final_size": float(model.N - result["S"][-1]),
        "R0_basic": float(result["R0_basic"]),
    }


def run_sensitivity_analysis(base_config, csv_path, summary_path):
    """Perturb each parameter by the given factors and record the outcome.

    The sensitivity index is the relative change of an output divided by the
    relative change of the parameter (factor - 1). Writes a CSV file and a
    plain-text summary and returns the summary lines.
    """
    base = dict(SEIR_DEFAULTS)
    base.update(base_config or {})
    base_metrics = _run_metrics(base)
    rows = []
    for param in SENSITIVITY_PARAMETERS:
        base_value = float(base[param])
        for factor in PERTURBATION_FACTORS:
            cfg = dict(base)
            cfg[param] = base_value * factor
            if factor == 1.0:
                metrics = dict(base_metrics)
            else:
                metrics = _run_metrics(cfg)
            row = {"parameter": param, "factor": factor,
                   "value": cfg[param]}
            row.update(metrics)
            for out in ("peak_infected", "final_size"):
                if factor == 1.0 or base_metrics[out] == 0:
                    index = 0.0
                else:
                    rel_out = (metrics[out] - base_metrics[out]) / base_metrics[out]
                    index = rel_out / (factor - 1.0)
                row[f"sensitivity_{out}"] = float(index)
            rows.append(row)

    table = pd.DataFrame(rows)
    if not np.all(np.isfinite(table.select_dtypes(include=float).to_numpy())):
        logger.warning("sensitivity table contains non-finite values")
    ensure_dir(_parent(csv_path))
    table.to_csv(csv_path, index=False)

    summary = ["Sensitivity analysis summary (SEIR model, +/-20% one-at-a-time)",
               f"Base peak infected = {base_metrics['peak_infected']:.2f}",
               f"Base final size = {base_metrics['final_size']:.2f}", ""]
    ranking = []
    for param in SENSITIVITY_PARAMETERS:
        subset = table[(table["parameter"] == param) & (table["factor"] != 1.0)]
        idx_peak = float(subset["sensitivity_peak_infected"].abs().mean())
        idx_final = float(subset["sensitivity_final_size"].abs().mean())
        ranking.append((idx_peak, param, idx_final))
        summary.append(f"{param}: mean |index| peak = {idx_peak:.4f}, "
                       f"final size = {idx_final:.4f}")
    ranking.sort(reverse=True)
    summary.append("")
    summary.append("Most influential parameter (peak infected): "
                   f"{ranking[0][1]}")
    write_lines(summary_path, summary)
    return summary


def _parent(path):
    import os
    return os.path.dirname(os.path.abspath(path))
