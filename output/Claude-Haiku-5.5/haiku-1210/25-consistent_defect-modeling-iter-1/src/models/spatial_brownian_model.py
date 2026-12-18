"""Spatial SEIR model on a 2D grid with Brownian motion of individuals.

Transmission only happens between individuals located in the same grid cell
and the transmission probability decreases linearly with their distance; pairs
farther apart than the distance threshold never transmit.  Isolated individuals
stop moving and do not transmit.
"""

import math
import time
from dataclasses import dataclass

import numpy as np

from config import SPATIAL_DEFAULTS
from models.base_model import Model, merge_config
from models.validation import ParameterValidator

VALID_STATES = ("S", "E", "I", "R")


def _reflect(position, size):
    """Reflect a coordinate back into [0, size) at the domain boundaries."""
    position = abs(position)
    if position >= size:
        position = 2.0 * size - position
    return min(max(position, 0.0), size - 1e-9)


def _chance(rate, dt):
    """Return True with probability rate*dt (clipped to [0, 1])."""
    probability = min(1.0, max(0.0, rate * dt))
    return np.random.random() < probability


class Individual:
    """A single agent that performs Brownian motion and follows S -> E -> I -> R."""

    def __init__(self, x, y, state):
        if state not in VALID_STATES:
            raise ValueError(f"state must be one of {VALID_STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """One Brownian motion step; isolated individuals stay in place."""
        if self.is_isolated:
            return
        step_x, step_y = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + step_x, grid_size)
        self.y = _reflect(self.y + step_y, grid_size)

    def _isolate(self):
        self.is_isolated = True
        self.isolation_time = 0.0

    def _release(self):
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression and isolation.

        Args:
            sigma_rate: E -> I rate (per day).
            gamma: I -> R rate (per day).
            v1: isolation rate of exposed individuals (per day).
            v2: isolation rate of infectious individuals (per day).
            isolation_duration: days of isolation before release.
            dt: time step in days.
        """
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release()

        if self.state == "E":
            if not self.is_isolated and _chance(v1, dt):
                self._isolate()
            if _chance(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if not self.is_isolated and _chance(v2, dt):
                self._isolate()
            if _chance(gamma, dt):
                self.state = "R"
                self._release()


@dataclass
class IsolationStrategy:
    """Isolation strategy: exposed/infectious isolation rates and duration."""

    exposed_isolation_rate: float = 1.0 / 5.0
    infectious_isolation_rate: float = 1.0 / 3.0
    duration_days: int = 14

    def apply_to(self, config):
        """Return a copy of a spatial configuration with this strategy applied."""
        cfg = dict(config)
        cfg["v1"] = self.exposed_isolation_rate
        cfg["v2"] = self.infectious_isolation_rate
        cfg["isolation_duration"] = self.duration_days
        return cfg

    @classmethod
    def none(cls):
        """Strategy without any isolation."""
        return cls(0.0, 0.0, 14)


class SpatialBrownianModel(Model):
    """Agent-based SEIR model with Brownian movement on a grid."""

    def __init__(self, config=None):
        cfg = merge_config(SPATIAL_DEFAULTS, config)
        self._validate(cfg)
        super().__init__("SpatialBrownianSEIR", int(cfg["days"]), float(cfg["dt"]))
        self.grid_size = int(cfg["grid_size"])
        self.num_individuals = int(cfg["num_individuals"])
        self.sigma = float(cfg["sigma"])
        self.beta = float(cfg["beta"])
        self.sigma_rate = float(cfg["sigma_rate"])
        self.gamma = float(cfg["gamma"])
        self.v1 = float(cfg["v1"])
        self.v2 = float(cfg["v2"])
        self.isolation_duration = float(cfg["isolation_duration"])
        self.initial_infected = int(cfg["initial_infected"])
        self.transmission_distance_threshold = float(cfg["transmission_distance_threshold"])
        self.seed = cfg.get("seed")
        self.config = dict(cfg)
        if self.seed is not None:
            np.random.seed(int(self.seed))
        self.individuals = self._initialize_individuals()

    @staticmethod
    def _validate(cfg):
        v = ParameterValidator("SpatialBrownianModel")
        v.check_integer("grid_size", cfg["grid_size"], minimum=1)
        v.check_integer("num_individuals", cfg["num_individuals"], minimum=1)
        v.check_non_negative("sigma", cfg["sigma"])
        v.check_range("beta", cfg["beta"], 0.0, 1.0)
        v.check_non_negative("sigma_rate", cfg["sigma_rate"])
        v.check_non_negative("gamma", cfg["gamma"])
        v.check_non_negative("v1", cfg["v1"])
        v.check_non_negative("v2", cfg["v2"])
        v.check_non_negative("isolation_duration", cfg["isolation_duration"])
        v.check_integer("initial_infected", cfg["initial_infected"], minimum=0)
        if isinstance(cfg["num_individuals"], int) and isinstance(cfg["initial_infected"], int):
            if cfg["initial_infected"] > cfg["num_individuals"]:
                v._add("initial_infected", "out_of_range",
                       "initial_infected cannot exceed num_individuals")
        v.check_positive("transmission_distance_threshold",
                         cfg["transmission_distance_threshold"])
        v.check_time_parameters(cfg["days"], cfg["dt"])
        v.raise_if_invalid()

    def _initialize_individuals(self):
        """Place individuals uniformly at random; pick initial infectious ones."""
        n = self.num_individuals
        positions = np.random.uniform(0.0, self.grid_size, size=(n, 2))
        infected = set(np.random.choice(n, size=self.initial_infected,
                                        replace=False).tolist())
        return [
            Individual(positions[idx, 0], positions[idx, 1],
                       "I" if idx in infected else "S")
            for idx in range(n)
        ]

    @staticmethod
    def calculate_distance(ind1, ind2):
        """Euclidean distance between two individuals (grid units)."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def _cell_of(self, individual):
        """Return the (row, column) grid cell containing an individual."""
        limit = self.grid_size - 1
        return (min(int(individual.x), limit), min(int(individual.y), limit))

    def transmission_step(self):
        """One infection step: susceptibles in the same cell may become exposed.

        Transmission probability for a pair at distance d is
        beta * (1 - d / threshold) if d <= threshold, otherwise zero.
        Newly exposed individuals are updated after all contacts are checked,
        so an infection cannot chain within a single step.
        """
        cells = {}
        for individual in self.individuals:
            cells.setdefault(self._cell_of(individual), []).append(individual)

        newly_exposed = []
        threshold = self.transmission_distance_threshold
        for members in cells.values():
            sources = [m for m in members if m.state == "I" and not m.is_isolated]
            if not sources:
                continue
            for target in members:
                if target.state != "S" or target.is_isolated:
                    continue
                for source in sources:
                    distance = self.calculate_distance(target, source)
                    if distance > threshold:
                        continue
                    probability = self.beta * (1.0 - distance / threshold)
                    if np.random.random() < probability:
                        newly_exposed.append(target)
                        break
        for target in newly_exposed:
            target.state = "E"

    def move_all(self):
        """Apply one Brownian motion step to every individual."""
        for individual in self.individuals:
            individual.move(self.sigma, self.grid_size)

    def update_all(self):
        """Apply one state/isolation update to every individual."""
        for individual in self.individuals:
            individual.update_state(self.sigma_rate, self.gamma, self.v1,
                                    self.v2, self.isolation_duration,
                                    self.time_step)

    def state_counts(self):
        """Return counts of S, E, I, R and of isolated individuals."""
        counts = {"S": 0, "E": 0, "I": 0, "R": 0, "isolated": 0}
        for individual in self.individuals:
            counts[individual.state] += 1
            if individual.is_isolated:
                counts["isolated"] += 1
        return counts

    def _record(self, history, day):
        counts = self.state_counts()
        for key in ("S", "E", "I", "R", "isolated"):
            history[key][day] = counts[key]

    def run_simulation(self, snapshot_callback=None, snapshot_interval=10):
        """Run the spatial simulation from a fresh random initial state.

        Args:
            snapshot_callback: optional function(day, individuals) called on
                day 0 and every snapshot_interval days (used for animation frames).
            snapshot_interval: days between snapshots.

        Returns:
            dict with "time", "S", "E", "I", "R", "isolated" numpy arrays.
        """
        self._validate(self._current_config())
        self.individuals = self._initialize_individuals()
        days = int(self.simulation_days)
        history = {key: np.zeros(days + 1) for key in ("S", "E", "I", "R", "isolated")}
        self._record(history, 0)
        if snapshot_callback is not None:
            snapshot_callback(0, self.individuals)

        start = time.perf_counter()
        for day in range(1, days + 1):
            self.transmission_step()
            self.move_all()
            self.update_all()
            self._record(history, day)
            if snapshot_callback is not None and day % max(1, snapshot_interval) == 0:
                snapshot_callback(day, self.individuals)
        self.last_run_time = time.perf_counter() - start
        history["time"] = np.arange(days + 1, dtype=float)
        return history

    def _current_config(self):
        return {
            "grid_size": self.grid_size,
            "num_individuals": self.num_individuals,
            "sigma": self.sigma,
            "beta": self.beta,
            "sigma_rate": self.sigma_rate,
            "gamma": self.gamma,
            "v1": self.v1,
            "v2": self.v2,
            "isolation_duration": self.isolation_duration,
            "initial_infected": self.initial_infected,
            "transmission_distance_threshold": self.transmission_distance_threshold,
            "days": self.simulation_days,
            "dt": self.time_step,
        }
