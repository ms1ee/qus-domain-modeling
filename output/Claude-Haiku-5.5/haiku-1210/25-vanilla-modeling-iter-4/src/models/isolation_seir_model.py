"""Improved SEIR model with isolation of susceptible and exposed individuals and hospital treatment.

States: S, E, I, Sq (susceptible in isolation), Eq (exposed in isolation), H (hospitalised), R.

Transitions (rate per day in parentheses):
  S  -> E    infection           (beta*S*I/N)
  S  -> Sq   isolation of S      (q*S)
  Sq -> S    release from S-iso  (lambda_val*Sq)
  E  -> I    onset of infection  (sigma*E)
  E  -> Eq   isolation of E      (q*E)
  Eq -> E    release from E-iso  (alpha*Eq)
  Eq -> H    hospitalisation of isolated exposed (deltaH*Eq)
  I  -> H    hospitalisation     (deltaI*I)
  I  -> R    recovery            (gamma*I)
  H  -> R    recovery in hospital (gammaI*H)

A rate of zero disables the corresponding transition.
"""

import numpy as np
from scipy.integrate import solve_ivp

from models.base_model import Model, default_susceptible, merge_config
from models.validation import (
    check_initial_conditions,
    check_population,
    check_rate,
    check_time_parameters,
    raise_on_errors,
)

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")


class IsolationSEIRModel(Model):
    """Seven-state SEIR model with isolation measures."""

    DEFAULT_CONFIG = {
        "N": 1000000,
        "beta": 0.3,
        "sigma": 0.2,
        "gamma": 0.1,
        "q": 1e-6,
        "deltaI": 0.13,
        "gammaI": 0.007,
        "lambda_val": 0.05,
        "deltaH": 0.02,
        "alpha": 0.1,
        "S0": None,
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

    def __init__(self, config=None):
        cfg = merge_config(self.DEFAULT_CONFIG, config)
        for key in ("N", "days", "dt") + self.RATE_KEYS:
            setattr(self, key, cfg[key])
        self.E0 = cfg["E0"]
        self.I0 = cfg["I0"]
        self.Sq0 = cfg["Sq0"]
        self.Eq0 = cfg["Eq0"]
        self.H0 = cfg["H0"]
        self.R0 = cfg["R0"]
        if cfg["S0"] is not None:
            self.S0 = cfg["S0"]
        else:
            self.S0 = default_susceptible(
                self.N, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0
            )
        super().__init__("IsolationSEIR", self.N, self.days, self.dt)
        self.validate_parameters()
        # Result attributes, filled by solve_ode()
        self.time = None
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None

    def validate_parameters(self):
        """Raise ValueError describing every invalid parameter."""
        errors = []
        errors += check_population(self.N)
        errors += check_time_parameters(self.days, self.dt)
        for key in self.RATE_KEYS:
            errors += check_rate(key, getattr(self, key))
        errors += check_initial_conditions(
            self.N,
            {
                "S0": self.S0,
                "E0": self.E0,
                "I0": self.I0,
                "Sq0": self.Sq0,
                "Eq0": self.Eq0,
                "H0": self.H0,
                "R0": self.R0,
            },
        )
        raise_on_errors(errors)

    def _derivatives(self, _t, y):
        """Right-hand side of the seven-state system (state order S,E,I,Sq,Eq,H,R)."""
        s, e, i, sq, eq, h, r = np.maximum(y, 0.0)
        infection = self.beta * s * i / self.N
        iso_s = self.q * s
        release_sq = self.lambda_val * sq
        progression = self.sigma * e
        iso_e = self.q * e
        release_eq = self.alpha * eq
        hosp_eq = self.deltaH * eq
        hosp_i = self.deltaI * i
        recover_i = self.gamma * i
        recover_h = self.gammaI * h

        d_s = -infection - iso_s + release_sq
        d_e = infection - progression - iso_e + release_eq
        d_i = progression - hosp_i - recover_i
        d_sq = iso_s - release_sq
        d_eq = iso_e - release_eq - hosp_eq
        d_h = hosp_i + hosp_eq - recover_h
        d_r = recover_i + recover_h
        return np.array([d_s, d_e, d_i, d_sq, d_eq, d_h, d_r])

    def solve_ode(self):
        """Integrate the system over the simulation horizon.

        Sets the attributes S, E, I, Sq, Eq, H, R (numpy arrays, one value per day)
        and time.  Returns self for convenience.
        """
        self.validate_parameters()
        y0 = np.array(
            [self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0], dtype=float
        )
        t_eval = np.arange(int(self.days) + 1, dtype=float)
        sol = solve_ivp(
            self._derivatives,
            (0.0, float(self.days)),
            y0,
            t_eval=t_eval,
            method="RK45",
            max_step=float(self.dt),
            rtol=1e-6,
            atol=1e-3,
        )
        if not sol.success or sol.y.shape[1] != t_eval.size:
            raise RuntimeError(f"isolation SEIR integration failed: {sol.message}")
        self.time = sol.t
        self.S, self.E, self.I, self.Sq, self.Eq, self.H, self.R = (
            np.maximum(sol.y[k], 0.0) for k in range(len(STATE_NAMES))
        )
        return self

    def results(self):
        """Return the solved state arrays as a dictionary (calls solve_ode if needed)."""
        if self.S is None:
            self.solve_ode()
        return {
            "time": self.time,
            "S": self.S,
            "E": self.E,
            "I": self.I,
            "Sq": self.Sq,
            "Eq": self.Eq,
            "H": self.H,
            "R": self.R,
        }
