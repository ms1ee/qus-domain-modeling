"""Spatial SEIR-type model with Brownian motion and isolation.

Individuals live on a square grid, move with Brownian motion, transmit the
infection with a distance-dependent probability and may be isolated while
exposed or infectious.
"""

import logging
import math
from dataclasses import dataclass

import numpy as np

from models.base import (merge_config, require_days, require_positive,
                         require_time_step)

logger = logging.getLogger(__name__)

STATES = ("S", "E", "I", "R")

# Module-level random generator shared by individuals.
_rng = np.random.default_rng(42)


def set_random_seed(seed):
    """Reset the random generator used for movement and infection."""
    global _rng
    _rng = np.random.default_rng(seed)


def _event_probability(rate, dt):
    """Probability that a process with the given per-day rate fires in dt."""
    if rate <= 0:
        return 0.0
    return 1.0 - math.exp(-rate * dt)


def _reflect(position, size):
    """Reflect a coordinate back into [0, size] (reflecting boundary)."""
    period = 2.0 * size
    p = math.fmod(position, period)
    if p < 0:
        p += period
    return p if p <= size else period - p


class Individual:
    """A single agent with position, health state and isolation status."""

    def __init__(self, x, y, state):
        if state not in STATES:
            raise ValueError(f"state must be one of {STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """Perform one Brownian motion step; isolated individuals stay put."""
        if self.is_isolated or sigma <= 0:
            return
        dx, dy = _rng.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + dx, grid_size)
        self.y = _reflect(self.y + dy, grid_size)

    def _release(self):
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """Advance disease progression and isolation by one time step.

        Args:
            sigma_rate: E -> I rate (per day).
            gamma: I -> R rate (per day).
            v1: isolation rate for exposed individuals (per day).
            v2: isolation rate for infectious individuals (per day).
            isolation_duration: isolation length in days.
            dt: time step in days.
        """
        # 1. Disease progression.
        if self.state == "E" and _rng.random() < _event_probability(sigma_rate, dt):
            self.state = "I"
        elif self.state == "I" and _rng.random() < _event_probability(gamma, dt):
            self.state = "R"

        if self.state == "R":
            self._release()
            return

        # 2. Isolation management.
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release()
            return

        rate = 0.0
        if self.state == "E":
            rate = v1
        elif self.state == "I":
            rate = v2
        if rate > 0 and _rng.random() < _event_probability(rate, dt):
            self.is_isolated = True
            self.isolation_time = 0.0


@dataclass(frozen=True)
class IsolationStrategy:
    """A named isolation policy applied to the spatial model."""

    name: str
    exposed_isolation_rate: float
    infectious_isolation_rate: float
    isolation_duration_days: int

    def to_config(self):
        """Convert the strategy into model configuration keys."""
        return {
            "v1": float(self.exposed_isolation_rate),
            "v2": float(self.infectious_isolation_rate),
            "isolation_duration": float(self.isolation_duration_days),
        }


DEFAULT_STRATEGIES = (
    IsolationStrategy("no_isolation", 0.0, 0.0, 14),
    IsolationStrategy("exposed_isolation", 1.0 / 5.0, 0.0, 14),
    IsolationStrategy("infectious_isolation", 0.0, 1.0 / 3.0, 14),
    IsolationStrategy("combined_isolation", 1.0 / 5.0, 1.0 / 3.0, 14),
)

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
    "transmission_distance": 2.0,
    "frame_interval": 5,
}


def _positive_int(name, value, allow_zero=False):
    number = require_positive(name, value, allow_zero=allow_zero)
    if number != int(number):
        raise ValueError(f"{name} must be an integer, got {value!r}")
    return int(number)


class SpatialBrownianModel:
    """Agent-based spatial epidemic model driven by Brownian motion."""

    def __init__(self, config=None):
        cfg = self._validate(merge_config(DEFAULT_CONFIG, config))
        # Every configuration value becomes an attribute with the same name.
        for key, value in cfg.items():
            setattr(self, key, value)
        self.width = self.grid_size
        self.height = self.grid_size
        self.individuals = self._create_individuals()

    @staticmethod
    def _validate(cfg):
        """Validate all configuration values and return converted values."""
        out = dict(cfg)
        out["grid_size"] = _positive_int("grid_size", cfg["grid_size"])
        out["num_individuals"] = _positive_int("num_individuals",
                                               cfg["num_individuals"])
        out["sigma"] = require_positive("sigma", cfg["sigma"], allow_zero=True)
        out["beta"] = require_positive("beta", cfg["beta"], allow_zero=True)
        if out["beta"] > 1.0:
            raise ValueError("beta is a probability and must not exceed 1")
        out["sigma_rate"] = require_positive("sigma_rate", cfg["sigma_rate"],
                                             allow_zero=True)
        out["gamma"] = require_positive("gamma", cfg["gamma"], allow_zero=True)
        out["v1"] = require_positive("v1", cfg["v1"], allow_zero=True)
        out["v2"] = require_positive("v2", cfg["v2"], allow_zero=True)
        out["isolation_duration"] = require_positive("isolation_duration",
                                                     cfg["isolation_duration"],
                                                     allow_zero=True)
        out["days"] = require_days(cfg["days"])
        out["dt"] = require_time_step(cfg["dt"])
        out["initial_infected"] = _positive_int("initial_infected",
                                                cfg["initial_infected"],
                                                allow_zero=True)
        if out["initial_infected"] > out["num_individuals"]:
            logger.warning("initial_infected exceeds num_individuals; clipped")
            out["initial_infected"] = out["num_individuals"]
        out["transmission_distance"] = require_positive("transmission_distance",
                                                        cfg["transmission_distance"],
                                                        allow_zero=True)
        out["frame_interval"] = _positive_int("frame_interval",
                                              cfg["frame_interval"])
        return out

    def _create_individuals(self):
        """Place individuals uniformly at random and seed initial infections."""
        positions = _rng.uniform(0.0, self.grid_size,
                                 size=(self.num_individuals, 2))
        infected = set(int(k) for k in _rng.choice(
            self.num_individuals, size=self.initial_infected, replace=False))
        return [Individual(x, y, "I" if k in infected else "S")
                for k, (x, y) in enumerate(positions)]

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals (any objects with x, y)."""
        dx = float(ind1.x) - float(ind2.x)
        dy = float(ind1.y) - float(ind2.y)
        return math.sqrt(dx * dx + dy * dy)

    def _contact_probability(self, distances):
        """Per-step transmission probability for an array of distances.

        Exponential distance decay with the Brownian intensity sigma as the
        length scale: p = beta * dt * exp(-d / sigma). When sigma is 0 the
        contact is only possible at zero distance.
        """
        if self.sigma <= 0:
            kernel = (distances == 0).astype(float)
        else:
            kernel = np.exp(-distances / self.sigma)
        return np.clip(self.beta * self.dt * kernel, 0.0, 1.0)

    def transmission_step(self):
        """One infection step: susceptibles may become exposed.

        Each infectious, non-isolated individual contacts a susceptible with
        probability given by the distance kernel. Infection occurs if at
        least one contact succeeds. No movement or other state changes.
        """
        sources = [ind for ind in self.individuals
                   if ind.state == "I" and not ind.is_isolated]
        targets = [ind for ind in self.individuals if ind.state == "S"]
        if not sources or not targets:
            return
        src = np.array([[ind.x, ind.y] for ind in sources])
        tgt = np.array([[ind.x, ind.y] for ind in targets])
        dx = tgt[:, 0][:, None] - src[:, 0][None, :]
        dy = tgt[:, 1][:, None] - src[:, 1][None, :]
        distances = np.sqrt(dx * dx + dy * dy)
        prob = self._contact_probability(distances)
        escape = np.prod(1.0 - prob, axis=1)
        infected = _rng.random(len(targets)) < (1.0 - escape)
        for ind, flag in zip(targets, infected):
            if flag:
                ind.state = "E"

    def _record(self, day, counts, snapshots):
        """Store state counts and a snapshot of positions for ``day``."""
        states = np.array([ind.state for ind in self.individuals])
        isolated = np.array([ind.is_isolated for ind in self.individuals])
        for state in STATES:
            counts[state][day] = int(np.sum(states == state))
        counts["isolated"][day] = int(np.sum(isolated))
        snapshots.append({
            "day": day,
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "state": states,
            "isolated": isolated,
        })

    def run_simulation(self):
        """Simulate the spatial epidemic.

        Returns a dict with:
            "time", "S", "E", "I", "R", "isolated": integer arrays per day;
            "snapshots": list of per-day position/state snapshots.
        """
        substeps = max(1, int(round(1.0 / self.dt)))
        days = self.days
        counts = {key: np.zeros(days + 1, dtype=int)
                  for key in STATES + ("isolated",)}
        snapshots = []
        self._record(0, counts, snapshots)
        move_sigma = self.sigma * math.sqrt(self.dt)
        for day in range(1, days + 1):
            for _ in range(substeps):
                for ind in self.individuals:
                    ind.move(move_sigma, self.grid_size)
                self.transmission_step()
                for ind in self.individuals:
                    ind.update_state(self.sigma_rate, self.gamma, self.v1,
                                     self.v2, self.isolation_duration, self.dt)
            self._record(day, counts, snapshots)
        result = {"time": np.arange(days + 1)}
        result.update({key: value for key, value in counts.items()})
        result["snapshots"] = snapshots
        return result
