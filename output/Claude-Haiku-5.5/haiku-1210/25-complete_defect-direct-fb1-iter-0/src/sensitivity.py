"""Basic parameter sensitivity analysis of the SEIR model."""

from pathlib import Path

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel
from validation import require_positive

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma")
PERTURBATION_FACTORS = (0.8, 0.9, 1.0, 1.1, 1.2)


def _summarise_run(result, N):
    """Extract peak and final-size statistics from one SEIR run."""
    I = result["I"]
    peak = int(np.argmax(I))
    return {
        "peak_I": float(I[peak]),
        "peak_day": float(result["time"][peak]),
        "final_size": float(result["R"][-1] / N),
    }


def run_sensitivity(base_config, parameters=SENSITIVITY_PARAMETERS,
                    factors=PERTURBATION_FACTORS):
    """Vary each parameter by the given factors and record the response.

    Returns a DataFrame with one row per (parameter, factor) and an elasticity
    of the peak infectious count: relative change / relative parameter change.
    """
    base = dict(base_config)
    rows = []
    for param in parameters:
        if param not in base:
            raise ValueError(f"unknown parameter for sensitivity analysis: {param}")
        base_value = require_positive(param, base[param])
        for factor in factors:
            run_cfg = dict(base)
            run_cfg[param] = base_value * float(factor)
            model = SEIRModel(run_cfg)
            stats = _summarise_run(model.run_simulation(), model.N)
            rows.append({
                "parameter": param,
                "factor": float(factor),
                "value": run_cfg[param],
                "R0_basic": model.R0_basic,
                **stats,
            })

    df = pd.DataFrame(rows)
    elasticities = []
    for _, row in df.iterrows():
        base_peak = df[(df["parameter"] == row["parameter"]) & (df["factor"] == 1.0)]["peak_I"]
        if row["factor"] == 1.0 or base_peak.empty or base_peak.iloc[0] == 0:
            elasticities.append(0.0 if row["factor"] == 1.0 else float("nan"))
            continue
        rel_out = (row["peak_I"] - base_peak.iloc[0]) / base_peak.iloc[0]
        rel_in = row["factor"] - 1.0
        elasticities.append(float(rel_out / rel_in))
    df["elasticity_peak_I"] = elasticities
    return df


def write_sensitivity_outputs(df, csv_path, summary_path):
    """Save the sensitivity table as CSV and a short textual summary."""
    csv_path = Path(csv_path)
    summary_path = Path(summary_path)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(csv_path, index=False)

    lines = ["Sensitivity analysis of the SEIR model (peak infectious count)",
             "=" * 62]
    ranking = []
    for param in df["parameter"].unique():
        sub = df[df["parameter"] == param]
        finite = sub["elasticity_peak_I"].replace([np.inf, -np.inf], np.nan).dropna()
        mean_abs = float(finite.abs().mean()) if not finite.empty else float("nan")
        ranking.append((mean_abs, param))
        lines.append(
            f"{param}: peak_I range [{sub['peak_I'].min():.4f}, {sub['peak_I'].max():.4f}], "
            f"mean |elasticity| = {mean_abs:.4f}"
        )
    valid = [item for item in ranking if not np.isnan(item[0])]
    if valid:
        most = max(valid)[1]
        lines.append("")
        lines.append(f"Most influential parameter on peak size: {most}")
    text = "\n".join(lines) + "\n"
    summary_path.write_text(text, encoding="utf-8")
    return text
