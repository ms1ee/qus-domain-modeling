"""Improved SEIR model with isolation of susceptible and exposed people and hospital treatment.

State vector order: S, E, I, Sq, Eq, H, R.

Transitions (rate per day):
    1. S  -> E   beta * S * I / N   (infection)
    2. E  -> I   sigma * E          (onset of infectiousness)
    3. I  -> R   gamma * I          (recovery without hospital)
    4. S  -> Sq  q * S              (susceptible isolation)
    5. Sq -> S   alpha * Sq         (release from isolation)
    6. E  -> Eq  lambda_val * E     (exposed isolation)
    7. I  -> H   deltaI * I         (hospitalization)
    8. H  -> R   gammaI * H         (recovery in hospital)
    9. Eq -> H   deltaH * Eq        (exposed-isolated patients admitted to hospital)
A rate of zero disables the corresponding transition.
"""

import numpy as np

from models.base import CompartmentalModel, integrate_daily, merge_config
from validation import require_non_negative, require_positive, require_positive_int

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")
IDX_S, IDX_E, IDX_I, IDX_SQ, IDX_EQ, IDX_H, IDX_R = range(7)
TRANSITIONS = (
    (IDX_S, IDX_E),
    (IDX_E, IDX_I),
    (IDX_I, IDX_R),
    (IDX_S, IDX_SQ),
    (IDX_SQ, IDX_S),
    (IDX_E, IDX_EQ),
    (IDX_I, IDX_H),
    (IDX_H, IDX_R),
    (IDX_EQ, IDX_H),
)

DEFAULT_CONFIG = {
    "N": 58500000,
    "beta": 0.4,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.05,
    "alpha": 0.1,
    "S0": None,
    "E0": 100,
    "I0": 50,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 1.0,
}


class IsolationSEIRModel(CompartmentalModel):
    """Seven-state SEIR model with isolation and hospital treatment."""

    def __init__(self, config):
        cfg = merge_config(DEFAULT_CONFIG, config)
        days = require_positive_int("days", cfg["days"])
        dt = require_positive("dt", cfg["dt"])
        super().__init__("IsolationSEIR", "IsolationSEIR", dt, days)
        self.N = require_positive("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.sigma = require_non_negative("sigma", cfg["sigma"])
        self.gamma = require_non_negative("gamma", cfg["gamma"])
        self.isolation_rate = require_non_negative("q", cfg["q"])
        self.hospitalization_rate = require_non_negative("deltaI", cfg["deltaI"])
        self.recovery_rate_i = require_non_negative("gammaI", cfg["gammaI"])
        self.lambda_val = require_non_negative("lambda_val", cfg["lambda_val"])
        self.deltaH = require_non_negative("deltaH", cfg["deltaH"])
        self.alpha = require_non_negative("alpha", cfg["alpha"])
        self.transition_count = len(TRANSITIONS)
        self.initial_state = self._initial_state(cfg)
        self.dt = dt
        self.days = days
        self.time = None
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None

    def _initial_state(self, cfg):
        """Build the initial state vector, deriving S0 when it is not given."""
        others = {
            "E0": require_non_negative("E0", cfg["E0"]),
            "I0": require_non_negative("I0", cfg["I0"]),
            "Sq0": require_non_negative("Sq0", cfg["Sq0"]),
            "Eq0": require_non_negative("Eq0", cfg["Eq0"]),
            "H0": require_non_negative("H0", cfg["H0"]),
            "R0": require_non_negative("R0", cfg["R0"]),
        }
        s0 = cfg["S0"]
        if s0 is None:
            s0 = self.N - sum(others.values())
        s0 = require_non_negative("S0", s0)
        total = s0 + sum(others.values())
        if total > self.N + 1e-9:
            raise ValueError("initial compartments must not exceed N")
        return np.array([s0, others["E0"], others["I0"], others["Sq0"],
                         others["Eq0"], others["H0"], others["R0"]], dtype=float)

    def _rhs(self, y):
        """Time derivative of the seven-state system."""
        s, e, i, sq, eq, h, _ = y
        flows = np.array([
            self.beta * s * i / self.N,
            self.sigma * e,
            self.gamma * i,
            self.isolation_rate * s,
            self.alpha * sq,
            self.lambda_val * e,
            self.hospitalization_rate * i,
            self.recovery_rate_i * h,
            self.deltaH * eq,
        ])
        dy = np.zeros(len(STATE_NAMES))
        for flow, (src, dst) in zip(flows, TRANSITIONS):
            dy[src] -= flow
            dy[dst] += flow
        return dy

    def solve_ode(self):
        """Integrate the model and set the attributes S, E, I, Sq, Eq, H, R and time."""
        out = integrate_daily(self._rhs, self.initial_state, self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = out[:, IDX_S].copy()
        self.E = out[:, IDX_E].copy()
        self.I = out[:, IDX_I].copy()
        self.Sq = out[:, IDX_SQ].copy()
        self.Eq = out[:, IDX_EQ].copy()
        self.H = out[:, IDX_H].copy()
        self.R = out[:, IDX_R].copy()

    def to_dict(self):
        """Return the solved trajectories as a dict, solving first if necessary."""
        if self.S is None:
            self.solve_ode()
        return {"time": self.time, "S": self.S, "E": self.E, "I": self.I,
                "Sq": self.Sq, "Eq": self.Eq, "H": self.H, "R": self.R}
