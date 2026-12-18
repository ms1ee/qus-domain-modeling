"""Spatial SEIR model on a 2D grid with Brownian motion of individuals.

Contacts: infections can only pass between individuals that are close in the
grid. Positions are binned into grid cells, and an infectious individual can
transmit to a susceptible one when both lie in the local cell neighbourhood,
i.e. within ``transmission_distance`` grid units. The per-contact transmission
probability decays linearly with distance: beta * (1 - d / threshold).

Isolation: exposed individuals are isolated with rate v1 and infectious
individuals with rate v2. Isolated individuals do not move, do not transmit and
cannot be infected. They are released after ``isolation_duration`` days.
"""

from __future__ import annotations

import logging
import math
import random
import time
from typing import List, Optional

import numpy as np

from models.common import substeps_per_day
from models.validation import ParameterValidator

logger = logging.getLogger(__name__)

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
    "days": 200,
    "dt": 1.0,
    "initial_infected": 10,
    "seed": 2024,
}


def _reflect(value: float, upper: float) -> float:
    """Reflect a coordinate back into [0, upper]."""
    if value < 0.0:
        value = -value
    if value > upper:
        value = 2.0 * upper - value
    return min(max(value, 0.0), upper)


def _probability(rate: float, dt: float) -> float:
    """Probability of an event with constant rate during time dt."""
    return 1.0 - math.exp(-rate * dt)


class Individual:
    """One agent moving on the grid with a SEIR health state."""

    def __init__(self, x: float, y: float, state: str) -> None:
        if state not in VALID_STATES:
            raise ValueError(f"invalid health state {state!r}; expected one of {VALID_STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma: float, grid_size: float, rng=None) -> None:
        """One Brownian motion step: each coordinate gets an N(0, sigma^2) increment.

        Isolated individuals stay in place. Positions are reflected at the grid edges.
        """
        if self.is_isolated:
            return
        generator = rng if rng is not None else np.random
        step = generator.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + float(step[0]), float(grid_size))
        self.y = _reflect(self.y + float(step[1]), float(grid_size))

    def _start_isolation(self) -> None:
        self.is_isolated = True
        self.isolation_time = 0.0

    def _end_isolation(self) -> None:
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(
        self,
        sigma_rate: float,
        gamma: float,
        v1: float,
        v2: float,
        isolation_duration: float,
        dt: float,
        rng=None,
    ) -> None:
        """One time step of disease progression and isolation management.

        E -> I with rate sigma_rate; E is isolated with rate v1.
        I -> R with rate gamma; I is isolated with rate v2.
        While isolated, isolation_time grows by dt; isolation ends when it reaches
        isolation_duration.
        """
        draw = rng.random if rng is not None else random.random
        if self.state == "E":
            if draw() < _probability(sigma_rate, dt):
                self.state = "I"
            elif not self.is_isolated and draw() < _probability(v1, dt):
                self._start_isolation()
        elif self.state == "I":
            if draw() < _probability(gamma, dt):
                self.state = "R"
                self._end_isolation()
            elif not self.is_isolated and draw() < _probability(v2, dt):
                self._start_isolation()

        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._end_isolation()


