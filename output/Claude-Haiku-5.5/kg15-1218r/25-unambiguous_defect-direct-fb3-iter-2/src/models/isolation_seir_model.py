"""Seven-state SEIR model with isolation measures.

States: S (susceptible), E (exposed), I (infectious), Sq (susceptible in isolation),
Eq (exposed in isolation), H (hospitalised) and R (removed).

Transitions (rates are per day):
    S  -> E   : beta * S * I / N         (infection)
    S  -> Sq  : q * S                    (susceptible isolation)
    Sq -> S   : lambda_val * Sq          (release from susceptible isolation)
    E  -> I   : sigma * E                (incubation ends)
    E  -> Eq  : alpha * E                (exposed isolation)
    Eq -> R   : gamma * Eq               (isolated exposed individuals cleared)
    I  -> H   : deltaI * I               (hospitalisation)
    I  -> R   : gammaI * I               (recovery of infectious individuals)
    H  -> R   : deltaH * H               (recovery from hospital)

A rate of 0 disables the corresponding transition.
"""

import logging

import numpy as np

from config import ISOLATION_DEFAULTS
from models.integrator import rk4_integrate
from validation import (
    check_days,
    check_non_negative,
    check_population_split,
    check_positive,
    check_result_consistency,
    check_time_step,
)

logger = logging.getLogger(__name__)

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")


class IsolationSEIRModel:
    """SEIR model extended with susceptible and exposed isolation and hospital treatment."""

    def __init__(self, config=None):
        params = dict(ISOLATION_DEFAULTS)
        if config is not None:
            params.update(config)
        self.N = check_positive("N", params["N"])
        self.beta = check_non_negative("beta", params["beta"])
        self.sigma = check_non_negative("sigma", params["sigma"])
        self.gamma = check_non_negative("gamma", params["gamma"])
        self.q = check_non_negative("q", params["q"])
        self.deltaI = check_non_negative("deltaI", params["deltaI"])
        self.gammaI = check_non_negative("gammaI", params["gammaI"])
        self.lambda_val = check_non_negative("lambda_val", params["lambda_val"])
        self.deltaH = check_non_negative("deltaH", params["deltaH"])
        self.alpha = check_non_negative("alpha", params["alpha"])
        self.initial = {
            name: check_non_negative(f"{name}0", params[f"{name}0"]) for name in STATE_NAMES
        }
        self.days = check_days(params["days"])
        self.dt = check_time_step(params["dt"])
        check_population_split(self.N, {f"{k}0": v for k, v in self.initial.items()})
        self.time = None
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None

    def _derivatives(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the seven-state system (order follows STATE_NAMES)."""
        s, e, i, sq, eq, h, _ = y
        infection = self.beta * s * i / self.N
        to_sq = self.q * s
        from_sq = self.lambda_val * sq
        progression = self.sigma * e
        to_eq = self.alpha * e
        eq_recovery = self.gamma * eq
        hospitalisation = self.deltaI * i
        recovery_i = self.gammaI * i
        recovery_h = self.deltaH * h
        d_s = -infection - to_sq + from_sq
        d_e = infection - progression - to_eq
        d_i = progression - hospitalisation - recovery_i
        d_sq = to_sq - from_sq
        d_eq = to_eq - eq_recovery
        d_h = hospitalisation - recovery_h
        d_r = recovery_i + eq_recovery + recovery_h
        return np.array([d_s, d_e, d_i, d_sq, d_eq, d_h, d_r])

    def solve_ode(self) -> None:
        """Integrate the system and store daily arrays in the attributes
        S, E, I, Sq, Eq, H, R (and the day numbers in ``time``)."""
        y0 = [self.initial[name] for name in STATE_NAMES]
        traj = rk4_integrate(self._derivatives, y0, self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = traj[:, 0]
        self.E = traj[:, 1]
        self.I = traj[:, 2]
        self.Sq = traj[:, 3]
        self.Eq = traj[:, 4]
        self.H = traj[:, 5]
        self.R = traj[:, 6]
        check_result_consistency(
            {name: getattr(self, name) for name in STATE_NAMES},
            total=self.N,
            compartments=STATE_NAMES,
        )
