"""Spatial SEIR-type model with Brownian motion and isolation strategies.

Individuals live on a square grid (``grid_size`` x ``grid_size`` cells, continuous
coordinates). Each day every individual performs a Brownian motion step with
standard deviation ``sigma`` (grid units). Susceptible individuals are infected by
infectious individuals within ``threshold`` grid units with probability
``beta * (1 - d / threshold)`` per contact. Exposed and infectious individuals may be
isolated (rates v1 and v2), in which case they stop moving and do not transmit.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Callable, Dict, Optional

import numpy as np

from validation import ensure_valid, validate_model_inputs
from .common import merge_config

logger = logging.getLogger(__name__)

VALID_STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,            # Brownian motion step standard deviation (grid units)
    "beta": 0.04,            # transmission probability scale per contact per day
    "sigma_rate": 0.2,       # E -> I rate (1/day)
    "gamma": 0.1,            # I -> R rate (1/day)
    "v1": 1.0 / 5.0,         # exposed isolation rate (1/day)
    "v2": 1.0 / 3.0,         # infectious isolation rate (1/day)
    "isolation_duration": 14,  # days
    "days": 160,
    "dt": 1.0,
    "initial_infected": 10,
    "threshold": 4.0,        # transmission distance threshold (grid units)
    "seed": 42,
}


@dataclass(frozen=True)
class IsolationStrategy:
    """A named isolation policy."""

    name: str
    exposed_isolation_rate: float
    infectious_isolation_rate: float
    isolation_duration_days: int


STRATEGIES = (
    IsolationStrategy("no_isolation", 0.0, 0.0, 14),
    IsolationStrategy("exposed_only", 1.0 / 5.0, 0.0, 14),
    IsolationStrategy("infectious_only", 0.0, 1.0 / 3.0, 14),
    IsolationStrategy("full_isolation", 1.0 / 5.0, 1.0 / 3.0, 14),
)


def _reflect(position: float, size: float) -> float:
    """Reflect a coordinate back into [0, size] at the boundary."""
    if position < 0.0:
        position = -position
    if position > size:
        position = 2.0 * size - position
    return min(max(position, 0.0), size)


class Individual:
    """A single agent with a position, epidemiological state and isolation status."""

    def __init__(self, x: float, y: float, state: str):
        """Create an individual.

        Args:
            x: x coordinate in grid units.
            y: y coordinate in grid units.
            state: One of "S", "E", "I", "R".

        Raises:
            ValueError: If ``state`` is not valid.
        """
        if state not in VALID_STATES:
            raise ValueError(f"invalid health state {state!r}; expected one of {VALID_STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma: float, grid_size: float) -> None:
        """Perform one Brownian motion step (one day). Isolated individuals stay put."""
        if self.is_isolated:
            return
        self.x = _reflect(self.x + np.random.normal(0.0, sigma), grid_size)
        self.y = _reflect(self.y + np.random.normal(0.0, sigma), grid_size)

    def _release(self) -> None:
        """End the isolation period."""
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate: float, gamma: float, v1: float, v2: float,
                     isolation_duration: float, dt: float) -> None:
        """One time step of disease progression and isolation management.

        Args:
            sigma_rate: E -> I rate.
            gamma: I -> R rate.
            v1: Isolation rate for exposed individuals.
            v2: Isolation rate for infectious individuals.
            isolation_duration: Length of isolation in days.
            dt: Time step in days.
        """
        if self.state == "E":
            if np.random.random() < min(1.0, sigma_rate * dt):
                self.state = "I"
        elif self.state == "I":
            if np.random.random() < min(1.0, gamma * dt):
                self.state = "R"

        if self.state == "R":
            if self.is_isolated:
                self._release()
            return

        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release()
            return

        rate = v1 if self.state == "E" else v2
        if np.random.random() < min(1.0, rate * dt):
            self.is_isolated = True
            self.isolation_time = 0.0


class SpatialBrownianModel:
    """Agent-based spatial epidemic model driven by Brownian motion."""

    def __init__(self, config=None):
        """Create the model and the population.

        Args:
            config: Optional mapping overriding ``DEFAULT_CONFIG``.

        Raises:
            ValueError: If parameters are invalid.
        """
        cfg = merge_config(DEFAULT_CONFIG, config)
        for key, value in cfg.items():
            setattr(self, key, value)

        ensure_valid(validate_model_inputs(
            "SpatialBrownian", self.num_individuals,
            {"sigma": self.sigma, "beta": self.beta, "sigma_rate": self.sigma_rate,
             "gamma": self.gamma, "v1": self.v1, "v2": self.v2,
             "isolation_duration": self.isolation_duration, "threshold": self.threshold},
            {}, self.days, self.dt, check_initial_sum=False,
        ))
        if int(self.grid_size) <= 0 or int(self.grid_size) != float(self.grid_size):
            raise ValueError(f"grid_size must be a positive integer, got {self.grid_size}")
        if float(self.threshold) <= 0:
            raise ValueError(f"transmission distance threshold must be positive, got {self.threshold}")
        if not 0 <= int(self.initial_infected) <= int(self.num_individuals):
            raise ValueError("initial_infected must lie between 0 and num_individuals")

        if self.seed is not None:
            np.random.seed(int(self.seed))
        self.individuals = []
        for idx in range(int(self.num_individuals)):
            x = np.random.uniform(0.0, float(self.grid_size))
            y = np.random.uniform(0.0, float(self.grid_size))
            state = "I" if idx < int(self.initial_infected) else "S"
            self.individuals.append(Individual(x, y, state))
        self.history = {}

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals in grid units."""
        return float(np.hypot(ind1.x - ind2.x, ind1.y - ind2.y))

    def transmission_step(self) -> int:
        """One infection step: infectious contacts may turn susceptibles into E.

        Only non-isolated infectious individuals transmit. The transmission
        probability for a pair at distance d <= threshold is
        ``beta * (1 - d / threshold)``; the per-susceptible infection probability
        combines all infectious contacts. No movement or other state changes occur.

        Returns:
            Number of newly exposed individuals.
        """
        susceptible = [ind for ind in self.individuals if ind.state == "S"]
        infectious = [ind for ind in self.individuals
                      if ind.state == "I" and not ind.is_isolated]
        if not susceptible or not infectious:
            return 0
        sx = np.array([ind.x for ind in susceptible])
        sy = np.array([ind.y for ind in susceptible])
        ix = np.array([ind.x for ind in infectious])
        iy = np.array([ind.y for ind in infectious])
        dist = np.hypot(sx[:, None] - ix[None, :], sy[:, None] - iy[None, :])
        prob = np.where(dist <= self.threshold,
                        self.beta * (1.0 - dist / self.threshold), 0.0)
        prob = np.clip(prob, 0.0, 1.0)
        p_none = np.prod(1.0 - prob, axis=1)
        infected = np.random.random(len(susceptible)) < (1.0 - p_none)
        for ind, flag in zip(susceptible, infected):
            if flag:
                ind.state = "E"
        return int(infected.sum())

    def _counts(self) -> Dict[str, int]:
        """Current counts of each state and of isolated individuals."""
        counts = {s: 0 for s in VALID_STATES}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        counts["isolated"] = isolated
        return counts

    def run_simulation(self, frame_callback: Optional[Callable] = None,
                       frame_interval: int = 5) -> dict:
        """Simulate ``days`` days of spread.

        Args:
            frame_callback: Optional function ``callback(day, individuals)``
                invoked every ``frame_interval`` days (including day 0), used to
                render animation frames.
            frame_interval: Days between frame callbacks.

        Returns:
            Dictionary with arrays "time", "S", "E", "I", "R", "isolated".
        """
        records = {"S": [], "E": [], "I": [], "R": [], "isolated": []}

        def record():
            counts = self._counts()
            for key in records:
                records[key].append(counts[key])

        record()
        if frame_callback is not None:
            frame_callback(0, self.individuals)
        for day in range(1, int(self.days) + 1):
            self.transmission_step()
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
                ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                 self.isolation_duration, self.dt)
            record()
            if frame_callback is not None and day % frame_interval == 0:
                frame_callback(day, self.individuals)

        self.history = {key: np.asarray(vals, dtype=float) for key, vals in records.items()}
        self.history["time"] = np.arange(int(self.days) + 1, dtype=float)
        return dict(self.history)


def compare_isolation_strategies(base_config=None, strategies=STRATEGIES) -> Dict[str, dict]:
    """Run the spatial model once per isolation strategy with identical seeds.

    Args:
        base_config: Optional spatial configuration overrides.
        strategies: Iterable of ``IsolationStrategy``.

    Returns:
        Mapping from strategy name to the simulation result dictionary.
    """
    results = {}
    for strategy in strategies:
        cfg = merge_config(DEFAULT_CONFIG, base_config)
        cfg.update({
            "v1": strategy.exposed_isolation_rate,
            "v2": strategy.infectious_isolation_rate,
            "isolation_duration": strategy.isolation_duration_days,
        })
        model = SpatialBrownianModel(cfg)
        results[strategy.name] = model.run_simulation()
    return results
