"""Spatial SEIR-type model with Brownian motion on a 2-D grid.

Individuals perform reflected Brownian motion on a square grid. Susceptible
individuals catch the infection from infectious individuals within the
transmission distance with per-contact probability beta. Exposed individuals
become infectious at rate sigma_rate and infectious ones recover at rate gamma.
Exposed and infectious individuals may be placed in isolation, where they stop
moving and stop transmitting for isolation_duration days.
"""
from __future__ import annotations

import logging
import math
from dataclasses import dataclass

import numpy as np

from models.base_model import (
    EpidemicModel,
    merge_config,
    validate_non_negative,
    validate_positive,
    _to_float,
)

logger = logging.getLogger(__name__)

# Default parameters (PRD section 2.4). sigma_rate is not specified in the PRD
# and is set to 0.2 per day (mean latent period of 5 days).
SPATIAL_DEFAULTS = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "transmission_distance": 4.0,
    "sigma_rate": 0.2,
    "gamma": 0.1,
    "v1": 0.2,
    "v2": 1.0 / 3.0,
    "isolation_duration": 14,
    "days": 120,
    "dt": 1.0,
    "initial_infected": 5,
    "seed": None,
}

VALID_STATES = ("S", "E", "I", "R")


@dataclass(frozen=True)
class IsolationStrategy:
    """A named isolation strategy: exposed/infectious isolation rates and duration."""

    name: str
    exposed_isolation_rate: float
    infectious_isolation_rate: float
    isolation_duration_days: int

    def to_config(self) -> dict:
        """Return the matching SpatialBrownianModel configuration keys."""
        return {
            "v1": self.exposed_isolation_rate,
            "v2": self.infectious_isolation_rate,
            "isolation_duration": self.isolation_duration_days,
        }


ISOLATION_STRATEGIES = (
    IsolationStrategy("no_isolation", 0.0, 0.0, 0),
    IsolationStrategy("default_isolation", 1.0 / 5.0, 1.0 / 3.0, 14),
    IsolationStrategy("strict_isolation", 1.0, 1.0, 14),
)


def _reflect(value: float, size: float) -> float:
    """Reflect a coordinate back into [0, size]."""
    if value < 0.0:
        value = -value
    if value > size:
        value = 2.0 * size - value
    return min(max(value, 0.0), size)


class Individual:
    """A single person on the grid."""

    def __init__(self, x: float, y: float, state: str) -> None:
        if state not in VALID_STATES:
            raise ValueError(f"state must be one of {VALID_STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0  # days spent in the current isolation

    def move(self, sigma: float, grid_size: float) -> None:
        """One Brownian motion step; isolated individuals stay put."""
        if self.is_isolated:
            return
        dx, dy = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + float(dx), grid_size)
        self.y = _reflect(self.y + float(dy), grid_size)

    def update_state(self, sigma_rate: float, gamma: float, v1: float, v2: float,
                     isolation_duration: float, dt: float) -> None:
        """One time step of disease progression and isolation management.

        sigma_rate: E -> I rate; gamma: I -> R rate; v1/v2: isolation rates for
        exposed/infectious individuals; isolation_duration in days.
        """
        # Disease progression (at most one transition per step).
        if self.state == "E":
            if np.random.random() < min(1.0, sigma_rate * dt):
                self.state = "I"
        elif self.state == "I":
            if np.random.random() < min(1.0, gamma * dt):
                self.state = "R"

        # Isolation management.
        if self.is_isolated:
            self.isolation_time += dt
            if self.state == "R" or self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0
        elif self.state in ("E", "I"):
            rate = v1 if self.state == "E" else v2
            if rate > 0 and np.random.random() < min(1.0, rate * dt):
                self.is_isolated = True
                self.isolation_time = 0.0


