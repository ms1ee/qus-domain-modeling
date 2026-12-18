"""Spatial SEIR-type model with Brownian motion on a 2D grid.

Each individual performs a Brownian motion (Gaussian steps with standard
deviation ``sigma``) on a square grid with reflecting boundaries. Infection
spreads between individuals that are close to each other: an infectious
individual at distance d <= transmission_distance from a susceptible one
transmits with probability beta * (1 - d / transmission_distance). Isolation
is applied to exposed individuals (rate v1 per day) and infectious individuals
(rate v2 per day); isolated individuals stop moving and stop transmitting, and
they are released after ``isolation_duration`` days.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Mapping, Optional, Tuple

import numpy as np

from models.base import (merge_config, require_int, require_non_negative,
                         require_positive)

logger = logging.getLogger(__name__)

VALID_STATES = ("S", "E", "I", "R")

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
    "latent_infectious": False,
    "seed": 42,
}


def _reflect(position: float, grid_size: float) -> float:
    """Reflect a coordinate back into [0, grid_size]."""
    if position < 0.0:
        position = -position
    if position > grid_size:
        position = 2.0 * grid_size - position
    return min(max(position, 0.0), grid_size)


def _probability(rate: float, dt: float) -> float:
    """Convert a per-day rate into a probability for one time step."""
    return min(max(rate * dt, 0.0), 1.0)


class Individual:
    """A single agent with a position, an epidemiological state and isolation status."""

    def __init__(self, x: float, y: float, state: str = "S") -> None:
        if state not in VALID_STATES:
            raise ValueError(f"state must be one of {VALID_STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma: float, grid_size: float) -> None:
        """One Brownian motion step; isolated individuals do not move."""
        if self.is_isolated:
            return
        step_x, step_y = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + float(step_x), grid_size)
        self.y = _reflect(self.y + float(step_y), grid_size)

    def _isolate(self) -> None:
        self.is_isolated = True
        self.isolation_time = 0.0

    def _release(self) -> None:
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate: float, gamma: float, v1: float, v2: float,
                     isolation_duration: float, dt: float) -> None:
        """One time step of state progression and isolation management.

        * isolated individuals accumulate ``isolation_time`` by ``dt``; they are
          released once it reaches ``isolation_duration``;
        * exposed individuals are isolated with probability v1*dt and become
          infectious with probability sigma_rate*dt;
        * infectious individuals are isolated with probability v2*dt and
          recover with probability gamma*dt.
        """
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release()

        if self.state == "E":
            if not self.is_isolated and np.random.random() < _probability(v1, dt):
                self._isolate()
            if np.random.random() < _probability(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if not self.is_isolated and np.random.random() < _probability(v2, dt):
                self._isolate()
            if np.random.random() < _probability(gamma, dt):
                self.state = "R"
                self._release()


class SpatialBrownianModel:
    """Agent-based spatial epidemic model driven by Brownian motion."""

    def __init__(self, config: Optional[Mapping[str, Any]] = None) -> None:
        cfg = merge_config(DEFAULT_CONFIG, config)
        # Keep extra keys (e.g. seed) available as attributes as well.
        self.grid_size = require_positive("grid_size", cfg["grid_size"])
        self.num_individuals = require_int("num_individuals", cfg["num_individuals"], 1)
        self.sigma = require_non_negative("sigma", cfg["sigma"])
        self.beta = require_non_negative("beta", cfg["beta"])
        if self.beta > 1.0:
            raise ValueError("beta is a probability scale and must lie in [0, 1]")
        self.sigma_rate = require_non_negative("sigma_rate", cfg["sigma_rate"])
        self.gamma = require_non_negative("gamma", cfg["gamma"])
        self.v1 = require_non_negative("v1", cfg["v1"])
        self.v2 = require_non_negative("v2", cfg["v2"])
        self.isolation_duration = require_non_negative("isolation_duration",
                                                       cfg["isolation_duration"])
        self.days = require_int("days", cfg["days"], 1)
        self.dt = require_positive("dt", cfg["dt"])
        self.initial_infected = require_int("initial_infected", cfg["initial_infected"], 0)
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.transmission_distance = require_positive("transmission_distance",
                                                      cfg["transmission_distance"])
        self.latent_infectious = bool(cfg["latent_infectious"])
        self.seed = cfg.get("seed")
        for key, value in cfg.items():
            if not hasattr(self, key):
                setattr(self, key, value)

        if self.seed is not None:
            np.random.seed(int(self.seed))
        self.individuals: List[Individual] = self._create_individuals()

    def _create_individuals(self) -> List[Individual]:
        """Place individuals uniformly at random; infect a random subset."""
        positions = np.random.uniform(0.0, self.grid_size, size=(self.num_individuals, 2))
        states = np.array(["S"] * self.num_individuals, dtype=object)
        if self.initial_infected > 0:
            chosen = np.random.choice(self.num_individuals, size=self.initial_infected,
                                      replace=False)
            states[chosen] = "I"
        return [Individual(positions[i, 0], positions[i, 1], states[i])
                for i in range(self.num_individuals)]

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals in grid units."""
        return float(np.hypot(ind1.x - ind2.x, ind1.y - ind2.y))

    def transmission_step(self) -> int:
        """One infection step: susceptible individuals may become exposed ("E").

        Infection probability for a susceptible individual is
        1 - prod(1 - beta * (1 - d_k / d_max)) over all infectious sources k with
        d_k <= d_max. Isolated individuals neither infect nor get infected.
        Returns the number of new exposures.
        """
        source_states = {"I", "E"} if self.latent_infectious else {"I"}
        sources = [ind for ind in self.individuals
                   if ind.state in source_states and not ind.is_isolated]
        susceptibles = [ind for ind in self.individuals
                        if ind.state == "S" and not ind.is_isolated]
        if not sources or not susceptibles:
            return 0

        src_x = np.array([ind.x for ind in sources])
        src_y = np.array([ind.y for ind in sources])
        sus_x = np.array([ind.x for ind in susceptibles])
        sus_y = np.array([ind.y for ind in susceptibles])
        dist = np.hypot(sus_x[:, None] - src_x[None, :], sus_y[:, None] - src_y[None, :])
        d_max = self.transmission_distance
        weight = np.where(dist <= d_max, self.beta * (1.0 - dist / d_max), 0.0)
        weight = np.clip(weight, 0.0, 1.0 - 1e-12)
        log_escape = np.sum(np.log1p(-weight), axis=1)
        p_infection = -np.expm1(log_escape)

        draws = np.random.random(len(susceptibles))
        new_exposures = 0
        for individual, prob, draw in zip(susceptibles, p_infection, draws):
            if draw < prob:
                individual.state = "E"
                new_exposures += 1
        return new_exposures

    def move_all(self) -> None:
        """Brownian motion step for every individual."""
        for individual in self.individuals:
            individual.move(self.sigma, self.grid_size)

    def update_all(self) -> None:
        """State progression and isolation management for every individual."""
        for individual in self.individuals:
            individual.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                    self.isolation_duration, self.dt)

    def step(self) -> None:
        """Advance the model by one day: move, transmit, then update states."""
        self.move_all()
        self.transmission_step()
        self.update_all()

    def counts(self) -> Dict[str, int]:
        """Current number of individuals per state and number in isolation."""
        result = {state: 0 for state in VALID_STATES}
        isolated = 0
        for individual in self.individuals:
            result[individual.state] += 1
            if individual.is_isolated:
                isolated += 1
        result["isolated"] = isolated
        return result

    def snapshot(self) -> Dict[str, np.ndarray]:
        """Positions, states and isolation flags for visualisation."""
        return {
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "state": np.array([ind.state for ind in self.individuals]),
            "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
        }

    def run_simulation(self, snapshot_interval: Optional[int] = None) -> Dict[str, Any]:
        """Run ``days`` steps and record daily counts.

        Returns a dict with arrays "time", "S", "E", "I", "R", "isolated" (one value
        per day from day 0 to ``days``) and "snapshots", a list of (day, snapshot)
        tuples recorded every ``snapshot_interval`` days (empty if None).
        """
        records: Dict[str, List[int]] = {key: [] for key in
                                         ("S", "E", "I", "R", "isolated")}
        snapshots: List[Tuple[int, Dict[str, np.ndarray]]] = []

        def record(day: int) -> None:
            current = self.counts()
            for key in records:
                records[key].append(current[key])
            if snapshot_interval and day % snapshot_interval == 0:
                snapshots.append((day, self.snapshot()))

        record(0)
        for day in range(1, self.days + 1):
            self.step()
            record(day)

        result: Dict[str, Any] = {key: np.asarray(value, dtype=float)
                                  for key, value in records.items()}
        result["time"] = np.arange(self.days + 1, dtype=float)
        result["snapshots"] = snapshots
        return result
