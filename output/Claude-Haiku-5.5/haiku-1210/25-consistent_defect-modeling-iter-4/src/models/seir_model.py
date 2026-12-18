"""Susceptible-Exposed-Infectious-Recovered (SEIR) model."""

from __future__ import annotations

import logging
from numbers import Real

import numpy as np

from models.base import conservation_error, derive_susceptible, integrate_rk4, safe_ratio
from models.validation import ParameterValidator, ValidationError, raise_if_invalid

logger = logging.getLogger(__name__)


class SEIRModel:
    """SEIR model with contact rate r.

    Force of infection: lambda = beta*r*S*(I + eps*E)/N, where eps is the
    ``latent_infectiousness`` (0 = exposed individuals are not infectious).

    Config keys: N, beta, sigma, gamma, r, S0, E0, I0, R0, days, dt,
    latent_infectiousness.
    """

    DEFAULTS = {
        "N": 10000,
        "beta": 0.03,
        "sigma": 0.1,
        "gamma": 0.1,
        "r": 20.0,
        "S0": None,
        "E0": 0,
        "I0": 1,
        "R0": 0,
        "days": 160,
        "dt": 1.0,
        "latent_infectiousness": 0.0,
    }

    def __init__(self, config=None):
        cfg = dict(self.DEFAULTS)
        cfg.update(config or {})
        if cfg.get("S0") is None:
            cfg["S0"] = derive_susceptible(cfg, ["E0", "I0", "R0"])
        errors = ParameterValidator().validate("seir", cfg)
        eps = cfg["latent_infectiousness"]
        if not (isinstance(eps, Real) and not isinstance(eps, bool) and 0 <= eps <= 1):
            errors.append(ValidationError("latent_infectiousness", "out_of_range",
                                          f"latent_infectiousness must lie in [0, 1], got {eps!r}"))
        raise_if_invalid(errors)
        self.config = cfg
        self.N = int(cfg["N"])
        self.beta = float(cfg["beta"])
        self.sigma = float(cfg["sigma"])
        self.gamma = float(cfg["gamma"])
        self.r = float(cfg["r"])
        self.S0 = int(cfg["S0"])
        self.E0 = int(cfg["E0"])
        self.I0 = int(cfg["I0"])
        self.R0 = int(cfg["R0"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.latent_infectiousness = float(eps)
        self.basic_reproduction_number = safe_ratio(self.beta * self.r, self.gamma)
        self.last_conservation_error = 0.0

    def _rhs(self, y):
        s, e, i, _r = y
        force = self.beta * self.r * s * (i + self.latent_infectiousness * e) / self.N
        return np.array([-force,
                         force - self.sigma * e,
                         self.sigma * e - self.gamma * i,
                         self.gamma * i])

    def run_simulation(self) -> dict:
        """Integrate the SEIR model.

        Returns arrays S, E, I, R, time, and the scalar "R0_basic" = beta*r/gamma.
        """
        y0 = [self.S0, self.E0, self.I0, self.R0]
        traj = integrate_rk4(self._rhs, y0, self.days, self.dt)
        self.last_conservation_error = conservation_error(traj, self.N)
        return {
            "S": traj[:, 0].copy(),
            "E": traj[:, 1].copy(),
            "I": traj[:, 2].copy(),
            "R": traj[:, 3].copy(),
            "time": np.arange(traj.shape[0], dtype=float),
            "R0_basic": self.basic_reproduction_number,
        }
