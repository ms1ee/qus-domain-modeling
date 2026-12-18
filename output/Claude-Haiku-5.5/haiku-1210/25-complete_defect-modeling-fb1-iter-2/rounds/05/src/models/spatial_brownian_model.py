"""Spatial SEIR-type model with Brownian motion and isolation strategies.

Individuals move on a square grid using independent Brownian increments.
Infection depends on the distance between susceptible and infectious
individuals through the kernel beta * exp(-d / kernel_length). Exposed and
infectious individuals can be isolated (rates v1 and v2) for a fixed number
of days; isolated individuals stop moving and do not transmit the disease.
"""

from __future__ import annotations

import logging
import math
import time
from typing import Any, Dict, List, Mapping, Optional, Sequence

import numpy as np

from .base import EpidemicModel, merge_config, to_float, to_int

logger = logging.getLogger(__name__)

VALID_STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG: Dict[str, Any] = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "sigma_rate": 0.2,
    "gamma": 0.1,
    "v1": 0.2,
    "v2": 1.0 / 3.0,
    "isolation_duration": 14,
    "days": 100,
    "dt": 1.0,
    "initial_infected": 10,
    "kernel_length": 2.0,
    "seed": 42,
}

# Module-level random generator; re-seeded by SpatialBrownianModel.
_RNG = np.random.default_rng(42)


def seed_random_generator(seed: int) -> None:
    """Reset the random generator used by individuals and transmission."""
    global _RNG
    _RNG = np.random.default_rng(seed)


def get_random_generator() -> np.random.Generator:
    """Return the shared random generator."""
    return _RNG


def _probability(rate: float, dt: float) -> float:
    """Probability of at least one event in an interval dt for a given rate."""
    return -math.expm1(-rate * dt)


def _reflect(position: float, upper: float) -> float:
    """Reflect a coordinate back into [0, upper] at the boundaries."""
    if position < 0.0:
        position = -position
    if position > upper:
        position = 2.0 * upper - position
    return min(max(position, 0.0), upper)


class IsolationStrategy:
    """Isolation strategy: rates for exposed and infectious individuals and duration."""

    def __init__(
        self,
        name: str,
        exposed_isolation_rate: float,
        infectious_isolation_rate: float,
        isolation_duration_days: int,
    ) -> None:
        self.name = str(name)
        self.exposed_isolation_rate = to_float(exposed_isolation_rate, "exposed isolation rate", minimum=0.0)
        self.infectious_isolation_rate = to_float(infectious_isolation_rate, "infectious isolation rate", minimum=0.0)
        self.isolation_duration_days = to_int(isolation_duration_days, "isolation duration", minimum=0)

    def to_config(self) -> Dict[str, float]:
        """Configuration keys understood by SpatialBrownianModel."""
        return {
            "v1": self.exposed_isolation_rate,
            "v2": self.infectious_isolation_rate,
            "isolation_duration": self.isolation_duration_days,
        }

    def __repr__(self) -> str:
        return (
            f"IsolationStrategy({self.name!r}, v1={self.exposed_isolation_rate:.4f}, "
            f"v2={self.infectious_isolation_rate:.4f}, duration={self.isolation_duration_days})"
        )


DEFAULT_ISOLATION_STRATEGIES: Sequence[IsolationStrategy] = (
    IsolationStrategy("no_isolation", 0.0, 0.0, 14),
    IsolationStrategy("baseline", 1.0 / 5.0, 1.0 / 3.0, 14),
    IsolationStrategy("early_strict", 1.0 / 2.0, 1.0, 14),
)


