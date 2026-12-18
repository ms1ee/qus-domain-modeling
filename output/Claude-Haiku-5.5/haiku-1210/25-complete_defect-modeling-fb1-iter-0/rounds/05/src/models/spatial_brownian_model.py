"""Spatial SEIR model with Brownian motion of individuals on a 2D grid.

Each individual performs a Brownian random walk on a grid_size x grid_size
domain with reflecting boundaries. Infection spreads through a distance-based
kernel exp(-d^2 / (2 kernel_width^2)) between susceptible and infectious
individuals that are not isolated. Exposed (E) and infectious (I) individuals
may be isolated with rates v1 and v2; isolation lasts isolation_duration days.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import numpy as np
from scipy.spatial import cKDTree

from .base import Model, merge_config, require_int, require_positive, require_time_step
from .integrators import steps_per_day

VALID_STATES = ("S", "E", "I", "R")

# The distance kernel is negligible beyond this many kernel widths (exp(-18) ~ 1.5e-8).
KERNEL_CUTOFF_WIDTHS = 6.0

DEFAULT_CONFIG: Dict[str, Any] = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "sigma_rate": 0.2,
    "gamma": 0.1,
    "v1": 1.0 / 5.0,
    "v2": 1.0 / 3.0,
    "isolation_duration": 14,
    "days": 100,
    "dt": 1.0,
    "initial_infected": 10,
    "kernel_width": 1.0,
    "frame_interval": 5,
    "seed": 42,
}

_RNG = np.random.default_rng()


def set_random_seed(seed: int) -> None:
    """Reseed the module random generator used by individuals and the model."""
    global _RNG
    _RNG = np.random.default_rng(seed)


def _reflect(position: float, length: float) -> float:
    """Reflect a coordinate back into [0, length]."""
    period = 2.0 * length
    p = position % period
    if p > length:
        p = period - p
    return min(max(p, 0.0), length)


def _probability(rate: float, dt: float) -> float:
    """Probability of an exponential event with the given rate in time dt."""
    return 1.0 - math.exp(-rate * dt)


@dataclass
class SpatialGrid:
    """Rectangular spatial domain."""

    width: int
    height: int


class Individual:
    """A single agent with a 2D position, health state and isolation status."""

    def __init__(self, x: float, y: float, state: str = "S") -> None:
        if state not in VALID_STATES:
            raise ValueError(f"state must be one of {VALID_STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma: float, grid_size: float) -> None:
        """One Brownian motion step (one day); isolated individuals stay put."""
        if sigma < 0:
            raise ValueError("sigma must be >= 0")
        if self.is_isolated:
            return
        dx, dy = _RNG.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + float(dx), float(grid_size))
        self.y = _reflect(self.y + float(dy), float(grid_size))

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

        sigma_rate: E -> I rate; gamma: I -> R rate; v1: isolation rate for exposed;
        v2: isolation rate for infectious; isolation_duration: days in isolation.
        While isolated, isolation_time grows by dt on every call (including the call
        that starts the isolation).
        """
        if dt <= 0:
            raise ValueError("dt must be > 0")
        if self.state == "E":
            if _RNG.random() < _probability(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if _RNG.random() < _probability(gamma, dt):
                self.state = "R"

        if self.state == "R":
            self._end_isolation()
            return

        if not self.is_isolated:
            rate = v1 if self.state == "E" else v2 if self.state == "I" else 0.0
            if rate > 0 and _RNG.random() < _probability(rate, dt):
                self.is_isolated = True
                self.isolation_time = 0.0

        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._end_isolation()

    def _end_isolation(self) -> None:
        self.is_isolated = False
        self.isolation_time = 0.0


class SpatialBrownianModel(Model):
    """Agent-based spatial SEIR model with Brownian motion and isolation."""

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        cfg = merge_config(DEFAULT_CONFIG, config)
        n = require_int("num_individuals", cfg["num_individuals"], minimum=1)
        super().__init__("SpatialBrownianSEIR", n, cfg["days"])
        self.num_individuals = n
        self.grid_size = require_int("grid_size", cfg["grid_size"], minimum=1)
        self.grid = SpatialGrid(self.grid_size, self.grid_size)
        self.sigma = require_positive("sigma", cfg["sigma"], allow_zero=True)
        self.beta = require_positive("beta", cfg["beta"], allow_zero=True)
        self.sigma_rate = require_positive("sigma_rate", cfg["sigma_rate"], allow_zero=True)
        self.gamma = require_positive("gamma", cfg["gamma"], allow_zero=True)
        self.v1 = require_positive("v1", cfg["v1"], allow_zero=True)
        self.v2 = require_positive("v2", cfg["v2"], allow_zero=True)
        self.isolation_duration = require_positive(
            "isolation_duration", cfg["isolation_duration"], allow_zero=True
        )
        self.dt = require_time_step(cfg["dt"])
        self.initial_infected = require_int("initial_infected", cfg["initial_infected"], minimum=0)
        if self.initial_infected > n:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.kernel_width = require_positive("kernel_width", cfg["kernel_width"])
        self.frame_interval = require_int("frame_interval", cfg["frame_interval"], minimum=1)
        self.seed = cfg.get("seed")
        self.snapshots: List[Dict[str, Any]] = []
        if self.seed is not None:
            set_random_seed(int(self.seed))
        self.individuals: List[Individual] = self._initialize_individuals()

    def _initialize_individuals(self) -> List[Individual]:
        """Place individuals uniformly at random; the first infected ones are chosen randomly."""
        n = self.num_individuals
        xs = _RNG.uniform(0.0, self.grid_size, size=n)
        ys = _RNG.uniform(0.0, self.grid_size, size=n)
        infected = set(int(k) for k in _RNG.choice(n, size=self.initial_infected, replace=False))
        return [
            Individual(xs[k], ys[k], "I" if k in infected else "S") for k in range(n)
        ]

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self) -> None:
        """One infection step: non-isolated susceptibles may become exposed (E).

        The infection probability for a susceptible is 1 - exp(-sum_j beta*dt*K(d_ij))
        summed over non-isolated infectious individuals j, with K the distance kernel.
        Neighbours are found with a k-d tree; pairs farther apart than
        KERNEL_CUTOFF_WIDTHS kernel widths contribute negligibly and are skipped.
        """
        susceptible = [ind for ind in self.individuals if ind.state == "S" and not ind.is_isolated]
        infectious = [ind for ind in self.individuals if ind.state == "I" and not ind.is_isolated]
        if not susceptible or not infectious:
            return
        sx = np.array([ind.x for ind in susceptible])
        sy = np.array([ind.y for ind in susceptible])
        ix = np.array([ind.x for ind in infectious])
        iy = np.array([ind.y for ind in infectious])

        tree = cKDTree(np.column_stack((ix, iy)))
        cutoff = KERNEL_CUTOFF_WIDTHS * self.kernel_width
        neighbours = tree.query_ball_point(np.column_stack((sx, sy)), r=cutoff)
        two_var = 2.0 * self.kernel_width ** 2
        hazard = np.zeros(len(susceptible))
        for k, idx in enumerate(neighbours):
            if not idx:
                continue
            nb = np.asarray(idx, dtype=int)
            d2 = (ix[nb] - sx[k]) ** 2 + (iy[nb] - sy[k]) ** 2
            hazard[k] = self.beta * self.dt * float(np.exp(-d2 / two_var).sum())
        p_infect = 1.0 - np.exp(-hazard)
        draws = _RNG.random(len(susceptible))
        for ind, hit in zip(susceptible, draws < p_infect):
            if hit:
                ind.state = "E"

    def count_states(self) -> Dict[str, int]:
        """Counts of S, E, I, R and isolated individuals."""
        counts = {state: 0 for state in VALID_STATES}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        counts["isolated"] = isolated
        return counts

    def _record(self, series: Dict[str, np.ndarray], day: int) -> None:
        counts = self.count_states()
        for key in ("S", "E", "I", "R", "isolated"):
            series[key][day] = counts[key]

    def _take_snapshot(self, day: int) -> None:
        self.snapshots.append(
            {
                "day": day,
                "x": np.array([ind.x for ind in self.individuals]),
                "y": np.array([ind.y for ind in self.individuals]),
                "states": np.array([ind.state for ind in self.individuals]),
                "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
            }
        )

    def run_simulation(self) -> Dict[str, np.ndarray]:
        """Run the spatial simulation.

        Each day: transmission and state/isolation updates for each sub-step, then one
        Brownian movement step. Returns arrays S, E, I, R, isolated and time (day 0..days).
        Snapshots of positions are stored in self.snapshots every frame_interval days.
        """
        days = self.days
        series = {key: np.zeros(days + 1) for key in ("S", "E", "I", "R", "isolated")}
        self.snapshots = []
        self._record(series, 0)
        self._take_snapshot(0)
        steps = steps_per_day(self.dt)
        for day in range(1, days + 1):
            for _ in range(steps):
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
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            self._record(series, day)
            if day % self.frame_interval == 0:
                self._take_snapshot(day)
        series["time"] = np.arange(days + 1, dtype=float)
        return series
