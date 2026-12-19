"""Spatial SEIR model on a 2-D grid with Brownian-motion movement.

Individuals perform Brownian motion inside a square grid. Infection spreads
between susceptible and infectious individuals that are close enough, with a
probability that decays linearly with distance. Exposed and infectious
individuals may be isolated, which stops their movement and (for infectious
individuals) their ability to transmit.
"""

import logging
import math

import numpy as np

from models.common import (require_nonnegative, require_positive,
                           steps_per_day, validate_time_settings)

logger = logging.getLogger(__name__)

STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "sigma_rate": 0.2,          # E -> I rate (per day)
    "gamma": 0.1,               # I -> R rate (per day)
    "v1": 1.0 / 5.0,            # exposed isolation rate
    "v2": 1.0 / 3.0,            # infectious isolation rate
    "isolation_duration": 14,   # days
    "days": 100,
    "dt": 1.0,
    "initial_infected": 5,
    "transmission_distance": 4.0,
    "isolation_enabled": True,
    "seed": None,
}

_RNG = np.random.default_rng()


def set_random_seed(seed):
    """Reseed the module random generator used by all spatial objects."""
    global _RNG
    _RNG = np.random.default_rng(seed)


def _event_happens(rate, dt):
    """Return True if a Poisson event with ``rate`` occurs within ``dt``."""
    if rate <= 0:
        return False
    probability = 1.0 - math.exp(-rate * dt)
    return _RNG.random() < probability


def _reflect(coord, size):
    """Reflect a coordinate back into [0, size] at the grid boundary."""
    while coord < 0 or coord > size:
        if coord < 0:
            coord = -coord
        if coord > size:
            coord = 2.0 * size - coord
    return coord


class Individual:
    """A single person located on the grid."""

    def __init__(self, x, y, state):
        if state not in STATES:
            raise ValueError(f"state must be one of {STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """One Brownian motion step; isolated individuals stay put."""
        if self.is_isolated:
            return
        dx, dy = _RNG.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + dx, grid_size)
        self.y = _reflect(self.y + dy, grid_size)

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression and isolation management."""
        if dt <= 0:
            raise ValueError(f"dt must be positive, got {dt}")
        # Advance the isolation clock and release finished isolations.
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0
        # Disease progression.
        if self.state == "E":
            if _event_happens(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if _event_happens(gamma, dt):
                self.state = "R"
        # Recovered individuals leave isolation.
        if self.state == "R" and self.is_isolated:
            self.is_isolated = False
            self.isolation_time = 0.0
        # New isolation decisions for exposed / infectious individuals.
        if not self.is_isolated:
            if self.state == "E" and _event_happens(v1, dt):
                self.is_isolated = True
                self.isolation_time = 0.0
            elif self.state == "I" and _event_happens(v2, dt):
                self.is_isolated = True
                self.isolation_time = 0.0


class SpatialBrownianModel:
    """Agent-based spatial SEIR model driven by Brownian motion."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
        self.config = cfg
        self.grid_size = require_positive("grid_size", cfg["grid_size"])
        self.num_individuals = int(
            require_positive("num_individuals", cfg["num_individuals"]))
        self.sigma = require_nonnegative("sigma", cfg["sigma"])
        self.beta = require_nonnegative("beta", cfg["beta"])
        if self.beta > 1:
            raise ValueError(f"beta must be <= 1, got {self.beta}")
        self.sigma_rate = require_nonnegative("sigma_rate", cfg["sigma_rate"])
        self.gamma = require_nonnegative("gamma", cfg["gamma"])
        self.v1 = require_nonnegative("v1", cfg["v1"])
        self.v2 = require_nonnegative("v2", cfg["v2"])
        self.isolation_duration = require_nonnegative(
            "isolation_duration", cfg["isolation_duration"])
        self.transmission_distance = require_positive(
            "transmission_distance", cfg["transmission_distance"])
        self.initial_infected = int(
            require_nonnegative("initial_infected", cfg["initial_infected"]))
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.days, self.dt = validate_time_settings(cfg["days"], cfg["dt"])
        self.isolation_enabled = bool(cfg.get("isolation_enabled", True))
        if cfg.get("seed") is not None:
            set_random_seed(int(cfg["seed"]))
        self.individuals = self._create_population()
        self.history = {}

    def _create_population(self):
        """Place individuals uniformly at random and seed the infection."""
        n = self.num_individuals
        xs = _RNG.uniform(0.0, self.grid_size, n)
        ys = _RNG.uniform(0.0, self.grid_size, n)
        individuals = [Individual(xs[k], ys[k], "S") for k in range(n)]
        if self.initial_infected:
            chosen = _RNG.choice(n, size=self.initial_infected, replace=False)
            for idx in chosen:
                individuals[int(idx)].state = "I"
        return individuals

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals (grid units)."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step: susceptibles near infectious people may become E.

        Each infectious (non-isolated) individual exerts a contact probability
        beta*dt*(1 - d/transmission_distance) on susceptibles within
        ``transmission_distance``. Returns the number of new exposures.
        """
        susceptible = [i for i in self.individuals if i.state == "S"]
        infectious = [i for i in self.individuals
                      if i.state == "I" and not i.is_isolated]
        if not susceptible or not infectious:
            return 0
        sx = np.array([i.x for i in susceptible])
        sy = np.array([i.y for i in susceptible])
        ix = np.array([i.x for i in infectious])
        iy = np.array([i.y for i in infectious])
        dist = np.hypot(sx[:, None] - ix[None, :], sy[:, None] - iy[None, :])
        proximity = np.clip(1.0 - dist / self.transmission_distance, 0.0, None)
        contact = np.clip(self.beta * self.dt * proximity, 0.0, 1.0)
        infect_prob = 1.0 - np.prod(1.0 - contact, axis=1)
        hits = _RNG.random(len(susceptible)) < infect_prob
        count = 0
        for individual, hit in zip(susceptible, hits):
            if hit:
                individual.state = "E"
                count += 1
        return count

    def _record(self, records):
        """Append current state counts to the records dictionary."""
        counts = {state: 0 for state in STATES}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        for state in STATES:
            records[state].append(counts[state])
        records["isolated"].append(isolated)

    def run_simulation(self, on_step=None):
        """Run the simulation for ``days`` days.

        ``on_step(day, model)`` is called after each recorded day (day 0
        included), which allows callers to render animation frames.
        Returns arrays "time", "S", "E", "I", "R" and "isolated".
        """
        n_sub = steps_per_day(self.dt)
        sigma_step = self.sigma * math.sqrt(self.dt)
        v1 = self.v1 if self.isolation_enabled else 0.0
        v2 = self.v2 if self.isolation_enabled else 0.0
        records = {key: [] for key in STATES + ("isolated",)}
        self._record(records)
        if on_step is not None:
            on_step(0, self)
        for day in range(1, self.days + 1):
            for _ in range(n_sub):
                self.transmission_step()
                for ind in self.individuals:
                    ind.update_state(self.sigma_rate, self.gamma, v1, v2,
                                     self.isolation_duration, self.dt)
                    ind.move(sigma_step, self.grid_size)
            self._record(records)
            if on_step is not None:
                on_step(day, self)
        result = {"time": np.arange(self.days + 1, dtype=float)}
        for key, values in records.items():
            result[key] = np.array(values, dtype=float)
        self.history = result
        return result
