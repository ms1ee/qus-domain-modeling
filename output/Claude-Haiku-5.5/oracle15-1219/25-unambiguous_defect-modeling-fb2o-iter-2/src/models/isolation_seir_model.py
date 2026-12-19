"""Seven-state SEIR model with susceptible isolation, exposed isolation and hospital treatment.

States: S (susceptible), E (exposed), I (infectious), Sq (susceptible in isolation),
Eq (exposed in isolation), H (hospitalised), R (removed).

Flows (rate parameters from the configuration):
    S  -> E   beta * S * I / N         (infection)
    S  -> Sq  q * S                    (susceptible isolation)
    Sq -> S   lambda_val * Sq          (release from susceptible isolation)
    E  -> I   sigma * E                (incubation ends)
    E  -> Eq  alpha * E                (exposed isolation)
    Eq -> R   gamma * Eq               (isolated exposed individuals clear the infection)
    I  -> H   deltaI * I               (hospitalisation)
    I  -> R   gammaI * I               (recovery without hospitalisation)
    H  -> R   deltaH * H               (recovery in hospital)

A rate of zero disables the corresponding flow.
"""

import numpy as np

from models.base_model import Model
from models.numerics import check_number, check_time_settings, rk4_integrate

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.3,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.02,
    "deltaH": 0.05,
    "alpha": 0.2,
    "S0": 9999,
    "E0": 0,
    "I0": 1,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")


class IsolationSEIRModel(Model):
    """SEIR model extended with isolation compartments and hospital treatment."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.N = check_number("N", cfg["N"], minimum=0, strict=True)
        self.beta = check_number("beta", cfg["beta"], minimum=0)
        self.sigma = check_number("sigma", cfg["sigma"], minimum=0)
        self.gamma = check_number("gamma", cfg["gamma"], minimum=0)
        self.q = check_number("q (isolation rate)", cfg["q"], minimum=0)
        self.deltaI = check_number("deltaI (hospitalisation rate)", cfg["deltaI"], minimum=0)
        self.gammaI = check_number("gammaI (recovery rate)", cfg["gammaI"], minimum=0)
        self.lambda_val = check_number("lambda_val", cfg["lambda_val"], minimum=0)
        self.deltaH = check_number("deltaH", cfg["deltaH"], minimum=0)
        self.alpha = check_number("alpha (exposed isolation rate)", cfg["alpha"], minimum=0)
        self.initial = {
            "S": check_number("S0", cfg["S0"], minimum=0),
            "E": check_number("E0", cfg["E0"], minimum=0),
            "I": check_number("I0", cfg["I0"], minimum=0),
            "Sq": check_number("Sq0", cfg["Sq0"], minimum=0),
            "Eq": check_number("Eq0", cfg["Eq0"], minimum=0),
            "H": check_number("H0", cfg["H0"], minimum=0),
            "R": check_number("R0", cfg["R0"], minimum=0),
        }
        if sum(self.initial.values()) > self.N * (1.0 + 1e-9):
            raise ValueError("initial state sums exceed the total population N")
        self.days, self.dt = check_time_settings(cfg["days"], cfg["dt"])
        self.time = None
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None
        super().__init__("IsolationSEIR", self.N, self.days)

    def _initial_state(self):
        return np.array([self.initial[name] for name in STATE_NAMES], dtype=float)

    def _derivative(self, y):
        """Right-hand side of the seven-state system."""
        s, e, i, sq, eq, h, rec = y
        f_se = self.beta * s * i / self.N
        f_s_sq = self.q * s
        f_sq_s = self.lambda_val * sq
        f_ei = self.sigma * e
        f_e_eq = self.alpha * e
        f_eq_r = self.gamma * eq
        f_ih = self.deltaI * i
        f_ir = self.gammaI * i
        f_hr = self.deltaH * h
        return np.array([
            -f_se - f_s_sq + f_sq_s,
            f_se - f_ei - f_e_eq,
            f_ei - f_ih - f_ir,
            f_s_sq - f_sq_s,
            f_e_eq - f_eq_r,
            f_ih - f_hr,
            f_ir + f_hr + f_eq_r,
        ])

    def solve_ode(self):
        """Solve the system and set the attributes S, E, I, Sq, Eq, H, R and time.

        Returns the same data as a dict for convenience.
        """
        traj = rk4_integrate(self._derivative, self._initial_state(), self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S, self.E, self.I = traj[:, 0], traj[:, 1], traj[:, 2]
        self.Sq, self.Eq, self.H, self.R = traj[:, 3], traj[:, 4], traj[:, 5], traj[:, 6]
        return {"time": self.time, "S": self.S, "E": self.E, "I": self.I,
                "Sq": self.Sq, "Eq": self.Eq, "H": self.H, "R": self.R}
