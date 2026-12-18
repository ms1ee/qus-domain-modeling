"""SI (Susceptible-Infectious) model: mass-action transmission without recovery."""

import numpy as np

from models._common import (check_population, check_rates, check_time_parameters,
                            derive_susceptible, integrate_ode, merge_config,
                            raise_on_errors)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}


def validate_si_config(cfg):
    """Raise ValueError describing every invalid SI parameter."""
    errors = []
    check_rates({"beta": cfg.get("beta"), "r": cfg.get("r")}, errors)
    check_time_parameters(cfg.get("days"), cfg.get("dt"), errors)
    check_population(cfg.get("N"), {"S": cfg.get("S0"), "I": cfg.get("I0")}, errors)
    raise_on_errors("SI", errors)


def _si_rhs(y, t, N, beta, r):
    """Right-hand side of the SI equations: dS/dt = -dI/dt = -beta*r*S*I/N."""
    S, I = y
    new_infections = beta * r * S * I / N
    return [-new_infections, new_infections]


class SIModel:
    """Deterministic SI model integrated with odeint."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        derive_susceptible(cfg, ["I0"])
        validate_si_config(cfg)
        for key, value in cfg.items():
            setattr(self, key, value)

    def _current_config(self):
        return {key: getattr(self, key) for key in DEFAULT_CONFIG}

    def run_simulation(self):
        """Run the simulation; returns {"S": array, "I": array}, one value per day (0..days)."""
        validate_si_config(self._current_config())
        sol = integrate_ode(
            _si_rhs, [self.S0, self.I0], self.days, self.dt,
            args=(float(self.N), float(self.beta), float(self.r)),
        )
        return {"S": np.asarray(sol[:, 0]), "I": np.asarray(sol[:, 1])}
