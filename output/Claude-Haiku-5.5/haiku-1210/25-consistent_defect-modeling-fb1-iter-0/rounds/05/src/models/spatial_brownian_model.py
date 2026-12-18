"""Spatial epidemic model with Brownian motion on a 2D grid.

Individuals move with independent Gaussian increments (Brownian motion) inside a
square domain of side `grid_size`. Transmission only happens between a susceptible
and an infectious individual that share the same grid cell (unit cells of the
50x50 grid). The pair must also be within `transmission_distance_threshold`; the
per-contact probability decreases linearly with distance:
    p = beta * (1 - d / threshold)
Isolation: exposed individuals are isolated with rate v1, infectious with rate v2;
isolated individuals neither move nor transmit, and are released after
`isolation_duration` days.
"""
from __future__ import annotations

import math
from collections import defaultdict
from typing import Any, Callable, Dict, List, Optional

import numpy as np

from models.ode_solver import steps_per_day
from validation import is_number, is_whole

VALID_STATES = ("S", "E", "I", "R")
GRID_CELL_SIZE = 1.0

DEFAULT_CONFIG: Dict[str, Any] = {
    "grid_size": 50.0,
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
    "transmission_distance_threshold": 4.0,
    "seed": None,
}


def _occurs(rate: float, dt: float) -> bool:
    """Return True if a Poisson event with the given rate happens in time dt."""
    if rate <= 0 or dt <= 0:
        return False
    return bool(np.random.random() < 1.0 - math.exp(-rate * dt))


def _reflect(position: float, length: float) -> float:
    """Reflect a coordinate back into [0, length] at the domain boundary."""
    if position < 0:
        position = -position
    if position > length:
        position = 2.0 * length - position
    return min(max(position, 0.0), length)


