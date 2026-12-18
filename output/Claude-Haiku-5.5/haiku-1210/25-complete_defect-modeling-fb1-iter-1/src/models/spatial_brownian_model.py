"""Spatial SEIR-type model in which individuals perform Brownian motion on a 2D grid."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Optional

import numpy as np

from .base import (
    merge_config,
    require_days,
    require_dt,
    require_non_negative,
    require_positive,
    steps_per_day,
)
from .isolation import IsolationStrategy

VALID_STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG = {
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
    "kernel_width": 1.0,
    "seed": 42,
    "frame_interval": 1,
}


def _reflect(coordinate: float, size: float) -> float:
    """Reflect a coordinate back into the interval [0, size]."""
    period = 2.0 * size
    wrapped = math.fmod(coordinate, period)
    if wrapped < 0.0:
        wrapped += period
    if wrapped > size:
        wrapped = period - wrapped
    return wrapped


def _event_happens(rate: float, dt: float) -> bool:
    """Bernoulli trial with probability rate * dt (clipped to [0, 1])."""
    probability = min(1.0, max(0.0, rate * dt))
    return np.random.random() < probability


@dataclass(frozen=True)
class SpatialGrid:
    """Rectangular domain [0, width] x [0, height]."""

    width: int
    height: int

    def contains(self, x: float, y: float) -> bool:
        """Return True when the point lies inside the grid."""
        return 0.0 <= x <= self.width and 0.0 <= y <= self.height


class Individual:
    """A person located on the grid with an epidemiological state."""

    def __init__(self, x: float, y: float, state: str):
        if state not in VALID_STATES:
            raise ValueError(f"state must be one of {VALID_STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma: float, grid_size: float) -> None:
        """One Brownian motion step; isolated individuals stay put.

        Each coordinate receives an independent N(0, sigma^2) increment and the
        individual is reflected at the boundary of [0, grid_size].
        """
        if self.is_isolated:
            return
        step_x, step_y = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + float(step_x), grid_size)
        self.y = _reflect(self.y + float(step_y), grid_size)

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
    ) -> None:
        """One time step of disease progression and isolation.

        sigma_rate: E -> I rate; gamma: I -> R rate; v1: isolation rate for
        exposed individuals; v2: isolation rate for infectious individuals;
        isolation_duration: days spent in isolation before release.
        """
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._end_isolation()

        if self.state == "E":
            if _event_happens(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if _event_happens(gamma, dt):
                self.state = "R"
                self._end_isolation()
                return

        if self.state in ("E", "I") and not self.is_isolated:
            rate = v1 if self.state == "E" else v2
            if _event_happens(rate, dt):
                self.is_isolated = True
                self.isolation_time = 0.0


class SpatialBrownianModel:
    """Spatial SEIR-type model with Brownian motion and isolation.

    Individuals move on a grid_size x grid_size domain. A susceptible person
    is infected by each infectious, non-isolated person with probability
    beta * exp(-d^2 / (2 * kernel_width^2)), where d is their distance.
    """

    def __init__(self, config: Optional[dict] = None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.grid_size = int(require_positive("grid_size", cfg["grid_size"]))
        self.num_individuals = int(require_positive("num_individuals", cfg["num_individuals"]))
        self.sigma = require_non_negative("sigma", cfg["sigma"])
        self.beta = require_non_negative("beta", cfg["beta"])
        if self.beta > 1.0:
            raise ValueError("beta is a probability and must not exceed 1")
        self.sigma_rate = require_non_negative("sigma_rate", cfg["sigma_rate"])
        self.gamma = require_non_negative("gamma", cfg["gamma"])
        self.v1 = require_non_negative("v1", cfg["v1"])
        self.v2 = require_non_negative("v2", cfg["v2"])
        if self.v1 > 1.0 or self.v2 > 1.0:
            raise ValueError("isolation rates v1 and v2 must lie in [0, 1]")
        self.isolation_duration = require_non_negative(
            "isolation_duration", cfg["isolation_duration"]
        )
        self.days = require_days(cfg["days"])
        self.dt = require_dt(cfg["dt"])
        self.initial_infected = int(require_non_negative("initial_infected", cfg["initial_infected"]))
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.kernel_width = require_positive("kernel_width", cfg["kernel_width"])
        self.frame_interval = int(require_non_negative("frame_interval", cfg["frame_interval"]))
        self.seed = cfg.get("seed")

        if self.seed is not None:
            np.random.seed(int(self.seed))

        self.grid = SpatialGrid(self.grid_size, self.grid_size)
        self.isolation_strategy = IsolationStrategy(
            "configured", self.v1, self.v2, int(round(self.isolation_duration))
        )
        self.individuals: List[Individual] = self._create_population()
        self.snapshots: List[Dict[str, np.ndarray]] = []
        self.history: Dict[str, np.ndarray] = {}

    def _create_population(self) -> List[Individual]:
        """Place individuals uniformly at random; the first ones are infected."""
        positions = np.random.uniform(0.0, self.grid_size, size=(self.num_individuals, 2))
        individuals = []
        for index, (x, y) in enumerate(positions):
            state = "I" if index < self.initial_infected else "S"
            individuals.append(Individual(x, y, state))
        return individuals

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self) -> int:
        """One infection step: infected susceptibles become exposed ("E").

        Returns the number of new exposures. The computation is vectorised over
        all susceptible/infectious pairs.
        """
        infectious = [ind for ind in self.individuals if ind.state == "I" and not ind.is_isolated]
        susceptible = [ind for ind in self.individuals if ind.state == "S"]
        if not infectious or not susceptible or self.beta == 0.0:
            return 0

        sus_xy = np.array([[ind.x, ind.y] for ind in susceptible])
        inf_xy = np.array([[ind.x, ind.y] for ind in infectious])
        diff = sus_xy[:, None, :] - inf_xy[None, :, :]
        dist_sq = np.sum(diff * diff, axis=2)
        pair_prob = self.beta * np.exp(-dist_sq / (2.0 * self.kernel_width ** 2))
        infection_prob = 1.0 - np.prod(1.0 - pair_prob, axis=1)

        draws = np.random.random(len(susceptible))
        new_exposures = 0
        for individual, prob, draw in zip(susceptible, infection_prob, draws):
            if draw < prob:
                individual.state = "E"
                new_exposures += 1
        return new_exposures

    def _record(self, day: int, history: Dict[str, np.ndarray]) -> None:
        states = [ind.state for ind in self.individuals]
        for state in VALID_STATES:
            history[state][day] = states.count(state)
        history["isolated"][day] = sum(ind.is_isolated for ind in self.individuals)
        if self.frame_interval > 0 and day % self.frame_interval == 0:
            self.snapshots.append(
                {
                    "day": day,
                    "x": np.array([ind.x for ind in self.individuals]),
                    "y": np.array([ind.y for ind in self.individuals]),
                    "states": np.array(states),
                    "isolated": np.array([ind.is_isolated for ind in self.individuals]),
                }
            )

    def run_simulation(self) -> Dict[str, np.ndarray]:
        """Simulate the configured number of days.

        Returns daily arrays "time", "S", "E", "I", "R" and "isolated" (number of
        isolated individuals). Spatial snapshots are stored in ``self.snapshots``.
        """
        self.snapshots = []
        days = self.days
        history = {key: np.zeros(days + 1) for key in ("S", "E", "I", "R", "isolated")}
        self._record(0, history)
        n_sub = steps_per_day(self.dt)
        for day in range(1, days + 1):
            for individual in self.individuals:
                individual.move(self.sigma, self.grid_size)
            for _ in range(n_sub):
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
            self._record(day, history)
        history["time"] = np.arange(days + 1, dtype=float)
        self.history = history
        return history
