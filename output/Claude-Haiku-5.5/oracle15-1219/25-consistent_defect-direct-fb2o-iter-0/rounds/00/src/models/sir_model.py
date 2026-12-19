"""SIR (Susceptible-Infectious-Recovered) epidemic model with parameter validation."""

import logging
import math

from .common import (
    collect_initial_conditions,
    collect_population,
    collect_rate,
    collect_time,
    integrate_daily,
    is_real_number,
    raise_on_errors,
)
import numpy as np

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,        # initial number of recovered individuals (not R0 number)
    "days": 100,
    "dt": 1.0,
}


def validate_sir_config(cfg):
    """Check an SIR configuration and return a list of human-readable problems.

    Detected anomaly types: non-numeric/non-finite values, abnormal population,
    negative rates, out-of-range time parameters, abnormal initial conditions.
    """
    errors = []
    N = collect_population(cfg["N"], errors)
    collect_rate("transmission rate beta", cfg["beta"], errors)
    collect_rate("recovery rate gamma", cfg["gamma"], errors)
    collect_initial_conditions(
        N, {"S0": cfg["S0"], "I0": cfg["I0"], "R0": cfg["R0"]}, errors
    )
    collect_time(cfg["days"], cfg["dt"], errors)
    return errors


class SIRModel:
    """SIR model:

        dS/dt = -beta*S*I/N
        dI/dt =  beta*S*I/N - gamma*I
        dR/dt =  gamma*I

    The basic reproduction number is R0 = beta/gamma. gamma=0 is valid and
    reduces the model to SI dynamics (R0 is then infinite).
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
            if "S0" not in config and all(
                is_real_number(cfg[k]) for k in ("N", "I0", "R0")
            ):
                cfg["S0"] = cfg["N"] - cfg["I0"] - cfg["R0"]

        errors = validate_sir_config(cfg)
        raise_on_errors("SIR", errors)

        N = float(cfg["N"])
        beta = float(cfg["beta"])
        gamma = float(cfg["gamma"])
        init = {k: float(cfg[k]) for k in ("S0", "I0", "R0")}
        self.N = N
        self.beta = beta
        self.gamma = gamma
        self.S0 = init["S0"]
        self.I0 = init["I0"]
        self.R0 = init["R0"]
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])

        self.notes = []
        if gamma == 0:
            self.notes.append(
                "gamma=0: no recovery, the SIR model reduces to the SI model; "
                "basic reproduction number is infinite"
            )
        if beta == 0:
            self.notes.append("beta=0: no transmission, the epidemic cannot grow")
        if self.I0 == 0:
            self.notes.append("I0=0: no infectious individuals initially")
        for note in self.notes:
            logger.warning(note)

        # Division by zero is avoided explicitly when gamma == 0.
        self.basic_reproduction_number = beta / gamma if gamma > 0 else math.inf

    def _derivatives(self, y):
        """Right-hand side of the SIR equations."""
        S, I, R = y
        new_infections = self.beta * S * I / self.N
        recoveries = self.gamma * I
        return np.array([-new_infections, new_infections - recoveries, recoveries])

    def run_simulation(self):
        """Run the simulation.

        Returns:
            dict with "S", "I", "R" numpy arrays, one value per day (day 0..days).
        """
        traj = integrate_daily(
            self._derivatives, [self.S0, self.I0, self.R0], self.days, self.dt
        )
        return {"S": traj[:, 0].copy(), "I": traj[:, 1].copy(), "R": traj[:, 2].copy()}
