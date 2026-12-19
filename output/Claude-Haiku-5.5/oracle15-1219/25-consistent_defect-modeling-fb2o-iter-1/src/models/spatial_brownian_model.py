"""Spatial SEIR-type model with Brownian motion of individuals on a grid.

Individuals perform independent Brownian motion on a square grid. Infection
only happens between susceptible and infectious individuals that are close
enough: the grid is bucketed into cells of side ``transmission_distance_threshold``
and each susceptible individual only checks infectious individuals in its own
and the eight neighbouring cells. Within that neighbourhood, the infection
probability for a pair at distance d is ``beta * (1 - d / threshold)``.

Isolation: exposed individuals are isolated at rate v1 and infectious ones at
rate v2. Isolated individuals stop moving and do not transmit. While isolated,
``isolation_time`` grows by ``dt`` per update; the individual is released when
``isolation_time`` reaches ``isolation_duration`` or when it recovers.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Sequence

import numpy as np

from models.base import Model, merge_config
from models.validation import ParameterValidator

logger = logging.getLogger(__name__)

VALID_STATES = ("S", "E", "I", "R")

SPATIAL_DEFAULTS: Dict[str, Any] = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "transmission_distance_threshold": 4.0,
    "sigma_rate": 0.1,
    "gamma": 0.1,
    "v1": 1.0 / 5.0,
    "v2": 1.0 / 3.0,
    "isolation_duration": 14,
    "days": 160,
    "dt": 1.0,
    "initial_infected": 10,
    "seed": None,
}


def _probability(rate: float, dt: float) -> float:
    """Probability of an event with the given per-day rate within ``dt`` days."""
    return 1.0 - math.exp(-max(rate, 0.0) * dt)


def _reflect(position: float, length: float) -> float:
    """Reflect a coordinate back into [0, length] at the boundaries."""
    if position < 0.0:
        position = -position
    if position > length:
        position = 2.0 * length - position
    return min(max(position, 0.0), length)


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
        """Take one Brownian motion step (one day). Isolated individuals stay still."""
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

    def update_state(
        self,
        sigma_rate: float,
        gamma: float,
        v1: float,
        v2: float,
        isolation_duration: float,
        dt: float,
    ) -> None:
        """One time step of disease progression and isolation handling.

        Order within the step:
        1. disease progression (E -> I, I -> R) and new isolation decisions;
        2. while isolated, ``isolation_time`` grows by ``dt``; the individual is
           released once ``isolation_time >= isolation_duration``.

        Parameters
        ----------
        sigma_rate : float
            Per-day rate of E -> I progression.
        gamma : float
            Per-day recovery rate of I -> R.
        v1 : float
            Per-day rate at which exposed individuals are isolated.
        v2 : float
            Per-day rate at which infectious individuals are isolated.
        isolation_duration : float
            Days an individual stays in isolation before release.
        dt : float
            Time step in days.
        """
        if self.state == "E":
            if np.random.random() < _probability(sigma_rate, dt):
                self.state = "I"
            elif not self.is_isolated and np.random.random() < _probability(v1, dt):
                self._isolate()
        elif self.state == "I":
            if np.random.random() < _probability(gamma, dt):
                self.state = "R"
                self._release()
            elif not self.is_isolated and np.random.random() < _probability(v2, dt):
                self._isolate()

        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release()


class SpatialBrownianModel(Model):
    """Agent-based SEIR model on a 2D grid with Brownian movement and isolation."""

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        cfg = merge_config(SPATIAL_DEFAULTS, config)
        validator = ParameterValidator()
        validator.check_population("grid_size", cfg["grid_size"])
        validator.check_population("num_individuals", cfg["num_individuals"])
        validator.check_rate("sigma", cfg["sigma"])
        validator.check_rate("beta", cfg["beta"], upper=1.0)
        validator.check_rate("transmission_distance_threshold", cfg["transmission_distance_threshold"])
        validator.check_rate("sigma_rate", cfg["sigma_rate"])
        validator.check_rate("gamma", cfg["gamma"])
        validator.check_rate("v1", cfg["v1"], upper=1.0)
        validator.check_rate("v2", cfg["v2"], upper=1.0)
        validator.check_rate("isolation_duration", cfg["isolation_duration"])
        validator.check_initial_conditions(
            cfg["num_individuals"], {"initial_infected": cfg["initial_infected"]}
        )
        validator.check_time(cfg["days"], cfg["dt"])
        validator.raise_if_invalid("spatial Brownian SEIR")
        if float(cfg["transmission_distance_threshold"]) <= 0:
            raise ValueError("transmission_distance_threshold must be positive")

        super().__init__("Spatial SEIR (Brownian motion)", cfg["days"])
        self.config = cfg
        self.grid_size = int(cfg["grid_size"])
        self.num_individuals = int(cfg["num_individuals"])
        self.sigma = float(cfg["sigma"])
        self.beta = float(cfg["beta"])
        self.transmission_distance_threshold = float(cfg["transmission_distance_threshold"])
        self.sigma_rate = float(cfg["sigma_rate"])
        self.gamma = float(cfg["gamma"])
        self.v1 = float(cfg["v1"])
        self.v2 = float(cfg["v2"])
        self.isolation_duration = float(cfg["isolation_duration"])
        self.dt = float(cfg["dt"])
        self.initial_infected = int(cfg["initial_infected"])
        self.seed = cfg["seed"]
        self.individuals: List[Individual] = []
        self.time_series: Dict[str, np.ndarray] = {}

        if self.seed is not None:
            np.random.seed(int(self.seed))

    # ------------------------------------------------------------------
    # geometry and transmission
    # ------------------------------------------------------------------
    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals in grid units."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_probability(self, distance: float) -> float:
        """Per-contact infection probability at a given distance."""
        threshold = self.transmission_distance_threshold
        if distance >= threshold:
            return 0.0
        return min(max(self.beta * (1.0 - distance / threshold), 0.0), 1.0)

    def _cell_of(self, ind: Individual):
        size = self.transmission_distance_threshold
        return (int(math.floor(ind.x / size)), int(math.floor(ind.y / size)))

    def transmission_step(self) -> int:
        """One infection step over ``self.individuals``.

        Susceptible individuals that are exposed to one or more non-isolated
        infectious individuals within the distance threshold become "E".

        Returns
        -------
        int
            Number of new exposures in this step.
        """
        infectious_cells: Dict[tuple, List[Individual]] = {}
        for ind in self.individuals:
            if ind.state == "I" and not ind.is_isolated:
                infectious_cells.setdefault(self._cell_of(ind), []).append(ind)

        new_exposures: List[Individual] = []
        threshold = self.transmission_distance_threshold
        for ind in self.individuals:
            if ind.state != "S" or ind.is_isolated:
                continue
            cx, cy = self._cell_of(ind)
            escape_probability = 1.0
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for source in infectious_cells.get((cx + dx, cy + dy), ()):
                        distance = self.calculate_distance(ind, source)
                        if distance < threshold:
                            escape_probability *= 1.0 - self.transmission_probability(distance)
            if escape_probability < 1.0 and np.random.random() < 1.0 - escape_probability:
                new_exposures.append(ind)

        for ind in new_exposures:
            ind.state = "E"
        return len(new_exposures)

    # ------------------------------------------------------------------
    # simulation
    # ------------------------------------------------------------------
    def initialize_population(self) -> List[Individual]:
        """Place individuals uniformly at random; the first ones are infectious."""
        xs = np.random.uniform(0.0, self.grid_size, self.num_individuals)
        ys = np.random.uniform(0.0, self.grid_size, self.num_individuals)
        self.individuals = [
            Individual(xs[i], ys[i], "I" if i < self.initial_infected else "S")
            for i in range(self.num_individuals)
        ]
        return self.individuals

    def _record(self, series: Dict[str, np.ndarray], day: int) -> None:
        counts = {state: 0 for state in VALID_STATES}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        for state in VALID_STATES:
            series[state][day] = counts[state]
        series["isolated"][day] = isolated

    def run_simulation(
        self,
        frame_callback: Optional[Callable[[int, Sequence[Individual]], None]] = None,
        frame_interval: int = 1,
    ) -> Dict[str, np.ndarray]:
        """Run the agent-based simulation.

        Parameters
        ----------
        frame_callback : callable, optional
            Called as ``frame_callback(day, individuals)`` for animation frames.
        frame_interval : int
            Call ``frame_callback`` every ``frame_interval`` days (day 0 included).

        Returns
        -------
        dict
            Arrays "S", "E", "I", "R", "isolated" with one value per day.
        """
        self.initialize_population()
        n_days = self.simulation_days
        series = {key: np.zeros(n_days + 1) for key in (*VALID_STATES, "isolated")}
        self._record(series, 0)
        if frame_callback is not None:
            frame_callback(0, self.individuals)

        for day in range(1, n_days + 1):
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(
                    self.sigma_rate, self.gamma, self.v1, self.v2,
                    self.isolation_duration, self.dt,
                )
            self._record(series, day)
            if frame_callback is not None and day % max(int(frame_interval), 1) == 0:
                frame_callback(day, self.individuals)

        self.time_series = series
        return series


@dataclass(frozen=True)
class IsolationStrategy:
    """A named isolation policy for the spatial model."""

    name: str
    exposed_isolation_rate: float
    infectious_isolation_rate: float
    isolation_duration_days: int


ISOLATION_STRATEGIES: tuple = (
    IsolationStrategy("no_isolation", 0.0, 0.0, 14),
    IsolationStrategy("exposed_only", 1.0 / 5.0, 0.0, 14),
    IsolationStrategy("infectious_only", 0.0, 1.0 / 3.0, 14),
    IsolationStrategy("full_isolation", 1.0 / 5.0, 1.0 / 3.0, 14),
    IsolationStrategy("short_full_isolation", 1.0 / 5.0, 1.0 / 3.0, 7),
)


def compare_isolation_strategies(
    base_config: Optional[Dict[str, Any]] = None,
    strategies: Sequence[IsolationStrategy] = ISOLATION_STRATEGIES,
) -> Dict[str, Dict[str, np.ndarray]]:
    """Run the spatial model once per isolation strategy with identical settings.

    Returns
    -------
    dict
        Mapping strategy name -> time series dictionary.
    """
    base = merge_config(SPATIAL_DEFAULTS, base_config)
    results: Dict[str, Dict[str, np.ndarray]] = {}
    for strategy in strategies:
        cfg = dict(base)
        cfg["v1"] = strategy.exposed_isolation_rate
        cfg["v2"] = strategy.infectious_isolation_rate
        cfg["isolation_duration"] = strategy.isolation_duration_days
        model = SpatialBrownianModel(cfg)
        results[strategy.name] = model.run_simulation()
        logger.info("Spatial strategy '%s' finished", strategy.name)
    return results
