"""Seven-compartment SEIR model with isolation and hospitalisation.

Compartments: S, E, I, Sq (isolated susceptible), Eq (isolated exposed),
H (hospitalised), R.

Transitions (per day):
    S  -> E   beta * I / N * S   (force of infection)
    S  -> Sq  q * S              (isolation of susceptibles)
    Sq -> S   alpha * Sq         (release from isolation)
    E  -> I   sigma * E
    E  -> Eq  lambda_val * E     (exposed isolation)
    Eq -> R   deltaH * Eq        (isolated exposed leave isolation)
    I  -> H   deltaI * I         (hospitalisation)
    I  -> R   gamma * I          (recovery without hospitalisation)
    H  -> R   gammaI * H         (recovery in hospital)

Setting a rate to zero disables the corresponding transition. Isolated
compartments do not transmit infection.
"""

import numpy as np

from models._ode import integrate_daily, merge_config
from validation import (check_non_negative, check_population, check_positive,
                        check_positive_int, check_time_step)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.3,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.1,
    "alpha": 0.1,
    "E0": 0,
    "I0": 1,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}

RATE_NAMES = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI",
              "lambda_val", "deltaH", "alpha")


class IsolationSEIRModel:
    """SEIR model with isolation of susceptible and exposed people and hospital care."""

    def __init__(self, config):
        """Create the model.

        Args:
            config: Dictionary with keys N, beta, sigma, gamma, q, deltaI,
                gammaI, lambda_val, deltaH, alpha, S0, E0, I0, Sq0, Eq0, H0,
                R0, days, dt. S0 defaults to N minus the other compartments.

        Raises:
            ValueError: If a parameter is invalid.
        """
        user_config = config if config is not None else {}
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = check_positive("N", cfg["N"])
        self.rates = {name: check_non_negative(name, cfg[name]) for name in RATE_NAMES}
        self.E0 = check_non_negative("E0", cfg["E0"])
        self.I0 = check_non_negative("I0", cfg["I0"])
        self.Sq0 = check_non_negative("Sq0", cfg["Sq0"])
        self.Eq0 = check_non_negative("Eq0", cfg["Eq0"])
        self.H0 = check_non_negative("H0", cfg["H0"])
        self.R0 = check_non_negative("R0", cfg["R0"])
        if "S0" in user_config:
            s0 = user_config["S0"]
        else:
            s0 = self.N - (self.E0 + self.I0 + self.Sq0 + self.Eq0 + self.H0 + self.R0)
        self.S0 = check_non_negative("S0", s0)
        self.N = check_population(self.N, {
            "S0": self.S0, "E0": self.E0, "I0": self.I0, "Sq0": self.Sq0,
            "Eq0": self.Eq0, "H0": self.H0, "R0": self.R0,
        })
        self.days = check_positive_int("days", cfg["days"])
        self.dt = check_time_step(cfg["dt"])
        self.time = None
        self.S = None
        self.E = None
        self.I = None
        self.Sq = None
        self.Eq = None
        self.H = None
        self.R = None

    def _rhs(self, y, t):
        """Right-hand side of the seven-compartment system."""
        s, e, i, sq, eq, h, r = y
        k = self.rates
        force = k["beta"] * i / self.N
        d_s = -force * s - k["q"] * s + k["alpha"] * sq
        d_e = force * s - k["sigma"] * e - k["lambda_val"] * e
        d_i = k["sigma"] * e - k["deltaI"] * i - k["gamma"] * i
        d_sq = k["q"] * s - k["alpha"] * sq
        d_eq = k["lambda_val"] * e - k["deltaH"] * eq
        d_h = k["deltaI"] * i - k["gammaI"] * h
        d_r = k["gamma"] * i + k["gammaI"] * h + k["deltaH"] * eq
        return [d_s, d_e, d_i, d_sq, d_eq, d_h, d_r]

    def solve_ode(self):
        """Integrate the model and store the daily trajectories as attributes.

        Sets the attributes S, E, I, Sq, Eq, H, R and time (numpy arrays with
        one value per day from day 0 to day ``days``).

        Returns:
            dict: The same arrays keyed by name, for convenience.
        """
        y0 = [self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0]
        solution = integrate_daily(self._rhs, y0, self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = solution[:, 0].copy()
        self.E = solution[:, 1].copy()
        self.I = solution[:, 2].copy()
        self.Sq = solution[:, 3].copy()
        self.Eq = solution[:, 4].copy()
        self.H = solution[:, 5].copy()
        self.R = solution[:, 6].copy()
        return self.as_dict()

    def as_dict(self):
        """Return the stored trajectories as a dictionary.

        Raises:
            RuntimeError: If ``solve_ode`` has not been called yet.
        """
        if self.S is None:
            raise RuntimeError("call solve_ode() before reading results")
        return {
            "time": self.time, "S": self.S, "E": self.E, "I": self.I,
            "Sq": self.Sq, "Eq": self.Eq, "H": self.H, "R": self.R,
        }
