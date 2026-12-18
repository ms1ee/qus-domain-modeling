"""Spatial SEIR model with Brownian motion of individuals on a 2-D grid.

Each day:
  1. every non-isolated individual performs a Brownian step (reflecting walls);
  2. infection happens between susceptible and infectious individuals that are
     located in the same grid cell and within the distance threshold;
  3. individuals progress (E->I, I->R) and may enter/leave isolation.
"""
from __future__ import annotations

import math
from collections import defaultdict

import numpy as np

VALID_STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,                   # Brownian motion intensity (std per day)
    "beta": 0.04,                   # transmission rate
    "sigma_rate": 0.2,              # E -> I rate
    "gamma": 0.1,                   # I -> R rate
    "v1": 1 / 5,                    # exposed isolation rate
    "v2": 1 / 3,                    # infectious isolation rate
    "isolation_duration": 14,       # days
    "days": 100,
    "dt": 1.0,
    "initial_infected": 5,
    "transmission_distance_threshold": 4.0,
    "enable_isolation": True,
    "random_seed": 42,
}


def _reflect(value: float, length: float) -> float:
    """Reflect a coordinate back into [0, length] (reflecting boundaries)."""
    period = 2.0 * length
    value = math.fmod(value, period)
    if value < 0:
        value += period
    if value > length:
        value = period - value
    return min(max(value, 0.0), length)


class Individual:
    """One individual moving on the grid with an SEIR state and isolation status."""

    def __init__(self, x: float, y: float, state: str = "S"):
        if state not in VALID_STATES:
            raise ValueError(f"invalid state {state!r}; expected one of {VALID_STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma: float, grid_size: float) -> None:
        """One Brownian motion step; isolated individuals stay still."""
        if self.is_isolated or sigma <= 0:
            return
        dx, dy = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + dx, grid_size)
        self.y = _reflect(self.y + dy, grid_size)

    def _isolate(self) -> None:
        self.is_isolated = True
        self.isolation_time = 0.0

    def update_state(self, sigma_rate: float, gamma: float, v1: float, v2: float,
                     isolation_duration: float, dt: float) -> None:
        """One time step of state progression and isolation management."""
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0

        if self.state == "E":
            if np.random.random() < sigma_rate * dt:
                self.state = "I"
            elif not self.is_isolated and np.random.random() < v1 * dt:
                self._isolate()
        elif self.state == "I":
            if np.random.random() < gamma * dt:
                self.state = "R"
                self.is_isolated = False
                self.isolation_time = 0.0
            elif not self.is_isolated and np.random.random() < v2 * dt:
                self._isolate()


