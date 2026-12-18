"""Spatial SEIR model on a 2D grid with Brownian motion of individuals.

Each day (one step):
    1. transmission: susceptibles near non-isolated infectious individuals
       become exposed with a probability that depends on distance;
    2. state progression: E -> I, I -> R, and isolation onset / release;
    3. movement: every non-isolated individual performs a Brownian step.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import numpy as np

from validation import (
    require_non_negative,
    require_positive,
    require_positive_int,
    require_probability,
)

logger = logging.getLogger(__name__)

STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG: Dict[str, Any] = {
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
    "initial_infected": 10,
    "transmission_distance": 4.0,
    "frame_interval": 5,
    "seed": 42,
}


@dataclass
class IsolationStrategy:
    """Isolation strategy: rates of isolation onset and its duration in days."""

    exposed_isolation_rate: float = 1.0 / 5.0
    infectious_isolation_rate: float = 1.0 / 3.0
    isolation_duration_days: int = 14

    def to_config(self) -> Dict[str, Any]:
        """Convert the strategy to spatial model configuration keys."""
        return {
            "v1": self.exposed_isolation_rate,
            "v2": self.infectious_isolation_rate,
            "isolation_duration": self.isolation_duration_days,
        }


def _reflect(position: float, grid_size: float) -> float:
    """Reflect a coordinate back into the interval [0, grid_size]."""
    period = 2.0 * grid_size
    p = position % period
    if p > grid_size:
        p = period - p
    return p


def _event_probability(rate: float, dt: float) -> float:
    """Probability that a Poisson event with the given rate occurs within dt."""
    if rate <= 0:
        return 0.0
    return 1.0 - math.exp(-rate * dt)


class Individual:
    """A single agent located on the grid."""

    def __init__(self, x: float, y: float, state: str) -> None:
        if state not in STATES:
            raise ValueError(f"state must be one of {STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0
        self.infection_day = -1

    def move(self, sigma: float, grid_size: float) -> None:
        """Perform one Brownian motion step; isolated individuals stay still."""
        if self.is_isolated:
            return
        dx, dy = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + float(dx), grid_size)
        self.y = _reflect(self.y + float(dy), grid_size)

    def _start_isolation(self) -> None:
        self.is_isolated = True
        self.isolation_time = 0.0

    def update_state(
        self,
        sigma_rate: float,
        gamma: float,
        v1: float,
        v2: float,
        isolation_duration: float,
        dt: float,
    ) -> None:
        """Advance progression and isolation by one time step of length dt (days).

        sigma_rate: E -> I rate; gamma: I -> R rate; v1: isolation rate for
        exposed individuals; v2: isolation rate for infectious individuals.
        """
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0
        if not self.is_isolated:
            if self.state == "E" and np.random.random() < _event_probability(v1, dt):
                self._start_isolation()
            elif self.state == "I" and np.random.random() < _event_probability(v2, dt):
                self._start_isolation()
        if self.state == "E":
            if np.random.random() < _event_probability(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if np.random.random() < _event_probability(gamma, dt):
                self.state = "R"


class SpatialBrownianModel:
    """Spatial SEIR-type model with Brownian motion and isolation management."""

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
        self.grid_size = require_positive_int("grid_size", cfg["grid_size"])
        self.num_individuals = require_positive_int("num_individuals", cfg["num_individuals"])
        self.sigma = require_non_negative("sigma", cfg["sigma"])
        self.beta = require_probability("beta", cfg["beta"])
        self.sigma_rate = require_non_negative("sigma_rate", cfg["sigma_rate"])
        self.gamma = require_non_negative("gamma", cfg["gamma"])
        self.v1 = require_non_negative("v1", cfg["v1"])
        self.v2 = require_non_negative("v2", cfg["v2"])
        self.isolation_duration = require_non_negative(
            "isolation_duration", cfg["isolation_duration"]
        )
        self.days = require_positive_int("days", cfg["days"])
        self.dt = require_positive("dt", cfg["dt"])
        self.initial_infected = int(
            require_non_negative("initial_infected", cfg["initial_infected"])
        )
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.transmission_distance = require_positive(
            "transmission_distance", cfg["transmission_distance"]
        )
        self.frame_interval = require_positive_int("frame_interval", cfg["frame_interval"])
        self.seed = cfg.get("seed")
        # Keep any additional configuration keys as attributes as well.
        for key, value in cfg.items():
            if not hasattr(self, key):
                setattr(self, key, value)
        self.config = cfg
        self.current_day = 0
        if self.seed is not None:
            np.random.seed(int(self.seed))
        self.individuals: List[Individual] = self._create_individuals()

    def _create_individuals(self) -> List[Individual]:
        """Place individuals uniformly at random and seed initial infections."""
        n = self.num_individuals
        xs = np.random.uniform(0.0, self.grid_size, n)
        ys = np.random.uniform(0.0, self.grid_size, n)
        infected_idx = set(np.random.choice(n, self.initial_infected, replace=False).tolist())
        individuals = []
        for idx in range(n):
            state = "I" if idx in infected_idx else "S"
            ind = Individual(xs[idx], ys[idx], state)
            if state == "I":
                ind.infection_day = 0
            individuals.append(ind)
        return individuals

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals on the grid."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self) -> int:
        """Infect susceptibles near non-isolated infectious individuals.

        Per-contact transmission probability is beta * exp(-(d / d0)^2), where d0
        is the transmission distance. Returns the number of new exposures.
        """
        infectious = [ind for ind in self.individuals if ind.state == "I" and not ind.is_isolated]
        susceptible = [ind for ind in self.individuals if ind.state == "S"]
        if not infectious or not susceptible:
            return 0
        src_x = np.array([ind.x for ind in infectious])
        src_y = np.array([ind.y for ind in infectious])
        log_escape = np.empty(len(susceptible), dtype=float)
        chunk = 512
        for start in range(0, len(susceptible), chunk):
            block = susceptible[start:start + chunk]
            bx = np.array([ind.x for ind in block])[:, None]
            by = np.array([ind.y for ind in block])[:, None]
            dist = np.hypot(bx - src_x[None, :], by - src_y[None, :])
            prob = self.beta * np.exp(-((dist / self.transmission_distance) ** 2))
            prob = np.clip(prob, 0.0, 1.0 - 1e-12)
            log_escape[start:start + len(block)] = np.sum(np.log1p(-prob), axis=1)
        infection_prob = 1.0 - np.exp(log_escape)
        draws = np.random.random(len(susceptible))
        new_exposures = 0
        for ind, prob, draw in zip(susceptible, infection_prob, draws):
            if draw < prob:
                ind.state = "E"
                ind.infection_day = self.current_day
                new_exposures += 1
        return new_exposures

    def _record(
        self,
        day: int,
        counts: Dict[str, np.ndarray],
        snapshots: List[Dict[str, Any]],
    ) -> None:
        """Store state counts and (periodically) a snapshot of positions."""
        states = np.array([ind.state for ind in self.individuals])
        isolated = np.array([ind.is_isolated for ind in self.individuals], dtype=bool)
        for state in STATES:
            counts[state][day] = np.count_nonzero(states == state)
        counts["isolated"][day] = np.count_nonzero(isolated)
        if day % self.frame_interval == 0 or day == self.days:
            snapshots.append({
                "day": day,
                "x": np.array([ind.x for ind in self.individuals]),
                "y": np.array([ind.y for ind in self.individuals]),
                "states": states,
                "isolated": isolated,
            })

    def run_simulation(self) -> Dict[str, Any]:
        """Run the spatial simulation for ``days`` steps.

        Returns daily arrays S, E, I, R, isolated (count of isolated individuals),
        time, and a list of position snapshots taken every ``frame_interval`` days.
        """
        counts = {key: np.zeros(self.days + 1, dtype=float) for key in STATES + ("isolated",)}
        snapshots: List[Dict[str, Any]] = []
        self.current_day = 0
        self._record(0, counts, snapshots)
        for day in range(1, self.days + 1):
            self.current_day = day
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(
                    self.sigma_rate, self.gamma, self.v1, self.v2,
                    self.isolation_duration, self.dt,
                )
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            self._record(day, counts, snapshots)
        result: Dict[str, Any] = dict(counts)
        result["time"] = np.arange(self.days + 1, dtype=float)
        result["snapshots"] = snapshots
        return result
