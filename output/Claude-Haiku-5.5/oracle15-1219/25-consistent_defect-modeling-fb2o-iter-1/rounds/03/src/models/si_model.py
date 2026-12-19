"""Susceptible-Infectious (SI) model.

    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N

The equations are advanced with explicit Euler steps of size ``dt`` (days),
and the state is recorded once per day.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from models.base import Model, merge_config
from models.ode_utils import euler_daily
from models.validation import ParameterValidator

SI_DEFAULTS: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}


class SIModel(Model):
    """SI model with contact-based transmission over a fixed population."""

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        cfg = merge_config(SI_DEFAULTS, config)
        validator = ParameterValidator()
        validator.check_population("N", cfg["N"])
        validator.check_rate("beta", cfg["beta"])
        validator.check_rate("r", cfg["r"])
        validator.check_initial_conditions(cfg["N"], {"S0": cfg["S0"], "I0": cfg["I0"]})
        validator.check_time(cfg["days"], cfg["dt"])
        validator.raise_if_invalid("SI")

        super().__init__("SI", cfg["days"])
        self.config = cfg
        self.N = cfg["N"]
        self.beta = float(cfg["beta"])
        self.r = float(cfg["r"])
        self.S0 = cfg["S0"]
        self.I0 = cfg["I0"]
        self.dt = float(cfg["dt"])

    def _derivatives(self, t: float, y) -> list:
        """Right-hand side of the SI equations."""
        susceptible, infectious = y
        new_infections = self.beta * self.r * susceptible * infectious / self.N
        return [-new_infections, new_infections]

    def run_simulation(self) -> dict:
        """Simulate the model.

        Returns
        -------
        dict
            ``"S"`` and ``"I"``: arrays with one value per day (day 0 to ``days``).
        """
        states = euler_daily(
            self._derivatives, [self.S0, self.I0], self.simulation_days, self.dt
        )
        return {"S": states[:, 0], "I": states[:, 1]}
