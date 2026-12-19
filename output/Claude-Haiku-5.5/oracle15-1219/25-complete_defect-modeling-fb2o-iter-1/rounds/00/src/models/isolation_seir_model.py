"""Seven-state SEIR model with isolation (Sq, Eq) and hospital treatment (H).

States: S, E, I, Sq, Eq, H, R

Flows (rate parameters from the configuration):
    S  -> E    beta * S * I / N       (infection)
    S  -> Sq   q * S                  (susceptible isolation)
    Sq -> S    alpha * Sq             (release from susceptible isolation)
    E  -> I    sigma * E              (onset of infectiousness)
    E  -> Eq   lambda_val * E         (exposed isolation)
    Eq -> R    deltaH * Eq            (release of isolated exposed)
    I  -> R    gamma * I              (recovery at home)
    I  -> H    deltaI * I             (hospitalisation)
    H  -> R    gammaI * H             (recovery in hospital)

A rate of 0 disables the corresponding flow.
"""

import numpy as np

from models._utils import (
    check_compartment_sum,
    check_days,
    check_positive,
    integrate_rk4,
    steps_per_day,
)


class IsolationSEIRModel:
    """Seven-state isolation SEIR model solved with fixed-step RK4."""

    STATES = ("S", "E", "I", "Sq", "Eq", "H", "R")

    DEFAULTS = {
        "N": 10000,
        "beta": 0.3,
        "sigma": 0.2,
        "gamma": 0.1,
        "q": 0.000001,
        "deltaI": 0.13,
        "gammaI": 0.007,
        "lambda_val": 0.05,
        "deltaH": 0.05,
        "alpha": 0.01,
        "S0": 9999.0,
        "E0": 0.0,
        "I0": 1.0,
        "Sq0": 0.0,
        "Eq0": 0.0,
        "H0": 0.0,
        "R0": 0.0,
        "days": 70,
        "dt": 0.1,
    }

    def __init__(self, config=None):
        cfg = dict(self.DEFAULTS)
        cfg.update(config or {})
        self.config = cfg
        self.N = check_positive("N", cfg["N"])
        self.beta = check_positive("beta", cfg["beta"], allow_zero=True)
        self.sigma = check_positive("sigma", cfg["sigma"])
        self.gamma = check_positive("gamma", cfg["gamma"], allow_zero=True)
        self.q = check_positive("q", cfg["q"], allow_zero=True)
        self.deltaI = check_positive("deltaI", cfg["deltaI"], allow_zero=True)
        self.gammaI = check_positive("gammaI", cfg["gammaI"], allow_zero=True)
        self.lambda_val = check_positive("lambda_val", cfg["lambda_val"], allow_zero=True)
        self.deltaH = check_positive("deltaH", cfg["deltaH"], allow_zero=True)
        self.alpha = check_positive("alpha", cfg["alpha"], allow_zero=True)
        self._initial = np.array([
            check_positive("S0", cfg["S0"], allow_zero=True),
            check_positive("E0", cfg["E0"], allow_zero=True),
            check_positive("I0", cfg["I0"], allow_zero=True),
            check_positive("Sq0", cfg["Sq0"], allow_zero=True),
            check_positive("Eq0", cfg["Eq0"], allow_zero=True),
            check_positive("H0", cfg["H0"], allow_zero=True),
            check_positive("R0", cfg["R0"], allow_zero=True),
        ])
        check_compartment_sum(self.N, self._initial, "initial compartments")
        self.days = check_days(cfg["days"])
        self.dt = check_positive("dt", cfg["dt"])
        steps_per_day(self.dt)

        # Result attributes, populated by solve_ode().
        self.time = None
        self.S = None
        self.E = None
        self.I = None
        self.Sq = None
        self.Eq = None
        self.H = None
        self.R = None

    def _derivative(self, y):
        """Return the time derivative of the seven-state vector."""
        s, e, i, sq, eq, h, r = y
        infection = self.beta * s * i / self.N
        to_sq = self.q * s
        release_sq = self.alpha * sq
        e_to_i = self.sigma * e
        e_to_eq = self.lambda_val * e
        eq_to_r = self.deltaH * eq
        i_to_r = self.gamma * i
        i_to_h = self.deltaI * i
        h_to_r = self.gammaI * h
        return np.array([
            -infection - to_sq + release_sq,
            infection - e_to_i - e_to_eq,
            e_to_i - i_to_r - i_to_h,
            to_sq - release_sq,
            e_to_eq - eq_to_r,
            i_to_h - h_to_r,
            i_to_r + h_to_r + eq_to_r,
        ])

    def solve_ode(self):
        """Integrate the model and store one value per day in the state attributes."""
        trajectory = integrate_rk4(self._derivative, self._initial, self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        for index, name in enumerate(self.STATES):
            setattr(self, name, trajectory[:, index].copy())

    def result_dict(self):
        """Return the solved trajectories as a dict of numpy arrays.

        Raises:
            RuntimeError: If solve_ode() has not been called.
        """
        if self.time is None:
            raise RuntimeError("solve_ode() must be called before reading results")
        result = {"time": self.time.copy()}
        for name in self.STATES:
            result[name] = getattr(self, name).copy()
        return result

    def run_simulation(self):
        """Solve the model and return :meth:`result_dict`."""
        self.solve_ode()
        return self.result_dict()
