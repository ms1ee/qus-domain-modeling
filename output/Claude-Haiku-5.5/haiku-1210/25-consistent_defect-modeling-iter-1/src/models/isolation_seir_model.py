"""Improved SEIR model with isolation mechanisms (seven compartments).

States: S, E, I, R, Sq (isolated susceptible), Eq (isolated exposed), H (hospitalised).

Transitions (rates per day):
    S  -> E   beta * S * I / N        (infection)
    S  -> Sq  q * S                   (isolation of susceptibles)
    Sq -> S   alpha * Sq              (release from isolation)
    E  -> I   sigma * E               (progression)
    E  -> Eq  lambda_val * E          (isolation of exposed; 0 disables)
    I  -> H   deltaI * I              (hospitalisation)
    I  -> R   gammaI * I              (recovery)
    H  -> R   gamma * H               (discharge from hospital)
    Eq -> I   deltaH * Eq             (release of quarantined exposed; 0 disables)
"""

import numpy as np

from config import ISOLATION_SEIR_DEFAULTS
from models.base_model import Model, merge_config
from models.validation import ParameterValidator

RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI",
             "lambda_val", "deltaH", "alpha")
INITIAL_KEYS = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")


class IsolationSEIRModel(Model):
    """Seven-state SEIR model with isolation and hospital treatment."""

    def __init__(self, config=None):
        cfg = merge_config(ISOLATION_SEIR_DEFAULTS, config)
        self._validate(cfg)
        super().__init__("IsolationSEIR", int(cfg["days"]), float(cfg["dt"]))
        self.N = cfg["N"]
        self.beta = float(cfg["beta"])
        self.sigma = float(cfg["sigma"])
        self.gamma = float(cfg["gamma"])
        self.q = float(cfg["q"])
        self.delta_i = float(cfg["deltaI"])
        self.gamma_i = float(cfg["gammaI"])
        self.lambda_val = float(cfg["lambda_val"])
        self.delta_h = float(cfg["deltaH"])
        self.alpha = float(cfg["alpha"])
        self.initial = {key: cfg[key] for key in INITIAL_KEYS}
        # Results, filled by solve_ode().
        self.S = self.E = self.I = self.R = None
        self.Sq = self.Eq = self.H = None
        self.time = None

    @staticmethod
    def _validate(cfg):
        v = ParameterValidator("IsolationSEIRModel")
        v.check_population(cfg["N"])
        for key in RATE_KEYS:
            v.check_non_negative(key, cfg[key])
        v.check_initial_conditions(cfg["N"], {key: cfg[key] for key in INITIAL_KEYS})
        v.check_time_parameters(cfg["days"], cfg["dt"])
        v.raise_if_invalid()

    def _current_config(self):
        cfg = {
            "N": self.N,
            "S0": self.initial["S0"],
            "E0": self.initial["E0"],
            "I0": self.initial["I0"],
            "Sq0": self.initial["Sq0"],
            "Eq0": self.initial["Eq0"],
            "H0": self.initial["H0"],
            "R0": self.initial["R0"],
            "days": self.simulation_days,
            "dt": self.time_step,
            "beta": self.beta,
            "sigma": self.sigma,
            "gamma": self.gamma,
            "q": self.q,
            "deltaI": self.delta_i,
            "gammaI": self.gamma_i,
            "lambda_val": self.lambda_val,
            "deltaH": self.delta_h,
            "alpha": self.alpha,
        }
        return cfg

    def _rhs(self, y):
        """Right-hand side of the seven-state system.

        State order: [S, E, I, R, Sq, Eq, H].
        """
        s, e, i, _r, sq, eq, h = y
        infection = self.beta * s * i / self.N
        to_isolation = self.q * s
        from_isolation = self.alpha * sq
        progression = self.sigma * e
        exposed_isolation = self.lambda_val * e
        hospitalisation = self.delta_i * i
        recovery = self.gamma_i * i
        discharge = self.gamma * h
        quarantine_release = self.delta_h * eq

        d_s = -infection - to_isolation + from_isolation
        d_e = infection - progression - exposed_isolation
        d_i = progression + quarantine_release - hospitalisation - recovery
        d_r = recovery + discharge
        d_sq = to_isolation - from_isolation
        d_eq = exposed_isolation - quarantine_release
        d_h = hospitalisation - discharge
        return np.array([d_s, d_e, d_i, d_r, d_sq, d_eq, d_h])

    def solve_ode(self):
        """Integrate the model and set the attributes S, E, I, R, Sq, Eq, H, time.

        Raises:
            ValueError: if the current parameters are invalid.
        """
        self._validate(self._current_config())
        y0 = [self.initial[key] for key in
              ("S0", "E0", "I0", "R0", "Sq0", "Eq0", "H0")]
        days = int(self.simulation_days)
        traj = self.integrate_daily(self._rhs, y0, days, float(self.time_step))
        self.S = traj[:, 0].copy()
        self.E = traj[:, 1].copy()
        self.I = traj[:, 2].copy()
        self.R = traj[:, 3].copy()
        self.Sq = traj[:, 4].copy()
        self.Eq = traj[:, 5].copy()
        self.H = traj[:, 6].copy()
        self.time = np.arange(days + 1, dtype=float)
