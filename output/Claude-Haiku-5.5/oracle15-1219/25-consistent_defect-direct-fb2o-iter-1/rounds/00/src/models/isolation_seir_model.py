"""SEIR model with isolation mechanisms (seven compartments).

Compartments: S, E, I, Sq (isolated susceptibles), Eq (isolated exposed),
H (hospitalised), R (removed).

Transition channels::

    S  -> E   beta * S * I / N         infection
    S  -> Sq  q * S                    isolation of susceptibles
    Sq -> S   lambda_val * Sq          release from isolation
    E  -> I   sigma * E                onset of infectiousness
    E  -> Eq  alpha * E                isolation of exposed individuals
    I  -> H   deltaI * I               hospitalisation
    I  -> R   gamma * I                natural recovery
    H  -> R   deltaH * H               hospital discharge
    Eq -> R   gammaI * Eq              recovery of isolated exposed individuals

Optional rates lambda_val, deltaH and alpha default to 0, which disables them.
"""

import numpy as np

from .common import check_nonnegative, check_population, integrate_rk4, check_days, check_dt

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")

REQUIRED_KEYS = (
    "N", "beta", "sigma", "gamma", "q", "deltaI", "gammaI",
    "S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0", "days", "dt",
)

OPTIONAL_RATES = {"lambda_val": 0.0, "deltaH": 0.0, "alpha": 0.0}

DEFAULT_ISOLATION_CONFIG = {
    "N": 10000,
    "beta": 0.6,
    "sigma": 0.1,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.02,
    "alpha": 0.2,
    "S0": 9999,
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
    """Seven-compartment SEIR model with isolation and hospital treatment."""

    def __init__(self, config):
        """Create the model from a configuration dictionary.

        Raises
        ------
        ValueError
            If the configuration is missing, or a parameter is invalid.
        """
        if config is None:
            raise ValueError("IsolationSEIRModel requires a configuration dictionary")
        cfg = dict(OPTIONAL_RATES)
        cfg.update(config)
        missing = [key for key in REQUIRED_KEYS if key not in cfg]
        if missing:
            raise ValueError(f"missing configuration key(s): {', '.join(missing)}")
        self.config = cfg

        self.N, initial = check_population(
            cfg["N"],
            {
                "S0": cfg["S0"], "E0": cfg["E0"], "I0": cfg["I0"],
                "Sq0": cfg["Sq0"], "Eq0": cfg["Eq0"], "H0": cfg["H0"], "R0": cfg["R0"],
            },
        )
        self._initial = np.array([initial[name] for name in (
            "S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")])

        self.beta = check_nonnegative("beta", cfg["beta"])
        self.sigma = check_nonnegative("sigma", cfg["sigma"])
        self.gamma = check_nonnegative("gamma", cfg["gamma"])
        self.q = check_nonnegative("q", cfg["q"])
        self.deltaI = check_nonnegative("deltaI", cfg["deltaI"])
        self.gammaI = check_nonnegative("gammaI", cfg["gammaI"])
        self.lambda_val = check_nonnegative("lambda_val", cfg["lambda_val"])
        self.deltaH = check_nonnegative("deltaH", cfg["deltaH"])
        self.alpha = check_nonnegative("alpha", cfg["alpha"])
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])

        # Result attributes, filled by solve_ode().
        self.time = None
        self.S = None
        self.E = None
        self.I = None
        self.Sq = None
        self.Eq = None
        self.H = None
        self.R = None

    def _derivative(self, y):
        """Right-hand side of the seven-compartment system."""
        s_val, e_val, i_val, sq, eq, h_val, r_val = y
        infection = self.beta * s_val * i_val / self.N
        d_s = -infection - self.q * s_val + self.lambda_val * sq
        d_e = infection - self.sigma * e_val - self.alpha * e_val
        d_i = self.sigma * e_val - self.deltaI * i_val - self.gamma * i_val
        d_sq = self.q * s_val - self.lambda_val * sq
        d_eq = self.alpha * e_val - self.gammaI * eq
        d_h = self.deltaI * i_val - self.deltaH * h_val
        d_r = self.gamma * i_val + self.deltaH * h_val + self.gammaI * eq
        return np.array([d_s, d_e, d_i, d_sq, d_eq, d_h, d_r])

    def solve_ode(self):
        """Integrate the system and set the attributes S, E, I, Sq, Eq, H, R, time.

        Returns
        -------
        dict
            The same arrays keyed by name.
        """
        result = integrate_rk4(self._derivative, self._initial, self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = result[:, 0].copy()
        self.E = result[:, 1].copy()
        self.I = result[:, 2].copy()
        self.Sq = result[:, 3].copy()
        self.Eq = result[:, 4].copy()
        self.H = result[:, 5].copy()
        self.R = result[:, 6].copy()
        return {
            "time": self.time, "S": self.S, "E": self.E, "I": self.I,
            "Sq": self.Sq, "Eq": self.Eq, "H": self.H, "R": self.R,
        }
