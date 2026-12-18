"""Seven-state SEIR model with isolation and hospitalization.

States: S (susceptible), E (exposed), I (infectious), Sq (susceptible in
isolation), Eq (exposed in isolation), H (hospitalized), R (removed).

Transitions and rates (flow = rate * source compartment):
    S  -> E   beta * S * I / N     infection
    S  -> Sq  q * S                susceptible isolation
    Sq -> S   lambda_val * Sq      release from susceptible isolation
    E  -> I   sigma * E            onset of infectiousness
    E  -> Eq  gamma * E            exposed isolation
    Eq -> I   alpha * Eq           progression of isolated exposed individuals
    I  -> H   deltaI * I           hospitalization
    I  -> R   gammaI * I           recovery of infectious individuals
    H  -> R   deltaH * H           recovery of hospitalized individuals

Setting a rate to 0 disables that transition. Nine transitions connect the seven states.
"""

from __future__ import annotations

from numbers import Real

import numpy as np

from models.common import integrate_ode, merge_config
from validation import ParameterValidator

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.5,
    "sigma": 0.2,
    "gamma": 0.05,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.02,
    "deltaH": 0.05,
    "alpha": 0.1,
    "S0": 9990,
    "E0": 0,
    "I0": 10,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}

RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI", "lambda_val", "deltaH", "alpha")


def no_isolation_config(config) -> dict:
    """Return a copy of ``config`` with every isolation transition disabled.

    Disabled: susceptible isolation (q), release (lambda_val), exposed isolation
    (gamma) and isolated-exposed progression (alpha). Hospitalization is kept.
    """
    cfg = merge_config(DEFAULT_CONFIG, config)
    cfg.update({"q": 0.0, "gamma": 0.0, "lambda_val": 0.0, "alpha": 0.0})
    return cfg


class IsolationSEIRModel:
    """Seven-state isolation SEIR model solved as an ODE system."""

    OUTPUT_IMAGE = "isolation_comparison.png"

    def __init__(self, config):
        cfg = merge_config(DEFAULT_CONFIG, config)
        # If S0 is not given, derive it so that the seven compartments sum to N.
        if config is not None and "S0" not in config and isinstance(cfg["N"], Real):
            cfg["S0"] = (cfg["N"] - cfg["E0"] - cfg["I0"] - cfg["Sq0"]
                         - cfg["Eq0"] - cfg["H0"] - cfg["R0"])
        for key in DEFAULT_CONFIG:
            setattr(self, key, cfg[key])
        self.state_transition_count = 9
        self.output_image = self.OUTPUT_IMAGE
        self.time = None
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None
        self._validate()

    def _validate(self) -> None:
        """Raise ValueError listing every anomaly in the configuration."""
        validator = ParameterValidator("isolation_seir_rules", "parameter_anomaly")
        validator.check_population(self.N)
        for key in RATE_KEYS:
            validator.check_range(key, getattr(self, key), 0.0, 10.0)
        validator.check_initial_conditions(self.N, {
            "S0": self.S0, "E0": self.E0, "I0": self.I0, "Sq0": self.Sq0,
            "Eq0": self.Eq0, "H0": self.H0, "R0": self.R0,
        })
        validator.check_time(self.days, self.dt)
        validator.raise_if_invalid("isolation SEIR")

    def _rhs(self, _t, y):
        """Right-hand side of the seven-state system."""
        S, E, I, Sq, Eq, H, R = y
        N = float(self.N)
        f_infection = self.beta * S * I / N
        f_iso_susceptible = self.q * S
        f_release = self.lambda_val * Sq
        f_onset = self.sigma * E
        f_iso_exposed = self.gamma * E
        f_iso_progress = self.alpha * Eq
        f_hospital = self.deltaI * I
        f_recover_i = self.gammaI * I
        f_recover_h = self.deltaH * H
        return [
            -f_infection - f_iso_susceptible + f_release,
            f_infection - f_onset - f_iso_exposed,
            f_onset + f_iso_progress - f_hospital - f_recover_i,
            f_iso_susceptible - f_release,
            f_iso_exposed - f_iso_progress,
            f_hospital - f_recover_h,
            f_recover_i + f_recover_h,
        ]

    def solve_ode(self) -> None:
        """Integrate the system and set attributes S, E, I, Sq, Eq, H, R and time."""
        self._validate()
        y0 = [self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0]
        y = integrate_ode(self._rhs, y0, int(self.days), float(self.dt))
        self.time = np.arange(int(self.days) + 1)
        self.S, self.E, self.I, self.Sq, self.Eq, self.H, self.R = y
