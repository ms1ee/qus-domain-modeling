"""Spatial SEIR model with Brownian motion of individuals on a 2D grid.

Each individual performs a Gaussian random walk on a square grid with reflecting
boundaries. Infection spreads through an exponential distance kernel. Exposed and
infectious individuals may be placed in isolation with daily probabilities v1 and v2.
"""

from __future__ import annotations

import logging
import math
from typing import Any, Callable

import numpy as np

from validation import (
    ensure_nonnegative,
    ensure_positive,
    ensure_positive_int,
    merge_config,
)

logger = logging.getLogger(__name__)

_VALID_STATES: tuple[str, ...] = ("S", "E", "I", "R")
_rng: np.random.Generator = np.random.default_rng(42)

DEFAULT_CONFIG: dict[str, Any] = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "sigma_rate": 0.2,
    "gamma": 0.1,
    "v1": 1.0 / 5.0,
    "v2": 1.0 / 3.0,
    "isolation_duration": 14,
    "days": 200,
    "dt": 1.0,
    "initial_infected": 5,
    "kernel_length": 1.0,
}


def set_random_seed(seed: int) -> None:
    """Reseed the random generator used by the spatial model."""
    global _rng
    _rng = np.random.default_rng(int(seed))


def _reflect(position: float, grid_size: float) -> float:
    """Reflect a coordinate back into ``[0, grid_size]``."""
    period = 2.0 * grid_size
    p = math.fmod(position, period)
    if p < 0:
        p += period
    if p > grid_size:
        p = period - p
    return p


def _probability(rate: float, dt: float) -> float:
    """Probability of at least one event in a time interval ``dt`` for a given rate."""
    return -math.expm1(-rate * dt)


class Individual:
    """A single agent with position, epidemiological state and isolation status."""

    def __init__(self, x: float, y: float, state: str) -> None:
        if state not in _VALID_STATES:
            raise ValueError(f"state must be one of {_VALID_STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma: float, grid_size: float) -> None:
        """Perform one Brownian motion step; isolated individuals stay in place."""
        if sigma < 0:
            raise ValueError("sigma must be non-negative")
        if grid_size <= 0:
            raise ValueError("grid_size must be positive")
        if self.is_isolated or sigma == 0:
            return
        step = _rng.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + float(step[0]), grid_size)
        self.y = _reflect(self.y + float(step[1]), grid_size)

    def _isolate(self) -> None:
        self.is_isolated = True
        self.isolation_time = 0.0

    def _release(self) -> None:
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
    ) -> None:
        """Advance state progression and isolation by one time step ``dt``."""
        if dt <= 0:
            raise ValueError("dt must be positive")
        if sigma_rate < 0 or gamma < 0 or v1 < 0 or v2 < 0:
            raise ValueError("rates must be non-negative")
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release()
        if self.state == "E":
            if _rng.random() < _probability(sigma_rate, dt):
                self.state = "I"
            elif not self.is_isolated and _rng.random() < _probability(v1, dt):
                self._isolate()
        elif self.state == "I":
            if _rng.random() < _probability(gamma, dt):
                self.state = "R"
                self._release()
            elif not self.is_isolated and _rng.random() < _probability(v2, dt):
                self._isolate()


