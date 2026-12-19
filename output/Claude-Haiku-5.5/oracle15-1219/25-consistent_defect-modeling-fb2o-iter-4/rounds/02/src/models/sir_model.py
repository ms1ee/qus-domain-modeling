"""SIR (Susceptible-Infectious-Recovered) epidemic model.

Basic reproduction number: R0 = beta / gamma. Boundary conditions:
    * gamma = 0 is valid: there is no recovery, the dynamics reduce exactly to the
      SI model, the recovered compartment stays at its initial value, and the basic
      reproduction number is reported as math.inf (no division by zero is performed).
    * beta = 0 and I0 = 0 are valid (no transmission / no initial infection).
    * days = 0 is valid and returns only the initial state (day 0).
Invalid inputs (negative values, non-integer or negative days, non-positive dt,
abnormal populations or initial conditions) raise ValueError with specific messages.
"""

import logging
import math

import numpy as np

from .common import clip_non_negative, default_susceptible, integrate_ode
from .validation import ParameterValidator, is_integer_valued, is_real_number

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": None,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 1.0,
}


def basic_reproduction_number(beta, gamma):
    """beta / gamma, or math.inf when gamma is zero (SI boundary case)."""
    if gamma == 0:
        return math.inf
    return beta / gamma


class SIRModel:
    """Susceptible-Infectious-Recovered model.

    Config key ``R0`` is the initial number of recovered individuals; the basic
    reproduction number is available as ``r0`` / ``basic_reproduction_number``.
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
        self.N = cfg["N"]
        self.beta = cfg["beta"]
        self.gamma = cfg["gamma"]
        self.I0 = cfg["I0"]
        self.initial_recovered = cfg["R0"]
        if cfg["S0"] is None:
            self.S0 = default_susceptible(self.N, self.I0, self.initial_recovered)
        else:
            self.S0 = cfg["S0"]
        self.simulation_days = cfg["days"]
        self.dt = cfg["dt"]
        self.time_step = self.dt
        self.r0 = float("nan")
        self.notes = []
        self.time = None
        self._validate()

    @property
    def basic_reproduction_number(self):
        """Basic reproduction number beta/gamma (math.inf when gamma is zero)."""
        return self.r0

    def _validate(self):
        """Raise ValueError with specific messages for invalid parameters."""
        validator = ParameterValidator("SIR")
        validator.check_population(self.N)
        validator.check_non_negative("beta", self.beta)
        validator.check_non_negative("gamma", self.gamma)
        validator.check_initial_conditions(
            {"S0": self.S0, "I0": self.I0, "R0": self.initial_recovered}, self.N)
        self._check_time(validator)
        validator.raise_if_invalid()

        self.notes = []
        if self.gamma == 0:
            self.notes.append("gamma=0: no recovery, the SIR model reduces to the SI model; "
                              "basic reproduction number is reported as infinity")
            logger.info(self.notes[-1])
        self.r0 = basic_reproduction_number(float(self.beta), float(self.gamma))

    def _check_time(self, validator):
        """Time checks: days may be 0 (initial state only); dt must be positive."""
        days = self.simulation_days
        if not (is_integer_valued(days) and days >= 0):
            validator.check_time(days, self.dt)  # reports the incorrect time parameter
            return
        if days == 0:
            if validator.check_finite("dt", self.dt) and self.dt <= 0:
                validator._report("incorrect_time_parameter", "dt",
                                  f"time step dt must be positive, got {self.dt}")
            return
        validator.check_time(days, self.dt)

    def run_simulation(self):
        """Integrate the SIR model.

        Returns:
            dict with numpy arrays "S", "I", "R", one value per day (day 0 .. days).
        """
        self._validate()
        N = float(self.N)
        beta = float(self.beta)
        gamma = float(self.gamma)

        def rhs(_t, y):
            S, I, _R = y
            infection = beta * S * I / N
            # With gamma == 0 the recovery term vanishes: exact SI dynamics.
            recovery = gamma * I
            return [-infection, infection - recovery, recovery]

        days = int(self.simulation_days)
        y0 = [float(self.S0), float(self.I0), float(self.initial_recovered)]
        traj = clip_non_negative(integrate_ode(rhs, y0, days, self.dt))
        self.time = np.arange(days + 1, dtype=float)
        return {"S": traj[:, 0].copy(), "I": traj[:, 1].copy(), "R": traj[:, 2].copy()}
