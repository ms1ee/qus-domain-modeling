"""Spatial SEIR-type model with Brownian motion on a 2-D grid."""

import logging
import math
import random

import numpy as np
from scipy.spatial import cKDTree

from models.base import require_nonnegative, require_positive, to_float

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
    "initial_infected": 10,
    "transmission_distance": 4.0,
    "seed": 42,
    "frame_interval": 5,
}


def _probability(rate, dt):
    """Probability of at least one event at the given rate over dt."""
    return 1.0 - math.exp(-rate * dt)


def _reflect(coord, upper):
    """Reflect a coordinate back into [0, upper]."""
    if coord < 0.0:
        coord = -coord
    if coord > upper:
        coord = 2.0 * upper - coord
    return min(max(coord, 0.0), upper)


class Individual:
    """A person on the grid with an epidemiological state and isolation.

    An individual isolated once (``has_been_isolated``) is not isolated
    again after release.
    """

    def __init__(self, x, y, state="S"):
        if state not in VALID_STATES:
            raise ValueError(f"state must be one of {VALID_STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0
        self.has_been_isolated = False

    def move(self, sigma, grid_size):
        """One Brownian motion step (one day); isolated people stay put."""
        if self.is_isolated:
            return
        self.x = _reflect(self.x + random.gauss(0.0, sigma), grid_size)
        self.y = _reflect(self.y + random.gauss(0.0, sigma), grid_size)

    def _start_isolation(self):
        self.is_isolated = True
        self.isolation_time = 0.0
        self.has_been_isolated = True

    def _release(self):
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration,
                     dt):
        """One time step of isolation release, progression and isolation.

        Order: (1) advance or release current isolation, (2) E->I and I->R
        progression, (3) start isolation of E with rate v1 or of I with
        rate v2, if not already isolated before.
        """
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release()

        if self.state == "E":
            if random.random() < _probability(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if random.random() < _probability(gamma, dt):
                self.state = "R"
                if self.is_isolated:
                    self._release()

        if not self.is_isolated and not self.has_been_isolated:
            if self.state == "E":
                rate = v1
            elif self.state == "I":
                rate = v2
            else:
                return
            if random.random() < _probability(rate, dt):
                self._start_isolation()


class SpatialBrownianModel:
    """Agent-based SEIR-type spread on a grid with Brownian movement.

    Infection: each susceptible, not isolated, with k infectious non-isolated
    neighbours within ``transmission_distance`` becomes exposed with
    probability 1 - exp(-beta*k) per step.
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        if config is not None:
            cfg.update(config)
        self.config = cfg
        self.grid_size = require_positive("grid_size", cfg["grid_size"])
        n_raw = to_float("num_individuals", cfg["num_individuals"])
        if n_raw < 1 or n_raw != int(n_raw):
            raise ValueError("num_individuals must be a positive integer")
        self.num_individuals = int(n_raw)
        self.sigma = require_nonnegative("sigma", cfg["sigma"])
        self.beta = require_nonnegative("beta", cfg["beta"])
        self.sigma_rate = require_nonnegative("sigma_rate", cfg["sigma_rate"])
        self.gamma = require_nonnegative("gamma", cfg["gamma"])
        self.v1 = require_nonnegative("v1", cfg["v1"])
        self.v2 = require_nonnegative("v2", cfg["v2"])
        self.isolation_duration = require_nonnegative(
            "isolation_duration", cfg["isolation_duration"])
        days_raw = to_float("days", cfg["days"])
        if days_raw < 1 or days_raw != int(days_raw):
            raise ValueError("days must be a positive integer")
        self.days = int(days_raw)
        self.dt = require_positive("dt", cfg["dt"])
        init_raw = to_float("initial_infected", cfg["initial_infected"])
        if not 0 <= init_raw <= self.num_individuals or \
                init_raw != int(init_raw):
            raise ValueError("initial_infected must be an integer in "
                             "[0, num_individuals]")
        self.initial_infected = int(init_raw)
        self.transmission_distance = require_positive(
            "transmission_distance", cfg["transmission_distance"])
        self.seed = int(cfg["seed"])
        self.frame_interval = max(1, int(cfg.get("frame_interval", 5)))
        for key, value in cfg.items():
            if not hasattr(self, key):
                setattr(self, key, value)

        random.seed(self.seed)
        self._np_rng = np.random.default_rng(self.seed)
        self.individuals = self._create_individuals()
        self.history = []
        self.snapshots = []

    def _create_individuals(self):
        """Place individuals uniformly; pick initial infectious ones."""
        n = self.num_individuals
        xs = self._np_rng.uniform(0.0, self.grid_size, size=n)
        ys = self._np_rng.uniform(0.0, self.grid_size, size=n)
        infected = set(random.sample(range(n), self.initial_infected))
        return [Individual(xs[i], ys[i], "I" if i in infected else "S")
                for i in range(n)]

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step: infected susceptibles become exposed."""
        infectious = [ind for ind in self.individuals
                      if ind.state == "I" and not ind.is_isolated]
        susceptible = [ind for ind in self.individuals
                       if ind.state == "S" and not ind.is_isolated]
        if not infectious or not susceptible:
            return
        sources = np.array([[ind.x, ind.y] for ind in infectious])
        targets = np.array([[ind.x, ind.y] for ind in susceptible])
        tree = cKDTree(sources)
        counts = np.asarray(tree.query_ball_point(
            targets, r=self.transmission_distance, return_length=True))
        probs = 1.0 - np.exp(-self.beta * counts)
        draws = self._np_rng.random(len(susceptible))
        for ind, count, prob, draw in zip(susceptible, counts, probs, draws):
            if count > 0 and draw < prob:
                ind.state = "E"

    def state_counts(self):
        """Count individuals per epidemiological state."""
        counts = {state: 0 for state in VALID_STATES}
        for ind in self.individuals:
            counts[ind.state] += 1
        return counts

    def _record(self, day):
        counts = self.state_counts()
        counts["isolated"] = sum(1 for ind in self.individuals
                                 if ind.is_isolated)
        self.history.append(counts)
        self.snapshots.append({
            "day": day,
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "state": np.array([ind.state for ind in self.individuals]),
            "isolated": np.array([ind.is_isolated
                                  for ind in self.individuals]),
        })

    def run_simulation(self):
        """Run the daily loop: infection, state update, then movement.

        Returns arrays S, E, I, R, isolated and time (length days + 1).
        """
        self.history = []
        self.snapshots = []
        self._record(0)
        for day in range(1, self.days + 1):
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(self.sigma_rate, self.gamma, self.v1,
                                 self.v2, self.isolation_duration, self.dt)
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            self._record(day)
        result = {key: np.array([h[key] for h in self.history], dtype=float)
                  for key in ("S", "E", "I", "R", "isolated")}
        result["time"] = np.arange(self.days + 1, dtype=float)
        return result
