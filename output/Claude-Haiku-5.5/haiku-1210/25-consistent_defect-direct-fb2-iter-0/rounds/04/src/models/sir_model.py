"""Susceptible-Infectious-Recovered (SIR) model.

    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I

Config key ``R0`` is the initial number of recovered individuals; the basic
reproduction number is available via :meth:`SIRModel.basic_reproduction_number`.
"""

import logging

import numpy as np

from models.integrator import rk4_integrate
from models.validation import (
    check_initial,
    check_population,
    check_rate,
    check_time,
    check_totals,
    is_real_number,
    raise_if_errors,
)

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 0.1,
}


def _check_days(days, errors):
    """Accept zero days (single output row); reject negative or non-integer values."""
    if (not is_real_number(days)) or float(days) != int(float(days)) or days < 0:
        errors.append(f"incorrect time parameter: days must be a non-negative integer, got {days!r}")
        return False
    return True


def validate_sir_parameters(config):
    """Return a list of human readable parameter errors (empty if valid).

    Detects: non-numeric / negative values, out-of-range values, abnormal
    initial conditions, incorrect time parameters and abnormal population.
    """
    errors = []
    n_ok = check_population(config["N"], errors)
    check_rate("beta", config["beta"], errors)
    check_rate("gamma", config["gamma"], errors)
    init_ok = all([
        check_initial("S0", config["S0"], errors),
        check_initial("I0", config["I0"], errors),
        check_initial("R0", config["R0"], errors),
    ])
    _check_days(config["days"], errors)
    # days has been checked above; check_time validates the step size only.
    check_time(1, config["dt"], errors)
    if n_ok and init_ok:
        check_totals(
            config["N"],
            {"S0": config["S0"], "I0": config["I0"], "R0": config["R0"]},
            errors,
        )
    return errors


def _non_negative(state):
    """Clamp compartments to be non-negative (boundary condition of the model)."""
    return np.maximum(state, 0.0)


class SIRModel:
    """Deterministic SIR model integrated with RK4."""

    def __init__(self, config=None):
        user = dict(config) if config else {}
        self.config = dict(DEFAULT_CONFIG)
        self.config.update(user)
        # If only the population is supplied, the susceptible count follows
        # from it: S0 = N - I0 - R0 (keeps the initial state consistent).
        if "N" in user and "S0" not in user and is_real_number(user["N"]):
            self.config["S0"] = user["N"] - self.config["I0"] - self.config["R0"]
        raise_if_errors(validate_sir_parameters(self.config), "SIR")
        c = self.config
        self.N = float(c["N"])
        self.beta = float(c["beta"])
        self.gamma = float(c["gamma"])
        self.S0 = float(c["S0"])
        self.I0 = float(c["I0"])
        self.initial_recovered = float(c["R0"])
        self.days = int(c["days"])
        self.dt = float(c["dt"])
        self.result = None

    def basic_reproduction_number(self):
        """Return R0 = beta / gamma.

        R0 is undefined when gamma = 0 (division by zero). Instead of crashing
        or returning a silent infinity, a ValueError with a clear message is
        raised. The simulation itself still accepts gamma = 0 (SI behaviour).
        """
        if self.gamma == 0:
            raise ValueError(
                "cannot compute basic reproduction number R0 = beta/gamma: "
                "gamma=0 (no recovery) makes R0 undefined; "
                "the simulation still runs and reduces to the SI model"
            )
        return self.beta / self.gamma

    def run_simulation(self):
        """Run the simulation; returns {"S", "I", "R"} arrays, one value per day.

        Compartments are kept non-negative at every integration sub-step, so a
        large beta combined with a coarse time step cannot produce negative
        populations. ``days=0`` returns the initial state only.
        """
        raise_if_errors(validate_sir_parameters(self.config), "SIR")
        if self.gamma == 0:
            logger.warning("gamma=0 supplied: recovery disabled (SI behaviour)")

        def rhs(y):
            s, i, _ = y
            new_infections = self.beta * s * i / self.N
            return np.array([-new_infections,
                             new_infections - self.gamma * i,
                             self.gamma * i])

        y0 = [self.S0, self.I0, self.initial_recovered]
        traj = rk4_integrate(rhs, y0, self.days, self.dt, project=_non_negative)
        self.result = {
            "S": traj[:, 0].copy(),
            "I": traj[:, 1].copy(),
            "R": traj[:, 2].copy(),
        }
        return self.result
