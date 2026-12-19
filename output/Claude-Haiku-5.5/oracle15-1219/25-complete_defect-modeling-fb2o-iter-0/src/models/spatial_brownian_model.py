"""Spatial SEIR model with Brownian motion of individuals on a 2D grid.

Time is discrete (days). Transitions within a step are Markov-chain events whose
probability is min(1, rate * dt). The transmission probability between a susceptible
i and an infectious j is beta * exp(-d_ij / sigma), where d_ij is the Euclidean distance
and sigma is the Brownian motion intensity used as the spatial decay length.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, Optional, Sequence, Union

import numpy as np

from .base_model import (
    merge_config,
    validate_non_negative,
    validate_positive,
    validate_positive_int,
)

STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG: Dict[str, Any] = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,            # Brownian motion intensity and spatial decay length
    "beta": 0.04,            # transmission probability scale per infectious contact
    "sigma_rate": 0.2,       # E -> I rate per day
    "gamma": 0.1,            # I -> R recovery rate per day
    "v1": 1.0 / 5.0,         # exposed isolation rate per day
    "v2": 1.0 / 3.0,         # infectious isolation rate per day
    "isolation_duration": 14,
    "days": 160,
    "dt": 1.0,
    "initial_infected": 10,
    "name": "baseline",
}


@dataclass(frozen=True)
class SpatialGrid:
    """Rectangular spatial domain."""

    width: int
    height: int


@dataclass(frozen=True)
class IsolationStrategy:
    """An isolation policy: rates v1 (exposed), v2 (infectious) and duration in days."""

    name: str
    exposed_isolation_rate: float
    infectious_isolation_rate: float
    isolation_duration_days: int

    def apply(self, config: Mapping[str, Any]) -> dict:
        """Return a copy of ``config`` with this strategy's isolation settings applied."""
        cfg = dict(config)
        cfg.update(
            name=self.name,
            v1=self.exposed_isolation_rate,
            v2=self.infectious_isolation_rate,
            isolation_duration=self.isolation_duration_days,
        )
        return cfg


DEFAULT_STRATEGIES = (
    IsolationStrategy("no_isolation", 0.0, 0.0, 14),
    IsolationStrategy("baseline", 1.0 / 5.0, 1.0 / 3.0, 14),
    IsolationStrategy("intensive", 1.0 / 2.0, 1.0, 21),
)


def _reflect(value: float, length: float) -> float:
    """Reflect a coordinate back into [0, length] at the domain boundary."""
    period = 2.0 * length
    v = value % period
    return period - v if v > length else v


def _probability(rate: float, dt: float) -> float:
    """Probability of an event with the given per-day rate during a step of length dt."""
    return float(min(1.0, rate * dt))


class Individual:
    """A person on the grid with an epidemic state and isolation status."""

    def __init__(self, x: float, y: float, state: str):
        if state not in STATES:
            raise ValueError(f"state must be one of {STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0  # days spent in the current isolation

    def move(self, sigma: float, grid_size: float) -> None:
        """One Brownian motion step (one day), reflected at the grid boundary.

        Isolated individuals do not move.
        """
        if self.is_isolated:
            return
        if sigma < 0:
            raise ValueError("sigma must be >= 0")
        dx, dy = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + dx, grid_size)
        self.y = _reflect(self.y + dy, grid_size)

    def update_state(
        self,
        sigma_rate: float,
        gamma: float,
        v1: float,
        v2: float,
        isolation_duration: float,
        dt: float,
    ) -> None:
        """One time step of isolation release, E->I progression, I->R recovery and isolation.

        Args:
            sigma_rate: E -> I rate (per day).
            gamma: I -> R recovery rate (per day).
            v1: isolation rate for exposed individuals (per day).
            v2: isolation rate for infectious individuals (per day).
            isolation_duration: days an individual stays isolated.
            dt: length of the time step in days.
        """
        # 1. Isolation time grows while isolated; release after the duration.
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0

        # 2. Exposed -> infectious progression.
        if self.state == "E" and np.random.random() < _probability(sigma_rate, dt):
            self.state = "I"

        # 3. Infectious -> recovered (isolation continues until its duration ends).
        if self.state == "I" and np.random.random() < _probability(gamma, dt):
            self.state = "R"

        # 4. New isolation for exposed (rate v1) or infectious (rate v2) individuals.
        if not self.is_isolated:
            if self.state == "E" and np.random.random() < _probability(v1, dt):
                self.is_isolated = True
                self.isolation_time = 0.0
            elif self.state == "I" and np.random.random() < _probability(v2, dt):
                self.is_isolated = True
                self.isolation_time = 0.0


