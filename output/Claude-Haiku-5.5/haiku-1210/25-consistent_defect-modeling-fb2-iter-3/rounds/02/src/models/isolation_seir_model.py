"""Seven-state SEIR model with isolation and hospitalization.

States: S (susceptible), E (exposed), I (infectious), Sq (isolated susceptible),
Eq (isolated exposed), H (hospital treatment), R (removed).

Transitions and rates (all per day):
    S  -> E    beta * S * I / N         infection
    S  -> Sq   q * S                    isolation of susceptibles
    Sq -> S    alpha * Sq               release from isolation
    E  -> I    sigma * E                onset of infectiousness
    E  -> Eq   lambda_val * E           isolation of exposed people
    Eq -> H    deltaH * Eq              isolated exposed presenting to hospital
    I  -> H    deltaI * I               hospitalization
    I  -> R    gammaI * I               natural recovery of infectious people
    H  -> R    gamma * H                recovery in hospital

A rate of 0 disables the corresponding transition.
"""

import numpy as np

from models.base import EpidemicModel, build_config, integrate_daily, raise_on_invalid
from parameter_validator import ParameterValidator

DEFAULT_CONFIG = {
    "N": 58500000,
    "beta": 0.2,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.1,
    "alpha": 0.02,
    "E0": 100,
    "I0": 50,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 1.0,
}


class IsolationSEIRModel(EpidemicModel):
    """Seven-state SEIR model with isolation of susceptible and exposed people."""

    def __init__(self, config):
        """Create the model. S0 defaults to N minus all other compartments."""
        cfg = build_config(
            DEFAULT_CONFIG,
            config,
            ("S0", ["E0", "I0", "Sq0", "Eq0", "H0", "R0"]),
        )
        validator = ParameterValidator()
        validator.validate_isolation(cfg)
        raise_on_invalid(validator)

        super().__init__("Isolation SEIR", cfg["days"], cfg["dt"])
        self.N = cfg["N"]
        self.beta = float(cfg["beta"])
        self.sigma = float(cfg["sigma"])
        self.gamma = float(cfg["gamma"])
        self.q = float(cfg["q"])
        self.deltaI = float(cfg["deltaI"])
        self.gammaI = float(cfg["gammaI"])
        self.lambda_val = float(cfg["lambda_val"])
        self.deltaH = float(cfg["deltaH"])
        self.alpha = float(cfg["alpha"])
        self.initial_state = [
            cfg["S0"], cfg["E0"], cfg["I0"], cfg["Sq0"],
            cfg["Eq0"], cfg["H0"], cfg["R0"],
        ]
        self.time = None
        self.S = None
        self.E = None
        self.I = None
        self.Sq = None
        self.Eq = None
        self.H = None
        self.R = None

    def _rhs(self):
        """Return the right-hand side of the seven-state system."""
        population = float(self.N)
        beta, sigma, gamma = self.beta, self.sigma, self.gamma
        q, deltaI, gammaI = self.q, self.deltaI, self.gammaI
        lam, deltaH, alpha = self.lambda_val, self.deltaH, self.alpha

        def rhs(_t, y):
            s_val, e_val, i_val, sq_val, eq_val, h_val, _r_val = y
            infection = beta * s_val * i_val / population
            isolate_s = q * s_val
            release = alpha * sq_val
            onset = sigma * e_val
            isolate_e = lam * e_val
            hospital_from_eq = deltaH * eq_val
            hospitalize = deltaI * i_val
            recover_i = gammaI * i_val
            recover_h = gamma * h_val
            return [
                -infection - isolate_s + release,               # S
                infection - onset - isolate_e,                  # E
                onset - hospitalize - recover_i,                # I
                isolate_s - release,                            # Sq
                isolate_e - hospital_from_eq,                   # Eq
                hospitalize + hospital_from_eq - recover_h,     # H
                recover_i + recover_h,                          # R
            ]

        return rhs

    def solve_ode(self):
        """Integrate the model and store the daily series as attributes.

        Sets the attributes ``time``, ``S``, ``E``, ``I``, ``Sq``, ``Eq``, ``H``, ``R``.
        Returns the result dictionary (see :meth:`to_dict`).
        """
        trajectory = integrate_daily(
            self._rhs(), self.initial_state, self.simulation_days, self.time_step_days
        )
        self.time = np.arange(self.simulation_days + 1, dtype=float)
        (self.S, self.E, self.I, self.Sq, self.Eq, self.H, self.R) = trajectory.T
        return self.to_dict()

    def to_dict(self):
        """Return the daily series and the population size as a dictionary."""
        return {
            "time": self.time,
            "S": self.S,
            "E": self.E,
            "I": self.I,
            "Sq": self.Sq,
            "Eq": self.Eq,
            "H": self.H,
            "R": self.R,
            "N": float(self.N),
        }
