"""Seven-state SEIR model with susceptible isolation, exposed isolation and hospitalisation.

States: S, E, I, Sq (isolated susceptible), Eq (isolated exposed),
        H (hospitalised), R (removed).

Transitions (rates are per day):
    S  -> E    beta * S * I / N           (infection)
    S  -> Sq   q * S                      (susceptible isolation)
    Sq -> S    lambda_val * Sq            (release from isolation)
    E  -> I    sigma * E                  (onset of infectiousness)
    E  -> Eq   q * E                      (exposed isolation)
    Eq -> H    deltaH * Eq                (hospitalisation of isolated exposed)
    Eq -> R    alpha * Eq                 (clearance of isolated exposed)
    I  -> R    gamma * I                  (recovery)
    I  -> H    deltaI * I                 (hospitalisation)
    H  -> R    gammaI * H                 (recovery in hospital)
A rate of 0 disables the corresponding transition.
"""

import numpy as np

from .utils import (check_initial_total, require_non_negative, require_positive,
                    resolve_time_grid, rk4_integrate)

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")
RATE_NAMES = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI",
              "lambda_val", "deltaH", "alpha")

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.25,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.02,
    "alpha": 0.05,
    "S0": 9990,
    "E0": 5,
    "I0": 5,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 1.0,
}


class IsolationSEIRModel:
    """Seven-state SEIR model with isolation and hospital treatment."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.config = cfg
        self.N = require_positive("N", cfg["N"])
        for name in RATE_NAMES:
            setattr(self, name, require_non_negative(name, cfg[name]))
        initial = {}
        for name in STATE_NAMES:
            initial[name] = require_non_negative(f"{name}0", cfg[f"{name}0"])
        self.initial_states = initial
        check_initial_total(self.N, {f"{k}0": v for k, v in initial.items()})
        self.days, self.steps_per_day = resolve_time_grid(cfg["days"], cfg["dt"])
        self.time = np.arange(self.days + 1, dtype=float)
        for name in STATE_NAMES:
            setattr(self, name, None)

    def _rhs(self, t, y):
        S, E, I, Sq, Eq, H, R = y
        f_infection = self.beta * S * I / self.N
        f_iso_s_in = self.q * S
        f_iso_s_out = self.lambda_val * Sq
        f_onset = self.sigma * E
        f_iso_e_in = self.q * E
        f_eq_h = self.deltaH * Eq
        f_eq_r = self.alpha * Eq
        f_recover = self.gamma * I
        f_hosp = self.deltaI * I
        f_h_r = self.gammaI * H

        dS = -f_infection - f_iso_s_in + f_iso_s_out
        dE = f_infection - f_onset - f_iso_e_in
        dI = f_onset - f_recover - f_hosp
        dSq = f_iso_s_in - f_iso_s_out
        dEq = f_iso_e_in - f_eq_h - f_eq_r
        dH = f_hosp + f_eq_h - f_h_r
        dR = f_recover + f_eq_r + f_h_r
        return np.array([dS, dE, dI, dSq, dEq, dH, dR])

    def solve_ode(self):
        """Integrate the system and set attributes S, E, I, Sq, Eq, H, R (daily arrays)."""
        y0 = [self.initial_states[name] for name in STATE_NAMES]
        traj = rk4_integrate(self._rhs, y0, self.days, self.steps_per_day)
        for idx, name in enumerate(STATE_NAMES):
            setattr(self, name, traj[:, idx])
        return None

    def run_simulation(self):
        """Convenience wrapper returning all state arrays and the time axis."""
        self.solve_ode()
        result = {name: getattr(self, name) for name in STATE_NAMES}
        result["time"] = self.time
        return result