class Individual:
    """A single person on the spatial grid."""

    def __init__(self, x: float, y: float, state: str = "S") -> None:
        if state not in VALID_STATES:
            raise ValueError(f"state must be one of {VALID_STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma: float, grid_size: float) -> None:
        """One Brownian motion step (one day); isolated individuals stay still."""
        if sigma < 0 or grid_size <= 0:
            raise ValueError("sigma must be >= 0 and grid_size > 0")
        if self.is_isolated or sigma == 0.0:
            return
        rng = get_random_generator()
        dx, dy = rng.normal(0.0, sigma, size=2)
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
        """One time step of isolation management and disease progression.

        Order of operations:
        1. isolation timer (grows by dt while isolated; release after the duration);
        2. new isolation decision, using the state at the start of the step
           (rate v1 for exposed, v2 for infectious individuals);
        3. disease progression (E -> I with sigma_rate, I -> R with gamma).
        """
        if min(sigma_rate, gamma, v1, v2, isolation_duration, dt) < 0:
            raise ValueError("rates, isolation duration and dt must be non-negative")
        rng = get_random_generator()

        # 1. isolation timer
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0

        # 2. isolation decision based on the state at the start of the step
        start_state = self.state
        if not self.is_isolated and start_state in ("E", "I"):
            rate = v1 if start_state == "E" else v2
            if rng.random() < _probability(rate, dt):
                self.is_isolated = True
                self.isolation_time = 0.0

        # 3. disease progression
        if self.state == "E":
            if rng.random() < _probability(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if rng.random() < _probability(gamma, dt):
                self.state = "R"
                self.is_isolated = False
                self.isolation_time = 0.0


class SpatialBrownianModel(EpidemicModel):
    """Agent-based spatial epidemic model with Brownian motion."""

    def __init__(self, config: Optional[Mapping[str, Any]] = None) -> None:
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.grid_size = to_int(cfg["grid_size"], "grid_size", minimum=1)
        self.num_individuals = to_int(cfg["num_individuals"], "num_individuals", minimum=1)
        self.sigma = to_float(cfg["sigma"], "sigma", minimum=0.0)
        self.beta = to_float(cfg["beta"], "beta", minimum=0.0)
        if self.beta > 1.0:
            raise ValueError("beta must not exceed 1 (it is a contact probability scale)")
        self.sigma_rate = to_float(cfg["sigma_rate"], "sigma_rate", minimum=0.0)
        self.gamma = to_float(cfg["gamma"], "gamma", minimum=0.0)
        self.v1 = to_float(cfg["v1"], "v1", minimum=0.0)
        self.v2 = to_float(cfg["v2"], "v2", minimum=0.0)
        self.isolation_duration = to_float(cfg["isolation_duration"], "isolation_duration", minimum=0.0)
        self.initial_infected = to_int(cfg["initial_infected"], "initial_infected", minimum=0)
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.kernel_length = to_float(cfg["kernel_length"], "kernel_length", minimum=0.0, inclusive=False)
        self.seed = to_int(cfg["seed"], "seed")
        self.strategy_name = str(cfg.get("strategy_name", "custom"))
        super().__init__("SpatialBrownianSEIR", self.num_individuals, cfg["days"], cfg["dt"])
        self.grid_width = self.grid_size
        self.grid_height = self.grid_size
        self.individuals: List[Individual] = []
        self.snapshots: List[Dict[str, Any]] = []

    # ------------------------------------------------------------------
    def apply_strategy(self, strategy: IsolationStrategy) -> None:
        """Adopt the isolation settings of a strategy."""
        settings = strategy.to_config()
        self.v1 = settings["v1"]
        self.v2 = settings["v2"]
        self.isolation_duration = settings["isolation_duration"]
        self.strategy_name = strategy.name

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_probability(self, distance: float) -> float:
        """Per-day infection probability contributed by one infectious contact."""
        return self.beta * math.exp(-distance / self.kernel_length)

    def initialize_population(self) -> None:
        """Place individuals uniformly at random and infect the initial cases."""
        seed_random_generator(self.seed)
        rng = get_random_generator()
        positions = rng.uniform(0.0, self.grid_size, size=(self.N, 2))
        states = ["S"] * self.N
        for index in rng.choice(self.N, size=self.initial_infected, replace=False):
            states[int(index)] = "I"
        self.individuals = [
            Individual(positions[k, 0], positions[k, 1], states[k]) for k in range(self.N)
        ]
        self.snapshots = []

    def _move_all(self) -> None:
        """Brownian step for every non-isolated individual (vectorised noise draw).

        Equivalent to calling Individual.move for each individual, but draws
        all random increments at once for speed.
        """
        if self.sigma == 0.0:
            return
        movers = [ind for ind in self.individuals if not ind.is_isolated]
        if not movers:
            return
        noise = get_random_generator().normal(0.0, self.sigma, size=(len(movers), 2))
        grid = float(self.grid_size)
        for ind, step in zip(movers, noise):
            ind.x = _reflect(ind.x + float(step[0]), grid)
            ind.y = _reflect(ind.y + float(step[1]), grid)

    def transmission_step(self) -> int:
        """One infection step: susceptibles near non-isolated infectious individuals
        become exposed ("E"). Returns the number of new exposures."""
        inds = self.individuals
        susceptible = [k for k, ind in enumerate(inds) if ind.state == "S"]
        infectious = [k for k, ind in enumerate(inds) if ind.state == "I" and not ind.is_isolated]
        if not susceptible or not infectious:
            return 0
        s_idx = np.asarray(susceptible, dtype=np.intp)
        i_idx = np.asarray(infectious, dtype=np.intp)
        s_x = np.fromiter((inds[k].x for k in susceptible), dtype=float, count=s_idx.size)
        s_y = np.fromiter((inds[k].y for k in susceptible), dtype=float, count=s_idx.size)
        i_x = np.fromiter((inds[k].x for k in infectious), dtype=float, count=i_idx.size)
        i_y = np.fromiter((inds[k].y for k in infectious), dtype=float, count=i_idx.size)

        dx = s_x[:, None] - i_x[None, :]
        dy = s_y[:, None] - i_y[None, :]
        distance = np.sqrt(dx * dx + dy * dy)
        del dx, dy
        p = self.beta * np.exp(-distance / self.kernel_length)
        del distance
        np.clip(p, 0.0, 1.0 - 1e-12, out=p)
        log_escape = np.log1p(-p).sum(axis=1)
        p_infect = -np.expm1(log_escape)
        draws = get_random_generator().random(s_idx.size) < p_infect
        newly = s_idx[draws]
        for k in newly:
            inds[int(k)].state = "E"
        return int(newly.size)

    def _state_counts(self) -> Dict[str, int]:
        counts = {state: 0 for state in VALID_STATES}
        counts["isolated"] = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                counts["isolated"] += 1
        return counts

    def _take_snapshot(self, day: int) -> None:
        self.snapshots.append(
            {
                "day": day,
                "x": np.array([ind.x for ind in self.individuals]),
                "y": np.array([ind.y for ind in self.individuals]),
                "state": np.array([ind.state for ind in self.individuals]),
                "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
            }
        )

    def run_simulation(self, snapshot_interval: int = 0) -> Dict[str, Any]:
        """Simulate the spatial epidemic.

        Parameters
        ----------
        snapshot_interval : int
            If positive, store individual positions every ``snapshot_interval``
            days (including day 0) in ``self.snapshots`` for animation frames.

        Returns
        -------
        dict
            ``"time"``, ``"S"``, ``"E"``, ``"I"``, ``"R"`` and ``"isolated"``
            count arrays (day 0 to ``days``) plus ``"runtime_seconds"``.
        """
        start = time.perf_counter()
        self.initialize_population()
        n_days = self.days
        records = {key: np.zeros(n_days + 1) for key in ("S", "E", "I", "R", "isolated")}

        def record(day: int) -> None:
            counts = self._state_counts()
            for key in records:
                records[key][day] = counts[key]
            if snapshot_interval > 0 and day % snapshot_interval == 0:
                self._take_snapshot(day)

        record(0)
        for day in range(1, n_days + 1):
            self._move_all()
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(
                    self.sigma_rate,
                    self.gamma,
                    self.v1,
                    self.v2,
                    self.isolation_duration,
                    self.dt,
                )
            record(day)

        runtime = time.perf_counter() - start
        logger.info("spatial simulation (%s) finished in %.2f s", self.strategy_name, runtime)
        result: Dict[str, Any] = {"time": self._time_axis()}
        result.update(records)
        result["runtime_seconds"] = runtime
        return result