class SpatialBrownianModel:
    """Agent-based spatial SEIR model driven by Brownian motion."""

    def __init__(self, config: dict[str, Any] | None = None) -> None:
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.config = cfg
        self.grid_size = ensure_positive("grid_size", cfg["grid_size"])
        self.num_individuals = ensure_positive_int("num_individuals", cfg["num_individuals"])
        self.sigma = ensure_nonnegative("sigma", cfg["sigma"])
        self.beta = ensure_nonnegative("beta", cfg["beta"])
        if self.beta > 1.0:
            raise ValueError("beta is a probability and must not exceed 1")
        self.sigma_rate = ensure_nonnegative("sigma_rate", cfg["sigma_rate"])
        self.gamma = ensure_nonnegative("gamma", cfg["gamma"])
        self.v1 = ensure_nonnegative("v1", cfg["v1"])
        self.v2 = ensure_nonnegative("v2", cfg["v2"])
        self.isolation_duration = ensure_nonnegative("isolation_duration", cfg["isolation_duration"])
        self.days = ensure_positive_int("days", cfg["days"])
        self.dt = ensure_positive("dt", cfg["dt"])
        self.initial_infected = int(ensure_nonnegative("initial_infected", cfg["initial_infected"]))
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.kernel_length = ensure_positive("kernel_length", cfg["kernel_length"])
        self.individuals: list[Individual] = self._create_population()
        self.results: dict[str, np.ndarray] | None = None

    def _create_population(self) -> list[Individual]:
        """Place individuals uniformly at random; the first ones are initially infectious."""
        positions = _rng.uniform(0.0, self.grid_size, size=(self.num_individuals, 2))
        individuals = []
        for index, (x, y) in enumerate(positions):
            state = "I" if index < self.initial_infected else "S"
            individuals.append(Individual(float(x), float(y), state))
        return individuals

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals on the grid."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self) -> None:
        """One infection step: susceptibles near non-isolated infectious individuals become E.

        Infection probability per susceptible is ``1 - prod(1 - beta * k(d_ij))`` where
        ``k(d) = exp(-d^2 / (2 * kernel_length^2))``.
        """
        if self.beta == 0.0:
            return
        susceptible = [ind for ind in self.individuals if ind.state == "S"]
        sources = [ind for ind in self.individuals if ind.state == "I" and not ind.is_isolated]
        if not susceptible or not sources:
            return
        sx = np.array([ind.x for ind in susceptible])
        sy = np.array([ind.y for ind in susceptible])
        ix = np.array([ind.x for ind in sources])
        iy = np.array([ind.y for ind in sources])
        log_escape = np.zeros(len(susceptible))
        chunk = 512
        length_sq = self.kernel_length ** 2
        for start in range(0, len(susceptible), chunk):
            stop = min(start + chunk, len(susceptible))
            dx = sx[start:stop, None] - ix[None, :]
            dy = sy[start:stop, None] - iy[None, :]
            kernel = np.exp(-(dx * dx + dy * dy) / (2.0 * length_sq))
            p = np.clip(self.beta * kernel, 0.0, 1.0 - 1e-12)
            log_escape[start:stop] = np.log1p(-p).sum(axis=1)
        infection_prob = -np.expm1(log_escape)
        draws = _rng.random(len(susceptible))
        for individual, infected in zip(susceptible, draws < infection_prob):
            if infected:
                individual.state = "E"

    def _counts(self) -> dict[str, int]:
        counts = {state: 0 for state in _VALID_STATES}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        counts["isolated"] = isolated
        return counts

    def run_simulation(
        self,
        frame_callback: Callable[[int, list[Individual]], None] | None = None,
    ) -> dict[str, np.ndarray]:
        """Simulate ``days`` steps.

        ``frame_callback(day, individuals)`` is called on day 0 and after every day,
        which allows external code to draw animation frames.
        Returns arrays ``S``, ``E``, ``I``, ``R``, ``isolated`` and ``time``.
        """
        history: dict[str, list[int]] = {"S": [], "E": [], "I": [], "R": [], "isolated": []}

        def record() -> None:
            counts = self._counts()
            for key in history:
                history[key].append(counts[key])

        record()
        if frame_callback is not None:
            frame_callback(0, self.individuals)
        for day in range(1, self.days + 1):
            for individual in self.individuals:
                individual.move(self.sigma, self.grid_size)
            self.transmission_step()
            for individual in self.individuals:
                individual.update_state(
                    self.sigma_rate,
                    self.gamma,
                    self.v1,
                    self.v2,
                    self.isolation_duration,
                    self.dt,
                )
            record()
            if frame_callback is not None:
                frame_callback(day, self.individuals)
        self.results = {key: np.asarray(values, dtype=float) for key, values in history.items()}
        self.results["time"] = np.arange(self.days + 1, dtype=float)
        logger.debug("spatial simulation finished after %d days", self.days)
        return self.results
