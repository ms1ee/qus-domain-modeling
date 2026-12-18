"""Spatial SEIR-type model with Brownian motion on a 2D grid.

Each individual performs a reflected Brownian motion on [0, grid_size]^2.
Infection is possible between susceptible and infectious individuals that are
not isolated. The per-contact infection probability per day is
1 - exp(-beta * k(d)), where k(d) = exp(-d^2 / (2 sigma^2)) is a Gaussian
distance kernel of width sigma.
"""

from __future__ import annotations

import logging
import math
from typing import Dict, List

import numpy as np

from models.base import merge_config
from validation import (
    require_non_negative,
    require_non_negative_int,
    require_positive,
    require_positive_int,
)

logger = logging.getLogger(__name__)

STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "sigma_rate": 0.2,
    "gamma": 0.1,
    "v1": 1.0 / 5.0,
    "v2": 1.0 / 3.0,
    "isolation_duration": 14,
    "days": 100,
    "dt": 1.0,
    "initial_infected": None,  # None means min(5, num_individuals)
    "seed": 42,
}


def _reflect(position: float, size: float) -> float:
    """Reflect a coordinate back into [0, size] (reflecting boundaries)."""
    period = 2.0 * size
    p = position % period
    if p > size:
        p = period - p
    return p


def _probability(rate: float, dt: float) -> float:
    """Probability of at least one event in a time step dt for a rate."""
    return -math.expm1(-rate * dt)


