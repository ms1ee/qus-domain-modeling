"""Spatial SEIR model on a 2D grid with Brownian motion of individuals.

Individuals perform reflected Brownian motion on a square grid. Susceptible
individuals near infectious ones become exposed with a probability that
decreases with distance, up to ``transmission_distance``. Exposed and infectious
individuals may be isolated; isolated individuals neither move nor transmit or
receive infection.
"""

from __future__ import annotations

import math
from typing import List, Optional

import numpy as np

from .validation import (check_days, check_dt, check_nonnegative,
                         check_positive, check_probability, to_float)

STATES = ("S", "E", "I", "R")

# Module-level random generator; reseeded by SpatialBrownianModel.
_rng = np.random.default_rng()


def set_random_seed(seed: Optional[int]) -> None:
    """Reseed the module random generator (None gives a fresh random stream)."""
    global _rng
    _rng = np.random.default_rng(seed)


def _reflect(value: float, length: float) -> float:
    """Reflect a coordinate back into [0, length]."""
    if value < 0.0:
        value = -value
    if value > length:
        value = 2.0 * length - value
    return min(max(value, 0.0), length)


def _probability(rate: float, dt: float) -> float:
    """Convert a per-day rate into a probability over one time step."""
    return min(1.0, max(0.0, rate * dt))


class Individual:
    """A single agent with a position, disease state and isolation status."""

    def __init__(self, x, y, state):
        if state not in STATES:
            raise ValueError(f"state must be one of {STATES}, got {state!r}")
        self.x = to_float("x", x)
        self.y = to_float("y", y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma: float, grid_size: float) -> None:
        """Take one Brownian motion step; isolated individuals stay still."""
        if self.is_isolated:
            return
        step = _rng.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + float(step[0]), float(grid_size))
        self.y = _reflect(self.y + float(step[1]), float(grid_size))

    def update_state(self, sigma_rate: float, gamma: float, v1: float,
                     v2: float, isolation_duration: float, dt: float) -> None:
        """Advance disease progression and isolation by one time step.

        Args:
            sigma_rate: E -> I rate (per day).
            gamma: I -> R recovery rate (per day).
            v1: isolation rate for exposed individuals (per day).
            v2: isolation rate for infectious individuals (per day).
            isolation_duration: length of isolation in days.
            dt: length of the time step in days.
        """
        # 1. Advance the isolation clock; release when the period is over.
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0

        # 2. Disease progression (isolated individuals still progress).
        if self.state == "E" and _rng.random() < _probability(sigma_rate, dt):
            self.state = "I"
        elif self.state == "I" and _rng.random() < _probability(gamma, dt):
            self.state = "R"

        # 3. New isolation for exposed or infectious individuals.
        if not self.is_isolated:
            if self.state == "E":
                rate = v1
            elif self.state == "I":
                rate = v2
            else:
                rate = 0.0
            if rate > 0.0 and _rng.random() < _probability(rate, dt):
                self.is_isolated = True
                self.isolation_time = 0.0


