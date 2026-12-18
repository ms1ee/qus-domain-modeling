"""Spatial SEIR-type model on a 2D grid with Brownian motion and isolation.

Individuals perform independent Brownian motion on a square grid with reflecting
boundaries. Infection happens with a distance-dependent probability from infectious
neighbours. Exposed and infectious individuals may be isolated for a fixed duration;
isolated individuals neither move nor transmit or receive infection.
"""
from __future__ import annotations

import logging
import math

import numpy as np

from validation import (
    merge_config,
    require_days,
    require_dt,
    require_nonnegative,
    require_positive,
)

logger = logging.getLogger(__name__)

STATES = ("S", "E", "I", "R")
CHUNK_SIZE = 512  # rows processed at once in the vectorised transmission step

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,                 # Brownian motion step standard deviation per day
    "beta": 0.04,                 # transmission probability scale
    "sigma_rate": 0.2,            # E -> I rate (per day)
    "gamma": 0.1,                 # I -> R rate (per day)
    "v1": 1.0 / 5.0,              # isolation rate of exposed individuals (per day)
    "v2": 1.0 / 3.0,              # isolation rate of infectious individuals (per day)
    "isolation_duration": 14,     # days
    "days": 100,
    "dt": 1.0,
    "initial_infected": 10,
    "transmission_distance": 4.0,  # grid units
    "seed": None,
}


def _probability(rate, dt):
    """Probability of an event with constant rate during time dt."""
    return 1.0 - math.exp(-rate * dt)


def _reflect(coord, size):
    """Reflect a coordinate back into [0, size] (reflecting boundary)."""
    period = 2.0 * size
    value = math.fmod(coord, period)
    if value < 0:
        value += period
    if value > size:
        value = period - value
    return value


