"""Improved SEIR model with isolation of susceptible and exposed people and hospital treatment."""
from __future__ import annotations

import logging

import numpy as np
from scipy.integrate import solve_ivp

from models.base import Model, merge_config, rk4_integrate
from validation import validate_or_raise

logger = logging.getLogger(__name__)

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")


class IsolationSEIRModel(Model):
    """Seven-compartment SEIR model with isolation and hospitalisation.

    Compartments: S, E, I, Sq (isolated susceptible), Eq (isolated exposed),
    H (hospitalised), R (recovered).

    Transitions (flow rates):
      S  -> E  : beta * S * I / N         (contact infection)
      S  -> Sq : q * S * I                (isolation of susceptibles)
      Sq -> S  : alpha * Sq               (release of isolated susceptibles)
      E  -> I  : sigma * E                (onset of infectiousness)
      E  -> Eq : lambda_val * E           (isolation of exposed people)
      Eq -> R  : gamma * Eq               (recovery of isolated exposed people)
      I  -> H  : deltaI * I               (hospitalisation)
      I  -> R  : gammaI * I               (recovery without hospitalisation)
      H  -> R  : deltaH * H               (discharge from hospital)
    A rate of 0 disables the corresponding transition.
    The system is solved with an adaptive, tight-tolerance integrator; RK4 is used
    as a fallback if the adaptive solver fails.
    """

    DEFAULTS = {
        "N": 10000,
        "beta": 0.3,
        "sigma": 0.2,
        "gamma": 0.1,
        "q": 1e-6,
        "deltaI": 0.13,
        "gammaI": 0.007,
        "lambda_val": 0.05,
        "deltaH": 0.05,
        "alpha": 0.01,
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

    def __init__(self, config=None) -> None:
        cfg = merge_config(self.DEFAULTS, config,
                           derived_from=["E0", "I0", "Sq0", "Eq0", "H0", "R0"])
        validate_or_raise("ISOLATION", cfg)
        super().__init__("Isolation-SEIR", cfg["days"], cfg["dt"])
        self.N = int(round(cfg["N"]))
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        for key in ("beta", "sigma", "gamma", "q", "deltaI", "gammaI",
                    "lambda_val", "deltaH", "alpha"):
            setattr(self, key, float(cfg[key]))
        self.initial_state = np.array(
            [float(cfg[k]) for k in ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")])
        self.time = None
        for name in STATE_NAMES:
            setattr(self, name, None)

    def _derivative(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the seven-compartment system (mass conserving)."""
        y = np.maximum(np.asarray(y, dtype=float), 0.0)
        S, E, I, Sq, Eq, H, R = y
        f_infect = self.beta * S * I / self.N
        f_iso_s = self.q * S * I
        f_release = self.alpha * Sq
        f_onset = self.sigma * E
        f_iso_e = self.lambda_val * E
        f_recover_eq = self.gamma * Eq
        f_hosp = self.deltaI * I
        f_recover_i = self.gammaI * I
        f_discharge = self.deltaH * H
        dS = -f_infect - f_iso_s + f_release
        dE = f_infect - f_onset - f_iso_e
        dI = f_onset - f_hosp - f_recover_i
        dSq = f_iso_s - f_release
        dEq = f_iso_e - f_recover_eq
        dH = f_hosp - f_discharge
        dR = f_recover_i + f_discharge + f_recover_eq
        return np.array([dS, dE, dI, dSq, dEq, dH, dR])

    def _integrate(self) -> np.ndarray:
        """Return states of shape (days+1, 7) sampled at integer days."""
        t_eval = np.arange(self.days + 1, dtype=float)
        try:
            sol = solve_ivp(lambda _t, y: self._derivative(y), (0.0, float(self.days)),
                            self.initial_state, t_eval=t_eval, method="LSODA",
                            rtol=1e-9, atol=1e-9)
            if sol.success and sol.y.shape[1] == self.days + 1:
                return np.maximum(sol.y.T, 0.0)
            logger.warning("Adaptive solver did not succeed (%s); using RK4", sol.message)
        except Exception as exc:  # numerical fallback
            logger.warning("Adaptive solver failed (%s); using RK4", exc)
        return rk4_integrate(self._derivative, self.initial_state, self.days, self.dt)

    def solve_ode(self) -> dict:
        """Integrate the system and set the attributes S, E, I, Sq, Eq, H, R and time.

        Returns the same data as a dictionary for convenience.
        """
        states = self._integrate()
        if not np.all(np.isfinite(states)):
            raise RuntimeError("isolation model produced non-finite values")
        self.time = np.arange(self.days + 1, dtype=float)
        for index, name in enumerate(STATE_NAMES):
            setattr(self, name, states[:, index].copy())
        return self.to_dict()

    def to_dict(self) -> dict:
        """Return the latest solution as a dictionary of arrays."""
        if self.time is None:
            raise RuntimeError("solve_ode() must be called first")
        data = {"time": self.time}
        for name in STATE_NAMES:
            data[name] = getattr(self, name)
        return data

    def run_simulation(self) -> dict:
        """Alias of solve_ode()."""
        return self.solve_ode()
