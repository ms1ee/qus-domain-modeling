"""Susceptible-Exposed-Infectious-Recovered (SEIR) epidemic model.

Dynamics (mass-action transmission)::

    force = beta * S * (I + eps * E)
    dS/dt = -force
    dE/dt =  force - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I

``eps`` (config key ``E_infectiousness``) is the relative infectiousness of
exposed (latent) individuals. ``eps = 0`` is the standard SEIR model.

Mass-action transmission lets the default PRD parameters (beta=0.03) produce a
genuine outbreak in a population of N=10000. The basic reproduction number for
these equations at the start of the epidemic is ``beta * N / gamma``.

The infection rate is ``beta * N`` per day at most, which is stiff for an
explicit integrator, so the day is subdivided into enough RK4 steps to keep the
integration stable.
"""

import math

import numpy as np

from models.ode_utils import (
    check_positive,
    integrate_daily,
    merge_config,
    steps_per_day,
    to_days,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "S0": None,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 1.0,
    "E_infectiousness": 0.0,
}


class SEIRModel:
    """SEIR model solved with a fixed-step RK4 integrator.

    Attributes
    ----------
    N : float
        Total population.
    R0_basic : float
        Basic reproduction number ``beta * N / gamma`` (mass-action form).
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = cfg["N"]
        self.beta = cfg["beta"]
        self.sigma = cfg["sigma"]
        self.gamma = cfg["gamma"]
        self.E0 = cfg["E0"]
        self.I0 = cfg["I0"]
        self.R0 = cfg["R0"]
        self.E_infectiousness = cfg["E_infectiousness"]
        # When S0 is not given, the remaining population is susceptible.
        if cfg["S0"] is None:
            self.S0 = self.N - self.E0 - self.I0 - self.R0
        else:
            self.S0 = cfg["S0"]
        self.days = to_days(cfg["days"])
        self.dt = cfg["dt"]
        self._validate()
        self.R0_basic = self.beta * self.N / self.gamma

    def _validate(self):
        """Check parameter validity and raise ValueError on problems."""
        check_positive("N", self.N)
        check_positive("beta", self.beta, allow_zero=True)
        check_positive("sigma", self.sigma, allow_zero=True)
        check_positive("gamma", self.gamma)
        check_positive("E_infectiousness", self.E_infectiousness, allow_zero=True)
        for name in ("S0", "E0", "I0", "R0"):
            check_positive(name, getattr(self, name), allow_zero=True)
        total = self.S0 + self.E0 + self.I0 + self.R0
        if not np.isclose(total, self.N, rtol=1e-9, atol=1e-6):
            raise ValueError(
                f"S0 + E0 + I0 + R0 must equal N (got {total} and N={self.N})"
            )
        steps_per_day(self.dt)

    def _rhs(self, y):
        """Right-hand side of the SEIR equations (mass-action transmission)."""
        s, e, i, _ = y
        force = self.beta * s * (i + self.E_infectiousness * e)
        return np.array(
            [
                -force,
                force - self.sigma * e,
                self.sigma * e - self.gamma * i,
                self.gamma * i,
            ]
        )

    def _integration_steps_per_day(self):
        """Number of RK4 sub-steps per day needed for a stable integration."""
        base = steps_per_day(self.dt)
        stiffness = math.ceil(2.0 * self.beta * self.N)
        return max(base, stiffness, 1)

    def run_simulation(self):
        """Run the simulation.

        Returns
        -------
        dict
            ``"S"``, ``"E"``, ``"I"``, ``"R"``, ``"time"`` numpy arrays (one
            value per day, day 0 to day ``days``) and ``"R0_basic"`` float.
        """
        n_sub = self._integration_steps_per_day()
        traj = integrate_daily(
            self._rhs,
            [self.S0, self.E0, self.I0, self.R0],
            self.days,
            1.0 / n_sub,
        )
        return {
            "S": traj[:, 0],
            "E": traj[:, 1],
            "I": traj[:, 2],
            "R": traj[:, 3],
            "time": np.arange(self.days + 1),
            "R0_basic": float(self.R0_basic),
        }
