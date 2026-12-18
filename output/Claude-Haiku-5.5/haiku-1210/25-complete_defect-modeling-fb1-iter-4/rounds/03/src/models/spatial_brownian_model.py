"""Spatial SEIR model on a 2D grid with Brownian motion of individuals.

Every individual moves with independent Gaussian steps (Brownian motion),
reflected at the grid boundary. Infection between a susceptible and an
infectious individual depends on their spatial distance through a Gaussian
kernel. Exposed and infectious individuals may be placed in isolation,
where they stop moving and cannot transmit the disease.
"""

from __future__ import annotations

import math
import random
from typing import Any, Dict, List, Optional

import numpy as np

from models.base import (
    as_nonnegative,
    as_positive,
    as_positive_int,
    check_time_step,
    merge_config,
)

VALID_STATES = ("S", "E", "I", "R")

# PRD values: 50x50 grid, 2500 individuals, sigma=2, beta=0.04,
# isolation rates v1=1/5 (exposed), v2=1/3 (infectious), 14-day isolation.
DEFAULT_CONFIG: Dict[str, Any] = {
    "name": "custom",
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "sigma_rate": 0.1,
    "gamma": 0.1,
    "v1": 1.0 / 5.0,
    "v2": 1.0 / 3.0,
    "isolation_duration": 14,
    "days": 100,
    "dt": 1.0,
    "initial_infected": 10,
    "seed": 42,
}


def _reflect(position: float, lower: float, upper: float) -> float:
    """Reflect a coordinate back into [lower, upper] at the boundaries."""
    span = upper - lower
    if span <= 0:
        return lower
    offset = (position - lower) % (2.0 * span)
    if offset > span:
        offset = 2.0 * span - offset
    return lower + offset


def _probability(rate: float, dt: float) -> float:
    """Convert a per-day rate into a probability for one step of length dt."""
    return min(1.0, max(0.0, rate * dt))


class Individual:
    """A single person located on the spatial grid."""

    def __init__(self, x: float, y: float, state: str = "S") -> None:
        """Create an individual.

        Args:
            x, y: coordinates (float).
            state: one of "S", "E", "I", "R".

        Raises:
            ValueError: if the state is not valid.
        """
        if state not in VALID_STATES:
            raise ValueError(f"invalid state {state!r}; expected one of {VALID_STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0  # days spent in the current isolation

    def isolate(self) -> None:
        """Place the individual in isolation (starts the isolation clock)."""
        self.is_isolated = True
        self.isolation_time = 0.0

    def release(self) -> None:
        """End isolation and reset the isolation clock."""
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma: float, grid_size: float) -> None:
        """Perform one Brownian motion step.

        Args:
            sigma: standard deviation of each coordinate increment per step.
            grid_size: side length of the square grid.

        An isolated individual does not move.

        Raises:
            ValueError: if sigma is negative.
        """
        if sigma < 0:
            raise ValueError(f"sigma must be non-negative, got {sigma}")
        if self.is_isolated:
            return
        upper = float(grid_size)
        self.x = _reflect(self.x + random.gauss(0.0, sigma), 0.0, upper)
        self.y = _reflect(self.y + random.gauss(0.0, sigma), 0.0, upper)

    def update_state(
        self,
        sigma_rate: float,
        gamma: float,
        v1: float,
        v2: float,
        isolation_duration: float,
        dt: float,
    ) -> None:
        """Advance the individual's health and isolation state by one time step.

        Args:
            sigma_rate: rate of progression E -> I (per day).
            gamma: recovery rate I -> R (per day).
            v1: isolation rate for exposed individuals (per day).
            v2: isolation rate for infectious individuals (per day).
            isolation_duration: days an individual stays in isolation.
            dt: time step length in days.

        Raises:
            ValueError: if dt is negative.
        """
        if dt < 0:
            raise ValueError("dt must be non-negative")
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration or self.state == "R":
                self.release()

        if self.state == "E":
            if random.random() < _probability(sigma_rate, dt):
                self.state = "I"
            elif not self.is_isolated and random.random() < _probability(v1, dt):
                self.isolate()
        elif self.state == "I":
            if random.random() < _probability(gamma, dt):
                self.state = "R"
                self.release()
            elif not self.is_isolated and random.random() < _probability(v2, dt):
                self.isolate()


