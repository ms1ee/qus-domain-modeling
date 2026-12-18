"""Spatial SEIR model on a 2-D grid with Brownian motion and isolation.

Individuals perform independent Brownian motion (Gaussian steps with standard
deviation sigma per day) on a grid_size x grid_size domain with reflecting
boundaries. Infection is spatial: a susceptible individual within the
transmission distance of an infectious individual becomes exposed with
probability beta * (1 - d / threshold) per contact. Exposed and infectious
individuals can be isolated (rates v1 and v2); isolated individuals neither
move nor take part in transmission.
"""

from __future__ import annotations

import math
import random
from typing import Dict, List, Optional

import numpy as np

from .common import (
    require_non_negative,
    require_positive,
    require_time_settings,
    to_finite_float,
)

VALID_STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG: Dict[str, object] = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "sigma_rate": 0.2,
    "gamma": 0.1,
    "v1": 1 / 5,
    "v2": 1 / 3,
    "isolation_duration": 14,
    "days": 100,
    "dt": 1.0,
    "initial_infected": 10,
    "transmission_distance": 4.0,
    "seed": 42,
}

# Module-level random generator shared by individuals (Individual signatures
# are fixed by the interface). Re-seeded by every SpatialBrownianModel.
_RNG = random.Random(42)


def seed_random(seed: int) -> None:
    """Seed the generator used for all stochastic spatial events."""
    _RNG.seed(seed)


def _probability(rate: float, dt: float) -> float:
    """Convert a per-day rate into a probability for one time step."""
    return min(1.0, max(0.0, rate * dt))


def _reflect(position: float, size: int) -> float:
    """Reflect a coordinate back into [0, size - 1]."""
    upper = size - 1.0
    if position < 0.0:
        position = -position
    if position > upper:
        position = 2.0 * upper - position
    return min(max(position, 0.0), upper)


class Individual:
    """A single agent with position, epidemiological state and isolation status."""

    def __init__(self, x: float, y: float, state: str) -> None:
        if state not in VALID_STATES:
            raise ValueError(f"invalid individual state {state!r}; expected one of S, E, I, R")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma: float, grid_size: int) -> None:
        """Perform one Brownian motion step; isolated individuals stay put."""
        if self.is_isolated:
            return
        self.x = _reflect(self.x + _RNG.gauss(0.0, sigma), grid_size)
        self.y = _reflect(self.y + _RNG.gauss(0.0, sigma), grid_size)

    def update_state(
        self,
        sigma_rate: float,
        gamma: float,
        v1: float,
        v2: float,
        isolation_duration: float,
        dt: float,
    ) -> None:
        """Advance disease progression and isolation by one time step.

        sigma_rate: E -> I rate; gamma: I -> R rate; v1/v2: isolation rates for
        exposed/infectious individuals; isolation_duration: days in isolation
        before release. ``isolation_time`` grows by dt on every call while
        the individual is isolated.
        """
        if self.state == "E" and _RNG.random() < _probability(sigma_rate, dt):
            self.state = "I"
        elif self.state == "I" and _RNG.random() < _probability(gamma, dt):
            self.state = "R"

        if self.is_isolated:
            self.isolation_time += dt
            if self.state == "R" or self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0
        elif self.state in ("E", "I"):
            rate = v1 if self.state == "E" else v2
            if _RNG.random() < _probability(rate, dt):
                self.is_isolated = True
                self.isolation_time = 0.0


def _int_param(config: Dict[str, object], name: str, minimum: int) -> int:
    """Validate an integer configuration value with a lower bound."""
    raw = config[name]
    value = to_finite_float(name, raw)
    if value != int(value) or value < minimum:
        raise ValueError(f"parameter '{name}' must be an integer >= {minimum}, got {raw!r}")
    return int(value)


