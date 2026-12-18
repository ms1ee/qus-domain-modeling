"""Seven-compartment SEIR model with isolation (quarantine) and hospitalisation.

Compartments: S, E, I, Sq (isolated susceptible), Eq (isolated exposed), H (hospitalised), R.

Transitions:
    S  -> E   beta * S * I / N     (infection)
    S  -> Sq  q * S                (isolation of susceptibles)
    Sq -> S   alpha * Sq           (release from isolation; alpha = 0 disables)
    E  -> I   sigma * E            (onset of infectiousness)
    E  -> Eq  lambda_val * E       (isolation of exposed; 0 disables)
    Eq -> R   gamma * Eq           (recovery of isolated exposed)
    I  -> H   deltaI * I           (hospitalisation)
    I  -> R   gammaI * I           (recovery without hospitalisation)
    H  -> R   deltaH * H           (recovery in hospital; 0 disables)
"""

from __future__ import annotations

import numpy as np

from models.common import (
    check_days,
    check_non_negative,
    check_positive,
    merge_config,
    rk4_integrate,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.6,
    "sigma": 0.1,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.05,
    "alpha": 0.02,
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


class IsolationSEIRModel:
    """Isolation SEIR model; see module docstring for the transition structure.

    Attributes set by :meth:`solve_ode`: S, E, I, Sq, Eq, H, R, time (numpy arrays).
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = int(check_positive("N", cfg["N"]))
        self.beta = check_non_negative("beta", cfg["beta"])
        self.sigma = check_non_negative("sigma", cfg["sigma"])
        self.gamma = check_non_negative("gamma", cfg["gamma"])
        self.q = check_non_negative("q", cfg["q"])
        self.deltaI = check_non_negative("deltaI", cfg["deltaI"])
        self.gammaI = check_non_negative("gammaI", cfg["gammaI"])
        self.lambda_val = check_non_negative("lambda_val", cfg["lambda_val"])
        self.deltaH = check_non_negative("deltaH", cfg["deltaH"])
        self.alpha = check_non_negative("alpha", cfg["alpha"])
        self.E0 = check_non_negative("E0", cfg["E0"])
        self.I0 = check_non_negative("I0", cfg["I0"])
        self.Sq0 = check_non_negative("Sq0", cfg["Sq0"])
        self.Eq0 = check_non_negative("Eq0", cfg["Eq0"])
        self.H0 = check_non_negative("H0", cfg["H0"])
        self.R0 = check_non_negative("R0", cfg["R0"])
        if cfg["S0"] is None:
            self.S0 = float(self.N) - (
                self.E0 + self.I0 + self.Sq0 + self.Eq0 + self.H0 + self.R0
            )
        else:
            self.S0 = check_non_negative("S0", cfg["S0"])
        total = self.S0 + self.E0 + self.I0 + self.Sq0 + self.Eq0 + self.H0 + self.R0
        if self.S0 < 0 or abs(total - self.N) > 1e-6:
            raise ValueError("initial compartments must sum to N and S0 must be non-negative")
        self.days = check_days(cfg["days"])
        self.dt = check_positive("dt", cfg["dt"])
        self.time = None
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None

    def _rhs(self):
        """Return the right-hand side function of the 7-compartment ODE system."""
        n_pop = float(self.N)
        beta, sigma, gamma = self.beta, self.sigma, self.gamma
        q, deltaI, gammaI = self.q, self.deltaI, self.gammaI
        lam, deltaH, alpha = self.lambda_val, self.deltaH, self.alpha

        def rhs(y):
            s, e, i, sq, eq, h, _ = y
            infection = beta * s * i / n_pop
            d_s = -infection - q * s + alpha * sq
            d_e = infection - sigma * e - lam * e
            d_i = sigma * e - deltaI * i - gammaI * i
            d_sq = q * s - alpha * sq
            d_eq = lam * e - gamma * eq
            d_h = deltaI * i - deltaH * h
            d_r = gammaI * i + deltaH * h + gamma * eq
            return np.array([d_s, d_e, d_i, d_sq, d_eq, d_h, d_r])

        return rhs

    def solve_ode(self) -> None:
        """Integrate the system and store one value per day in the attributes S..R and time."""
        y0 = [self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0]
        traj = rk4_integrate(self._rhs(), y0, self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = traj[:, 0].copy()
        self.E = traj[:, 1].copy()
        self.I = traj[:, 2].copy()
        self.Sq = traj[:, 3].copy()
        self.Eq = traj[:, 4].copy()
        self.H = traj[:, 5].copy()
        self.R = traj[:, 6].copy()
