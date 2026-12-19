"""Classic SIR (Susceptible-Infectious-Recovered) epidemic model.

    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I
"""

import numpy as np

from models._utils import (
    check_compartment_sum,
    check_days,
    check_positive,
    integrate_rk4,
    steps_per_day,
)


class SIRModel:
    """SIR model integrated with a fixed-step fourth-order Runge-Kutta scheme.

    The config key ``R0`` is the initial number of recovered individuals; the
    basic reproduction number is available from :meth:`basic_reproduction_number`.
    """

    DEFAULTS = {
        "N": 10000,
        "beta": 0.05,
        "gamma": 0.1,
        "S0": None,
        "I0": 1,
        "R0": 0,
        "days": 100,
        "dt": 0.1,
    }

    def __init__(self, config=None):
        cfg = dict(self.DEFAULTS)
        cfg.update(config or {})
        self.config = cfg
        self.N = check_positive("N", cfg["N"])
        self.beta = check_positive("beta", cfg["beta"], allow_zero=True)
        self.gamma = check_positive("gamma", cfg["gamma"])
        self.I0 = check_positive("I0", cfg["I0"], allow_zero=True)
        self.initial_recovered = check_positive("R0", cfg["R0"], allow_zero=True)
        if cfg["S0"] is None:
            self.S0 = self.N - self.I0 - self.initial_recovered
            if self.S0 < 0:
                raise ValueError("I0 + R0 exceeds the total population N")
        else:
            self.S0 = check_positive("S0", cfg["S0"], allow_zero=True)
        check_compartment_sum(self.N, [self.S0, self.I0, self.initial_recovered],
                              "S0 + I0 + R0")
        self.days = check_days(cfg["days"])
        self.dt = check_positive("dt", cfg["dt"])
        steps_per_day(self.dt)

    def basic_reproduction_number(self):
        """Return the basic reproduction number R0 = beta / gamma."""
        return self.beta / self.gamma

    def _derivative(self, y):
        """Return the time derivative of the state vector ``y = [S, I, R]``."""
        s, i, _ = y
        new_infections = self.beta * s * i / self.N
        recoveries = self.gamma * i
        return np.array([-new_infections, new_infections - recoveries, recoveries])

    def run_simulation(self):
        """Simulate the model.

        Returns:
            dict with numpy arrays "S", "I", "R" (one value per day, day 0 to
            ``days`` inclusive) and "time" (day indices).
        """
        trajectory = integrate_rk4(
            self._derivative,
            [self.S0, self.I0, self.initial_recovered],
            self.days,
            self.dt,
        )
        return {
            "S": trajectory[:, 0].copy(),
            "I": trajectory[:, 1].copy(),
            "R": trajectory[:, 2].copy(),
            "time": np.arange(self.days + 1, dtype=float),
        }
