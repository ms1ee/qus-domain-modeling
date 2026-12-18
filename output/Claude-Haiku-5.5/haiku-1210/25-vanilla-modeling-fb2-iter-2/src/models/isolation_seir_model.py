"""Improved SEIR model with isolation mechanisms (seven compartments).

Compartments: S, E, I, R, Sq (isolated susceptible), Eq (isolated exposed),
H (hospitalised). Transitions (rates are per day):

    S  -> E   beta * S * I / N        infection
    S  -> Sq  q * S                   susceptible isolation
    Sq -> S   lambda_val * Sq         release from isolation
    E  -> I   sigma * E               onset of infectiousness
    E  -> Eq  alpha * E               exposed isolation
    Eq -> H   deltaH * Eq             isolated exposed cases admitted to hospital
    I  -> H   deltaI * I              hospitalisation of infectious cases
    I  -> R   gamma * I               natural recovery
    H  -> R   gammaI * H              recovery in hospital

A rate of 0 disables the corresponding transition.
"""

import numpy as np

from models.base import ValidationCollector, is_number, raise_for_issues, rk4_integrate

RATE_NAMES = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI",
              "lambda_val", "deltaH", "alpha")
COMPARTMENT_NAMES = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.3,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.1,
    "alpha": 0.1,
    "S0": 9985,
    "E0": 5,
    "I0": 10,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}


def resolve_isolation_config(config=None):
    """Merge a user configuration with the default parameter set."""
    cfg = dict(DEFAULT_CONFIG)
    cfg.update(config or {})
    return cfg


def validate_isolation_config(cfg):
    """Return the list of parameter anomalies in ``cfg``."""
    v = ValidationCollector()
    v.check_population(cfg["N"])
    for name in RATE_NAMES:
        v.check_non_negative(name, cfg[name])
    v.check_in_range("q", cfg["q"], 0.0, 1.0)
    v.check_compartments(cfg["N"], {name: cfg[name] for name in COMPARTMENT_NAMES})
    v.check_time(cfg["days"], cfg["dt"])
    return v.issues


class IsolationSEIRModel:
    """Seven-compartment SEIR model with isolation, integrated with RK4."""

    def __init__(self, config=None):
        cfg = resolve_isolation_config(config)
        raise_for_issues(validate_isolation_config(cfg), "Isolation SEIR")
        self.N = cfg["N"]
        for name in RATE_NAMES:
            setattr(self, name, float(cfg[name]))
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.initial_state = np.array([float(cfg[name]) for name in COMPARTMENT_NAMES])
        # Populated by solve_ode()
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None
        self.time = None

    def solve_ode(self):
        """Integrate the seven-state model and set the attributes S, E, I, Sq, Eq, H, R
        (numpy arrays with one value per day, day 0..days) and ``time``."""
        population = float(self.N)
        beta, q, sigma, gamma = self.beta, self.q, self.sigma, self.gamma
        deltaI, gammaI, lam = self.deltaI, self.gammaI, self.lambda_val
        deltaH, alpha = self.deltaH, self.alpha

        def deriv(_t, y):
            S, E, I, Sq, Eq, H, R = y
            infection = beta * S * I / population
            isolate_s = q * S
            release = lam * Sq
            progress = sigma * E
            isolate_e = alpha * E
            admit_eq = deltaH * Eq
            admit_i = deltaI * I
            recover_i = gamma * I
            recover_h = gammaI * H
            return np.array([
                -infection - isolate_s + release,                 # S
                infection - progress - isolate_e,                 # E
                progress - recover_i - admit_i,                   # I
                isolate_s - release,                              # Sq
                isolate_e - admit_eq,                             # Eq
                admit_i + admit_eq - recover_h,                   # H
                recover_i + recover_h,                            # R
            ])

        traj = rk4_integrate(deriv, self.initial_state, self.days, self.dt)
        self.S = traj[:, 0].copy()
        self.E = traj[:, 1].copy()
        self.I = traj[:, 2].copy()
        self.Sq = traj[:, 3].copy()
        self.Eq = traj[:, 4].copy()
        self.H = traj[:, 5].copy()
        self.R = traj[:, 6].copy()
        self.time = np.arange(self.days + 1)
