"""Seven-state SEIR model with susceptible isolation, exposed isolation and hospital treatment.

States: S, E, I (infectious), Sq (susceptible in isolation), Eq (exposed in isolation),
H (hospitalised), R (removed).

Transitions (nine flows between the seven states):
    S  -> E   beta*S*I/N         infection
    S  -> Sq  q*S                susceptible isolation
    Sq -> S   alpha*Sq           release from isolation
    E  -> I   sigma*E            onset of infectiousness
    E  -> Eq  lambda_val*E       exposed isolation
    Eq -> H   deltaH*Eq          hospitalisation of isolated exposed
    I  -> H   deltaI*I           hospitalisation of infectious
    I  -> R   gamma*I            natural recovery
    H  -> R   gammaI*H           recovery in hospital
A rate of 0 disables the corresponding transition.
"""

import numpy as np

from numerics import integrate_daily
from validation import ParameterValidator, build_config

DEFAULT_CONFIG = {
    "N": 1000000,
    "beta": 0.4,
    "sigma": 0.1,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.2,
    "deltaH": 0.1,
    "alpha": 0.05,
    "E0": 0,
    "I0": 10,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 1.0,
}

RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI", "lambda_val", "deltaH", "alpha")
INITIAL_KEYS = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")


class IsolationSEIRModel:
    """Isolation SEIR model solved as an ODE system."""

    state_transition_count = 9  # number of distinct flows between the seven states

    def __init__(self, config=None):
        cfg = build_config(
            DEFAULT_CONFIG,
            config,
            compartments=("E0", "I0", "Sq0", "Eq0", "H0", "R0"),
        )
        ParameterValidator().validate(cfg, rate_keys=RATE_KEYS, initial_keys=INITIAL_KEYS)
        self.name = "IsolationSEIR"
        self.N = int(cfg["N"])
        for key in RATE_KEYS:
            setattr(self, key, float(cfg[key]))
        self.S0 = int(cfg["S0"])
        self.E0 = int(cfg["E0"])
        self.I0 = int(cfg["I0"])
        self.Sq0 = int(cfg["Sq0"])
        self.Eq0 = int(cfg["Eq0"])
        self.H0 = int(cfg["H0"])
        self.R0 = int(cfg["R0"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.simulation_days = self.days
        # Results, filled by solve_ode()
        self.time = None
        self.S = None
        self.E = None
        self.I = None
        self.Sq = None
        self.Eq = None
        self.H = None
        self.R = None

    def _derivatives(self, y):
        """Right-hand side of the seven-state system."""
        s, e, i, sq, eq, h, r = y
        f_se = self.beta * s * i / self.N
        f_s_sq = self.q * s
        f_sq_s = self.alpha * sq
        f_ei = self.sigma * e
        f_e_eq = self.lambda_val * e
        f_eq_h = self.deltaH * eq
        f_i_h = self.deltaI * i
        f_i_r = self.gamma * i
        f_h_r = self.gammaI * h
        return np.array(
            [
                -f_se - f_s_sq + f_sq_s,
                f_se - f_ei - f_e_eq,
                f_ei - f_i_h - f_i_r,
                f_s_sq - f_sq_s,
                f_e_eq - f_eq_h,
                f_i_h + f_eq_h - f_h_r,
                f_i_r + f_h_r,
            ]
        )

    def solve_ode(self):
        """Integrate the system and store one value per day in the attributes S ... R."""
        y0 = [
            self.S0,
            self.E0,
            self.I0,
            self.Sq0,
            self.Eq0,
            self.H0,
            self.R0,
        ]
        traj = integrate_daily(self._derivatives, y0, self.days, self.dt)
        self.time = np.arange(self.days + 1)
        self.S = traj[:, 0].copy()
        self.E = traj[:, 1].copy()
        self.I = traj[:, 2].copy()
        self.Sq = traj[:, 3].copy()
        self.Eq = traj[:, 4].copy()
        self.H = traj[:, 5].copy()
        self.R = traj[:, 6].copy()
