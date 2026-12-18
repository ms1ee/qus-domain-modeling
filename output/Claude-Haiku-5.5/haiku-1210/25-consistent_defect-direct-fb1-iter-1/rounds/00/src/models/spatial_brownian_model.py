"""Spatial SEIR model with Brownian motion on a 2-D grid.

Individuals perform independent Brownian motions on a square domain
[0, grid_size]^2 with reflecting boundaries. Infection can only occur between
a susceptible and an infectious individual that share a grid cell; the
probability is beta * max(0, 1 - d / distance_threshold) where d is the
Euclidean distance. Isolated individuals neither infect nor get infected and
do not move.
"""

import math
from collections import Counter

import numpy as np

from models.base import (is_integer_value, is_number, raise_on_errors,
                         validate_rate, validate_time)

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
    "distance_threshold": 4.0,
    "seed": None,
}

_rng = np.random.default_rng()


def set_random_seed(seed=None):
    """Reseed the module-level random generator used by all agents."""
    global _rng
    _rng = np.random.default_rng(seed)


def _event_happens(rate, dt):
    """Bernoulli trial with probability rate * dt (clipped to [0, 1])."""
    probability = min(1.0, max(0.0, rate * dt))
    return _rng.random() < probability


def _reflect(value, grid_size):
    """Reflect a coordinate back into [0, grid_size] at the boundaries."""
    span = float(grid_size)
    v = value % (2.0 * span)
    if v > span:
        v = 2.0 * span - v
    return v