class SpatialBrownianModel:
    """Spatial SEIR simulation with Brownian motion and isolation strategies."""

    def __init__(self, config=None):
        defaults = {
            "grid_size": 50, "num_individuals": 2500, "sigma": 2.0,
            "beta": 0.04, "transmission_distance": 4.0, "sigma_rate": 0.2,
            "gamma": 0.1, "v1": 1.0 / 5.0, "v2": 1.0 / 3.0,
            "isolation_duration": 14, "days": 200, "dt": 1.0,
            "initial_infected": 5, "seed": None,
        }
        cfg = {**defaults, **(config or {})}
        self.grid_size = int(check_positive("grid_size", cfg["grid_size"]))
        self.num_individuals = int(check_positive("num_individuals",
                                                  cfg["num_individuals"]))
        self.sigma = check_nonnegative("sigma", cfg["sigma"])
        self.beta = check_probability("beta", cfg["beta"])
        self.transmission_distance = check_positive(
            "transmission_distance", cfg["transmission_distance"])
        self.sigma_rate = check_nonnegative("sigma_rate", cfg["sigma_rate"])
        self.gamma = check_nonnegative("gamma", cfg["gamma"])
        self.v1 = check_nonnegative("v1", cfg["v1"])
        self.v2 = check_nonnegative("v2", cfg["v2"])
        self.isolation_duration = check_nonnegative("isolation_duration",
                                                    cfg["isolation_duration"])
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])
        self.initial_infected = int(check_nonnegative("initial_infected",
                                                      cfg["initial_infected"]))
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.seed = cfg["seed"]
        set_random_seed(self.seed)
        self.individuals: List[Individual] = self._create_population()

    def _create_population(self) -> List[Individual]:
        """Place individuals uniformly at random; seed the initial infections."""
        positions = _rng.uniform(0.0, self.grid_size, size=(self.num_individuals, 2))
        infected = set(_rng.choice(self.num_individuals, size=self.initial_infected,
                                   replace=False).tolist())
        individuals = []
        for idx in range(self.num_individuals):
            state = "I" if idx in infected else "S"
            individuals.append(Individual(positions[idx, 0], positions[idx, 1], state))
        return individuals

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals in grid units."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self) -> None:
        """One infection step: susceptibles near infectious individuals become E.

        Transmission probability per infectious contact is
        ``beta * (1 - d / transmission_distance)`` for distance d below the
        transmission distance, and zero otherwise. Only non-isolated
        individuals take part.
        """
        infectious = [ind for ind in self.individuals
                      if ind.state == "I" and not ind.is_isolated]
        susceptible = [ind for ind in self.individuals
                       if ind.state == "S" and not ind.is_isolated]
        if not infectious or not susceptible or self.beta == 0.0:
            return
        ix = np.array([ind.x for ind in infectious])
        iy = np.array([ind.y for ind in infectious])
        sx = np.array([ind.x for ind in susceptible])
        sy = np.array([ind.y for ind in susceptible])
        dist = np.hypot(ix[:, None] - sx[None, :], iy[:, None] - sy[None, :])
        prob = self.beta * np.clip(1.0 - dist / self.transmission_distance, 0.0, 1.0)
        prob = np.minimum(prob, 1.0 - 1e-12)
        log_survival = np.log1p(-prob).sum(axis=0)
        prob_infected = -np.expm1(log_survival)
        draws = _rng.random(len(susceptible)) < prob_infected
        for ind, hit in zip(susceptible, draws):
            if hit:
                ind.state = "E"

    def _snapshot(self):
        """Return (counts [S,E,I,R,isolated], positions, states, isolation flags)."""
        states = np.array([ind.state for ind in self.individuals])
        isolated = np.array([ind.is_isolated for ind in self.individuals], dtype=bool)
        positions = np.array([[ind.x, ind.y] for ind in self.individuals])
        counts = [int(np.sum(states == s)) for s in STATES] + [int(isolated.sum())]
        return counts, positions, states, isolated

    def run_simulation(self, record_positions: bool = False) -> dict:
        """Run the simulation over ``days`` days with time step ``dt``.

        Returns a dict with arrays "time", "S", "E", "I", "R" and "isolated"
        (number of isolated individuals). If ``record_positions`` is True, the
        dict also contains "positions" (list of (N, 2) arrays), "states" and
        "isolation_flags" (per-step arrays) for animation.
        """
        n_steps = max(1, int(round(self.days / self.dt)))
        counts_hist = np.zeros((n_steps + 1, 5))
        positions_hist, states_hist, flags_hist = [], [], []

        def record(step):
            counts, pos, states, flags = self._snapshot()
            counts_hist[step] = counts
            if record_positions:
                positions_hist.append(pos)
                states_hist.append(states)
                flags_hist.append(flags)

        record(0)
        brownian_sigma = self.sigma * math.sqrt(self.dt)
        for step in range(1, n_steps + 1):
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                 self.isolation_duration, self.dt)
            for ind in self.individuals:
                ind.move(brownian_sigma, self.grid_size)
            record(step)

        result = {
            "time": np.arange(n_steps + 1) * self.dt,
            "S": counts_hist[:, 0],
            "E": counts_hist[:, 1],
            "I": counts_hist[:, 2],
            "R": counts_hist[:, 3],
            "isolated": counts_hist[:, 4],
        }
        if record_positions:
            result["positions"] = positions_hist
            result["states"] = states_hist
            result["isolation_flags"] = flags_hist
        return result
