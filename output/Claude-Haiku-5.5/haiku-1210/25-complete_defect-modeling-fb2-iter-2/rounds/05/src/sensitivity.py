"""Basic parameter sensitivity analysis for the SEIR model (PRD 2.5)."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Dict, List, Mapping, Sequence

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel

logger = logging.getLogger(__name__)

DEFAULT_PARAMETERS = ("beta", "sigma", "gamma")
DEFAULT_VARIATIONS = (-0.2, -0.1, 0.1, 0.2)
OUTPUT_COLUMNS = [
    "parameter",
    "variation_percent",
    "value",
    "peak_infectious",
    "peak_day",
    "final_recovered",
    "final_susceptible",
    "R0_basic",
]


def simulate_seir(config: Mapping[str, object]) -> Dict[str, float]:
    """Run an SEIR simulation and return summary metrics."""
    result = SEIRModel(dict(config)).run_simulation()
    infectious = result["I"]
    peak_index = int(np.argmax(infectious))
    return {
        "peak_infectious": float(infectious[peak_index]),
        "peak_day": float(result["time"][peak_index]),
        "final_recovered": float(result["R"][-1]),
        "final_susceptible": float(result["S"][-1]),
        "R0_basic": float(result["R0_basic"]),
    }


def run_seir_sensitivity(
    base_config: Mapping[str, object],
    parameters: Sequence[str] = DEFAULT_PARAMETERS,
    variations: Sequence[float] = DEFAULT_VARIATIONS,
) -> pd.DataFrame:
    """Vary each parameter by the given relative amounts and record outputs.

    Returns:
        DataFrame with one baseline row and one row per parameter/variation.
    """
    base = dict(base_config)
    for name in parameters:
        if name not in base:
            raise ValueError(f"parameter {name!r} missing from base configuration")
    rows = []
    baseline = simulate_seir(base)
    rows.append(
        {
            "parameter": "baseline",
            "variation_percent": 0.0,
            "value": np.nan,
            **baseline,
        }
    )
    for name in parameters:
        base_value = float(base[name])
        for variation in variations:
            config = dict(base)
            config[name] = base_value * (1.0 + variation)
            metrics = simulate_seir(config)
            rows.append(
                {
                    "parameter": name,
                    "variation_percent": 100.0 * variation,
                    "value": config[name],
                    **metrics,
                }
            )
    return pd.DataFrame(rows, columns=OUTPUT_COLUMNS)


def write_sensitivity_csv(frame: pd.DataFrame, path) -> Path:
    """Write the sensitivity table as CSV."""
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(file_path, index=False, float_format="%.6g")
    return file_path


def write_sensitivity_summary(frame: pd.DataFrame, path) -> List[str]:
    """Write elasticities (relative output change per relative input change).

    The elasticity is computed for the largest positive variation of each
    parameter against the baseline run.

    Returns:
        the lines written to the file.
    """
    baseline = frame[frame["parameter"] == "baseline"].iloc[0]
    lines = [
        "Sensitivity analysis summary (SEIR model)",
        "=" * 45,
        f"Baseline: peak infectious={baseline['peak_infectious']:.6g}, "
        f"peak day={baseline['peak_day']:.6g}, "
        f"final recovered={baseline['final_recovered']:.6g}, "
        f"R0={baseline['R0_basic']:.6g}",
        "",
        "Elasticities (relative change of output / relative change of parameter):",
    ]
    for name in sorted(set(frame["parameter"]) - {"baseline"}):
        subset = frame[frame["parameter"] == name]
        positive = subset[subset["variation_percent"] > 0]
        if positive.empty or baseline["peak_infectious"] == 0:
            continue
        row = positive.sort_values("variation_percent").iloc[-1]
        delta = row["variation_percent"] / 100.0
        peak_elasticity = (
            (row["peak_infectious"] - baseline["peak_infectious"])
            / baseline["peak_infectious"]
        ) / delta
        size_base = baseline["final_recovered"]
        size_elasticity = (
            ((row["final_recovered"] - size_base) / size_base) / delta
            if size_base
            else float("nan")
        )
        lines.append(
            f"  {name}: peak infectious elasticity={peak_elasticity:.4f}, "
            f"final size elasticity={size_elasticity:.4f}"
        )
    lines.append("")
    lines.append(
        "An elasticity near 0 means the output is insensitive to the parameter;"
        " larger magnitudes mean stronger influence."
    )
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return lines