class SpatialBrownianModel:
    """Individual-based SEIR model with Brownian movement on a square grid."""

    model_name = "SpatialBrownianSEIR"

    def __init__(self, config=None) -> None:
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        validator = ParameterValidator()
        validator.validate_spatial(cfg)
        validator.raise_if_invalid("Spatial model: ")
        self.config = cfg
        for key, value in cfg.items():
            setattr(self, key, value)
        self.step_dt = 1.0  # duration of one internal step in days (set in run_simulation)
        self.rng = np.random.default_rng(cfg["seed"])
        self.py_rng = random.Random(cfg["seed"])
        self.individuals: List[Individual] = self._create_population()
        self.frames: List[dict] = []
        self.runtime_seconds = 0.0

    # ----------------------------------------------------------- construction
    def _create_population(self) -> List[Individual]:
        n = int(self.num_individuals)
        size = float(self.grid_size)
        positions = self.rng.uniform(0.0, size, size=(n, 2))
        infected = set(
            self.rng.choice(n, size=int(self.initial_infected), replace=False).tolist()
        )
        population = []
        for index in range(n):
            state = "I" if index in infected else "S"
            population.append(Individual(positions[index, 0], positions[index, 1], state))
        return population

    # ----------------------------------------------------------- queries
    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals in grid units."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def state_counts(self) -> dict:
        """Counts of S, E, I, R and isolated individuals."""
        counts = {"S": 0, "E": 0, "I": 0, "R": 0, "isolated": 0}
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                counts["isolated"] += 1
        return counts

    # ----------------------------------------------------------- dynamics
    def transmission_step(self) -> int:
        """One infection step using self.beta: susceptible contacts of infectious
        (non-isolated) individuals within the transmission distance become exposed.

        Probability of infection per contact: beta * (1 - d / threshold) * step_dt.
        Returns the number of new exposures. No movement or other state changes.
        """
        inds = self.individuals
        if not inds:
            return 0
        xs = np.fromiter((ind.x for ind in inds), dtype=float, count=len(inds))
        ys = np.fromiter((ind.y for ind in inds), dtype=float, count=len(inds))
        states = np.array([ind.state for ind in inds])
        isolated = np.fromiter((ind.is_isolated for ind in inds), dtype=bool, count=len(inds))
        sources = np.flatnonzero((states == "I") & ~isolated)
        targets = np.flatnonzero((states == "S") & ~isolated)
        if sources.size == 0 or targets.size == 0:
            return 0

        threshold = float(self.transmission_distance)
        dx = xs[targets][:, None] - xs[sources][None, :]
        dy = ys[targets][:, None] - ys[sources][None, :]
        dist = np.hypot(dx, dy)
        prob = float(self.beta) * self.step_dt * np.clip(1.0 - dist / threshold, 0.0, 1.0)
        prob[dist > threshold] = 0.0
        prob = np.clip(prob, 0.0, 1.0 - 1e-12)
        log_escape = np.log1p(-prob).sum(axis=1)
        infection_prob = -np.expm1(log_escape)
        draws = self.rng.random(targets.size) < infection_prob
        for index in targets[draws]:
            inds[index].state = "E"
        return int(draws.sum())

    def _record(self, series: dict, index: int, day: int, frame_interval: Optional[int]) -> None:
        counts = self.state_counts()
        for key, value in counts.items():
            series[key][index] = value
        if frame_interval and day % frame_interval == 0:
            self.frames.append({
                "day": day,
                "x": np.array([ind.x for ind in self.individuals]),
                "y": np.array([ind.y for ind in self.individuals]),
                "state": np.array([ind.state for ind in self.individuals]),
                "isolated": np.array([ind.is_isolated for ind in self.individuals]),
            })

    def run_simulation(self, frame_interval: Optional[int] = None) -> dict:
        """Simulate ``days`` days in steps of ``dt`` days.

        Returns arrays "time", "S", "E", "I", "R", "isolated" with one value per day
        (day 0..days). Snapshots of positions and states are stored in ``self.frames``
        every ``frame_interval`` days when given.
        """
        start = time.perf_counter()
        days = int(self.days)
        steps_per_day = substeps_per_day(self.dt)
        self.step_dt = 1.0 / steps_per_day
        sqrt_dt = math.sqrt(self.step_dt)
        series = {key: np.zeros(days + 1) for key in ("S", "E", "I", "R", "isolated")}
        self.frames = []
        self._record(series, 0, 0, frame_interval)
        for step in range(1, days * steps_per_day + 1):
            for ind in self.individuals:
                ind.move(float(self.sigma) * sqrt_dt, float(self.grid_size), self.rng)
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(
                    float(self.sigma_rate), float(self.gamma), float(self.v1), float(self.v2),
                    float(self.isolation_duration), self.step_dt, self.py_rng,
                )
            if step % steps_per_day == 0:
                day = step // steps_per_day
                self._record(series, day, day, frame_interval)
        self.step_dt = 1.0
        self.runtime_seconds = time.perf_counter() - start
        result = {"time": np.arange(days + 1, dtype=float)}
        result.update(series)
        return result
