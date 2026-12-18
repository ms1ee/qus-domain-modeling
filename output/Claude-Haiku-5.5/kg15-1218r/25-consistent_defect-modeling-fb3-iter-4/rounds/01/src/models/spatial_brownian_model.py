"""Spatial SEIR model: individuals perform Brownian motion on a 2-D grid.

Transmission only happens between susceptible and infectious individuals that
share the same grid cell and lie within the transmission distance threshold.
Isolated individuals neither move nor transmit or receive infection.
"""
from __future__ import annotations

import logging
import random
from collections import defaultdict

import numpy as np

from .base import EpidemicModel, require_non_negative

logger = logging.getLogger(__name__)

SPATIAL_DEFAULTS = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,              # Brownian motion intensity (grid units per day)
    "beta": 0.04,              # transmission rate
    "sigma_rate": 0.2,         # E -> I rate (1 / 5 days incubation)
    "gamma": 0.05,             # I -> R rate (20 days infectious period)
    "v1": 1.0 / 5.0,           # isolation rate of exposed individuals
    "v2": 1.0 / 3.0,           # isolation rate of infectious individuals
    "isolation_duration": 14,  # days
    "days": 100,
    "dt": 1.0,
    "initial_infected": 50,
    "distance_threshold": 4.0,  # transmission distance threshold (grid units)
    "seed": 2024,
}

VALID_STATES = ("S", "E", "I", "R")


def _reflect(coord: float, upper: float) -> float:
    """Reflect a coordinate back into [0, upper] at the domain boundary."""
    if coord < 0.0:
        coord = -coord
    if coord > upper:
        coord = 2.0 * upper - coord
    return min(max(coord, 0.0), upper)


class Individual:
    """A single individual with position, health state and isolation status."""

    def __init__(self, x: float, y: float, state: str = "S") -> None:
        if state not in VALID_STATES:
            raise ValueError(f"state must be one of {VALID_STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0  # days spent in the current isolation

    def grid_cell(self, grid_size: int) -> tuple[int, int]:
        """Return the (row, column) grid cell containing the individual."""
        row = min(max(int(self.y), 0), grid_size - 1)
        col = min(max(int(self.x), 0), grid_size - 1)
        return row, col

    def move(self, sigma: float, grid_size: int) -> None:
        """One Brownian motion step (one day). Isolated individuals stay put."""
        if self.is_isolated or sigma <= 0:
            return
        step_x, step_y = np.random.normal(0.0, sigma, 2)
        self.x = _reflect(self.x + step_x, float(grid_size))
        self.y = _reflect(self.y + step_y, float(grid_size))

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt) -> None:
        """One time step of isolation management and disease progression.

        Exposed individuals enter isolation with probability v1*dt per step and
        infectious individuals with probability v2*dt. Isolation lasts
        isolation_duration days. E -> I occurs with probability sigma_rate*dt and
        I -> R with probability gamma*dt.
        """
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0
        elif self.state == "E" and v1 > 0 and random.random() < min(1.0, v1 * dt):
            self.is_isolated = True
            self.isolation_time = 0.0
        elif self.state == "I" and v2 > 0 and random.random() < min(1.0, v2 * dt):
            self.is_isolated = True
            self.isolation_time = 0.0

        if self.state == "E":
            if random.random() < min(1.0, sigma_rate * dt):
                self.state = "I"
        elif self.state == "I":
            if random.random() < min(1.0, gamma * dt):
                self.state = "R"


