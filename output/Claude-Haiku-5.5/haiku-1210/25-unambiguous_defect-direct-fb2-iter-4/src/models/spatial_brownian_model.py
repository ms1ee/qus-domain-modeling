"""Spatial SEIR-type model with Brownian motion of individuals on a 2D grid."""

import logging
import math

import numpy as np
from scipy.spatial import cKDTree

from models.base import (
    require_int,
    require_non_negative,
    require_positive,
    to_float,
    validate_time_settings,
)

logger = logging.getLogger(__name__)

VALID_STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "sigma_rate": 0.1,
    "gamma": 0.1,
    "v1": 1.0 / 5.0,
    "v2": 1.0 / 3.0,
    "isolation_duration": 14,
    "days": 100,
    "dt": 1.0,
    "initial_infected": 5,
    "transmission_distance": 4.0,
    "seed": None,
}


def _probability(rate, dt):
    """Probability of an event with exponential rate ``rate`` within time ``dt``."""
    return 1.0 - math.exp(-max(rate, 0.0) * dt)


def _reflect(position, size):
    """Reflect a coordinate back into [0, size] (reflecting boundaries)."""
    period = 2.0 * size
    p = position % period
    return period - p if p > size else p


class Individual:
    """A person moving on the grid with an epidemiological state."""

    def __init__(self, x, y, state="S"):
        if state not in VALID_STATES:
            raise ValueError(f"state must be one of {VALID_STATES}, got {state!r}")
        self.x = to_float("x", x)
        self.y = to_float("y", y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """Perform one Brownian motion step (one day). Isolated individuals stay put."""
        if self.is_isolated:
            return
        sigma = require_non_negative("sigma", sigma)
        dx, dy = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + dx, grid_size)
        self.y = _reflect(self.y + dy, grid_size)

    def _release(self):
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression and isolation management.

        E -> I occurs with rate ``sigma_rate``; I -> R with rate ``gamma``.
        Exposed individuals enter isolation with rate ``v1`` and infectious
        individuals with rate ``v2``. Isolated individuals are released after
        ``isolation_duration`` days or on recovery; ``isolation_time`` grows by
        ``dt`` per call while isolated.
        """
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration or self.state == "R":
                self._release()

        if self.state == "E":
            if np.random.random() < _probability(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if np.random.random() < _probability(gamma, dt):
                self.state = "R"

        if not self.is_isolated and self.state in ("E", "I"):
            rate = v1 if self.state == "E" else v2
            if np.random.random() < _probability(rate, dt):
                self.is_isolated = True
                self.isolation_time = 0.0


class SpatialBrownianModel:
    """Individual-based SEIR model with spatial Brownian motion and isolation."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.grid_size = require_positive("grid_size", cfg["grid_size"])
        self.num_individuals = require_int("num_individuals", cfg["num_individuals"], 1)
        self.sigma = require_non_negative("sigma", cfg["sigma"])
        self.beta = require_non_negative("beta", cfg["beta"])
        if self.beta > 1.0:
            raise ValueError("beta is a per-contact probability and must lie in [0, 1]")
        self.sigma_rate = require_non_negative("sigma_rate", cfg["sigma_rate"])
        self.gamma = require_non_negative("gamma", cfg["gamma"])
        self.v1 = require_non_negative("v1", cfg["v1"])
        self.v2 = require_non_negative("v2", cfg["v2"])
        self.isolation_duration = require_non_negative(
            "isolation_duration", cfg["isolation_duration"]
        )
        self.days, self.dt = validate_time_settings(cfg["days"], cfg["dt"])
        self.initial_infected = require_int("initial_infected", cfg["initial_infected"], 0)
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.transmission_distance = require_non_negative(
            "transmission_distance", cfg["transmission_distance"]
        )
        self.seed = cfg.get("seed")
        if self.seed is not None:
            np.random.seed(int(self.seed))
        self.individuals = self._create_population()
        self.snapshots = []

    def _create_population(self):
        """Create individuals at uniformly random positions; seed initial infections."""
        n = self.num_individuals
        xs = np.random.uniform(0.0, self.grid_size, n)
        ys = np.random.uniform(0.0, self.grid_size, n)
        infected = set(
            np.random.choice(n, self.initial_infected, replace=False).tolist()
        )
        return [
            Individual(xs[i], ys[i], "I" if i in infected else "S") for i in range(n)
        ]

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals on the grid."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step.

        Each non-isolated susceptible receives infection with probability
        ``1 - (1 - beta) ** k``, where ``k`` is the number of non-isolated
        infectious individuals within ``transmission_distance``. Infected
        susceptibles become "E". Returns the number of new infections.
        """
        susceptible = [
            ind for ind in self.individuals if ind.state == "S" and not ind.is_isolated
        ]
        infectious = [
            ind for ind in self.individuals if ind.state == "I" and not ind.is_isolated
        ]
        if not susceptible or not infectious:
            return 0
        sus_pos = np.array([[ind.x, ind.y] for ind in susceptible], dtype=float)
        inf_pos = np.array([[ind.x, ind.y] for ind in infectious], dtype=float)
        tree = cKDTree(inf_pos)
        counts = np.asarray(
            tree.query_ball_point(sus_pos, r=self.transmission_distance, return_length=True),
            dtype=float,
        )
        probabilities = 1.0 - (1.0 - self.beta) ** counts
        draws = np.random.random(len(susceptible)) < probabilities
        new_infections = 0
        for ind, infected in zip(susceptible, draws):
            if infected:
                ind.state = "E"
                new_infections += 1
        return new_infections

    def state_counts(self):
        """Return counts of S, E, I, R and isolated individuals."""
        counts = {state: 0 for state in VALID_STATES}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        counts["isolated"] = isolated
        return counts

    def _take_snapshot(self, day):
        """Store positions and states for animation frames."""
        self.snapshots.append(
            {
                "day": day,
                "x": np.array([ind.x for ind in self.individuals]),
                "y": np.array([ind.y for ind in self.individuals]),
                "state": np.array([ind.state for ind in self.individuals]),
                "isolated": np.array([ind.is_isolated for ind in self.individuals]),
            }
        )

    def run_simulation(self, snapshot_interval=None):
        """Run the spatial simulation.

        Parameters
        ----------
        snapshot_interval : int or None
            If given, store a snapshot of individual positions every this many days.

        Returns
        -------
        dict
            ``"time"``, ``"S"``, ``"E"``, ``"I"``, ``"R"``, ``"isolated"`` arrays
            with one value per day (day 0..days).
        """
        self.snapshots = []
        n_days = self.days
        records = {key: np.zeros(n_days + 1) for key in ("S", "E", "I", "R", "isolated")}

        def record(day):
            counts = self.state_counts()
            for key in records:
                records[key][day] = counts[key]
            if snapshot_interval and day % int(snapshot_interval) == 0:
                self._take_snapshot(day)

        record(0)
        for day in range(1, n_days + 1):
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(
                    self.sigma_rate, self.gamma, self.v1, self.v2,
                    self.isolation_duration, self.dt,
                )
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            record(day)

        result = {"time": np.arange(n_days + 1, dtype=float)}
        result.update(records)
        return result
