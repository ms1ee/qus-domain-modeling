"""SIR (Susceptible-Infectious-Recovered) epidemic model.

Basic reproduction number: R0 = beta / gamma. Boundary handling:
    * gamma = 0 is rejected with a clear ValueError: the basic reproduction number
      R0 = beta / gamma would be a division by zero, so the parameter must be positive.
    * negative beta or gamma, non-finite values, non-integer or non-positive days,
      non-positive dt, abnormal populations or initial conditions are rejected with
      specific ValueError messages.
beta = 0 and I0 = 0 remain valid (no transmission / no initial infection).
"""

import numpy as np

from .common import clip_non_negative, default_susceptible, integrate_ode
from .validation import ParameterValidator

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
    """Return beta / gamma; raises ValueError if gamma is not positive."""
    if gamma <= 0:
        raise ValueError(
            f"basic reproduction number R0 = beta/gamma is undefined for gamma={gamma}: "
            "gamma must be a positive recovery rate (gamma=0 would cause division by zero)")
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
        """Basic reproduction number beta/gamma."""
        return self.r0

    def _validate(self):
        """Raise ValueError with specific messages for invalid parameters."""
        validator = ParameterValidator("SIR")
        validator.check_population(self.N)
        validator.check_non_negative("beta", self.beta)
        validator.check_non_negative("gamma", self.gamma)
        if validator.check_finite("gamma", self.gamma) and self.gamma == 0:
            validator._report(
                "out_of_range", "gamma",
                "gamma=0 is rejected: the basic reproduction number R0 = beta/gamma "
                "would divide by zero; gamma must be a positive recovery rate")
        validator.check_initial_conditions(
            {"S0": self.S0, "I0": self.I0, "R0": self.initial_recovered}, self.N)
        validator.check_time(self.simulation_days, self.dt)
        validator.raise_if_invalid()

        self.notes = []
        self.r0 = basic_reproduction_number(float(self.beta), float(self.gamma))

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
            return [-infection, infection - gamma * I, gamma * I]

        days = int(self.simulation_days)
        y0 = [float(self.S0), float(self.I0), float(self.initial_recovered)]
        traj = clip_non_negative(integrate_ode(rhs, y0, days, self.dt))
        self.time = np.arange(days + 1, dtype=float)
        return {"S": traj[:, 0].copy(), "I": traj[:, 1].copy(), "R": traj[:, 2].copy()}
