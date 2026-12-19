"""Comparison of SEIR outcomes with and without infectiousness in the latent
(exposed) period."""

import logging

import numpy as np

from file_utils import write_lines
from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULTS
from models.seir_model import SEIRModel

logger = logging.getLogger(__name__)

LATENT_FACTORS = (0.0, 0.5, 1.0)


def run_latent_period_comparison(base_config, output_path,
                                 factors=LATENT_FACTORS):
    """Run SEIR scenarios with different latent infectiousness.

    ``factors`` gives the infectiousness of exposed individuals relative to
    infectious ones (0 = not infectious). Writes a text report and returns the
    list of result rows.
    """
    base = dict(SEIR_DEFAULTS)
    base.update(base_config or {})
    rows = []
    for factor in factors:
        cfg = dict(base, latent_infectivity=float(factor))
        model = SEIRModel(cfg)
        result = model.run_simulation()
        infected = result["I"]
        peak_idx = int(np.argmax(infected))
        rows.append({
            "latent_infectivity": float(factor),
            "R0_basic": float(result["R0_basic"]),
            "peak_infected": float(infected[peak_idx]),
            "peak_day": float(result["time"][peak_idx]),
            "peak_exposed": float(result["E"].max()),
            "final_size": float(model.N - result["S"][-1]),
        })

    lines = ["Latent period infectiousness comparison",
             "latent_infectivity = infectiousness of exposed individuals "
             "relative to infectious ones (0 = not infectious).", ""]
    header = (f"{'latent_infectivity':>20}{'R0':>10}{'peak_I':>14}"
              f"{'peak_day':>10}{'peak_E':>14}{'final_size':>14}")
    lines.append(header)
    for row in rows:
        lines.append(f"{row['latent_infectivity']:>20.2f}"
                     f"{row['R0_basic']:>10.3f}"
                     f"{row['peak_infected']:>14.2f}"
                     f"{row['peak_day']:>10.1f}"
                     f"{row['peak_exposed']:>14.2f}"
                     f"{row['final_size']:>14.2f}")
    lines.append("")
    if len(rows) >= 2:
        delta = rows[-1]["final_size"] - rows[0]["final_size"]
        lines.append("Change in final epidemic size when exposed individuals "
                     f"are infectious: {delta:+.2f}")
    write_lines(output_path, lines)
    return rows
