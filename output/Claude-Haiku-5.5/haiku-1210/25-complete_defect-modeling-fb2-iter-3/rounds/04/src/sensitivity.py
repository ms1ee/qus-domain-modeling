"""One-at-a-time sensitivity analysis of the SEIR model."""

from __future__ import annotations

import logging
import math
from pathlib import Path
from typing import Iterable, List, Mapping, Tuple, Union

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel
from report import write_lines

logger = logging.getLogger(__name__)

PARAMETERS = ("beta", "sigma", "gamma")


def _summarize(result: Mapping[str, np.ndarray]) -> Tuple[float, int, float]:
    """Return (peak infectious count, peak day, final recovered count)."""
    infected = np.asarray(result["I"], dtype=float)
    peak_day = int(np.argmax(infected))
    return float(infected[peak_day]), peak_day, float(result["R"][-1])


def _relative_change(value: float, base: float) -> float:
    """Percentage change of value relative to base (NaN if base is zero)."""
    if base == 0.0:
        return math.nan
    return (value - base) / base * 100.0


def run_sensitivity_analysis(base_config: Mapping, change_percents: Iterable[float],
                             csv_path: Union[str, Path],
                             summary_path: Union[str, Path]) -> pd.DataFrame:
    """Perturb beta, sigma and gamma by the given percentages and record output impacts."""
    base_result = SEIRModel(base_config).run_simulation()
    base_peak, _base_day, base_final = _summarize(base_result)
    changes = sorted({float(c) for c in change_percents} | {0.0})

    rows = []
    for parameter in PARAMETERS:
        base_value = float(base_config[parameter])
        for change in changes:
            config = dict(base_config)
            config[parameter] = base_value * (1.0 + change / 100.0)
            try:
                peak, peak_day, final = _summarize(SEIRModel(config).run_simulation())
            except ValueError as exc:
                logger.warning("sensitivity case %s %+g%% skipped: %s", parameter, change, exc)
                continue
            rows.append({
                "parameter": parameter,
                "change_percent": change,
                "parameter_value": config[parameter],
                "peak_infected": peak,
                "peak_day": peak_day,
                "final_recovered": final,
                "peak_impact_percent": _relative_change(peak, base_peak),
                "final_size_impact_percent": _relative_change(final, base_final),
            })

    table = pd.DataFrame(rows)
    csv_file = Path(csv_path)
    csv_file.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(csv_file, index=False, float_format="%.6g")

    lines = ["Sensitivity analysis summary (SEIR, one parameter at a time)", "=" * 60,
             f"Baseline peak infectious = {base_peak:.2f}, baseline final recovered = {base_final:.2f}",
             "Sensitivity index = mean absolute relative change of peak infectious count",
             ""]
    indices = {}
    for parameter in PARAMETERS:
        subset = table[(table["parameter"] == parameter) & (table["change_percent"] != 0.0)]
        values = subset["peak_impact_percent"].abs().dropna()
        indices[parameter] = float(values.mean()) if not values.empty else math.nan
        lines.append(f"{parameter:<8s} sensitivity index = {indices[parameter]:.3f} %")
    valid = {k: v for k, v in indices.items() if not math.isnan(v)}
    if valid:
        most = max(valid, key=valid.get)
        lines.append("")
        lines.append(f"Most influential parameter on peak infection: {most}")
    write_lines(summary_path, lines)
    return table