class SpatialBrownianModel:
    """Spatial SEIR simulation with Brownian movement and isolation strategies."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self._validate(cfg)
        for key, value in cfg.items():
            setattr(self, key, value)
        self.config = cfg
        self.name = "SpatialBrownianSEIR"
        self.population_size = int(self.num_individuals)
        self.grid_size = float(self.grid_size)
        self.results = None

        if self.random_seed is not None:
            np.random.seed(int(self.random_seed))
        self.individuals = self._create_population()

    @staticmethod
    def _validate(cfg: dict) -> None:
        """Raise ValueError with a specific message for invalid spatial settings."""
        if cfg["grid_size"] <= 0:
            raise ValueError("grid_size must be positive")
        n = cfg["num_individuals"]
        if not isinstance(n, int) or n <= 0:
            raise ValueError("num_individuals must be a positive integer")
        if not (isinstance(cfg["initial_infected"], int)
                and 0 <= cfg["initial_infected"] <= n):
            raise ValueError("initial_infected must be an integer in [0, num_individuals]")
        for key in ("sigma", "sigma_rate", "gamma", "v1", "v2", "isolation_duration"):
            if cfg[key] < 0:
                raise ValueError(f"{key} must be non-negative, got {cfg[key]}")
        if not 0 <= cfg["beta"] <= 1:
            raise ValueError(f"beta must lie in [0, 1], got {cfg['beta']}")
        if cfg["transmission_distance_threshold"] <= 0:
            raise ValueError("transmission_distance_threshold must be positive")
        if not (isinstance(cfg["days"], int) and cfg["days"] > 0):
            raise ValueError("days must be a positive integer")
        if not (0 < cfg["dt"] <= 1):
            raise ValueError(f"dt must satisfy 0 < dt <= 1, got {cfg['dt']}")

    def _create_population(self) -> list:
        """Place individuals uniformly at random; a random subset starts infected."""
        n = self.num_individuals
        xs = np.random.uniform(0.0, self.grid_size, n)
        ys = np.random.uniform(0.0, self.grid_size, n)
        infected = set()
        if self.initial_infected > 0:
            infected = set(np.random.choice(n, size=self.initial_infected,
                                            replace=False).tolist())
        return [Individual(xs[i], ys[i], "I" if i in infected else "S")
                for i in range(n)]

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_probability(self, susceptible: Individual,
                                 infectious: Individual) -> float:
        """Per-contact infection probability.

        Zero unless both individuals are in the same grid cell and their distance
        d is within the transmission distance threshold; otherwise
        p = beta * exp(-d / threshold).
        """
        if self._cell_index(susceptible) != self._cell_index(infectious):
            return 0.0
        threshold = self.transmission_distance_threshold
        dist = self.calculate_distance(susceptible, infectious)
        if dist > threshold:
            return 0.0
        return float(self.beta * math.exp(-dist / threshold))

    def _cell_index(self, ind: Individual) -> tuple:
        """Grid cell (unit cells of the 50x50 grid) containing an individual."""
        max_index = int(self.grid_size) - 1
        col = min(max(int(math.floor(ind.x)), 0), max_index)
        row = min(max(int(math.floor(ind.y)), 0), max_index)
        return (col, row)

    def transmission_step(self) -> int:
        """Infect susceptibles from infectious neighbours; returns number of new exposures.

        Isolated individuals neither transmit nor receive infection. The probability
        of infection from several sources is 1 - prod(1 - p_k). No movement or other
        state change happens here.
        """
        sources = defaultdict(list)
        for ind in self.individuals:
            if ind.state == "I" and not ind.is_isolated:
                sources[self._cell_index(ind)].append(ind)
        if not sources:
            return 0

        newly_exposed = []
        for ind in self.individuals:
            if ind.state != "S" or ind.is_isolated:
                continue
            escape = 1.0
            for src in sources.get(self._cell_index(ind), ()):
                escape *= (1.0 - self.transmission_probability(ind, src))
            if escape < 1.0 and np.random.random() < 1.0 - escape:
                newly_exposed.append(ind)

        for ind in newly_exposed:
            ind.state = "E"
        return len(newly_exposed)

    def run_simulation(self, snapshot_interval: int = 0) -> dict:
        """Run the simulation for `days` steps.

        Returns arrays 'time', 'S', 'E', 'I', 'R', 'isolated' (one value per day,
        day 0 included) and 'snapshots' (list of position/state snapshots taken
        every `snapshot_interval` days; empty when snapshot_interval is 0).
        """
        v1 = self.v1 if self.enable_isolation else 0.0
        v2 = self.v2 if self.enable_isolation else 0.0
        history = {key: [] for key in ("time", "S", "E", "I", "R", "isolated")}
        snapshots = []

        def record(day: int) -> None:
            counts = {state: 0 for state in VALID_STATES}
            isolated = 0
            for ind in self.individuals:
                counts[ind.state] += 1
                isolated += int(ind.is_isolated)
            history["time"].append(day)
            for state in VALID_STATES:
                history[state].append(counts[state])
            history["isolated"].append(isolated)
            if snapshot_interval > 0 and day % snapshot_interval == 0:
                snapshots.append({
                    "day": day,
                    "x": np.array([i.x for i in self.individuals]),
                    "y": np.array([i.y for i in self.individuals]),
                    "state": [i.state for i in self.individuals],
                    "isolated": np.array([i.is_isolated for i in self.individuals],
                                         dtype=bool),
                })

        record(0)
        for day in range(1, int(self.days) + 1):
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(self.sigma_rate, self.gamma, v1, v2,
                                 self.isolation_duration, self.dt)
            record(day)

        self.results = {key: np.asarray(val) for key, val in history.items()}
        self.results["snapshots"] = snapshots
        return self.results