class Individual:
    """A single agent with position, disease state and isolation status."""

    def __init__(self, x, y, state):
        if state not in STATES:
            raise ValueError(f"invalid state {state!r}; must be one of {STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """One Brownian motion step (one day). Isolated individuals stay put."""
        if self.is_isolated or sigma == 0:
            return
        self.x = _reflect(self.x + np.random.normal(0.0, sigma), grid_size)
        self.y = _reflect(self.y + np.random.normal(0.0, sigma), grid_size)

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression and isolation management.

        Order:
          1. An isolated individual's isolation clock advances by dt; when it reaches
             the isolation duration the individual is released.
          2. Disease progression: E -> I with rate sigma_rate, I -> R with rate gamma.
          3. An exposed or infectious individual that is not isolated is isolated with
             rate v1 (exposed) or v2 (infectious). A newly isolated individual has
             already spent one step (dt) in isolation.
        """
        if dt <= 0:
            raise ValueError("dt must be positive")

        released = False
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0
                released = True

        if self.state == "E":
            if np.random.random() < _probability(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if np.random.random() < _probability(gamma, dt):
                self.state = "R"

        if released or self.is_isolated or self.state not in ("E", "I"):
            return
        rate = v1 if self.state == "E" else v2
        if np.random.random() < _probability(rate, dt):
            self.is_isolated = True
            self.isolation_time = dt


class SpatialBrownianModel:
    """Agent-based spatial epidemic model driven by Brownian motion."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.grid_size = require_positive("grid_size", cfg["grid_size"])
        self.num_individuals = int(require_positive("num_individuals", cfg["num_individuals"]))
        self.sigma = require_nonnegative("sigma", cfg["sigma"])
        self.beta = require_nonnegative("beta", cfg["beta"])
        if self.beta > 1:
            raise ValueError("parameter 'beta' must be <= 1 (it is a probability scale)")
        self.sigma_rate = require_nonnegative("sigma_rate", cfg["sigma_rate"])
        self.gamma = require_nonnegative("gamma", cfg["gamma"])
        self.v1 = require_nonnegative("v1", cfg["v1"])
        self.v2 = require_nonnegative("v2", cfg["v2"])
        self.isolation_duration = require_nonnegative(
            "isolation_duration", cfg["isolation_duration"]
        )
        self.days = require_days(cfg["days"])
        self.dt = require_dt(cfg["dt"])
        self.initial_infected = int(require_nonnegative("initial_infected", cfg["initial_infected"]))
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.transmission_distance = require_positive(
            "transmission_distance", cfg["transmission_distance"]
        )
        self.seed = cfg.get("seed")
        self.config = cfg
        # Expose every configuration value under the same attribute name.
        for key, value in cfg.items():
            if not hasattr(self, key):
                setattr(self, key, value)

        if self.seed is not None:
            np.random.seed(int(self.seed))
        self.individuals = self._initialise_individuals()
        self.snapshots = []
        self.time = 0

    def _initialise_individuals(self):
        """Place individuals uniformly at random; pick initial infectious ones."""
        n = self.num_individuals
        xs = np.random.uniform(0.0, self.grid_size, n)
        ys = np.random.uniform(0.0, self.grid_size, n)
        infected = set()
        if self.initial_infected > 0:
            picks = np.random.choice(n, size=self.initial_infected, replace=False)
            infected = {int(i) for i in picks}
        return [
            Individual(xs[i], ys[i], "I" if i in infected else "S") for i in range(n)
        ]

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals in grid units."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step: susceptible, non-isolated individuals may become exposed.

        For a susceptible individual, the infection probability is
        1 - prod_i(1 - p_i) over non-isolated infectious neighbours i, where
        p_i = beta * exp(-(d_i / D)^2) for d_i <= D (D = transmission_distance).
        Returns the number of new exposures. No movement or other state change occurs.
        """
        infectious = [
            ind for ind in self.individuals if ind.state == "I" and not ind.is_isolated
        ]
        susceptible = [
            ind for ind in self.individuals if ind.state == "S" and not ind.is_isolated
        ]
        if not infectious or not susceptible:
            return 0

        sources = np.array([[ind.x, ind.y] for ind in infectious])
        targets = np.array([[ind.x, ind.y] for ind in susceptible])
        new_exposures = 0
        for start in range(0, len(susceptible), CHUNK_SIZE):
            block = targets[start:start + CHUNK_SIZE]
            diff = block[:, None, :] - sources[None, :, :]
            dist = np.sqrt(np.sum(diff ** 2, axis=2))
            prob = self.beta * np.exp(-(dist / self.transmission_distance) ** 2)
            prob[dist > self.transmission_distance] = 0.0
            p_infect = 1.0 - np.prod(1.0 - prob, axis=1)
            hits = np.random.random(len(block)) < p_infect
            for offset in np.nonzero(hits)[0]:
                susceptible[start + int(offset)].state = "E"
                new_exposures += 1
        return new_exposures

    def _snapshot(self):
        """Return positions, states and isolation flags of all individuals."""
        return {
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "state": np.array([ind.state for ind in self.individuals]),
            "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
        }

    @staticmethod
    def _census(snapshot):
        """Count individuals per state and the number currently isolated."""
        counts = {state: int(np.sum(snapshot["state"] == state)) for state in STATES}
        counts["isolated"] = int(np.sum(snapshot["isolated"]))
        return counts

    def run_simulation(self, record_snapshots=True):
        """Run for ``days`` days.

        Returns a dict of arrays (length days + 1): time, S, E, I, R, isolated,
        new_infections. If ``record_snapshots`` is True, per-day snapshots are
        stored in ``self.snapshots`` for animation frames.
        """
        self.snapshots = []
        history = {key: [] for key in ("time", "S", "E", "I", "R", "isolated", "new_infections")}

        def record(day, new, snap):
            counts = self._census(snap)
            history["time"].append(day)
            history["new_infections"].append(new)
            for key in ("S", "E", "I", "R", "isolated"):
                history[key].append(counts[key])

        snap = self._snapshot()
        record(0, 0, snap)
        if record_snapshots:
            self.snapshots.append(snap)

        for day in range(1, self.days + 1):
            new = self.transmission_step()
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            for ind in self.individuals:
                ind.update_state(
                    self.sigma_rate, self.gamma, self.v1, self.v2,
                    self.isolation_duration, self.dt,
                )
            snap = self._snapshot()
            record(day, new, snap)
            if record_snapshots:
                self.snapshots.append(snap)

        self.time = self.days
        return {key: np.asarray(values) for key, values in history.items()}
