"""Susceptible-Infectious (SI) model."""

from __future__ import annotations

import numpy as np

from models.integrator import integrate_ode
from validation import check_model_parameters, raise_on_invalid

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}


def si_rhs(y, t, k, N):
    """Right-hand side of the SI model.

    dS/dt = -k*S*I/N,  dI/dt = k*S*I/N with k = beta * r.
    """
    S, I = y
    new_infections = k * S * I / N
    return [-new_infections, new_infections]


class SIModel:
    """SI model with contact rate r and transmission rate beta."""

    def __init__(self, config=None):
        user_cfg = dict(config) if config else {}
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(user_cfg)
        if "S0" not in user_cfg:
            try:
                cfg["S0"] = cfg["N"] - cfg["I0"]
            except TypeError:
                pass  # validation below reports the non-numeric value

        problems = check_model_parameters(
            N=cfg["N"],
            rates={"beta": cfg["beta"], "r": cfg["r"]},
            initial={"S0": cfg["S0"], "I0": cfg["I0"]},
            days=cfg["days"],
            dt=cfg["dt"],
        )
        raise_on_invalid(problems)

        self.config = cfg
        self.N = cfg["N"]
        self.beta = float(cfg["beta"])
        self.r = float(cfg["r"])
        self.S0 = float(cfg["S0"])
        self.I0 = float(cfg["I0"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])

    def run_simulation(self) -> dict:
        """Run the SI simulation.

        Returns
        -------
        dict
            ``"S"`` and ``"I"``: numpy arrays with one value per day (day 0..days).
        """
        k = self.beta * self.r
        out = integrate_ode(
            si_rhs,
            [self.S0, self.I0],
            self.days,
            self.dt,
            args=(k, float(self.N)),
        )
        return {"S": out[:, 0], "I": out[:, 1]}
