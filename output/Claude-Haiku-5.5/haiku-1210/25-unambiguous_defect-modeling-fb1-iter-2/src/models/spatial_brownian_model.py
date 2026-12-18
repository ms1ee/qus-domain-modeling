"""Spatial SEIR model on a 2-D grid with Brownian motion of individuals.

Each individual performs a Brownian random walk (reflecting boundaries).
Infection spreads between susceptible and infectious individuals that are
closer than ``transmission_distance``. Individuals can be placed in isolation:
exposed individuals are isolated at rate v1, infectious individuals at rate
v2; isolated individuals neither move nor take part in transmission, and are
released after ``isolation_duration`` days.
"""

from __future__ import annotations

import logging
import math
from typing import Callable, Dict, List, Optional

import numpy as np
from scipy.spatial import cKDTree

from validation import (
    ValidationError,
    require_non_negative,
    require_positive,
    require_probability,
    require_time_settings,
    to_finite_float,
)

LOGGER = logging.getLogger(__name__)

VALID_STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "transmission_distance": 4.0,
    "sigma_rate": 0.2,
    "gamma": 0.1,
    "v1": 1.0 / 5.0,
    "v2": 1.0 / 3.0,
    "isolation_duration": 14,
    "days": 120,
    "dt": 1.0,
    "initial_infected": 10,
    "seed": 42,
    "frame_interval": 5,
}


def _reflect(coordinate: float, upper: float) -> float:
    """Reflect a coordinate back into [0, upper]."""
    if coordinate < 0.0:
        coordinate = -coordinate
    if coordinate > upper:
        coordinate = 2.0 * upper - coordinate
    return min(max(coordinate, 0.0), upper)


class Individual:
    """A single agent with position, epidemiological state and isolation status."""

    def __init__(self, x: float, y: float, state: str = "S") -> None:
        if state not in VALID_STATES:
            raise ValueError(f"state must be one of {VALID_STATES}, got {state!r}")
        self.x = to_finite_float("x", x)
        self.y = to_finite_float("y", y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma: float, grid_size: float) -> None:
        """One Brownian motion step; isolated individuals stay still."""
        if self.is_isolated or sigma <= 0:
            return
        step = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + float(step[0]), grid_size)
        self.y = _reflect(self.y + float(step[1]), grid_size)

    def update_state(
        self,
        sigma_rate: float,
        gamma: float,
        v1: float,
        v2: float,
        isolation_duration: float,
        dt: float,
    ) -> None:
        """One time step of disease progression and isolation management.

        sigma_rate: E -> I rate; gamma: I -> R rate; v1/v2: isolation rates for
        exposed/infectious individuals; isolation_time grows by dt while isolated.
        """

        def event_probability(rate: float) -> float:
            return 1.0 - math.exp(-max(rate, 0.0) * dt)

        if self.is_isolated:
            self.isolation_time += dt
            if self.state == "R" or self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0

        if self.state == "E":
            if np.random.random() < event_probability(sigma_rate):
                self.state = "I"
        elif self.state == "I":
            if np.random.random() < event_probability(gamma):
                self.state = "R"

        if not self.is_isolated and self.state in ("E", "I"):
            rate = v1 if self.state == "E" else v2
            if np.random.random() < event_probability(rate):
                self.is_isolated = True
                self.isolation_time = 0.0