class SpatialBrownianModel:
    """Agent-based SEIR model where individuals perform Brownian motion on a grid.

    Each day: (1) infection step, (2) Brownian movement, (3) state and isolation update.
    """

    def __init__(self, config: Optional[Mapping[str, Any]] = None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.grid_size = validate_positive_int(cfg["grid_size"], "grid_size")
        self.num_individuals = validate_positive_int(cfg["num_individuals"], "num_individuals")
        self.sigma = validate_non_negative(cfg["sigma"], "sigma")
        self.beta = validate_non_negative(cfg["beta"], "beta")
        self.sigma_rate = validate_non_negative(cfg["sigma_rate"], "sigma_rate")
        self.gamma = validate_non_negative(cfg["gamma"], "gamma")
        self.v1 = validate_non_negative(cfg["v1"], "v1")
        self.v2 = validate_non_negative(cfg["v2"], "v2")
        self.isolation_duration = validate_positive(cfg["isolation_duration"], "isolation_duration")
        self.days = validate_positive_int(cfg["days"], "days")
        self.dt = validate_positive(cfg["dt"], "dt")
        initial = int(cfg["initial_infected"])
        if initial < 0:
            raise ValueError("initial_infected must be >= 0")
        self.initial_infected = initial
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.name = str(cfg["name"])
        self.grid = SpatialGrid(self.grid_size, self.grid_size)
        self.individuals: List[Individual] = self._initialize_individuals()

    def _initialize_individuals(self) -> List[Individual]:
        """Place individuals uniformly at random; mark the initial infected."""
        positions = np.random.uniform(0.0, self.grid_size, size=(self.num_individuals, 2))
        individuals = [Individual(x, y, "S") for x, y in positions]
        if self.initial_infected > 0:
            chosen = np.random.choice(self.num_individuals, self.initial_infected, replace=False)
            for idx in chosen:
                individuals[idx].state = "I"
        return individuals

    def _coordinates(self, item: Union[Individual, Sequence[float], int]) -> tuple:
        """Return (x, y) for an Individual, an (x, y) pair, or an index into self.individuals."""
        if isinstance(item, Individual):
            return item.x, item.y
        if isinstance(item, (int, np.integer)) and not isinstance(item, bool):
            individual = self.individuals[int(item)]
            return individual.x, individual.y
        coords = np.asarray(item, dtype=float).ravel()
        if coords.size != 2:
            raise ValueError("a location must be an Individual, an (x, y) pair or an index")
        return float(coords[0]), float(coords[1])

    def calculate_distance(self, ind1: Any, ind2: Any) -> float:
        """Euclidean distance between two individuals (or (x, y) pairs / indices)."""
        x1, y1 = self._coords_of(ind1)
        x2, y2 = self._coords_of(ind2)
        return float(math.hypot(x1 - x2, y1 - y2))

    def _coords_of(self, item: Any) -> tuple:
        return self._coordinates(item)

    def _kernel(self, distance: np.ndarray) -> np.ndarray:
        """Distance decay exp(-d / sigma); with sigma = 0 only d = 0 contributes."""
        distance = np.asarray(distance, dtype=float)
        if self.sigma == 0:
            return np.where(distance == 0, 1.0, 0.0)
        return np.exp(-distance / self.sigma)

    def transmission_probability(self, ind1: Any, ind2: Any) -> float:
        """Probability that ind2 (infectious) infects ind1 (susceptible) in one step.

        p = beta * exp(-d / sigma), with d the Euclidean distance; capped at 1.
        """
        distance = self.calculate_distance(ind1, ind2)
        return float(min(1.0, self.beta * float(self._kernel(np.array(distance)))))

    def transmission_step(self) -> int:
        """One infection step over self.individuals.

        Each susceptible, non-isolated individual is exposed with probability
        1 - prod_j (1 - p_ij) over infectious, non-isolated individuals j, where
        p_ij = beta * exp(-d_ij / sigma). Infected susceptibles become "E".
        Positions and other states are not changed.

        Returns:
            number of newly exposed individuals.
        """
        susceptible = [i for i in self.individuals if i.state == "S" and not i.is_isolated]
        infectious = [i for i in self.individuals if i.state == "I" and not i.is_isolated]
        if not susceptible or not infectious:
            return 0
        s_xy = np.array([[i.x, i.y] for i in susceptible])
        i_xy = np.array([[i.x, i.y] for i in infectious])
        diff = s_xy[:, None, :] - i_xy[None, :, :]
        dist = np.sqrt(np.sum(diff ** 2, axis=2))
        prob = np.clip(self.beta * self._kernel(dist), 0.0, 1.0 - 1e-12)
        log_escape = np.sum(np.log1p(-prob), axis=1)
        p_infection = -np.expm1(log_escape)
        draws = np.random.random(len(susceptible)) < p_infection
        newly = 0
        for individual, infected in zip(susceptible, draws):
            if infected:
                individual.state = "E"
                newly += 1
        return newly

    def step_day(self) -> None:
        """Advance the simulation by one day."""
        self.transmission_step()
        for individual in self.individuals:
            individual.move(self.sigma, self.grid_size)
        for individual in self.individuals:
            individual.update_state(
                self.sigma_rate, self.gamma, self.v1, self.v2,
                self.isolation_duration, self.dt,
            )

    def count_states(self) -> Dict[str, int]:
        """Return counts of S, E, I, R and of isolated individuals."""
        counts = {state: 0 for state in STATES}
        isolated = 0
        for individual in self.individuals:
            counts[individual.state] += 1
            if individual.is_isolated:
                isolated += 1
        counts["isolated"] = isolated
        return counts

    def snapshot(self, day: int) -> dict:
        """Return positions, states and isolation flags for animation frames."""
        return {
            "day": int(day),
            "x": np.array([i.x for i in self.individuals]),
            "y": np.array([i.y for i in self.individuals]),
            "state": np.array([i.state for i in self.individuals]),
            "isolated": np.array([i.is_isolated for i in self.individuals], dtype=bool),
        }

    def run_simulation(self, record_frames: bool = False, frame_interval: int = 5) -> dict:
        """Run the spatial simulation.

        Args:
            record_frames: store snapshots for animation.
            frame_interval: store one snapshot every this many days (day 0 included).

        Returns:
            dict with arrays "time", "S", "E", "I", "R", "isolated" (one value per day,
            days 0..days), "frames" (list of snapshots, empty unless requested) and
            "run_time_seconds" (float).
        """
        frame_interval = validate_positive_int(frame_interval, "frame_interval")
        start = time.perf_counter()
        history: Dict[str, List[float]] = {k: [] for k in ("S", "E", "I", "R", "isolated")}
        frames: List[dict] = []

        def record(day: int) -> None:
            counts = self.count_states()
            for key in history:
                history[key].append(counts[key])
            if record_frames and day % frame_interval == 0:
                frames.append(self.snapshot(day))

        record(0)
        for day in range(1, self.days + 1):
            self.step_day()
            record(day)

        out: Dict[str, Any] = {k: np.asarray(v, dtype=float) for k, v in history.items()}
        out["time"] = np.arange(self.days + 1, dtype=float)
        out["frames"] = frames
        out["run_time_seconds"] = float(time.perf_counter() - start)
        return out
