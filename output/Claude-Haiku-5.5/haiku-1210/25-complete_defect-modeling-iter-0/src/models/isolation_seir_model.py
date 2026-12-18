"""Seven-state SEIR model with isolation and hospital treatment.

States: S (susceptible), E (exposed), I (infectious), Sq (isolated
susceptible), Eq (isolated exposed), H (hospitalised), R (removed).

Transitions (all rates per day):
    S  -> E   beta * S * I / N        infection
    S  -> Sq  q * S                   isolation of susceptibles
    Sq -> S   lambda_val * Sq         release from isolation
    E  -> I   sigma * E               progression to infectious
    E  -> Eq  q * E                   isolation of exposed
    Eq -> I   alpha * Eq              isolated exposed become infectious
    Eq -> R   deltaH * Eq             isolated exposed cleared
    I  -> H   deltaI * I              hospitalisation
    I  -> R   gammaI * I              recovery without hospital
    H  -> R   gamma * H               hospital discharge

A rate of zero disables the corresponding transition.
"""

from typing import Dict

import numpy as np

from models.common import check_days, check_number, integrate_ode, merge_config

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.3,
    "sigma": 0.1,
    "gamma": 0.03,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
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
    "dt": 1.0,
}

RATE_NAMES = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI",
              "lambda_val", "deltaH", "alpha")
STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")


def isolation_rhs(t, y, p):
    """Right-hand side of the seven-state isolation model.

    p is a dictionary of rates and the total population N.
    """
    s, e, i, sq, eq, h, r = y
    infection = p["beta"] * s * i / p["N"]
    f_s_to_sq = p["q"] * s
    f_sq_to_s = p["lambda_val"] * sq
    f_e_to_i = p["sigma"] * e
    f_e_to_eq = p["q"] * e
    f_eq_to_i = p["alpha"] * eq
    f_eq_to_r = p["deltaH"] * eq
    f_i_to_h = p["deltaI"] * i
    f_i_to_r = p["gammaI"] * i
    f_h_to_r = p["gamma"] * h

    ds = -infection - f_s_to_sq + f_sq_to_s
    de = infection - f_e_to_i - f_e_to_eq
    di = f_e_to_i + f_eq_to_i - f_i_to_h - f_i_to_r
    dsq = f_s_to_sq - f_sq_to_s
    deq = f_e_to_eq - f_eq_to_i - f_eq_to_r
    dh = f_i_to_h - f_h_to_r
    dr = f_eq_to_r + f_i_to_r + f_h_to_r
    return [ds, de, di, dsq, deq, dh, dr]


class IsolationSEIRModel:
    """Seven-state SEIR model with isolation of susceptible and exposed people."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = check_number("N", cfg["N"], minimum=0, strict=True)
        for name in RATE_NAMES:
            setattr(self, name, check_number(name, cfg[name], minimum=0))
        self.E0 = check_number("E0", cfg["E0"], minimum=0)
        self.I0 = check_number("I0", cfg["I0"], minimum=0)
        self.Sq0 = check_number("Sq0", cfg["Sq0"], minimum=0)
        self.Eq0 = check_number("Eq0", cfg["Eq0"], minimum=0)
        self.H0 = check_number("H0", cfg["H0"], minimum=0)
        self.R0 = check_number("R0", cfg["R0"], minimum=0)
        s0 = cfg["S0"]
        if s0 is None:
            s0 = self.N - self.E0 - self.I0 - self.Sq0 - self.Eq0 - self.H0 - self.R0
        self.S0 = check_number("S0", s0, minimum=0)
        total = self.S0 + self.E0 + self.I0 + self.Sq0 + self.Eq0 + self.H0 + self.R0
        if total > self.N + 1e-9:
            raise ValueError("initial compartments must not exceed N")
        self.days, self.dt = check_days(cfg["days"], cfg["dt"])
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = None
        self.E = None
        self.I = None
        self.Sq = None
        self.Eq = None
        self.H = None
        self.R = None

    def _parameters(self) -> Dict[str, float]:
        params = {name: getattr(self, name) for name in RATE_NAMES}
        params["N"] = self.N
        return params

    def solve_ode(self):
        """Integrate the model and set the state arrays S, E, I, Sq, Eq, H, R."""
        y0 = [self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0]
        trajectory = integrate_ode(isolation_rhs, y0, self.days, self.dt,
                                   args=(self._parameters(),))
        for index, name in enumerate(STATE_NAMES):
            setattr(self, name, trajectory[:, index].copy())
