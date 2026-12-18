"""Spatial SEIR model with Brownian motion, transmission by proximity and isolation.

Individuals live on a square grid of side ``grid_size`` (grid units). Each day they
perform a Brownian motion step (isolated individuals stay put). A susceptible,
non-isolated individual is infected by each infectious, non-isolated individual within
``transmission_distance`` grid units with per-contact probability

    p(d) = beta * (1 - d / transmission_distance)   for d <= transmission_distance,
    p(d) = 0                                        otherwise,

and the total infection probability combines all contacts: 1 - prod(1 - p_k).
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from models.common import merge_config

DEFAULT_CONFIG = {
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
    "initial_infected": 5,
    "transmission_distance": 4.0,
    "seed": 42,
    "frame_interval": 5,
}

STATES = ("S", "E", "I", "R")


@dataclass(frozen=True)
class IsolationStrategy:
    """A named isolation policy: rates for exposed/infectious isolation and duration."""

    name: str
    exposed_isolation_rate: float
    infectious_isolation_rate: float
    isolation_duration_days: int

    def apply(self, config: dict) -> dict:
        """Return a copy of ``config`` with this strategy's isolation settings."""
        cfg = dict(config)
        cfg["v1"] = self.exposed_isolation_rate
        cfg["v2"] = self.infectious_isolation_rate
        cfg["isolation_duration"] = self.isolation_duration_days
        return cfg


ISOLATION_STRATEGIES = (
    IsolationStrategy("no_isolation", 0.0, 0.0, 14),
    IsolationStrategy("exposed_isolation", 1.0 / 5.0, 0.0, 14),
    IsolationStrategy("infectious_isolation", 0.0, 1.0 / 3.0, 14),
    IsolationStrategy("combined_isolation", 1.0 / 5.0, 1.0 / 3.0, 14),
)


def _reflect_into_domain(value: float, upper: float) -> float:
    """Reflect a coordinate at the domain boundaries and clip it into [0, upper]."""
    if value < 0.0:
        value = -value
    if value > upper:
        value = 2.0 * upper - value
    return min(max(value, 0.0), upper)


def _event_probability(rate: float, dt: float) -> float:
    """Probability of at least one event of a Poisson process with the given rate in dt."""
    return 1.0 - math.exp(-rate * dt)


class Individual:
    """A single person with position, health state and isolation status."""

    def __init__(self, x: float, y: float, state: str = "S"):
        if state not in STATES:
            raise ValueError(f"state must be one of {STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0  # days spent in the current isolation

    def move(self, sigma: float, grid_size: float) -> None:
        """One Brownian motion step with intensity sigma. Isolated individuals do not move."""
        if self.is_isolated or sigma <= 0:
            return
        dx, dy = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect_into_domain(self.x + dx, grid_size)
        self.y = _reflect_into_domain(self.y + dy, grid_size)

    def _isolate(self) -> None:
        self.is_isolated = True
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt) -> None:
        """One time step of disease progression and isolation.

        sigma_rate: E -> I rate; gamma: I -> R rate; v1: exposed isolation rate;
        v2: infectious isolation rate; isolation_duration: days before release.
        """
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0

        if self.state == "E":
            if np.random.random() < _event_probability(sigma_rate, dt):
                self.state = "I"
            elif not self.is_isolated and np.random.random() < _event_probability(v1, dt):
                self._isolate()
        elif self.state == "I":
            if np.random.random() < _event_probability(gamma, dt):
                self.state = "R"
                self.is_isolated = False
                self.isolation_time = 0.0
            elif not self.is_isolated and np.random.random() < _event_probability(v2, dt):
                self._isolate()


def _validate_spatial_config(cfg: dict) -> None:
    """Raise ValueError listing every invalid spatial-model parameter."""
    try:
        checks = [
            (cfg["grid_size"] > 0, "grid_size must be positive"),
            (float(cfg["num_individuals"]).is_integer() and cfg["num_individuals"] > 0,
             "num_individuals must be a positive integer"),
            (0 <= int(cfg["initial_infected"]) <= int(cfg["num_individuals"]),
             "initial_infected must lie between 0 and num_individuals"),
            (cfg["sigma"] >= 0, "sigma (Brownian intensity) must be non-negative"),
            (0 <= cfg["beta"] <= 1, "beta must lie in [0, 1]"),
            (cfg["sigma_rate"] >= 0, "sigma_rate must be non-negative"),
            (cfg["gamma"] >= 0, "gamma must be non-negative"),
            (cfg["v1"] >= 0 and cfg["v2"] >= 0, "isolation rates v1 and v2 must be non-negative"),
            (cfg["isolation_duration"] > 0, "isolation_duration must be positive"),
            (cfg["days"] >= 1 and float(cfg["days"]).is_integer(),
             "days must be a positive integer"),
            (0 < cfg["dt"] <= 1, "dt must lie in (0, 1]"),
            (cfg["transmission_distance"] > 0, "transmission_distance must be positive"),
            (int(cfg["frame_interval"]) >= 0, "frame_interval must be non-negative"),
        ]
    except (TypeError, ValueError, KeyError) as exc:
        raise ValueError(f"Invalid spatial model parameters: {exc}") from exc
    problems = [message for ok, message in checks if not ok]
    if problems:
        raise ValueError("Invalid spatial model parameters: " + "; ".join(problems))