class Individual:
    """A single person located on the grid."""

    def __init__(self, x: float, y: float, state: str = "S"):
        if state not in STATES:
            raise ValueError(f"state must be one of {STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma: float, grid_size: float) -> None:
        """Perform one Brownian motion step; isolated individuals stay put."""
        if self.is_isolated:
            return
        if sigma < 0:
            raise ValueError("sigma must be >= 0")
        dx, dy = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + dx, grid_size)
        self.y = _reflect(self.y + dy, grid_size)

    def _isolate(self) -> None:
        self.is_isolated = True
        self.isolation_time = 0.0

    def _release(self) -> None:
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt) -> None:
        """One time step of disease progression and isolation management.

        sigma_rate: E -> I rate; gamma: I -> R rate;
        v1: isolation rate for exposed individuals; v2: isolation rate for infectious ones;
        isolation_duration: days in isolation before release.
        """
        if dt <= 0:
            raise ValueError("dt must be > 0")
        if self.state == "E":
            if np.random.random() < _probability(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if np.random.random() < _probability(gamma, dt):
                self.state = "R"

        if self.is_isolated:
            self.isolation_time += dt
            if self.state == "R" or self.isolation_time >= isolation_duration:
                self._release()
            return

        if self.state == "E" and v1 > 0 and np.random.random() < _probability(v1, dt):
            self._isolate()
        elif self.state == "I" and v2 > 0 and np.random.random() < _probability(v2, dt):
            self._isolate()


class SpatialBrownianModel:
    """Agent-based spatial SEIR-type model with Brownian motion and isolation."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.grid_size = require_positive("grid_size", cfg["grid_size"])
        self.num_individuals = require_positive_int("num_individuals", cfg["num_individuals"])
        self.sigma = require_non_negative("sigma", cfg["sigma"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.sigma_rate = require_non_negative("sigma_rate", cfg["sigma_rate"])
        self.gamma = require_non_negative("gamma", cfg["gamma"])
        self.v1 = require_non_negative("v1", cfg["v1"])
        self.v2 = require_non_negative("v2", cfg["v2"])
        self.isolation_duration = require_non_negative(
            "isolation_duration", cfg["isolation_duration"]
        )
        self.days = require_positive_int("days", cfg["days"])
        self.dt = require_positive("dt", cfg["dt"])
        if cfg["initial_infected"] is None:
            initial = min(5, self.num_individuals)
        else:
            initial = require_non_negative_int("initial_infected", cfg["initial_infected"])
        self.initial_infected = initial
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        # Store any extra configuration keys as attributes as well.
        for key, value in cfg.items():
            if key not in self.__dict__:
                setattr(self, key, value)
        self.history = None
        seed = getattr(self, "seed", None)
        if seed is not None:
            np.random.seed(int(seed))
        self.individuals: List[Individual] = self._create_population()

    def _create_population(self) -> List[Individual]:
        """Place individuals uniformly at random and seed initial infections."""
        n = self.num_individuals
        xs = np.random.uniform(0.0, self.grid_size, n)
        ys = np.random.uniform(0.0, self.grid_size, n)
        infected = set(
            np.random.choice(n, self.initial_infected, replace=False).tolist()
        )
        return [
            Individual(xs[i], ys[i], "I" if i in infected else "S") for i in range(n)
        ]

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals."""
        return float(math.hypot(ind1.x - ind2.x, ind1.y - ind2.y))

    def transmission_step(self) -> int:
        """Infect susceptibles near infectious individuals; returns number of new infections.

        Per-contact infection probability is 1 - exp(-beta * exp(-d^2 / (2 sigma^2))).
        Only non-isolated susceptibles and non-isolated infectious individuals take part.
        """
        susceptible = [
            ind for ind in self.individuals if ind.state == "S" and not ind.is_isolated
        ]
        infectious = [
            ind for ind in self.individuals if ind.state == "I" and not ind.is_isolated
        ]
        if not susceptible or not infectious or self.beta == 0:
            return 0
        s_xy = np.array([[ind.x, ind.y] for ind in susceptible])
        i_xy = np.array([[ind.x, ind.y] for ind in infectious])
        d2 = np.sum((s_xy[:, None, :] - i_xy[None, :, :]) ** 2, axis=2)
        width = max(self.sigma, 1e-9)
        kernel = np.exp(-d2 / (2.0 * width ** 2))
        p_each = -np.expm1(-self.beta * kernel)
        p_each = np.clip(p_each, 0.0, 1.0 - 1e-12)
        log_escape = np.sum(np.log1p(-p_each), axis=1)
        p_infect = -np.expm1(log_escape)
        draws = np.random.random(len(susceptible)) < p_infect
        for ind, flag in zip(susceptible, draws):
            if flag:
                ind.state = "E"
        return int(np.sum(draws))

    def _record(self, history: Dict[str, np.ndarray], day: int) -> None:
        """Store state counts for a given day."""
        states = [ind.state for ind in self.individuals]
        for st in STATES:
            history[st][day] = states.count(st)
        history["isolated"][day] = sum(1 for ind in self.individuals if ind.is_isolated)

    def _snapshot(self, day: int) -> dict:
        """Capture positions, states and isolation flags for visualisation."""
        return {
            "day": day,
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "state": np.array([ind.state for ind in self.individuals]),
            "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
        }

    def run_simulation(self, record_frames: bool = False, frame_interval: int = 5) -> dict:
        """Simulate the spatial process day by day.

        Returns a dictionary with arrays "time", "S", "E", "I", "R", "isolated"
        (one value per day from day 0 to days) and "snapshots" (list of frame dicts
        when record_frames is True).
        """
        frame_interval = require_positive_int("frame_interval", frame_interval)
        days = self.days
        history = {key: np.zeros(days + 1, dtype=float) for key in STATES + ("isolated",)}
        snapshots: List[dict] = []
        self._record(history, 0)
        if record_frames:
            snapshots.append(self._snapshot(0))
        for day in range(1, days + 1):
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(
                    self.sigma_rate,
                    self.gamma,
                    self.v1,
                    self.v2,
                    self.isolation_duration,
                    self.dt,
                )
            self._record(history, day)
            if record_frames and (day % frame_interval == 0 or day == days):
                snapshots.append(self._snapshot(day))
        result = {"time": np.arange(days + 1, dtype=float)}
        result.update(history)
        result["snapshots"] = snapshots
        self.history = result
        return result
