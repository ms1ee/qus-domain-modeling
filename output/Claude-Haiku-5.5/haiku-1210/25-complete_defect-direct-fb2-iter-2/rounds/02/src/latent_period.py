"""Comparison of models with and without infectiousness during the incubation period."""

from __future__ import annotations

import numpy as np

from config import DEFAULT_LATENT_CONFIG, DEFAULT_SEIR_CONFIG, merge_config
from file_utils import write_text
from models.numerics import rk4_integrate
from models.seir_model import SEIRModel
from validation import check_non_negative


def _resolve_seir_config(config: dict | None) -> dict:
    user_config = config if config is not None else {}
    cfg = merge_config(DEFAULT_SEIR_CONFIG, config)
    if "S0" not in user_config:
        cfg["S0"] = cfg["N"] - cfg["E0"] - cfg["I0"] - cfg["R0"]
    return cfg


def simulate_latent_infectiousness(config: dict | None, infectiousness_factor: float) -> dict:
    """SEIR variant in which exposed individuals transmit with relative weight f.

    Force of infection: beta * S * (I + f * E) / N.
    f = 0 reproduces the standard SEIR model.
    """
    cfg = _resolve_seir_config(config)
    factor = check_non_negative("infectiousness_factor", infectiousness_factor)
    N = float(cfg["N"])
    beta = float(cfg["beta"])
    sigma = float(cfg["sigma"])
    gamma = float(cfg["gamma"])

    def derivative(state: np.ndarray) -> np.ndarray:
        s, e, i, _ = state
        force = beta * s * (i + factor * e) / N
        return np.array([-force, force - sigma * e, sigma * e - gamma * i, gamma * i])

    y0 = [cfg["S0"], cfg["E0"], cfg["I0"], cfg["R0"]]
    trajectory = rk4_integrate(derivative, y0, int(cfg["days"]), float(cfg["dt"]))
    return {
        "time": np.arange(trajectory.shape[0], dtype=float),
        "S": trajectory[:, 0].copy(),
        "E": trajectory[:, 1].copy(),
        "I": trajectory[:, 2].copy(),
        "R": trajectory[:, 3].copy(),
    }


def compare_latent_infectiousness(
    config: dict | None = None,
    factors=None,
    output_path=None,
) -> dict:
    """Compare SEIR variants with different infectiousness during the incubation period.

    The effective reproduction number is R0_eff = beta * (1/gamma + f/sigma), which
    reduces to beta/gamma for f = 0.

    Returns
    -------
    dict
        "rows": list of per-factor summaries; "max_abs_difference_factor0_vs_SEIR":
        largest absolute difference in I between the f=0 variant and SEIRModel.
    """
    cfg = _resolve_seir_config(config)
    if factors is None:
        factors = DEFAULT_LATENT_CONFIG["factors"]
    factors = [float(f) for f in factors]
    if not factors:
        raise ValueError("at least one infectiousness factor is required")

    reference = SEIRModel(cfg).run_simulation()
    N = float(cfg["N"])
    beta = float(cfg["beta"])
    sigma = float(cfg["sigma"])
    gamma = float(cfg["gamma"])

    rows = []
    max_diff = None
    for factor in factors:
        sim = simulate_latent_infectiousness(cfg, factor)
        if factor == 0.0:
            max_diff = float(np.max(np.abs(sim["I"] - reference["I"])))
        infected = sim["I"]
        peak = int(np.argmax(infected))
        r0_eff = float("nan")
        if sigma > 0 and gamma > 0:
            r0_eff = beta * (1.0 / gamma + factor / sigma)
        rows.append(
            {
                "infectiousness_factor": factor,
                "R0_effective": r0_eff,
                "peak_infected": float(infected[peak]),
                "peak_day": peak,
                "final_attack_rate": float((N - sim["S"][-1]) / N),
                "final_recovered": float(sim["R"][-1]),
            }
        )

    result = {"rows": rows, "max_abs_difference_factor0_vs_SEIR": max_diff}

    if output_path is not None:
        lines = [
            "Latent-period infectiousness comparison (SEIR variants)",
            f"Parameters: N={N:.0f}, beta={beta}, sigma={sigma}, gamma={gamma}, "
            f"days={int(cfg['days'])}",
            "Force of infection = beta*S*(I + f*E)/N; f is the relative infectiousness of exposed individuals.",
            "",
            f"{'f':>6}{'R0_eff':>10}{'peak I':>12}{'peak day':>10}{'attack rate':>14}{'final R':>12}",
        ]
        for row in rows:
            lines.append(
                f"{row['infectiousness_factor']:>6.2f}{row['R0_effective']:>10.4f}"
                f"{row['peak_infected']:>12.4f}{row['peak_day']:>10d}"
                f"{row['final_attack_rate']:>14.6%}{row['final_recovered']:>12.4f}"
            )
        lines.append("")
        if max_diff is not None:
            lines.append(
                f"Consistency check: max |I(f=0) - SEIRModel I| = {max_diff:.3e}"
            )
        lines.append(
            "Infectious exposed individuals (f>0) increase the effective reproduction "
            "number and therefore the attack rate."
        )
        write_text(output_path, "\n".join(lines))

    return result