class SpatialBrownianModel:
    """Agent-based spatial SEIR model with Brownian motion and isolation strategies."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        _validate_spatial_config(cfg)
        for key, value in cfg.items():
            setattr(self, key, value)
        self.config = cfg
        self.num_individuals = int(cfg["num_individuals"])
        self.initial_infected = int(cfg["initial_infected"])
        self.days = int(cfg["days"])
        self.frame_interval = int(cfg["frame_interval"])
        self.grid_size = float(cfg["grid_size"])
        self.transmission_distance = float(cfg["transmission_distance"])
        self.individuals = []
        self.history = {}
        self.snapshots = []
        self._reset_population()

    def _reset_population(self) -> None:
        """Re-seed the RNG and create the population (used on construction and each run)."""
        np.random.seed(int(self.seed))
        positions = np.random.uniform(0.0, self.grid_size, size=(self.num_individuals, 2))
        self.individuals = []
        for index, (x, y) in enumerate(positions):
            state = "I" if index < self.initial_infected else "S"
            self.individuals.append(Individual(x, y, state))

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals in grid units."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_probability(self, distance: float) -> float:
        """Per-contact infection probability for two individuals ``distance`` apart."""
        threshold = self.transmission_distance
        if distance > threshold:
            return 0.0
        return float(self.beta * (1.0 - distance / threshold))

    def transmission_step(self) -> int:
        """One infection step: infectious non-isolated individuals may infect susceptible
        non-isolated individuals within the distance threshold. Infected susceptibles
        become "E". Returns the number of new infections.
        """
        susceptible = [i for i in self.individuals if i.state == "S" and not i.is_isolated]
        infectious = [i for i in self.individuals if i.state == "I" and not i.is_isolated]
        if not susceptible or not infectious:
            return 0

        sx = np.array([i.x for i in susceptible])
        sy = np.array([i.y for i in susceptible])
        ix = np.array([i.x for i in infectious])
        iy = np.array([i.y for i in infectious])

        dist = np.hypot(sx[:, None] - ix[None, :], sy[:, None] - iy[None, :])
        threshold = self.transmission_distance
        kernel = np.clip(1.0 - dist / threshold, 0.0, 1.0)
        per_contact = np.where(dist <= threshold, self.beta * kernel, 0.0)
        per_contact = np.clip(per_contact, 0.0, 1.0)

        infection_probability = 1.0 - np.prod(1.0 - per_contact, axis=1)
        draws = np.random.random(len(susceptible))
        newly_infected = draws < infection_probability
        for individual, flag in zip(susceptible, newly_infected):
            if flag:
                individual.state = "E"
        return int(newly_infected.sum())

    def _counts(self) -> dict:
        counts = {state: 0 for state in STATES}
        isolated = 0
        for individual in self.individuals:
            counts[individual.state] += 1
            if individual.is_isolated:
                isolated += 1
        counts["isolated"] = isolated
        return counts

    def _snapshot(self, day: int) -> dict:
        return {
            "day": day,
            "x": np.array([i.x for i in self.individuals]),
            "y": np.array([i.y for i in self.individuals]),
            "state": np.array([i.state for i in self.individuals]),
            "isolated": np.array([i.is_isolated for i in self.individuals], dtype=bool),
        }

    def run_simulation(self) -> dict:
        """Simulate ``days`` days. Returns arrays day, S, E, I, R, isolated (one value per day
        from day 0). Snapshots every ``frame_interval`` days are stored in ``self.snapshots``.
        """
        self._reset_population()
        records = {key: [] for key in ("day", "S", "E", "I", "R", "isolated")}
        self.snapshots = []

        def record(day: int) -> None:
            counts = self._counts()
            records["day"].append(day)
            for key in ("S", "E", "I", "R", "isolated"):
                records[key].append(counts[key])
            if self.frame_interval > 0 and day % self.frame_interval == 0:
                self.snapshots.append(self._snapshot(day))

        record(0)
        for day in range(1, self.days + 1):
            for individual in self.individuals:
                individual.move(self.sigma, self.grid_size)
            self.transmission_step()
            for individual in self.individuals:
                individual.update_state(
                    self.sigma_rate, self.gamma, self.v1, self.v2,
                    self.isolation_duration, self.dt,
                )
            record(day)

        self.history = {key: np.asarray(value) for key, value in records.items()}
        return self.history