class SpatialBrownianModel:
    """Agent-based spatial SEIR model driven by Brownian motion."""

    def __init__(self, config: Optional[Dict[str, object]] = None) -> None:
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.grid_size = _int_param(cfg, "grid_size", 2)
        self.num_individuals = _int_param(cfg, "num_individuals", 1)
        self.initial_infected = _int_param(cfg, "initial_infected", 0)
        if self.initial_infected > self.num_individuals:
            raise ValueError(
                "abnormal population value: initial_infected cannot exceed num_individuals"
            )
        self.sigma = require_non_negative("sigma", cfg["sigma"])
        self.beta = require_non_negative("beta", cfg["beta"])
        if self.beta > 1.0:
            raise ValueError("out-of-range parameter: beta is a per-contact probability, must be <= 1")
        self.sigma_rate = require_non_negative("sigma_rate", cfg["sigma_rate"])
        self.gamma = require_non_negative("gamma", cfg["gamma"])
        self.v1 = require_non_negative("v1", cfg["v1"])
        self.v2 = require_non_negative("v2", cfg["v2"])
        self.isolation_duration = require_non_negative("isolation_duration", cfg["isolation_duration"])
        self.transmission_distance = require_positive("transmission_distance", cfg["transmission_distance"])
        self.days, self.dt = require_time_settings(cfg["days"], cfg["dt"])
        if self.dt != 1.0:
            raise ValueError(
                "incorrect time parameter: the spatial model advances one day per step, dt must be 1"
            )
        self.seed = _int_param(cfg, "seed", 0)
        self.config = cfg
        seed_random(self.seed)
        self.individuals: List[Individual] = self._create_population()

    def _create_population(self) -> List[Individual]:
        """Place individuals uniformly at random; the first ones are infectious."""
        individuals = []
        for index in range(self.num_individuals):
            x = _RNG.uniform(0.0, self.grid_size - 1.0)
            y = _RNG.uniform(0.0, self.grid_size - 1.0)
            state = "I" if index < self.initial_infected else "S"
            individuals.append(Individual(x, y, state))
        return individuals

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals in grid units."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def _cell(self, individual: Individual):
        """Index of the spatial bucket (cell size equals the transmission distance)."""
        size = self.transmission_distance
        return (math.floor(individual.x / size), math.floor(individual.y / size))

    def transmission_step(self) -> int:
        """Infect susceptibles near infectious individuals.

        Returns the number of new infections. Newly exposed individuals are
        marked "E" after all decisions are made, so infections do not cascade
        within one step. Positions and other states are not changed.
        """
        radius = self.transmission_distance
        infectious_cells: Dict[tuple, List[Individual]] = {}
        for individual in self.individuals:
            if individual.state == "I" and not individual.is_isolated:
                infectious_cells.setdefault(self._cell(individual), []).append(individual)
        if not infectious_cells:
            return 0

        newly_exposed: List[Individual] = []
        for individual in self.individuals:
            if individual.state != "S" or individual.is_isolated:
                continue
            cx, cy = self._cell(individual)
            escape = 1.0
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for source in infectious_cells.get((cx + dx, cy + dy), ()):
                        distance = self.calculate_distance(individual, source)
                        if distance <= radius:
                            escape *= 1.0 - self.beta * (1.0 - distance / radius)
            if escape < 1.0 and _RNG.random() < 1.0 - escape:
                newly_exposed.append(individual)
        for individual in newly_exposed:
            individual.state = "E"
        return len(newly_exposed)

    def _record(self, log: Dict[str, list], day: int, new_infections: int) -> None:
        """Append daily counts and a spatial snapshot to the log."""
        states = np.array([ind.state for ind in self.individuals])
        log["time"].append(day)
        for state in VALID_STATES:
            log[state].append(int(np.count_nonzero(states == state)))
        log["isolated"].append(sum(1 for ind in self.individuals if ind.is_isolated))
        log["new_infections"].append(new_infections)
        log["snapshots"].append({
            "day": day,
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "state": states,
            "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
        })

    def run_simulation(self) -> Dict[str, object]:
        """Simulate the spatial epidemic.

        Returns arrays "time", "S", "E", "I", "R", "isolated", "new_infections"
        (one value per day, day 0 to days) and "snapshots" (per-day positions
        and states used for animation frames).
        """
        log: Dict[str, list] = {key: [] for key in
                                ("time", "S", "E", "I", "R", "isolated", "new_infections", "snapshots")}
        self._record(log, 0, 0)
        for day in range(1, self.days + 1):
            for individual in self.individuals:
                individual.move(self.sigma, self.grid_size)
            new_infections = self.transmission_step()
            for individual in self.individuals:
                individual.update_state(
                    self.sigma_rate, self.gamma, self.v1, self.v2,
                    self.isolation_duration, self.dt,
                )
            self._record(log, day, new_infections)
        result: Dict[str, object] = {}
        for key, values in log.items():
            if key != "snapshots":
                result[key] = np.array(values)
        result["snapshots"] = log["snapshots"]
        return result
