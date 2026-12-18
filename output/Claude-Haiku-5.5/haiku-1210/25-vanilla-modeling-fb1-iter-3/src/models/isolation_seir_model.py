"""Seven-state SEIR model with isolation (Sq, Eq) and hospitalisation (H).

States: S, E, I, R, Sq (isolated susceptible), Eq (isolated exposed), H (hospitalised).

Transitions (per day):
    S  -> E   : beta * S * I / N         (infection)
    S  -> Sq  : q * S                    (isolation of susceptibles)
    Sq -> S   : lambda_val * Sq          (release of isolated susceptibles)
    E  -> I   : sigma * E                (onset of infectiousness)
    E  -> Eq  : q * E                    (isolation of exposed)
    Eq -> E   : deltaH * Eq              (release of isolated exposed)
    Eq -> R   : alpha * Eq               (clearance of isolated exposed)
    I  -> R   : gamma * I                (recovery without hospitalisation)
    I  -> H   : deltaI * I               (hospitalisation)
    H  -> R   : gammaI * H               (recovery in hospital)

The rates lambda_val, deltaH and alpha are the "other transitions" of the model;
a rate of zero disables the corresponding transition.
"""

import numpy as np

from models.base import (
    nonnegative_issues,
    population_issues,
    raise_if_invalid,
    rk4_integrate,
    time_parameter_issues,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.6,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.0,
    "deltaH": 0.0,
    "alpha": 0.1,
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

STATE_NAMES = ("S", "E", "I", "R", "Sq", "Eq", "H")


class IsolationSEIRModel:
    """SEIR model extended with isolation and hospital compartments."""

    def __init__(self, config):
        self.config = dict(DEFAULT_CONFIG)
        self.config.update(config or {})
        cfg = self.config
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
        self.days = cfg["days"]
        self.dt = cfg["dt"]
        self.initial_state = [cfg["S0"], cfg["E0"], cfg["I0"], cfg["R0"],
                              cfg["Sq0"], cfg["Eq0"], cfg["H0"]]
        # Result attributes, filled by solve_ode().
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None
        self.time = None
        raise_if_invalid(self.validate(), "isolation SEIR")

    def validate(self):
        """Return the list of (issue_type, message) found in the parameters."""
        names = dict(zip(STATE_NAMES, self.initial_state))
        issues = population_issues(self.N, names)
        issues += time_parameter_issues(self.days, self.dt)
        issues += nonnegative_issues({
            "beta": self.beta, "sigma": self.sigma, "gamma": self.gamma,
            "q": self.q, "deltaI": self.deltaI, "gammaI": self.gammaI,
            "lambda_val": self.lambda_val, "deltaH": self.deltaH, "alpha": self.alpha,
        })
        return issues

    def _derivative(self, y):
        """Right-hand side of the seven-state system."""
        s_val, e_val, i_val, _, sq, eq, h_val = y
        population = float(self.N)
        f_se = self.beta * s_val * i_val / population
        f_s_sq = self.q * s_val
        f_sq_s = self.lambda_val * sq
        f_e_i = self.sigma * e_val
        f_e_eq = self.q * e_val
        f_eq_e = self.deltaH * eq
        f_eq_r = self.alpha * eq
        f_i_r = self.gamma * i_val
        f_i_h = self.deltaI * i_val
        f_h_r = self.gammaI * h_val
        return np.array([
            -f_se - f_s_sq + f_sq_s,                 # S
            f_se - f_e_i - f_e_eq + f_eq_e,          # E
            f_e_i - f_i_r - f_i_h,                   # I
            f_i_r + f_h_r + f_eq_r,                  # R
            f_s_sq - f_sq_s,                         # Sq
            f_e_eq - f_eq_e - f_eq_r,                # Eq
            f_i_h - f_h_r,                           # H
        ])

    def solve_ode(self):
        """Integrate the seven-state system and set the result attributes.

        Sets the numpy arrays S, E, I, Sq, Eq, H, R (one value per day) and time.
        """
        raise_if_invalid(self.validate(), "isolation SEIR")
        traj = rk4_integrate(self._derivative, self.initial_state,
                             int(self.days), float(self.dt))
        self.S = traj[:, 0]
        self.E = traj[:, 1]
        self.I = traj[:, 2]
        self.R = traj[:, 3]
        self.Sq = traj[:, 4]
        self.Eq = traj[:, 5]
        self.H = traj[:, 6]
        self.time = np.arange(int(self.days) + 1, dtype=float)