class SpatialBrownianModel(EpidemicModel):
    """Spatial epidemic simulation with Brownian individuals and isolation."""

    def __init__(self, config=None) -> None:
        cfg = merge_config(SPATIAL_DEFAULTS, config)
        super().__init__("SpatialBrownian", cfg["days"], cfg["num_individuals"], cfg["dt"])
        self.grid_size = validate_positive(cfg["grid_size"], "grid_size")
        n_individuals = validate_positive(cfg["num_individuals"], "num_individuals")
        if not n_individuals.is_integer():
            raise ValueError("num_individuals must be an integer")
        self.num_individuals = int(n_individuals)
        self.sigma = validate_non_negative(cfg["sigma"], "sigma")
        self.beta = validate_non_negative(cfg["beta"], "beta")
        if self.beta > 1.0:
            raise ValueError(f"beta is a per-contact probability and must be <= 1, got {cfg['beta']!r}")
        self.transmission_distance = validate_positive(
            cfg["transmission_distance"], "transmission_distance")
        self.sigma_rate = validate_non_negative(cfg["sigma_rate"], "sigma_rate")
        self.gamma = validate_non_negative(cfg["gamma"], "gamma")
        self.v1 = validate_non_negative(cfg["v1"], "v1")
        self.v2 = validate_non_negative(cfg["v2"], "v2")
        self.isolation_duration = validate_non_negative(
            cfg["isolation_duration"], "isolation_duration")
        initial = validate_non_negative(cfg["initial_infected"], "initial_infected")
        if initial > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.initial_infected = int(initial)
        self.seed = cfg["seed"]
        if self.seed is not None:
            np.random.seed(int(_to_float(self.seed, "seed")))
        self.individuals: list[Individual] = []
        self._initialise_individuals()

    def _initialise_individuals(self) -> None:
        """Place individuals uniformly at random; the first ones are infectious."""
        xs = np.random.uniform(0.0, self.grid_size, self.num_individuals)
        ys = np.random.uniform(0.0, self.grid_size, self.num_individuals)
        self.individuals = [
            Individual(float(xs[k]), float(ys[k]),
                       "I" if k < self.initial_infected else "S")
            for k in range(self.num_individuals)
        ]

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals in grid units."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self) -> int:
        """One infection step: susceptibles near infectious individuals become E.

        Only non-isolated individuals take part. Each infectious neighbour within
        transmission_distance independently infects a susceptible with
        probability beta. Returns the number of new exposures.
        """
        if not self.individuals:
            return 0
        xs = np.array([ind.x for ind in self.individuals])
        ys = np.array([ind.y for ind in self.individuals])
        states = np.array([ind.state for ind in self.individuals])
        isolated = np.array([ind.is_isolated for ind in self.individuals], dtype=bool)
        sus = np.flatnonzero((states == "S") & ~isolated)
        inf = np.flatnonzero((states == "I") & ~isolated)
        if sus.size == 0 or inf.size == 0 or self.beta == 0.0:
            return 0

        log_escape_per_contact = math.log1p(-self.beta) if self.beta < 1.0 else -math.inf
        log_escape = np.zeros(sus.size)
        for j in inf:
            dist = np.hypot(xs[sus] - xs[j], ys[sus] - ys[j])
            close = dist <= self.transmission_distance
            log_escape[close] += log_escape_per_contact
        infection_prob = -np.expm1(log_escape)

        draws = np.random.random(sus.size) < infection_prob
        new_cases = sus[draws]
        for idx in new_cases:
            self.individuals[int(idx)].state = "E"
        return int(new_cases.size)

    def _advance(self, h: float) -> None:
        """Advance the population by one sub-step of length h days."""
        self.transmission_step()
        move_sigma = self.sigma * math.sqrt(h)
        for ind in self.individuals:
            ind.move(move_sigma, self.grid_size)
        for ind in self.individuals:
            ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                             self.isolation_duration, h)

    def _snapshot(self, day: int) -> dict:
        """Capture positions, states and isolation flags for one day."""
        return {
            "day": day,
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "state": np.array([ind.state for ind in self.individuals]),
            "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
        }

    def run_simulation(self) -> dict:
        """Run the simulation for ``days`` days.

        Returns a dict with daily arrays "time", "S", "E", "I", "R", "isolated"
        and a list "snapshots" of per-day positions used for animation frames.
        """
        h = 1.0 / self.steps_per_day
        history = {state: [] for state in VALID_STATES}
        history["isolated"] = []
        snapshots = []

        def record(day: int) -> None:
            snap = self._snapshot(day)
            snapshots.append(snap)
            for state in VALID_STATES:
                history[state].append(int(np.sum(snap["state"] == state)))
            history["isolated"].append(int(np.sum(snap["isolated"])))

        record(0)
        for day in range(1, self.days + 1):
            for _ in range(self.steps_per_day):
                self._advance(h)
            record(day)

        result = {"time": self.time_axis()}
        for key, values in history.items():
            result[key] = np.asarray(values, dtype=float)
        result["snapshots"] = snapshots
        return result