class Individual:
    """A single agent with position, epidemiological state and isolation status."""

    def __init__(self, x, y, state):
        if state not in VALID_STATES:
            raise ValueError("invalid state {!r}; must be one of {}".format(
                state, VALID_STATES))
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """One Brownian motion step; isolated individuals stay still."""
        if self.is_isolated:
            return
        dx, dy = _rng.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + dx, grid_size)
        self.y = _reflect(self.y + dy, grid_size)

    def _isolate(self):
        self.is_isolated = True
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression and isolation management.

        sigma_rate: E -> I rate; gamma: I -> R rate; v1: isolation rate of
        exposed individuals; v2: isolation rate of infectious individuals;
        isolation_duration: days of isolation before release.
        """
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0
        if self.state == "E":
            if not self.is_isolated and _event_happens(v1, dt):
                self._isolate()
            if _event_happens(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if not self.is_isolated and _event_happens(v2, dt):
                self._isolate()
            if _event_happens(gamma, dt):
                self.state = "R"
                self.is_isolated = False
                self.isolation_time = 0.0


def validate_spatial_config(cfg):
    """Return a list of error messages for the spatial model configuration."""
    errors = []
    for key in ("grid_size", "num_individuals"):
        if not is_integer_value(cfg[key]) or cfg[key] < 1:
            errors.append("invalid parameter: {} must be a positive integer, "
                          "got {!r}".format(key, cfg[key]))
    if is_number(cfg["num_individuals"]) and is_integer_value(cfg["initial_infected"]):
        if not 0 <= cfg["initial_infected"] <= cfg["num_individuals"]:
            errors.append("abnormal initial condition: initial_infected must lie in "
                          "[0, num_individuals]")
    else:
        errors.append("invalid parameter: initial_infected must be an integer")
    errors += validate_rate("sigma", cfg["sigma"])
    errors += validate_rate("beta", cfg["beta"], upper=1.0)
    errors += validate_rate("sigma_rate", cfg["sigma_rate"], upper=1.0)
    errors += validate_rate("gamma", cfg["gamma"], upper=1.0)
    errors += validate_rate("v1", cfg["v1"], upper=1.0)
    errors += validate_rate("v2", cfg["v2"], upper=1.0)
    errors += validate_rate("isolation_duration", cfg["isolation_duration"])
    errors += validate_rate("distance_threshold", cfg["distance_threshold"])
    if is_number(cfg["distance_threshold"]) and cfg["distance_threshold"] == 0:
        errors.append("invalid parameter: distance_threshold must be positive")
    errors += validate_time(cfg["days"], cfg["dt"])
    return errors


class SpatialBrownianModel:
    """Agent-based spatial SEIR model driven by Brownian motion."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        raise_on_errors(validate_spatial_config(cfg))
        for key in DEFAULT_CONFIG:
            setattr(self, key, cfg[key])
        self.grid_size = int(cfg["grid_size"])
        self.num_individuals = int(cfg["num_individuals"])
        self.initial_infected = int(cfg["initial_infected"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        set_random_seed(self.seed)
        self.individuals = self._create_individuals()
        self.snapshots = []
        self.history = None

    def _create_individuals(self):
        """Place individuals uniformly at random; the first ones are infectious."""
        positions = _rng.uniform(0.0, self.grid_size, size=(self.num_individuals, 2))
        individuals = []
        for idx in range(self.num_individuals):
            state = "I" if idx < self.initial_infected else "S"
            individuals.append(Individual(positions[idx, 0], positions[idx, 1], state))
        return individuals

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals in grid units."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def _cell(self, ind):
        """Integer grid cell (column, row) containing an individual."""
        return (min(int(ind.x), self.grid_size - 1), min(int(ind.y), self.grid_size - 1))

    def transmission_step(self):
        """One infection step: susceptibles near infectious individuals become E.

        Only non-isolated S and I individuals in the same grid cell can interact.
        Returns the number of new infections. Does not move anyone or change any
        other state.
        """
        cells = {}
        for ind in self.individuals:
            if ind.is_isolated or ind.state not in ("S", "I"):
                continue
            group = cells.setdefault(self._cell(ind), {"S": [], "I": []})
            group[ind.state].append(ind)

        newly_exposed = []
        for group in cells.values():
            if not group["S"] or not group["I"]:
                continue
            for susceptible in group["S"]:
                for infectious in group["I"]:
                    distance = self.calculate_distance(susceptible, infectious)
                    if distance > self.distance_threshold:
                        continue
                    probability = self.beta * max(0.0, 1.0 - distance /
                                                  self.distance_threshold)
                    if _rng.random() < probability:
                        newly_exposed.append(susceptible)
                        break
        for ind in newly_exposed:
            ind.state = "E"
        return len(newly_exposed)

    def _move_all(self):
        for ind in self.individuals:
            ind.move(self.sigma, self.grid_size)

    def _update_all(self):
        for ind in self.individuals:
            ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                             self.isolation_duration, self.dt)

    def _record(self, step, hist):
        """Store compartment counts and a position snapshot for ``step``."""
        counts = Counter(ind.state for ind in self.individuals)
        for state in VALID_STATES:
            hist[state][step] = counts.get(state, 0)
        hist["isolated"][step] = sum(1 for ind in self.individuals if ind.is_isolated)
        self.snapshots.append({
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "state": np.array([ind.state for ind in self.individuals]),
            "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
        })

    def run_simulation(self):
        """Run the agent-based simulation.

        Each step: Brownian motion, transmission, state update. The number of
        steps is round(days / dt). Position snapshots are kept in ``snapshots``.

        Returns
        -------
        dict
            "time", "S", "E", "I", "R", "isolated" arrays (one value per step,
            including step 0).
        """
        self.individuals = self._create_individuals()
        steps = max(1, int(round(self.days / self.dt)))
        hist = {key: np.zeros(steps + 1, dtype=int) for key in VALID_STATES + ("isolated",)}
        self.snapshots = []
        self._record(0, hist)
        for step in range(1, steps + 1):
            self._move_all()
            self.transmission_step()
            self._update_all()
            self._record(step, hist)
        self.history = {
            "time": np.arange(steps + 1) * self.dt,
            "S": hist["S"], "E": hist["E"], "I": hist["I"], "R": hist["R"],
            "isolated": hist["isolated"],
        }
        return self.history
