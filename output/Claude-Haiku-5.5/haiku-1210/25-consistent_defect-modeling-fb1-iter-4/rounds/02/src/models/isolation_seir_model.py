"""Improved SEIR model with isolation mechanisms (seven-state structure).

States: S, E, I, Sq (isolated susceptible), Eq (isolated exposed),
H (hospitalised), R.

Transitions (rates are per day):
    S  -> E   : beta * S * I / N                 (infection)
    E  -> I   : sigma * E                         (progression)
    I  -> R   : gamma * I                         (recovery)
    S  -> Sq  : q * S * I                         (isolation of susceptibles)
    E  -> Eq  : lambda_val * E                    (isolation of exposed)
    I  -> H   : deltaI * I                        (hospitalisation)
    H  -> R   : gammaI * H                        (recovery of hospitalised)
    Eq -> I   : deltaH * Eq                       (isolated exposed develop, other transition)
    Sq -> S   : alpha * Sq                        (release from isolation, other transition)

A rate of 0 disables the corresponding transition.
"""

import numpy as np

from config import ISOLATION_SEIR_PARAMS
from models.numerics import merge_config, rk4_integrate
from models.validation import ParameterValidator

RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI", "lambda_val", "deltaH", "alpha")
COMPARTMENT_KEYS = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")


class IsolationSEIRModel:
    """SEIR model extended with isolation and hospital compartments."""

    def __init__(self, config=None):
        cfg = merge_config(
            ISOLATION_SEIR_PARAMS,
            config,
            s0_others=("E0", "I0", "Sq0", "Eq0", "H0", "R0"),
        )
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
        self.S0 = cfg["S0"]
        self.E0 = cfg["E0"]
        self.I0 = cfg["I0"]
        self.Sq0 = cfg["Sq0"]
        self.Eq0 = cfg["Eq0"]
        self.H0 = cfg["H0"]
        self.R0 = cfg["R0"]
        self.days = cfg["days"]
        self.dt = cfg["dt"]

        # Results, populated by solve_ode()
        self.S = None
        self.E = None
        self.I = None
        self.Sq = None
        self.Eq = None
        self.H = None
        self.R = None
        self.time = None

        self.validate()

    def validate(self):
        """Check parameters; raise ValueError on any anomaly."""
        validator = ParameterValidator()
        validator.check_population(self.N)
        for key in RATE_KEYS:
            validator.check_non_negative(key, getattr(self, key))
        validator.check_initial_conditions(
            self.N,
            S0=self.S0,
            E0=self.E0,
            I0=self.I0,
            Sq0=self.Sq0,
            Eq0=self.Eq0,
            H0=self.H0,
            R0=self.R0,
        )
        validator.check_time(self.days, self.dt)
        validator.raise_if_invalid()

    def _derivatives(self, y):
        """Right-hand side of the seven-state system."""
        S, E, I, Sq, Eq, H, R = y
        N = float(self.N)

        infection = self.beta * S * I / N
        isolate_susceptible = self.q * S * I
        progression = self.sigma * E
        isolate_exposed = self.lambda_val * E
        recover_infectious = self.gamma * I
        hospitalise = self.deltaI * I
        recover_hospital = self.gammaI * H
        develop_isolated_exposed = self.deltaH * Eq
        release_isolated_susceptible = self.alpha * Sq

        dS = -infection - isolate_susceptible + release_isolated_susceptible
        dE = infection - progression - isolate_exposed
        dI = progression + develop_isolated_exposed - recover_infectious - hospitalise
        dSq = isolate_susceptible - release_isolated_susceptible
        dEq = isolate_exposed - develop_isolated_exposed
        dH = hospitalise - recover_hospital
        dR = recover_infectious + recover_hospital
        return np.array([dS, dE, dI, dSq, dEq, dH, dR])

    def solve_ode(self):
        """Integrate the model and store the compartments as attributes.

        After the call, attributes S, E, I, Sq, Eq, H, R and time hold numpy
        arrays with one value per day (day 0 .. days).

        Returns
        -------
        dict
            The same arrays keyed by compartment name.
        """
        self.validate()
        y0 = [
            self.S0,
            self.E0,
            self.I0,
            self.Sq0,
            self.Eq0,
            self.H0,
            self.R0,
        ]
        traj = rk4_integrate(self._derivatives, y0, self.days, self.dt)
        self.S = traj[:, 0].copy()
        self.E = traj[:, 1].copy()
        self.I = traj[:, 2].copy()
        self.Sq = traj[:, 3].copy()
        self.Eq = traj[:, 4].copy()
        self.H = traj[:, 5].copy()
        self.R = traj[:, 6].copy()
        self.time = np.arange(int(self.days) + 1, dtype=float)
        return {
            "S": self.S,
            "E": self.E,
            "I": self.I,
            "Sq": self.Sq,
            "Eq": self.Eq,
            "H": self.H,
            "R": self.R,
            "time": self.time,
        }