class Individual:
    """A person with a 2D position, an epidemiological state and isolation status."""

    def __init__(self, x: float, y: float, state: str) -> None:
        if state not in VALID_STATES:
            raise ValueError(f"state must be one of {VALID_STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma: float, grid_size: float) -> None:
        """Apply one Brownian motion step with standard deviation sigma per axis."""
        if self.is_isolated or sigma <= 0:
            return
        dx, dy = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + float(dx), grid_size)
        self.y = _reflect(self.y + float(dy), grid_size)

    def update_state(self, sigma_rate: float, gamma: float, v1: float, v2: float,
                     isolation_duration: float, dt: float) -> None:
        """Advance disease progression and isolation status by one time step dt."""
        if self.state == "E":
            if _occurs(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if _occurs(gamma, dt):
                self.state = "R"

        if self.is_isolated:
            self.isolation_time += dt
            if self.state == "R" or self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0
        else:
            rate = 0.0
            if self.state == "E":
                rate = v1
            elif self.state == "I":
                rate = v2
            if _occurs(rate, dt):
                self.is_isolated = True
                self.isolation_time = 0.0


class SpatialBrownianModel:
    """Agent-based spatial SEIR-type model driven by Brownian motion."""

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
        errors = self._config_errors(cfg)
        if errors:
            raise ValueError("Invalid spatial model parameters: " + "; ".join(errors))
        self.config = cfg
        # Every configuration value is available under its own name (including dt).
        for key, value in cfg.items():
            setattr(self, key, value)
        self.grid_size = float(cfg["grid_size"])
        self.num_individuals = int(cfg["num_individuals"])
        self.initial_infected = int(cfg["initial_infected"])
        self.days = int(cfg["days"])
        # Internal sub-step length used for movement and state updates within a day.
        self.steps_per_day = steps_per_day(float(cfg["dt"]))
        self.time_step = 1.0 / self.steps_per_day
        if cfg["seed"] is not None:
            np.random.seed(int(cfg["seed"]))
        self.individuals: List[Individual] = self._create_population()

    @staticmethod
    def _config_errors(cfg: Dict[str, Any]) -> List[str]:
        """Return human-readable descriptions of invalid spatial parameters."""
        errors: List[str] = []
        if not is_number(cfg["grid_size"]) or cfg["grid_size"] <= 0:
            errors.append(f"grid_size must be a positive number, got {cfg['grid_size']!r}")
        if not is_whole(cfg["num_individuals"]) or cfg["num_individuals"] <= 0:
            errors.append("num_individuals must be a positive integer")
        elif not is_whole(cfg["initial_infected"]) or \
                not 0 <= cfg["initial_infected"] <= cfg["num_individuals"]:
            errors.append("initial_infected must be an integer between 0 and num_individuals")
        for key in ("sigma", "gamma", "sigma_rate", "v1", "v2", "isolation_duration"):
            if not is_number(cfg[key]) or cfg[key] < 0:
                errors.append(f"{key} must be a non-negative number, got {cfg[key]!r}")
        if not is_number(cfg["beta"]) or not 0 <= cfg["beta"] <= 1:
            errors.append(f"beta must lie in [0, 1], got {cfg['beta']!r}")
        if not is_number(cfg["transmission_distance_threshold"]) or \
                cfg["transmission_distance_threshold"] <= 0:
            errors.append("transmission_distance_threshold must be positive")
        if not is_whole(cfg["days"]) or cfg["days"] <= 0:
            errors.append(f"days must be a positive integer, got {cfg['days']!r}")
        if not is_number(cfg["dt"]) or not 0 < cfg["dt"] <= 1:
            errors.append(f"time step dt must satisfy 0 < dt <= 1, got {cfg['dt']!r}")
        return errors

    def _create_population(self) -> List[Individual]:
        """Place individuals uniformly at random and seed the initial infections."""
        n = self.num_individuals
        xs = np.random.uniform(0.0, self.grid_size, n)
        ys = np.random.uniform(0.0, self.grid_size, n)
        infected = set(np.random.choice(n, size=self.initial_infected, replace=False).tolist())
        return [Individual(xs[i], ys[i], "I" if i in infected else "S") for i in range(n)]

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Return the Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    @staticmethod
    def _cell_of(ind: Individual) -> tuple:
        """Return the grid cell index (unit cells) of an individual."""
        return (int(ind.x // GRID_CELL_SIZE), int(ind.y // GRID_CELL_SIZE))

    def transmission_step(self) -> int:
        """Infect susceptibles exposed to infectious individuals; return new infections.

        Only individuals in the same grid cell can transmit, and only within the
        transmission distance threshold. The per-contact probability is
        beta * (1 - d / threshold), clipped to [0, 1]. Newly infected individuals
        change from "S" to "E" only after all probabilities for this step are computed.
        """
        threshold = float(self.transmission_distance_threshold)
        infectious_by_cell: Dict[tuple, List[Individual]] = defaultdict(list)
        for ind in self.individuals:
            if ind.state == "I" and not ind.is_isolated:
                infectious_by_cell[self._cell_of(ind)].append(ind)
        if not infectious_by_cell:
            return 0

        newly_exposed: List[Individual] = []
        for ind in self.individuals:
            if ind.state != "S" or ind.is_isolated:
                continue
            sources = infectious_by_cell.get(self._cell_of(ind))
            if not sources:
                continue
            escape = 1.0
            for src in sources:
                dist = self.calculate_distance(ind, src)
                if dist > threshold:
                    continue
                prob = min(1.0, max(0.0, self.beta * (1.0 - dist / threshold)))
                escape *= (1.0 - prob)
            if escape < 1.0 and np.random.random() < 1.0 - escape:
                newly_exposed.append(ind)

        for ind in newly_exposed:
            ind.state = "E"
        return len(newly_exposed)

    def _record(self, history: Dict[str, List[float]], day: int, new_infections: int) -> None:
        """Append compartment counts for the current day to the history."""
        counts = {state: 0 for state in VALID_STATES}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        history["day"].append(day)
        for state in VALID_STATES:
            history[state].append(counts[state])
        history["isolated"].append(isolated)
        history["new_infections"].append(new_infections)

    def run_simulation(self, snapshot_callback: Optional[Callable[[int, List[Individual]], None]] = None
                       ) -> Dict[str, np.ndarray]:
        """Run the simulation for `days` days.

        snapshot_callback(day, individuals) is called on day 0 and after every day,
        which allows rendering animation frames. Returns daily count arrays.
        """
        history: Dict[str, List[float]] = {key: [] for key in
                                           ("day", "S", "E", "I", "R", "isolated", "new_infections")}
        self._record(history, 0, 0)
        if snapshot_callback is not None:
            snapshot_callback(0, self.individuals)
        h = self.time_step
        sigma_step = self.sigma * math.sqrt(h)
        for day in range(1, self.days + 1):
            new_infections = 0
            for _ in range(self.steps_per_day):
                new_infections += self.transmission_step()
                for ind in self.individuals:
                    ind.move(sigma_step, self.grid_size)
                for ind in self.individuals:
                    ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                     self.isolation_duration, h)
            self._record(history, day, new_infections)
            if snapshot_callback is not None:
                snapshot_callback(day, self.individuals)
        return {key: np.asarray(values) for key, values in history.items()}
