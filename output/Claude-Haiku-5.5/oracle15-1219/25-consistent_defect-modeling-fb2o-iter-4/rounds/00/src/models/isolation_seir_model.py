"""Improved SEIR model with isolation and hospital treatment.

Seven compartments: S, E, I, Sq (isolated susceptible), Eq (isolated exposed),
H (hospitalised) and R. Transitions (rates per day):

    S  -> E   beta * S * I / N         infection
    S  -> Sq  q * S                    susceptible isolation (q)
    Sq -> S   lambda_val * Sq          release of isolated susceptible
    E  -> I   sigma * E                progression to infectious
    E  -> Eq  alpha * E                exposed isolation (alpha)
    Eq -> R   gamma * Eq               recovery of isolated exposed (gamma)
    I  -> R   gammaI * I               recovery of infectious (gammaI)
    I  -> H   deltaI * I               hospitalisation (deltaI)
    H  -> R   deltaH * H               discharge from hospital (deltaH)

A rate of zero disables the corresponding transition.
"""

import numpy as np

from .common import clip_non_negative, integrate_ode
from .validation import ParameterValidator

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.35,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.05,
    "alpha": 0.05,
    "S0": 9990,
    "E0": 0,
    "I0": 10,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")
RATE_NAMES = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI",
              "lambda_val", "deltaH", "alpha")
INITIAL_NAMES = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")


class IsolationSEIRModel:
    """Seven-compartment SEIR model with isolation and hospitalisation."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
        for key, value in cfg.items():
            setattr(self, key, value)
        self.simulation_days = cfg["days"]
        self.time = None
        self._validate()
        self.isolation_enabled = bool(self.q > 0 or self.alpha > 0)
        for name in STATE_NAMES:
            setattr(self, name, None)

    def _validate(self):
        """Raise ValueError if any parameter or initial condition is invalid."""
        validator = ParameterValidator("IsolationSEIR")
        validator.check_population(self.N)
        for name in RATE_NAMES:
            validator.check_non_negative(name, getattr(self, name))
        validator.check_range("q", self.q, 0.0, 1.0)
        validator.check_initial_conditions(
            {name: getattr(self, name) for name in INITIAL_NAMES}, self.N)
        validator.check_time(self.simulation_days, self.dt)
        validator.raise_if_invalid()

    def _make_rhs(self):
        """Build the right-hand side of the seven-compartment ODE system."""
        N = float(self.N)
        beta = float(self.beta)
        sigma = float(self.sigma)
        gamma = float(self.gamma)
        q = float(self.q)
        deltaI = float(self.deltaI)
        gammaI = float(self.gammaI)
        lam = float(self.lambda_val)
        deltaH = float(self.deltaH)
        alpha = float(self.alpha)

        def rhs(_t, y):
            S, E, I, Sq, Eq, H, _R = y
            infection = beta * S * I / N
            isolate_s = q * S
            release_s = lam * Sq
            progression = sigma * E
            isolate_e = alpha * E
            hospitalise = deltaI * I
            recover_i = gammaI * I
            discharge = deltaH * H
            recover_eq = gamma * Eq
            return [
                -infection - isolate_s + release_s,
                infection - progression - isolate_e,
                progression - hospitalise - recover_i,
                isolate_s - release_s,
                isolate_e - recover_eq,
                hospitalise - discharge,
                recover_i + discharge + recover_eq,
            ]

        return rhs

    def solve_ode(self):
        """Integrate the model and store the results as attributes.

        Sets the attributes S, E, I, Sq, Eq, H, R (numpy arrays, one value per day)
        and time (day numbers).
        """
        self._validate()
        days = int(self.simulation_days)
        y0 = [float(getattr(self, name)) for name in INITIAL_NAMES]
        traj = clip_non_negative(integrate_ode(self._make_rhs(), y0, days, self.dt))
        self.time = np.arange(days + 1, dtype=float)
        for index, name in enumerate(STATE_NAMES):
            setattr(self, name, traj[:, index].copy())

    def mass_balance_error(self):
        """Maximum absolute deviation of the total population from N (after solve_ode)."""
        if self.S is None:
            raise RuntimeError("solve_ode() must be called first")
        total = sum(getattr(self, name) for name in STATE_NAMES)
        return float(np.max(np.abs(total - float(self.N))))
