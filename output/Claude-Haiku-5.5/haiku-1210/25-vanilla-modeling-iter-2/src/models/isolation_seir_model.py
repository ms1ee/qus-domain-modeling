"""Improved SEIR model with isolation (quarantine) and hospital treatment.

Seven compartments: S, E, I, Sq (isolated susceptible), Eq (isolated exposed),
H (hospitalised) and R. Transitions:
    S -> E   beta*S*I/N          S -> Sq  q*S*I         Sq -> S  gamma*Sq
    E -> I   sigma*E             E -> Eq  lambda_val*E  Eq -> I  alpha*Eq
    I -> H   deltaI*I            I -> R   gammaI*I      H  -> R  deltaH*H
A rate of 0 disables the corresponding transition.
"""

import numpy as np

from models.common import integrate_daily, merge_config, to_float, to_int, validate_time

DEFAULT_CONFIG = {
    "N": 1000000,
    "beta": 0.3,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.1,
    "deltaH": 0.05,
    "alpha": 0.1,
    "S0": None,          # None -> N - E0 - I0 - Sq0 - Eq0 - H0 - R0
    "E0": 50,
    "I0": 100,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 1.0,
}


class IsolationSEIRModel:
    """Seven-state SEIR model with isolation and hospitalisation."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = to_int("N", cfg["N"], minimum=1)
        self.beta = to_float("beta", cfg["beta"], minimum=0.0)
        self.sigma = to_float("sigma", cfg["sigma"], minimum=0.0)
        self.gamma = to_float("gamma", cfg["gamma"], minimum=0.0)
        self.q = to_float("q", cfg["q"], minimum=0.0)
        self.deltaI = to_float("deltaI", cfg["deltaI"], minimum=0.0)
        self.gammaI = to_float("gammaI", cfg["gammaI"], minimum=0.0)
        self.lambda_val = to_float("lambda_val", cfg["lambda_val"], minimum=0.0)
        self.deltaH = to_float("deltaH", cfg["deltaH"], minimum=0.0)
        self.alpha = to_float("alpha", cfg["alpha"], minimum=0.0)
        self.E0 = to_int("E0", cfg["E0"], minimum=0)
        self.I0 = to_int("I0", cfg["I0"], minimum=0)
        self.Sq0 = to_int("Sq0", cfg["Sq0"], minimum=0)
        self.Eq0 = to_int("Eq0", cfg["Eq0"], minimum=0)
        self.H0 = to_int("H0", cfg["H0"], minimum=0)
        self.R0 = to_int("R0", cfg["R0"], minimum=0)
        if cfg["S0"] is None:
            self.S0 = self.N - self.E0 - self.I0 - self.Sq0 - self.Eq0 - self.H0 - self.R0
        else:
            self.S0 = to_int("S0", cfg["S0"], minimum=0)
        total = (self.S0 + self.E0 + self.I0 + self.Sq0 + self.Eq0 + self.H0 + self.R0)
        if total != self.N:
            raise ValueError(f"abnormal initial conditions: compartments sum to {total}, "
                             f"which must equal N = {self.N}")
        self.days, self.dt = validate_time(cfg["days"], cfg["dt"])
        self.initial_state = np.array([self.S0, self.E0, self.I0, self.Sq0,
                                       self.Eq0, self.H0, self.R0], dtype=float)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None

    def _derivative(self, y):
        """Right-hand side of the seven-state system."""
        S, E, I, Sq, Eq, H, R = y
        infection = self.beta * S * I / self.N          # S -> E
        contact_isolation = self.q * S * I              # S -> Sq
        release = self.gamma * Sq                       # Sq -> S
        progression = self.sigma * E                    # E -> I
        exposed_isolation = self.lambda_val * E         # E -> Eq
        isolated_progression = self.alpha * Eq          # Eq -> I
        hospitalisation = self.deltaI * I               # I -> H
        recovery = self.gammaI * I                      # I -> R
        discharge = self.deltaH * H                     # H -> R
        dS = -infection - contact_isolation + release
        dE = infection - progression - exposed_isolation
        dI = progression + isolated_progression - hospitalisation - recovery
        dSq = contact_isolation - release
        dEq = exposed_isolation - isolated_progression
        dH = hospitalisation - discharge
        dR = recovery + discharge
        return np.array([dS, dE, dI, dSq, dEq, dH, dR])

    def solve_ode(self):
        """Integrate the system; sets the attributes S, E, I, Sq, Eq, H, R (one value per day)."""
        traj = integrate_daily(self._derivative, self.initial_state, self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = traj[:, 0].copy()
        self.E = traj[:, 1].copy()
        self.I = traj[:, 2].copy()
        self.Sq = traj[:, 3].copy()
        self.Eq = traj[:, 4].copy()
        self.H = traj[:, 5].copy()
        self.R = traj[:, 6].copy()
