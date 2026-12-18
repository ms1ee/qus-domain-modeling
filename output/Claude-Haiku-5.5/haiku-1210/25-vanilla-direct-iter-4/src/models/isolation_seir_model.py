"""Improved SEIR model with isolation (quarantine) and hospital treatment.

Compartments: S, E, I, Sq (isolated susceptible), Eq (isolated exposed),
H (hospitalised), R.

Flows (nine rate-driven flows; a zero rate disables the flow):
    S  -> E   beta * S * I / N         (infection)
    S  -> Sq  q * S                    (isolation of susceptibles)
    Sq -> S   alpha * Sq               (release from isolation)
    E  -> I   sigma * E                (onset of infectiousness)
    E  -> Eq  lambda_val * E           (isolation of exposed individuals)
    Eq -> I   sigma * Eq               (isolated exposed become infectious)
    Eq -> R   gamma * Eq               (recovery of isolated exposed)
    I  -> H   deltaI * I               (hospitalisation)
    I  -> R   gammaI * I               (recovery of non-hospitalised infected)
    H  -> R   deltaH * H               (recovery of hospitalised patients)

The seven core state transitions of the PRD are the seven flows that move
individuals between the seven compartments along the disease pathway; alpha,
gamma and the isolated-exposed route complete the isolation mechanism.
"""
import numpy as np

from models.integrators import rk4_integrate
from models.validation import (
    check_initial_conditions,
    check_non_negative,
    check_population,
    check_rate,
    check_time_parameters,
)

HUBEI_POPULATION = 58_500_000

DEFAULT_CONFIG = {
    "N": HUBEI_POPULATION,
    "beta": 0.3,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.05,
    "alpha": 0.1,
    "S0": HUBEI_POPULATION - 200,
    "E0": 100,
    "I0": 100,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}

RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI", "lambda_val", "deltaH", "alpha")
STATE_KEYS = ("S", "E", "I", "Sq", "Eq", "H", "R")


class IsolationSEIRModel:
    """Seven-compartment SEIR model with isolation and hospitalisation."""

    def __init__(self, config=None):
        cfg = {**DEFAULT_CONFIG, **(config or {})}
        self.config = cfg
        self.N = check_population(cfg["N"])
        for key in RATE_KEYS:
            setattr(self, key, check_rate(f"rate {key}", cfg[key]))

        self.initial = {}
        for key in STATE_KEYS:
            self.initial[key] = check_non_negative(f"initial count {key}0", cfg[f"{key}0"])
        check_initial_conditions(
            self.N, **{f"{key}0": self.initial[key] for key in STATE_KEYS}
        )
        self.days, self.steps_per_day = check_time_parameters(cfg["days"], cfg["dt"])
        self.dt = float(cfg["dt"])

        # Filled by solve_ode()
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None
        self.time = None

    def _derivative(self, y):
        """Right-hand side of the isolation SEIR equations."""
        s, e, i, sq, eq, h, r = y
        infection = self.beta * s * i / self.N
        to_isolation_s = self.q * s
        release_sq = self.alpha * sq
        to_isolation_e = self.lambda_val * e
        onset = self.sigma * e
        onset_iso = self.sigma * eq
        recover_eq = self.gamma * eq
        hospitalise = self.deltaI * i
        recover_i = self.gammaI * i
        recover_h = self.deltaH * h

        return np.array(
            [
                -infection - to_isolation_s + release_sq,                       # S
                infection - onset - to_isolation_e,                              # E
                onset + onset_iso - hospitalise - recover_i,                     # I
                to_isolation_s - release_sq,                                     # Sq
                to_isolation_e - onset_iso - recover_eq,                         # Eq
                hospitalise - recover_h,                                         # H
                recover_i + recover_h + recover_eq,                              # R
            ]
        )

    def solve_ode(self):
        """Integrate the model and store daily arrays in the attributes S ... R."""
        y0 = [self.initial[key] for key in STATE_KEYS]
        traj = rk4_integrate(self._derivative, y0, self.days, self.steps_per_day)
        for index, key in enumerate(STATE_KEYS):
            setattr(self, key, traj[:, index].copy())
        self.time = np.arange(self.days + 1)
