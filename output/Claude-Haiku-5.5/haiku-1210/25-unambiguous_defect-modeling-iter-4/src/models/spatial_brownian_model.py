"""Spatial SEIR model in which individuals perform Brownian motion on a 2-D grid.

Transmission is local: a susceptible individual can be infected by each infectious,
non-isolated individual within ``transmission_distance`` with probability
beta * (1 - d / transmission_distance). Isolated individuals neither move nor
transmit.
"""

from __future__ import annotations

import logging
import math
from collections import Counter
from dataclasses import dataclass

import numpy as np
from scipy.spatial import cKDTree

from models.common import (
    check_days,
    check_non_negative,
    check_positive,
    merge_config,
    steps_per_day,
)

logger = logging.getLogger(__name__)

STATES = ("S", "E", "I", "R")
STATE_CODES = {"S": 0, "E": 1, "I": 2, "R": 3}

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "transmission_distance": 4.0,
    "sigma_rate": 0.1,
    "gamma": 0.1,
    "v1": 1.0 / 5.0,
    "v2": 1.0 / 3.0,
    "isolation_duration": 14,
    "days": 100,
    "dt": 1.0,
    "initial_infected": 5,
    "seed": 42,
    "record_snapshots": True,
}

# Module-level random generator; reseeded by SpatialBrownianModel for reproducibility.
_RNG = np.random.default_rng(42)


def set_random_seed(seed=None) -> None:
    """Reseed the random generator used by individuals and the model."""
    global _RNG
    _RNG = np.random.default_rng(seed)


def _uniform() -> float:
    """Return a uniform random number in [0, 1)."""
    return float(_RNG.random())


def _reflect(position: float, size: float) -> float:
    """Reflect a coordinate back into [0, size] at the grid boundaries."""
    period = 2.0 * size
    p = math.fmod(position, period)
    if p < 0:
        p += period
    return period - p if p > size else p


@dataclass(frozen=True)
class Grid:
    """Rectangular 2-D grid of ``width`` x ``height`` units."""

    width: int
    height: int

    def __post_init__(self):
        if self.width <= 0 or self.height <= 0:
            raise ValueError("grid width and height must be positive")

    def contains(self, x: float, y: float) -> bool:
        """Return True if (x, y) lies inside the grid."""
        return 0.0 <= x <= self.width and 0.0 <= y <= self.height

    def random_position(self) -> tuple:
        """Return a uniformly random position on the grid."""
        return float(_RNG.uniform(0, self.width)), float(_RNG.uniform(0, self.height))


@dataclass(frozen=True)
class IsolationStrategy:
    """An isolation policy: rates v1 (exposed), v2 (infectious) and isolation duration."""

    name: str
    exposed_isolation_rate: float
    infectious_isolation_rate: float
    isolation_duration_days: int

    def __post_init__(self):
        check_non_negative("exposed_isolation_rate", self.exposed_isolation_rate)
        check_non_negative("infectious_isolation_rate", self.infectious_isolation_rate)
        check_non_negative("isolation_duration_days", self.isolation_duration_days)

    def to_config(self) -> dict:
        """Return the model config keys that realise this strategy."""
        return {
            "v1": float(self.exposed_isolation_rate),
            "v2": float(self.infectious_isolation_rate),
            "isolation_duration": int(self.isolation_duration_days),
        }


def build_strategies(entries) -> list:
    """Build IsolationStrategy objects from a list of dicts (e.g. loaded from JSON)."""
    strategies = []
    try:
        for entry in entries:
            strategies.append(
                IsolationStrategy(
                    name=str(entry["name"]),
                    exposed_isolation_rate=float(entry["exposed_isolation_rate"]),
                    infectious_isolation_rate=float(entry["infectious_isolation_rate"]),
                    isolation_duration_days=int(entry["isolation_duration_days"]),
                )
            )
    except (KeyError, TypeError) as exc:
        raise ValueError(f"invalid isolation strategy entry: {exc}") from exc
    return strategies


class Individual:
    """A person on the grid with a position, SEIR state and isolation status."""

    def __init__(self, x: float, y: float, state: str = "S"):
        if state not in STATES:
            raise ValueError(f"state must be one of {STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0  # days spent in the current isolation

    def _isolate(self) -> None:
        self.is_isolated = True
        self.isolation_time = 0.0

    def _release(self) -> None:
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma: float, grid_size: float) -> None:
        """Perform one Brownian motion step (one day) with standard deviation ``sigma``.

        Isolated individuals do not move. Positions are reflected at the boundaries.
        """
        if self.is_isolated or sigma == 0:
            return
        if sigma < 0:
            raise ValueError("Brownian motion intensity sigma must be non-negative")
        dx, dy = _RNG.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + float(dx), grid_size)
        self.y = _reflect(self.y + float(dy), grid_size)

    def update_state(self, sigma_rate: float, gamma: float, v1: float, v2: float,
                     isolation_duration: float, dt: float) -> None:
        """One time step of state progression and isolation.

        Args:
            sigma_rate: E -> I rate (per day).
            gamma: I -> R recovery rate (per day).
            v1: isolation rate for exposed individuals (per day).
            v2: isolation rate for infectious individuals (per day).
            isolation_duration: days an individual stays isolated.
            dt: time step length in days.
        """
        if dt <= 0:
            raise ValueError("dt must be positive")
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release()

        if self.state == "E" and _uniform() < min(1.0, sigma_rate * dt):
            self.state = "I"
        elif self.state == "I" and _uniform() < min(1.0, gamma * dt):
            self.state = "R"
            self._release()

        if not self.is_isolated:
            if self.state == "E" and _uniform() < min(1.0, v1 * dt):
                self._isolate()
            elif self.state == "I" and _uniform() < min(1.0, v2 * dt):
                self._isolate()


