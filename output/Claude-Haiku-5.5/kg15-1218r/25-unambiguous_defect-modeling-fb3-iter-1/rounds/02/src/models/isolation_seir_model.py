"""Isolation-enhanced SEIR model.

Compartments (seven states):
    S   susceptible            Sq  susceptible in isolation
    E   exposed (latent)       Eq  exposed in isolation
    I   infectious             H   hospital treatment
    R   recovered

Transitions (rates are per day):
    S  -> E   beta * S * I / N        (infection)
    S  -> Sq  q * S                   (susceptible isolation)
    Sq -> S   lambda_val * Sq         (release from isolation)
    E  -> I   sigma * E               (onset of infectiousness)
    E  -> Eq  alpha * E               (exposed isolation)
    Eq -> I   sigma * Eq              (isolated exposed become infectious)
    Eq -> H   deltaH * Eq             (isolated exposed hospitalised)
    I  -> H   deltaI * I              (hospitalisation)
    I  -> R   gammaI * I              (recovery without hospital)
    H  -> R   gamma * H               (recovery in hospital)
A rate of 0 disables the corresponding transition.
"""

import logging

import numpy as np

from models.base_model import EpidemicModel, integrate_rk4, merge_config
from validation import (
    check_non_negative,
    check_population_balance,
    check_positive,
    check_result_consistency,
    check_time_settings,
)

logger = logging.getLogger(__name__)

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.3,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.02,
    "alpha": 0.1,
    "S0": 9999,
    "E0": 0,
    "I0": 1,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 1.0,
}


class IsolationSEIRModel(EpidemicModel):
    """Seven-compartment SEIR model with isolation and hospital treatment."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        if config is None or "S0" not in config:
            cfg["S0"] = cfg["N"] - sum(cfg[k] for k in ("E0", "I0", "Sq0", "Eq0", "H0", "R0"))
        self.N = check_positive("N", cfg["N"])
        self.beta = check_non_negative("beta", cfg["beta"])
        self.sigma = check_non_negative("sigma", cfg["sigma"])
        self.gamma = check_non_negative("gamma", cfg["gamma"])
        self.q = check_non_negative("q", cfg["q"])
        self.deltaI = check_non_negative("deltaI", cfg["deltaI"])
        self.gammaI = check_non_negative("gammaI", cfg["gammaI"])
        self.lambda_val = check_non_negative("lambda_val", cfg["lambda_val"])
        self.deltaH = check_non_negative("deltaH", cfg["deltaH"])
        self.alpha = check_non_negative("alpha", cfg["alpha"])
        initial_keys = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")
        self.initial_state = np.array(
            [check_non_negative(k, cfg[k]) for k in initial_keys], dtype=float
        )
        check_population_balance(self.initial_state.sum(), self.N)
        days, dt = check_time_settings(cfg["days"], cfg["dt"])
        super().__init__("IsolationSEIR", days, dt)
        for name in STATE_NAMES:
            setattr(self, name, None)
        self.time = None

    def _derivatives(self, state):
        """Right-hand side of the seven-state system."""
        s, e, i, sq, eq, h, r = state
        infection = self.beta * s * i / self.N
        q_in = self.q * s
        release = self.lambda_val * sq
        exposed_isolation = self.alpha * e
        return np.array([
            -infection - q_in + release,                       # S
            infection - self.sigma * e - exposed_isolation,    # E
            self.sigma * e + self.sigma * eq
            - (self.gammaI + self.deltaI) * i,                 # I
            q_in - release,                                    # Sq
            exposed_isolation - (self.sigma + self.deltaH) * eq,  # Eq
            self.deltaI * i + self.deltaH * eq - self.gamma * h,  # H
            self.gammaI * i + self.gamma * h,                  # R
        ])

    def solve_ode(self):
        """Integrate the system and store one value per day in the attributes
        S, E, I, Sq, Eq, H, R (numpy arrays) and ``time``."""
        trajectory = integrate_rk4(
            self._derivatives, self.initial_state, self.simulation_days, self.time_step
        )
        for index, name in enumerate(STATE_NAMES):
            setattr(self, name, trajectory[:, index].copy())
        self.time = np.arange(self.simulation_days + 1, dtype=float)
        for issue in check_result_consistency(self.as_dict(), self.N, keys=STATE_NAMES):
            logger.warning("Isolation SEIR consistency issue: %s", issue)

    def as_dict(self):
        """Return the solved trajectories as a dictionary (None if not solved)."""
        result = {name: getattr(self, name) for name in STATE_NAMES}
        result["time"] = self.time
        return result
