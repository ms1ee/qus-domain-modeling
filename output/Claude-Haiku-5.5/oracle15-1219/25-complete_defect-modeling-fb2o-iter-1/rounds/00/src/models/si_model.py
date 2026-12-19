"""Classic SI (Susceptible-Infectious) epidemic model.

Frequency-dependent transmission with contact rate r:
    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
"""

import numpy as np

from models._utils import check_days, check_positive, integrate_rk4, steps_per_day


class SIModel:
    """SI model integrated with a fixed-step fourth-order Runge-Kutta scheme."""

    DEFAULTS = {
        "N": 10000,
        "beta": 0.01,
        "r": 10.0,
        "S0": 9999.0,
        "I0": 1.0,
        "days": 200,
        "dt": 0.1,
    }

    def __init__(self, config=None):
        cfg = dict(self.DEFAULTS)
        cfg.update(config or {})
        self.config = cfg
        self.N = check_positive("N", cfg["N"])
        self.beta = check_positive("beta", cfg["beta"], allow_zero=True)
        self.r = check_positive("r", cfg["r"], allow_zero=True)
        self.S0 = check_positive("S0", cfg["S0"], allow_zero=True)
        self.I0 = check_positive("I0", cfg["I0"], allow_zero=True)
        if self.S0 + self.I0 > self.N * (1 + 1e-9):
            raise ValueError(
                f"S0 + I0 = {self.S0 + self.I0} exceeds total population N = {self.N}"
            )
        self.days = check_days(cfg["days"])
        self.dt = check_positive("dt", cfg["dt"])
        steps_per_day(self.dt)

    def _derivative(self, y):
        """Return dS/dt and dI/dt for the state vector ``y = [S, I]``."""
        s, i = y
        new_cases = self.beta * self.r * s * i / self.N
        return np.array([-new_cases, new_cases])

    def run_simulation(self):
        """Simulate the model.

        Returns:
            dict with numpy arrays "S" and "I" (one value per day, day 0 to
            ``days`` inclusive) and "time" (day indices).
        """
        trajectory = integrate_rk4(
            self._derivative, [self.S0, self.I0], self.days, self.dt
        )
        return {
            "S": trajectory[:, 0].copy(),
            "I": trajectory[:, 1].copy(),
            "time": np.arange(self.days + 1, dtype=float),
        }