class SpatialBrownianModel:
    """Agent-based spatial SEIR model with Brownian movement.

    Config keys: grid_size, num_individuals, sigma, beta, transmission_distance,
    sigma_rate, gamma, v1, v2, isolation_duration, days, dt, initial_infected,
    seed, record_snapshots.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.grid_size = int(check_positive("grid_size", cfg["grid_size"]))
        self.num_individuals = int(check_positive("num_individuals", cfg["num_individuals"]))
        self.sigma = check_non_negative("sigma", cfg["sigma"])
        self.beta = check_non_negative("beta", cfg["beta"])
        self.transmission_distance = check_positive(
            "transmission_distance", cfg["transmission_distance"]
        )
        self.sigma_rate = check_non_negative("sigma_rate", cfg["sigma_rate"])
        self.gamma = check_non_negative("gamma", cfg["gamma"])
        self.v1 = check_non_negative("v1", cfg["v1"])
        self.v2 = check_non_negative("v2", cfg["v2"])
        self.isolation_duration = check_non_negative("isolation_duration", cfg["isolation_duration"])
        self.days = check_days(cfg["days"])
        self.dt = check_positive("dt", cfg["dt"])
        self.initial_infected = int(check_non_negative("initial_infected", cfg["initial_infected"]))
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.seed = cfg["seed"]
        self.record_snapshots = bool(cfg["record_snapshots"])

        self.grid = Grid(self.grid_size, self.grid_size)
        set_random_seed(self.seed)
        self.individuals = self._create_population()
        self.history = None
        self.snapshots = []
        self.peak_infectious = 0.0

    def _create_population(self) -> list:
        """Place individuals uniformly at random and infect the initial cases."""
        individuals = []
        for _ in range(self.num_individuals):
            x, y = self.grid.random_position()
            individuals.append(Individual(x, y, "S"))
        if self.initial_infected > 0:
            chosen = _RNG.choice(self.num_individuals, size=self.initial_infected, replace=False)
            for idx in chosen:
                individuals[int(idx)].state = "I"
        return individuals

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self) -> int:
        """Infection step: susceptibles near infectious individuals become exposed.

        Only non-isolated infectious individuals transmit, and only non-isolated
        susceptibles can be infected. Returns the number of new exposures.
        """
        sources = [ind for ind in self.individuals if ind.state == "I" and not ind.is_isolated]
        targets = [ind for ind in self.individuals if ind.state == "S" and not ind.is_isolated]
        if not sources or not targets:
            return 0
        src = np.array([[ind.x, ind.y] for ind in sources], dtype=float)
        tgt = np.array([[ind.x, ind.y] for ind in targets], dtype=float)
        radius = self.transmission_distance
        tree = cKDTree(src)
        neighbours = tree.query_ball_point(tgt, r=radius)
        new_exposed = 0
        for k, nb in enumerate(neighbours):
            if not nb:
                continue
            idx = np.asarray(nb, dtype=int)
            dist = np.hypot(src[idx, 0] - tgt[k, 0], src[idx, 1] - tgt[k, 1])
            prob = np.clip(self.beta * (1.0 - dist / radius), 0.0, 1.0)
            escape = float(np.prod(1.0 - prob))
            if _uniform() < 1.0 - escape:
                targets[k].state = "E"
                new_exposed += 1
        return new_exposed

    def _record(self, day: int, history: dict) -> None:
        """Store state counts (and optionally positions) for ``day``."""
        counts = Counter(ind.state for ind in self.individuals)
        for state in STATES:
            history[state][day] = counts.get(state, 0)
        history["isolated"][day] = sum(1 for ind in self.individuals if ind.is_isolated)
        if self.record_snapshots:
            snap = np.array(
                [[ind.x, ind.y, STATE_CODES[ind.state], float(ind.is_isolated)]
                 for ind in self.individuals],
                dtype=float,
            )
            self.snapshots.append(snap)

    def run_simulation(self) -> dict:
        """Run the stochastic simulation for ``days`` days.

        Each day: infection step, state progression (sub-steps of ``dt``),
        then Brownian movement.

        Returns:
            dict with numpy arrays "S", "E", "I", "R", "isolated" and "time".
        """
        steps = steps_per_day(self.dt)
        sub_dt = 1.0 / steps
        n_days = self.days + 1
        history = {key: np.zeros(n_days) for key in ("S", "E", "I", "R", "isolated")}
        self.snapshots = []
        self._record(0, history)
        for day in range(1, self.days + 1):
            self.transmission_step()
            for _ in range(steps):
                for ind in self.individuals:
                    ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                     self.isolation_duration, sub_dt)
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            self._record(day, history)
        history["time"] = np.arange(n_days, dtype=float)
        self.history = history
        self.peak_infectious = float(history["I"].max())
        return history
