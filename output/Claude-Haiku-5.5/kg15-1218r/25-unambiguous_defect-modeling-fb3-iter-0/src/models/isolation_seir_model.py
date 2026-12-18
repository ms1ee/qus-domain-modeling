"""Seven-state SEIR model with isolation, hospitalisation and recovery.

States: S, E, I, Sq (susceptible in isolation), Eq (exposed in isolation),
H (hospital treatment), R.

Transitions (per-day rates):
    S  -> E    beta * S * I / N     infection (only I transmits)
    E  -> I    sigma * E            end of incubation
    E  -> Eq   alpha * E            exposed isolation
    S  -> Sq   q * S                susceptible isolation
    Sq -> S    lambda_val * Sq      release from susceptible isolation
    I  -> R    gamma * I            recovery at home
    I  -> H    deltaI * I           hospitalisation of infectious cases
    Eq -> H    deltaH * Eq          hospitalisation of isolated exposed cases
    H  -> R    gammaI * H           recovery in hospital

A rate of 0 disables the corresponding transition.
"""

import numpy as np

from models._numerics import (
    check_number,
    check_positive_int,
    check_time_step,
    integrate_rk4,
    merge_config,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.4,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.02,
    "deltaH": 0.05,
    "alpha": 0.05,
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


class IsolationSEIRModel:
    """SEIR model extended with isolation compartments and hospital treatment."""

    def __init__(self, config):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.config = cfg
        self.N = check_positive_int("N", cfg["N"])
        self.beta = check_number("beta", cfg["beta"], minimum=0.0)
        self.sigma = check_number("sigma", cfg["sigma"], minimum=0.0)
        self.gamma = check_number("gamma", cfg["gamma"], minimum=0.0)
        self.q = check_number("q", cfg["q"], minimum=0.0)
        self.deltaI = check_number("deltaI", cfg["deltaI"], minimum=0.0)
        self.gammaI = check_number("gammaI", cfg["gammaI"], minimum=0.0)
        self.lambda_val = check_number("lambda_val", cfg["lambda_val"], minimum=0.0)
        self.deltaH = check_number("deltaH", cfg["deltaH"], minimum=0.0)
        self.alpha = check_number("alpha", cfg["alpha"], minimum=0.0)
        self.E0 = check_number("E0", cfg["E0"], minimum=0.0)
        self.I0 = check_number("I0", cfg["I0"], minimum=0.0)
        self.Sq0 = check_number("Sq0", cfg["Sq0"], minimum=0.0)
        self.Eq0 = check_number("Eq0", cfg["Eq0"], minimum=0.0)
        self.H0 = check_number("H0", cfg["H0"], minimum=0.0)
        self.R0 = check_number("R0", cfg["R0"], minimum=0.0)
        others = self.E0 + self.I0 + self.Sq0 + self.Eq0 + self.H0 + self.R0
        s0 = cfg["S0"] if cfg["S0"] is not None else self.N - others
        self.S0 = check_number("S0", s0, minimum=0.0)
        if self.S0 + others > self.N + 1e-9:
            raise ValueError("initial compartments must not exceed N")
        self.days = check_positive_int("days", cfg["days"])
        self.dt = check_time_step(cfg["dt"])
        # Filled by solve_ode().
        self.time = None
        self.S = None
        self.E = None
        self.I = None
        self.Sq = None
        self.Eq = None
        self.H = None
        self.R = None

    def _rhs(self, y):
        """Right-hand side for y = [S, E, I, Sq, Eq, H, R]."""
        s, e, i, sq, eq, h, _ = y
        infection = self.beta * s * i / self.N
        ds = -infection - self.q * s + self.lambda_val * sq
        de = infection - (self.sigma + self.alpha) * e
        di = self.sigma * e - (self.gamma + self.deltaI) * i
        dsq = self.q * s - self.lambda_val * sq
        deq = self.alpha * e - self.deltaH * eq
        dh = self.deltaI * i + self.deltaH * eq - self.gammaI * h
        dr = self.gamma * i + self.gammaI * h
        return np.array([ds, de, di, dsq, deq, dh, dr])

    def solve_ode(self):
        """Integrate the seven-state system and store one value per day.

        Sets the attributes S, E, I, Sq, Eq, H, R (numpy arrays, length days + 1)
        and time (day index array).
        """
        y0 = [self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0]
        traj = integrate_rk4(self._rhs, y0, self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = traj[:, 0].copy()
        self.E = traj[:, 1].copy()
        self.I = traj[:, 2].copy()
        self.Sq = traj[:, 3].copy()
        self.Eq = traj[:, 4].copy()
        self.H = traj[:, 5].copy()
        self.R = traj[:, 6].copy()

    def results(self):
        """Return the solved trajectories as a dict (call solve_ode first)."""
        if self.S is None:
            raise RuntimeError("solve_ode() must be called before results()")
        return {
            "time": self.time, "S": self.S, "E": self.E, "I": self.I,
            "Sq": self.Sq, "Eq": self.Eq, "H": self.H, "R": self.R,
        }