class SpatialBrownianModel:
    """Agent-based spatial epidemic model driven by Brownian motion."""

    def __init__(self, config: Optional[Dict] = None) -> None:
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.grid_size = require_positive("grid_size", cfg["grid_size"])
        self.num_individuals = int(require_positive("num_individuals", cfg["num_individuals"]))
        self.sigma = require_non_negative("sigma", cfg["sigma"])
        self.beta = require_probability("beta", cfg["beta"])
        self.transmission_distance = require_positive(
            "transmission_distance", cfg["transmission_distance"]
        )
        self.sigma_rate = require_non_negative("sigma_rate", cfg["sigma_rate"])
        self.gamma = require_non_negative("gamma", cfg["gamma"])
        self.v1 = require_probability("v1", cfg["v1"])
        self.v2 = require_probability("v2", cfg["v2"])
        self.isolation_duration = require_non_negative(
            "isolation_duration", cfg["isolation_duration"]
        )
        self.days, self.dt = require_time_settings(cfg["days"], cfg["dt"])
        self.initial_infected = int(require_non_negative("initial_infected", cfg["initial_infected"]))
        if self.initial_infected > self.num_individuals:
            raise ValidationError("initial_infected cannot exceed num_individuals")
        self.seed = int(cfg["seed"])
        self.frame_interval = max(1, int(cfg["frame_interval"]))
        np.random.seed(self.seed)
        self.individuals: List[Individual] = self._create_population()

    def _create_population(self) -> List[Individual]:
        """Place individuals uniformly at random; the first ones are infectious."""
        positions = np.random.uniform(0.0, self.grid_size, size=(self.num_individuals, 2))
        population = []
        for idx, (x, y) in enumerate(positions):
            state = "I" if idx < self.initial_infected else "S"
            population.append(Individual(float(x), float(y), state))
        return population

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self) -> None:
        """Infect susceptibles near infectious (non-isolated) individuals.

        Each infectious neighbour within transmission_distance contributes an
        independent infection chance beta * dt * (1 - d / D). Only susceptible
        individuals become "E"; no movement or other state changes happen here.
        """
        active = [idx for idx, ind in enumerate(self.individuals) if not ind.is_isolated]
        if len(active) < 2:
            return
        positions = np.array([[self.individuals[i].x, self.individuals[i].y] for i in active])
        states = np.array([self.individuals[i].state for i in active])
        tree = cKDTree(positions)
        pairs = tree.query_pairs(r=self.transmission_distance, output_type="ndarray")
        if pairs.size == 0:
            return
        a, b = pairs[:, 0], pairs[:, 1]
        dist = np.linalg.norm(positions[a] - positions[b], axis=1)
        sa, sb = states[a], states[b]
        sus_is_a = (sa == "S") & (sb == "I")
        sus_is_b = (sb == "S") & (sa == "I")
        if not np.any(sus_is_a) and not np.any(sus_is_b):
            return
        sus = np.concatenate([a[sus_is_a], b[sus_is_b]])
        source_dist = np.concatenate([dist[sus_is_a], dist[sus_is_b]])
        p_pair = np.clip(
            self.beta * self.dt * (1.0 - source_dist / self.transmission_distance),
            0.0,
            0.999999,
        )
        log_escape = np.zeros(len(active))
        np.add.at(log_escape, sus, np.log1p(-p_pair))
        p_infect = 1.0 - np.exp(log_escape)
        draws = np.random.random(len(active))
        newly_exposed = np.where((states == "S") & (draws < p_infect))[0]
        for k in newly_exposed:
            self.individuals[active[k]].state = "E"

    def step(self) -> None:
        """Advance the system by one time step dt (move, infect, progress)."""
        sigma_eff = self.sigma * math.sqrt(self.dt)
        for ind in self.individuals:
            ind.move(sigma_eff, self.grid_size)
        self.transmission_step()
        for ind in self.individuals:
            ind.update_state(
                self.sigma_rate, self.gamma, self.v1, self.v2, self.isolation_duration, self.dt
            )

    def _counts(self) -> Dict[str, float]:
        """Current compartment counts and isolation statistics."""
        states = [ind.state for ind in self.individuals]
        s_count = states.count("S")
        return {
            "S": float(s_count),
            "E": float(states.count("E")),
            "I": float(states.count("I")),
            "R": float(states.count("R")),
            "isolated": float(sum(ind.is_isolated for ind in self.individuals)),
            "cumulative_infected": float(self.num_individuals - s_count),
        }

    def run_simulation(
        self, frame_callback: Optional[Callable[[int, List[Individual]], None]] = None
    ) -> Dict[str, np.ndarray]:
        """Simulate the configured horizon, recording counts once per day.

        frame_callback(day, individuals) is invoked at day 0 and at every whole
        day, allowing the caller to render animation frames.
        """
        steps_total = int(round(self.days / self.dt))
        steps_per_day = int(round(1.0 / self.dt))
        keys = ("S", "E", "I", "R", "isolated", "cumulative_infected")
        records: Dict[str, List[float]] = {key: [] for key in keys}

        def record(day: int) -> None:
            counts = self._counts()
            for key in keys:
                records[key].append(counts[key])
            if frame_callback is not None:
                frame_callback(day, self.individuals)

        record(0)
        for step_idx in range(1, steps_total + 1):
            self.step()
            if step_idx % steps_per_day == 0:
                record(step_idx // steps_per_day)

        result = {key: np.asarray(values, dtype=float) for key, values in records.items()}
        result["time"] = np.arange(len(result["S"]), dtype=float)
        return result
