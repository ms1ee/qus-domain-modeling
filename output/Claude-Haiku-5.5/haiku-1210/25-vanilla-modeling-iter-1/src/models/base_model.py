"""Abstract base class shared by all epidemic models.

Provides configuration merging, the common daily time grid and an ODE
integration helper based on scipy.integrate.solve_ivp.
"""

from abc import ABC, abstractmethod

import numpy as np
from scipy.integrate import solve_ivp


def merge_config(defaults, config):
    """Return a new dictionary where values in `config` override `defaults`."""
    if config is None:
        config = {}
    if not isinstance(config, dict):
        raise ValueError(f"Configuration must be a dict, got {type(config).__name__}")
    merged = dict(defaults)
    merged.update(config)
    return merged


def infer_susceptible(cfg, other_keys):
    """Set S0 = N - sum(other compartments) when S0 was not given."""
    if cfg.get("S0") is not None:
        return cfg
    try:
        cfg["S0"] = cfg["N"] - sum(cfg[key] for key in other_keys)
    except TypeError as exc:
        raise ValueError("Population and initial conditions must be numeric") from exc
    return cfg


class EpidemicModel(ABC):
    """Base class holding the model name, simulation length and time step (days)."""

    def __init__(self, name, simulation_days, time_step):
        self.name = name
        self.simulation_days = int(simulation_days)
        self.time_step = float(time_step)

    def time_points(self):
        """Daily time points from day 0 to day `simulation_days` inclusive."""
        return np.arange(self.simulation_days + 1, dtype=float)

    def integrate(self, rhs, y0):
        """Integrate an ODE system and return an array of shape (days + 1, n_states).

        Values are sampled once per day; negative numerical noise is clipped to 0.
        """
        t_eval = self.time_points()
        sol = solve_ivp(
            rhs,
            (0.0, float(self.simulation_days)),
            np.asarray(y0, dtype=float),
            t_eval=t_eval,
            max_step=self.time_step,
            rtol=1e-8,
            atol=1e-10,
        )
        if not sol.success or sol.y.shape[1] != t_eval.size:
            raise RuntimeError(f"{self.name} model: ODE integration failed ({sol.message})")
        return np.clip(sol.y.T, 0.0, None)

    @abstractmethod
    def run_simulation(self):
        """Run the simulation and return a dictionary of numpy arrays."""