class SpatialBrownianModel:
    """Spatial SEIR simulation with Brownian movement and isolation strategies."""

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        """Create the model and its population.

        Args:
            config: optional dict overriding DEFAULT_CONFIG. Extra keys are kept.

        Raises:
            ValueError: if any parameter is invalid.
        """
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.name = str(cfg.get("name", "custom"))
        self.grid_size = as_positive_int("grid_size", cfg["grid_size"])
        self.num_individuals = as_positive_int("num_individuals", cfg["num_individuals"])
        self.sigma = as_nonnegative("sigma", cfg["sigma"])
        self.beta = as_nonnegative("beta", cfg["beta"])
        self.sigma_rate = as_nonnegative("sigma_rate", cfg["sigma_rate"])
        self.gamma = as_nonnegative("gamma", cfg["gamma"])
        self.v1 = as_nonnegative("v1", cfg["v1"])
        self.v2 = as_nonnegative("v2", cfg["v2"])
        self.isolation_duration = as_positive("isolation_duration", cfg["isolation_duration"])
        self.days = as_positive_int("days", cfg["days"])
        self.dt = check_time_step(cfg["dt"])

        initial = as_nonnegative("initial_infected", cfg["initial_infected"])
        if initial != int(initial):
            raise ValueError("initial_infected must be an integer")
        self.initial_infected = int(initial)
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.seed = int(cfg["seed"])

        self.rng = np.random.default_rng(self.seed)
        self.individuals: List[Individual] = []
        self.snapshots: List[Dict[str, Any]] = []
        self.history: Optional[Dict[str, Any]] = None
        self.reset()

    def reset(self) -> None:
        """Re-seed the random generators and rebuild the initial population."""
        self.rng = np.random.default_rng(self.seed)
        random.seed(self.seed)
        self.individuals = self._initialise_individuals()
        self.snapshots = []

    def _initialise_individuals(self) -> List[Individual]:
        """Place individuals uniformly at random; the first ones are infectious."""
        xs = self.rng.uniform(0.0, self.grid_size, self.num_individuals)
        ys = self.rng.uniform(0.0, self.grid_size, self.num_individuals)
        people = []
        for index in range(self.num_individuals):
            state = "I" if index < self.initial_infected else "S"
            people.append(Individual(xs[index], ys[index], state))
        return people

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals on the grid."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self) -> None:
        """One infection step.

        Each susceptible individual is exposed to every non-isolated infectious
        individual with probability beta * exp(-d^2 / (2 sigma^2)), where d is
        their distance. The per-pair probability is clipped to [0, 1]. Infected
        susceptibles become "E". No movement or other state changes happen here.
        """
        susceptible = [ind for ind in self.individuals if ind.state == "S"]
        infectious = [
            ind for ind in self.individuals if ind.state == "I" and not ind.is_isolated
        ]
        if not susceptible or not infectious:
            return
        s_x = np.fromiter((ind.x for ind in susceptible), float, len(susceptible))
        s_y = np.fromiter((ind.y for ind in susceptible), float, len(susceptible))
        i_x = np.fromiter((ind.x for ind in infectious), float, len(infectious))
        i_y = np.fromiter((ind.y for ind in infectious), float, len(infectious))
        dist_sq = (s_x[:, None] - i_x[None, :]) ** 2 + (s_y[:, None] - i_y[None, :]) ** 2
        if self.sigma > 0:
            kernel = np.exp(-dist_sq / (2.0 * self.sigma ** 2))
        else:
            kernel = (dist_sq == 0.0).astype(float)
        prob = np.clip(self.beta * kernel, 0.0, 1.0)
        infection_prob = 1.0 - np.prod(1.0 - prob, axis=1)
        draws = self.rng.random(len(susceptible))
        for individual, hit in zip(susceptible, draws < infection_prob):
            if hit:
                individual.state = "E"

    def move_individuals(self) -> None:
        """Apply one Brownian motion step to every individual."""
        for individual in self.individuals:
            individual.move(self.sigma, self.grid_size)

    def update_individuals(self) -> None:
        """Advance the health and isolation state of every individual."""
        for individual in self.individuals:
            individual.update_state(
                self.sigma_rate,
                self.gamma,
                self.v1,
                self.v2,
                self.isolation_duration,
                self.dt,
            )

    def _record(self, records: Dict[str, List[float]], time_point: float) -> None:
        """Store the compartment counts and a position snapshot for one time point."""
        states = np.array([ind.state for ind in self.individuals])
        isolated = np.array([ind.is_isolated for ind in self.individuals], dtype=bool)
        records["S"].append(float(np.sum(states == "S")))
        records["E"].append(float(np.sum(states == "E")))
        records["I"].append(float(np.sum(states == "I")))
        records["R"].append(float(np.sum(states == "R")))
        records["isolated"].append(float(np.sum(isolated)))
        records["time"].append(float(time_point))
        self.snapshots.append(
            {
                "time": float(time_point),
                "x": np.array([ind.x for ind in self.individuals]),
                "y": np.array([ind.y for ind in self.individuals]),
                "states": states,
                "isolated": isolated,
            }
        )

    def run_simulation(self) -> Dict[str, Any]:
        """Run the spatial simulation from a fresh population.

        Each step performs transmission, movement, then state update.

        Returns:
            dict with arrays "time", "S", "E", "I", "R", "isolated" (length
            days/dt + 1) and "snapshots" (list of per-step position dicts).
        """
        n_steps = int(round(self.days / self.dt))
        if n_steps < 1:
            raise ValueError("days / dt must yield at least one step")
        self.reset()
        records: Dict[str, List[float]] = {
            "S": [], "E": [], "I": [], "R": [], "isolated": [], "time": [],
        }
        self._record(records, 0.0)
        for step in range(1, n_steps + 1):
            self.transmission_step()
            self.move_individuals()
            self.update_individuals()
            self._record(records, step * self.dt)
        result: Dict[str, Any] = {key: np.asarray(values, dtype=float)
                                  for key, values in records.items()}
        result["snapshots"] = list(self.snapshots)
        self.history = result
        return result
