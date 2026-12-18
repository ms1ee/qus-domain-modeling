"""Susceptible-Infectious (SI) epidemic model.

The incidence is the mass-action term ``beta * r * S * I / N``. The ODE
system is integrated with a fixed-step fourth-order Runge-Kutta scheme.
"""

from .base import (
    check_compartments,
    check_days,
    check_non_negative,
    check_positive,
    check_time_step,
    merge_config,
    rk4_integrate,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "I0": 1,
    "days": 200,
    "dt": 0.1,
}


class SIModel:
    """SI model: susceptibles become infectious and never recover.

    Config keys: N, beta, r, S0, I0, days, dt. ``S0`` defaults to N - I0.
    """

    model_type = "SI"

    def __init__(self, config=None):
        user_cfg = merge_config({}, config)
        cfg = merge_config(DEFAULT_CONFIG, user_cfg)
        self.N = check_positive("N", cfg["N"])
        self.beta = check_non_negative("beta", cfg["beta"])
        self.r = check_non_negative("r", cfg["r"])
        self.I0 = check_non_negative("I0", cfg["I0"])
        self.S0 = check_non_negative(
            "S0", user_cfg.get("S0", self.N - self.I0)
        )
        check_compartments(self.N, {"S0": self.S0, "I0": self.I0})
        self.days = check_days(cfg["days"])
        self.dt = check_time_step(cfg["dt"])
        self.effective_rate = self.beta * self.r

    def _derivative(self, y):
        """Right-hand side of the SI system for state ``y = [S, I]``."""
        s_val, i_val = y
        new_infections = self.effective_rate * s_val * i_val / self.N
        return _array2(-new_infections, new_infections)

    def run_simulation(self):
        """Integrate the model.

        Returns
        -------
        dict
            ``"S"`` and ``"I"``: numpy arrays with one value per day,
            from day 0 to day ``days`` inclusive.
        """
        arr = rk4_integrate(
            self._derivative, [self.S0, self.I0], self.days, self.dt
        )
        return {"S": arr[:, 0].copy(), "I": arr[:, 1].copy()}


def _array2(first, second):
    """Build a 2-element numpy array (kept separate for readability)."""
    import numpy as np

    return np.array([first, second], dtype=float)
