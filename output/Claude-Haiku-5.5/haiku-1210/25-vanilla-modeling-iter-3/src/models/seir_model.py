"""SEIR (Susceptible-Exposed-Infectious-Recovered) epidemic model.

Dynamics with contact rate r:
    force = beta * r * S * (I + eps * E) / N
    dS/dt = -force
    dE/dt =  force - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I
The optional parameter eps (``exposed_infectiousness``, default 0) lets exposed
individuals transmit during the incubation period; eps = 0 gives the standard model.
Basic reproduction number: R0 = beta * r / gamma.
"""

from __future__ import annotations

import numpy as np

from models.base_model import (
    EpidemicModel,
    fill_default_susceptible,
    merge_config,
    parse_numeric,
    raise_if_errors,
    time_errors,
    validate_compartments,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20.0,
    "S0": None,          # None -> N - E0 - I0 - R0 (PRD: S0 = N - 1 with E0 = 0, I0 = 1)
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 0.1,
    "exposed_infectiousness": 0.0,
}

INITIAL_KEYS = ("E0", "I0", "R0")


def validate_seir_config(cfg: dict) -> list:
    """Return a list of parameter error messages (empty when valid)."""
    keys = ["N", "beta", "sigma", "gamma", "r", "S0", "E0", "I0", "R0", "exposed_infectiousness"]
    values, errors = parse_numeric(cfg, keys)
    errors.extend(time_errors(cfg.get("days"), cfg.get("dt")))
    if errors:
        return errors
    total = values["N"]
    if total <= 0 or total != int(total):
        errors.append(f"population N must be a positive integer, got {total:g}")
    for key in ("beta", "r"):
        if values[key] < 0:
            errors.append(f"negative rate: {key} must be >= 0, got {values[key]:g}")
    if values["sigma"] <= 0:
        errors.append(f"sigma must be > 0 (mean latent period is 1/sigma), got {values['sigma']:g}")
    if values["gamma"] == 0:
        errors.append("division by zero: gamma = 0 makes R0 = beta*r/gamma undefined")
    elif values["gamma"] < 0:
        errors.append(f"negative recovery rate: gamma must be > 0, got {values['gamma']:g}")
    if not 0.0 <= values["exposed_infectiousness"] <= 1.0:
        errors.append("out-of-range: exposed_infectiousness must lie in [0, 1]")
    errors.extend(
        validate_compartments(
            total,
            {"S": values["S0"], "E": values["E0"], "I": values["I0"], "R": values["R0"]},
        )
    )
    return errors


class SEIRModel(EpidemicModel):
    """SEIR model with RK4 integration and an optional infectious latent period."""

    def __init__(self, config=None) -> None:
        self.config = fill_default_susceptible(merge_config(DEFAULT_CONFIG, config), INITIAL_KEYS)
        raise_if_errors(validate_seir_config(self.config))
        cfg = self.config
        super().__init__("SEIR", cfg["days"], cfg["dt"])
        self.N = int(cfg["N"])
        self.total_population = self.N
        self.transmission_rate = float(cfg["beta"])
        self.incubation_rate = float(cfg["sigma"])
        self.recovery_rate = float(cfg["gamma"])
        self.contact_rate = float(cfg["r"])
        self.exposed_infectiousness = float(cfg["exposed_infectiousness"])
        self.S0 = float(cfg["S0"])
        self.E0 = float(cfg["E0"])
        self.I0 = float(cfg["I0"])
        self.R0_initial = float(cfg["R0"])
        self.R0_basic = self.transmission_rate * self.contact_rate / self.recovery_rate

    def _derivatives(self, state) -> np.ndarray:
        s, e, i, _r = state
        force = (
            self.transmission_rate
            * self.contact_rate
            * s
            * (i + self.exposed_infectiousness * e)
            / self.N
        )
        progression = self.incubation_rate * e
        recovery = self.recovery_rate * i
        return np.array([-force, force - progression, progression - recovery, recovery])

    def run_simulation(self) -> dict:
        """Simulate ``days`` days; returns S, E, I, R, time and the basic reproduction number."""
        history = self.integrate(
            self._derivatives, [self.S0, self.E0, self.I0, self.R0_initial]
        )
        return {
            "time": np.arange(self.days + 1),
            "S": history[:, 0].copy(),
            "E": history[:, 1].copy(),
            "I": history[:, 2].copy(),
            "R": history[:, 3].copy(),
            "R0_basic": float(self.R0_basic),
        }
