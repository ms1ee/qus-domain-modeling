"""SEIR model with isolation mechanisms (seven compartments).

Compartments: S, E, I, Sq (isolated susceptible), Eq (isolated exposed),
H (hospitalised), R.

Transitions (rates per day):
    S  -> E   : beta * S * I / N           (infection)
    S  -> Sq  : q * S * I                  (isolation of susceptibles after contact)
    Sq -> S   : lambda_val * Sq            (release from isolation)
    E  -> I   : sigma * E                  (onset of infectiousness)
    E  -> Eq  : q * E * I                  (isolation of exposed individuals)
    Eq -> E   : alpha * Eq                 (release of exposed individuals)
    Eq -> R   : gamma * Eq                 (clearance of isolated exposed)
    I  -> H   : deltaI * I                 (hospitalisation)
    I  -> R   : gammaI * I                 (recovery without hospitalisation)
    H  -> R   : deltaH * H                 (discharge from hospital)

A rate of 0 disables the corresponding transition (lambda_val, deltaH, alpha).
"""

from __future__ import annotations

import numpy as np

from validation import ensure_valid, validate_model_inputs
from .common import integrate_rk4, merge_config

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.3,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.01,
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

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")


class IsolationSEIRModel:
    """Seven-compartment SEIR model with isolation of susceptible and exposed people."""

    def __init__(self, config=None):
        """Create the model.

        Args:
            config: Mapping with keys N, beta, sigma, gamma, q, deltaI, gammaI,
                lambda_val, deltaH, alpha, S0, E0, I0, Sq0, Eq0, H0, R0, days, dt.
                Missing keys take the defaults in ``DEFAULT_CONFIG``.

        Raises:
            ValueError: If parameters or initial conditions are invalid.
        """
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = cfg["N"]
        self.beta = cfg["beta"]
        self.sigma = cfg["sigma"]
        self.gamma = cfg["gamma"]
        self.q = cfg["q"]
        self.deltaI = cfg["deltaI"]
        self.gammaI = cfg["gammaI"]
        self.lambda_val = cfg["lambda_val"]
        self.deltaH = cfg["deltaH"]
        self.alpha = cfg["alpha"]
        self.initial = np.array([cfg["S0"], cfg["E0"], cfg["I0"], cfg["Sq0"],
                                 cfg["Eq0"], cfg["H0"], cfg["R0"]], dtype=float)
        self.days = cfg["days"]
        self.dt = cfg["dt"]
        ensure_valid(validate_model_inputs(
            "IsolationSEIR", self.N,
            {"beta": self.beta, "sigma": self.sigma, "gamma": self.gamma, "q": self.q,
             "deltaI": self.deltaI, "gammaI": self.gammaI, "lambda_val": self.lambda_val,
             "deltaH": self.deltaH, "alpha": self.alpha},
            dict(zip(STATE_NAMES, self.initial)),
            self.days, self.dt,
        ))
        # Result arrays, populated by solve_ode().
        self.time = None
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None

    def _deriv(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the seven-compartment system."""
        s, e, i, sq, eq, h, _ = y
        n = self.N
        f_inf = self.beta * s * i / n
        f_sq_in = self.q * s * i
        f_sq_out = self.lambda_val * sq
        f_onset = self.sigma * e
        f_eq_in = self.q * e * i
        f_eq_out = self.alpha * eq
        f_eq_rec = self.gamma * eq
        f_hosp = self.deltaI * i
        f_rec_i = self.gammaI * i
        f_rec_h = self.deltaH * h
        d_s = -f_inf - f_sq_in + f_sq_out
        d_e = f_inf - f_onset - f_eq_in + f_eq_out
        d_i = f_onset - f_hosp - f_rec_i
        d_sq = f_sq_in - f_sq_out
        d_eq = f_eq_in - f_eq_out - f_eq_rec
        d_h = f_hosp - f_rec_h
        d_r = f_rec_i + f_rec_h + f_eq_rec
        return np.array([d_s, d_e, d_i, d_sq, d_eq, d_h, d_r])

    def solve_ode(self) -> None:
        """Integrate the system and store one value per day in the state attributes.

        After calling, the attributes ``S, E, I, Sq, Eq, H, R`` and ``time``
        hold numpy arrays of length ``days + 1``.
        """
        data = integrate_rk4(self._deriv, self.initial, self.days, self.dt)
        self.time = np.arange(int(self.days) + 1, dtype=float)
        self.S, self.E, self.I, self.Sq, self.Eq, self.H, self.R = (
            data[:, k].copy() for k in range(len(STATE_NAMES)))

    def get_results(self) -> dict:
        """Return the solved trajectories as a dictionary (solves if needed)."""
        if self.S is None:
            self.solve_ode()
        return {"time": self.time, "S": self.S, "E": self.E, "I": self.I,
                "Sq": self.Sq, "Eq": self.Eq, "H": self.H, "R": self.R}
