"""Spatial SEIR model in which individuals perform Brownian motion on a 2D grid."""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from typing import Dict, List

import numpy as np

from models.base import merge_config
from validation import (check_finite_number, check_integer, check_non_negative,
                        check_probability)

logger = logging.getLogger(__name__)

STATES = ("S", "E", "I", "R")


def _reflect(value: float, upper: float) -> float:
    """Reflect a coordinate back into [0, upper] (reflecting boundaries)."""
    if value < 0.0:
        value = -value
    if value > upper:
        value = 2.0 * upper - value
    return min(max(value, 0.0), upper)


def _occurs(rate: float, dt: float) -> bool:
    """Bernoulli trial for an event with exponential waiting time of the given rate."""
    if rate <= 0.0 or dt <= 0.0:
        return False
    probability = 1.0 - math.exp(-rate * dt)
    return bool(np.random.random() < probability)


def _gaussian_kernel(distance_sq, sigma: float):
    """Spatial kernel exp(-d^2 / (2 sigma^2)); a zero sigma means contact only at d = 0."""
    if sigma <= 0.0:
        return np.where(np.asarray(distance_sq) == 0.0, 1.0, 0.0)
    return np.exp(-np.asarray(distance_sq, dtype=float) / (2.0 * sigma * sigma))


class Individual:
    """One agent with a position, an infection state and an isolation status."""

    VALID_STATES = STATES

    def __init__(self, x: float, y: float, state: str = "S") -> None:
        if state not in self.VALID_STATES:
            raise ValueError(f"invalid state {state!r}; expected one of {self.VALID_STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0
        # States in which the individual has already been isolated once.
        self.isolated_in: set = set()

    def move(self, sigma: float, grid_size: float) -> None:
        """Perform one Brownian motion step; isolated individuals stay in place."""
        if self.is_isolated:
            return
        step_x, step_y = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + float(step_x), float(grid_size))
        self.y = _reflect(self.y + float(step_y), float(grid_size))

    def update_state(self, sigma_rate: float, gamma: float, v1: float, v2: float,
                     isolation_duration: float, dt: float) -> None:
        """One time step of isolation management and state progression.

        * isolated individuals accumulate isolation_time and are released after
          isolation_duration days;
        * E -> I with rate sigma_rate, I -> R with rate gamma;
        * exposed individuals are isolated with rate v1, infectious ones with rate v2,
          at most once per state.
        """
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0

        if self.state == "E":
            if _occurs(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if _occurs(gamma, dt):
                self.state = "R"
                if self.is_isolated:
                    self.is_isolated = False
                    self.isolation_time = 0.0

        if self.state in ("E", "I") and not self.is_isolated and self.state not in self.isolated_in:
            rate = v1 if self.state == "E" else v2
            if _occurs(rate, dt):
                self.is_isolated = True
                self.isolation_time = 0.0
                self.isolated_in.add(self.state)


@dataclass(frozen=True)
class IsolationStrategy:
    """An isolation policy: exposed/infectious isolation rates and isolation duration."""

    name: str = "PRD default"
    exposed_isolation_rate: float = 1.0 / 5.0
    infectious_isolation_rate: float = 1.0 / 3.0
    isolation_duration_days: int = 14

    def __post_init__(self) -> None:
        check_non_negative("exposed_isolation_rate", self.exposed_isolation_rate)
        check_non_negative("infectious_isolation_rate", self.infectious_isolation_rate)
        check_integer("isolation_duration_days", self.isolation_duration_days, minimum=0)

    def to_config(self) -> Dict[str, float]:
        """Return the spatial-model configuration keys implied by this strategy."""
        return {
            "v1": float(self.exposed_isolation_rate),
            "v2": float(self.infectious_isolation_rate),
            "isolation_duration": int(self.isolation_duration_days),
        }


class SpatialBrownianModel:
    """Spatial SEIR simulation with Brownian motion and distance-based transmission.

    Transmission probability from an infectious individual j to a susceptible i:
        p_ij = beta * exp(-d_ij^2 / (2 sigma^2))
    and the infection probability of i combines all infectious neighbours:
        P_i = 1 - prod_j (1 - p_ij).
    """

    DEFAULTS = {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
        "sigma_rate": 0.1, "gamma": 0.1, "v1": 0.2, "v2": 1.0 / 3.0,
        "isolation_duration": 14, "days": 200, "dt": 1.0, "initial_infected": 10,
        "latent_infectious": False, "snapshot_interval": 0, "seed": None,
    }

    def __init__(self, config=None) -> None:
        cfg = merge_config(self.DEFAULTS, config)
        self.grid_size = check_integer("grid_size", cfg["grid_size"], minimum=1)
        self.num_individuals = check_integer("num_individuals", cfg["num_individuals"], minimum=1)
        self.sigma = check_non_negative("sigma", cfg["sigma"])
        self.beta = check_probability("beta", cfg["beta"])
        self.sigma_rate = check_non_negative("sigma_rate", cfg["sigma_rate"])
        self.gamma = check_non_negative("gamma", cfg["gamma"])
        self.v1 = check_non_negative("v1", cfg["v1"])
        self.v2 = check_non_negative("v2", cfg["v2"])
        self.isolation_duration = check_integer("isolation_duration",
                                                cfg["isolation_duration"], minimum=0)
        self.days = check_integer("days", cfg["days"], minimum=1)
        # dt is the time unit of one update; it scales the event probabilities.
        self.dt = check_finite_number("dt", cfg["dt"])
        if self.dt <= 0.0:
            raise ValueError(f"dt must be > 0, got {self.dt}")
        initial = check_integer("initial_infected", cfg["initial_infected"], minimum=0)
        if initial > self.num_individuals:
            logger.warning("initial_infected %d exceeds num_individuals %d; clipping",
                           initial, self.num_individuals)
            initial = self.num_individuals
        self.initial_infected = initial
        self.snapshot_interval = check_integer("snapshot_interval", cfg["snapshot_interval"], minimum=0)
        self.latent_infectious = bool(cfg["latent_infectious"])
        self.seed = None if cfg["seed"] is None else check_integer("seed", cfg["seed"], minimum=0)
        self.individuals: List[Individual] = []
        self.snapshots: List[dict] = []
        self.reset()

    def reset(self) -> None:
        """Re-create the population (optionally seeded) and clear recorded snapshots."""
        if self.seed is not None:
            np.random.seed(self.seed)
        self.individuals = self._create_population()
        self.snapshots = []

    def _create_population(self) -> List[Individual]:
        """Place individuals uniformly at random; the first ones start infectious."""
        positions = np.random.uniform(0.0, float(self.grid_size), size=(self.num_individuals, 2))
        individuals = []
        for index in range(self.num_individuals):
            state = "I" if index < self.initial_infected else "S"
            individuals.append(Individual(positions[index, 0], positions[index, 1], state))
        return individuals

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals as a float."""
        dx = float(ind1.x) - float(ind2.x)
        dy = float(ind1.y) - float(ind2.y)
        return float(math.sqrt(dx * dx + dy * dy))

    def transmission_probability(self, source: Individual, target: Individual) -> float:
        """Probability that ``source`` infects ``target`` in one step: beta * exp(-d^2/(2 sigma^2))."""
        distance = self.calculate_distance(source, target)
        kernel = float(_gaussian_kernel(distance * distance, self.sigma))
        return float(self.beta * kernel)

    def transmission_step(self) -> None:
        """One infection step: susceptible, non-isolated individuals may become exposed."""
        infectious_states = {"I"} | ({"E"} if self.latent_infectious else set())
        susceptible = [ind for ind in self.individuals
                       if ind.state == "S" and not ind.is_isolated]
        infectious = [ind for ind in self.individuals
                      if ind.state in infectious_states and not ind.is_isolated]
        if not susceptible or not infectious:
            return
        source_x = np.array([ind.x for ind in infectious])
        source_y = np.array([ind.y for ind in infectious])
        new_infection = np.zeros(len(susceptible), dtype=bool)
        chunk = 512  # bound memory use of the pairwise distance matrix
        for start in range(0, len(susceptible), chunk):
            end = min(start + chunk, len(susceptible))
            target_x = np.array([ind.x for ind in susceptible[start:end]])[:, None]
            target_y = np.array([ind.y for ind in susceptible[start:end]])[:, None]
            dist_sq = (target_x - source_x[None, :]) ** 2 + (target_y - source_y[None, :]) ** 2
            escape = np.prod(1.0 - self.beta * _gaussian_kernel(dist_sq, self.sigma), axis=1)
            probability = 1.0 - escape
            new_infection[start:end] = np.random.random(end - start) < probability
        for individual, infected in zip(susceptible, new_infection):
            if infected:
                individual.state = "E"

    def _record(self, day: int, records: Dict[str, list]) -> None:
        """Store compartment counts and, if due, a snapshot of positions."""
        counts = {state: 0 for state in STATES}
        isolated = 0
        for individual in self.individuals:
            counts[individual.state] += 1
            if individual.is_isolated:
                isolated += 1
        for state in STATES:
            records[state].append(counts[state])
        records["isolated"].append(isolated)
        if self.snapshot_interval > 0 and day % self.snapshot_interval == 0:
            self.snapshots.append({
                "day": day,
                "x": np.array([ind.x for ind in self.individuals]),
                "y": np.array([ind.y for ind in self.individuals]),
                "states": np.array([ind.state for ind in self.individuals]),
                "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
            })

    def run_simulation(self) -> dict:
        """Run the daily simulation.

        Returns daily arrays under keys "S", "E", "I", "R", "isolated" (isolated count),
        and "time". Snapshots of positions are stored in ``self.snapshots``.
        """
        self.reset()
        records: Dict[str, list] = {"S": [], "E": [], "I": [], "R": [], "isolated": []}
        self._record(0, records)
        for day in range(1, self.days + 1):
            self.transmission_step()
            for individual in self.individuals:
                individual.move(self.sigma, self.grid_size)
            for individual in self.individuals:
                individual.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                        self.isolation_duration, self.dt)
            self._record(day, records)
        result = {key: np.asarray(values, dtype=float) for key, values in records.items()}
        result["time"] = np.arange(self.days + 1, dtype=float)
        return result
