"""Seven-state SEIR model with isolation and hospital treatment.

States: S (susceptible), E (exposed), I (infectious), Sq (susceptible in
isolation), Eq (exposed in isolation), H (hospitalised), R (recovered).

Transitions (rates are per day):
    S  -> E   beta * S * I / N          (infection)
    S  -> Sq  q * S * I                 (isolation of susceptibles)
    Sq -> S   alpha                     (release from isolation)
    E  -> I   sigma                     (incubation ends)
    E  -> Eq  lambda_val                (exposed isolation)
    Eq -> I   deltaH                    (isolated exposed are detected/progress)
    I  -> H   deltaI                    (hospitalisation)
    I  -> R   gamma                     (natural recovery)
    H  -> R   gammaI                    (hospital recovery)
A rate of 0 disables the corresponding transition.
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
    "beta": 0.3,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.2,
    "deltaH": 0.1,
    "alpha": 0.1,
    "S0": None,
    "E0": 0,
    "I0": 1,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}

RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI", "lambda_val", "deltaH", "alpha")
INITIAL_KEYS = ("E0", "I0", "Sq0", "Eq0", "H0", "R0")


def validate_isolation_config(cfg: dict) -> list:
    """Return a list of parameter error messages (empty when valid)."""
    values, errors = parse_numeric(cfg, ["N", "S0", *RATE_KEYS, *INITIAL_KEYS])
    errors.extend(time_errors(cfg.get("days"), cfg.get("dt")))
    if errors:
        return errors
    total = values["N"]
    if total <= 0 or total != int(total):
        errors.append(f"population N must be a positive integer, got {total:g}")
    for key in RATE_KEYS:
        if values[key] < 0:
            errors.append(f"negative rate: {key} must be >= 0, got {values[key]:g}")
    for key in ("deltaI", "gammaI", "deltaH", "alpha", "lambda_val", "gamma", "sigma"):
        if values[key] > 10.0:
            errors.append(f"out-of-range rate: {key}={values[key]:g} exceeds 10 per day")
    errors.extend(
        validate_compartments(
            total,
            {
                "S": values["S0"],
                "E": values["E0"],
                "I": values["I0"],
                "Sq": values["Sq0"],
                "Eq": values["Eq0"],
                "H": values["H0"],
                "R": values["R0"],
            },
        )
    )
    return errors


class IsolationSEIRModel(EpidemicModel):
    """Seven-state SEIR model with isolation compartments and hospital treatment."""

    def __init__(self, config=None) -> None:
        self.config = fill_default_susceptible(merge_config(DEFAULT_CONFIG, config), INITIAL_KEYS)
        raise_if_errors(validate_isolation_config(self.config))
        cfg = self.config
        super().__init__("IsolationSEIR", cfg["days"], cfg["dt"])
        self.N = int(cfg["N"])
        self.total_population = self.N
        self.transmission_rate = float(cfg["beta"])
        self.sigma = float(cfg["sigma"])
        self.gamma = float(cfg["gamma"])
        self.isolation_rate = float(cfg["q"])
        self.deltaI = float(cfg["deltaI"])
        self.gammaI = float(cfg["gammaI"])
        self.lambda_val = float(cfg["lambda_val"])
        self.deltaH = float(cfg["deltaH"])
        self.alpha = float(cfg["alpha"])
        self.initial_state = np.array(
            [cfg["S0"], cfg["E0"], cfg["I0"], cfg["Sq0"], cfg["Eq0"], cfg["H0"], cfg["R0"]],
            dtype=float,
        )
        # Filled by solve_ode()
        self.time = None
        self.S = None
        self.E = None
        self.I = None
        self.Sq = None
        self.Eq = None
        self.H = None
        self.R = None

    def _derivatives(self, state) -> np.ndarray:
        s, e, i, sq, eq, h, r = state
        n = self.N
        infection = self.transmission_rate * s * i / n
        isolate_s = self.isolation_rate * s * i
        release_sq = self.alpha * sq
        progress = self.sigma * e
        isolate_e = self.lambda_val * e
        detect_eq = self.deltaH * eq
        hospitalize = self.deltaI * i
        recover = self.gamma * i
        recover_h = self.gammaI * h
        d_s = -infection - isolate_s + release_sq
        d_e = infection - progress - isolate_e
        d_i = progress + detect_eq - hospitalize - recover
        d_sq = isolate_s - release_sq
        d_eq = isolate_e - detect_eq
        d_h = hospitalize - recover_h
        d_r = recover + recover_h
        return np.array([d_s, d_e, d_i, d_sq, d_eq, d_h, d_r])

    def solve_ode(self) -> None:
        """Integrate the seven-state system; sets S, E, I, Sq, Eq, H, R and time."""
        history = self.integrate(self._derivatives, self.initial_state)
        self.time = np.arange(self.days + 1)
        (self.S, self.E, self.I, self.Sq, self.Eq, self.H, self.R) = (
            history[:, k].copy() for k in range(7)
        )