class SpatialBrownianModel(EpidemicModel):
    """Spatial SEIR model with Brownian movement and distance-based transmission."""

    def __init__(self, config=None) -> None:
        cfg = dict(SPATIAL_DEFAULTS)
        cfg.update(config or {})
        for key, value in cfg.items():
            if not hasattr(self, key):
                setattr(self, key, value)

        self.grid_size = int(cfg["grid_size"])
        self.num_individuals = int(cfg["num_individuals"])
        self.initial_infected = int(cfg["initial_infected"])
        self.seed = int(cfg["seed"])
        self.isolation_duration = require_non_negative("isolation_duration", cfg["isolation_duration"])
        for key in ("sigma", "beta", "sigma_rate", "gamma", "v1", "v2", "distance_threshold"):
            setattr(self, key, require_non_negative(key, cfg[key]))

        if self.grid_size < 1:
            raise ValueError(f"grid_size must be >= 1, got {self.grid_size}")
        if self.num_individuals < 1:
            raise ValueError(f"num_individuals must be >= 1, got {self.num_individuals}")
        if not 0 <= self.initial_infected <= self.num_individuals:
            raise ValueError("initial_infected must lie in [0, num_individuals]")
        if self.beta > 1:
            raise ValueError(f"beta must be a probability-like value <= 1, got {self.beta}")
        if self.v1 > 1 or self.v2 > 1:
            raise ValueError("isolation rates v1 and v2 must not exceed 1 per day")
        if self.distance_threshold <= 0:
            raise ValueError("distance_threshold must be positive")

        super().__init__("SpatialSEIR", cfg["days"], cfg["dt"])

        random.seed(self.seed)
        np.random.seed(self.seed)
        xs = np.random.uniform(0.0, self.grid_size, self.num_individuals)
        ys = np.random.uniform(0.0, self.grid_size, self.num_individuals)
        self.individuals = [
            Individual(xs[i], ys[i], "I" if i < self.initial_infected else "S")
            for i in range(self.num_individuals)
        ]
        self.history: list[dict] = []

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals in grid units."""
        return float(np.hypot(ind1.x - ind2.x, ind1.y - ind2.y))

    def transmission_probability(self, distance: float) -> float:
        """Per-contact infection probability for an individual pair at this distance.

        The probability decreases linearly with distance:
        p = beta * (1 - d / distance_threshold) for d <= distance_threshold, else 0.
        """
        if distance < 0:
            raise ValueError("distance must be non-negative")
        if distance > self.distance_threshold:
            return 0.0
        return float(self.beta * (1.0 - distance / self.distance_threshold))

    def transmission_step(self) -> None:
        """One infection step: infected susceptibles in the same cell become exposed.

        Contacts are only considered within the same grid cell. Infection
        probabilities of all contacts are combined before states are updated.
        """
        cells: dict[tuple[int, int], list[Individual]] = defaultdict(list)
        for ind in self.individuals:
            cells[ind.grid_cell(self.grid_size)].append(ind)

        newly_exposed: list[Individual] = []
        for members in cells.values():
            susceptibles = [i for i in members if i.state == "S" and not i.is_isolated]
            if not susceptibles:
                continue
            infectious = [i for i in members if i.state == "I" and not i.is_isolated]
            if not infectious:
                continue
            for sus in susceptibles:
                escape = 1.0
                for inf in infectious:
                    prob = self.transmission_probability(self.calculate_distance(sus, inf))
                    escape *= 1.0 - prob
                if random.random() < 1.0 - escape:
                    newly_exposed.append(sus)

        for ind in newly_exposed:
            ind.state = "E"

    def _record(self) -> None:
        """Store a snapshot of positions, states and counts for the current day."""
        states = [ind.state for ind in self.individuals]
        isolated = np.array([ind.is_isolated for ind in self.individuals], dtype=bool)
        self.history.append({
            "day": len(self.history),
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "states": states,
            "isolated": isolated,
            "S": states.count("S"),
            "E": states.count("E"),
            "I": states.count("I"),
            "R": states.count("R"),
            "isolated_count": int(isolated.sum()),
        })

    def run_simulation(self) -> dict:
        """Run the spatial simulation day by day.

        Returns arrays S, E, I, R, isolated_count and time (day 0 .. days).
        Full snapshots are kept in self.history for animation frames.
        """
        self.history = []
        self._record()
        for _ in range(self.simulation_days):
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(
                    self.sigma_rate, self.gamma, self.v1, self.v2,
                    self.isolation_duration, self.time_step,
                )
            self._record()
        result = {"time": np.arange(len(self.history), dtype=float)}
        for key in ("S", "E", "I", "R", "isolated_count"):
            result[key] = np.array([h[key] for h in self.history], dtype=float)
        logger.info(
            "Spatial run finished: final S=%d E=%d I=%d R=%d",
            self.history[-1]["S"], self.history[-1]["E"],
            self.history[-1]["I"], self.history[-1]["R"],
        )
        return result
