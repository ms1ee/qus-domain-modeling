"""Spatial SEIR model with Brownian-motion movement and isolation (PRD 2.4).

Individuals live on a 2D grid of size grid_size x grid_size. Each day they move by
independent Brownian increments N(0, sigma^2) in x and y (reflected at the borders).
Infection is spatial: a susceptible individual is infected by each infectious,
non-isolated individual with probability beta * exp(-d^2 / (2 sigma^2)), where d is
the distance between them. Isolated individuals neither move nor take part in
transmission.
"""

import logging
import math

import numpy as np

from models.base import require_non_negative, require_positive, require_positive_int

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,               # Brownian motion intensity (std of daily displacement)
    "beta": 0.04,               # maximum transmission probability per contact
    "sigma_rate": 0.1,          # E -> I rate per day
    "gamma": 0.1,               # I -> R rate per day
    "v1": 1.0 / 5.0,            # exposed isolation rate per day
    "v2": 1.0 / 3.0,            # infectious isolation rate per day
    "isolation_duration": 14,   # days an individual stays isolated
    "days": 100,
    "dt": 1.0,                  # the model advances one day per step, so dt must be 1
    "initial_infected": 5,
    "seed": 42,
}

VALID_STATES = ("S", "E", "I", "R")


def _reflect(coordinate, grid_size):
    """Reflect a coordinate back into the interval [0, grid_size]."""
    period = 2.0 * grid_size
    value = math.fmod(coordinate, period)
    if value < 0.0:
        value += period
    if value > grid_size:
        value = period - value
    return value


def _event_occurs(rate, dt):
    """Return True if an event with the given per-day rate happens during a step of length dt."""
    if rate <= 0.0:
        return False
    probability = 1.0 - math.exp(-rate * dt)
    return np.random.random() < probability


class Individual:
    """One person on the spatial grid."""

    def __init__(self, x, y, state):
        if state not in VALID_STATES:
            raise ValueError(f"state must be one of {VALID_STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """One Brownian motion step (one day). Isolated individuals do not move."""
        if self.is_isolated:
            return
        self.x = _reflect(self.x + np.random.normal(0.0, sigma), grid_size)
        self.y = _reflect(self.y + np.random.normal(0.0, sigma), grid_size)

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression and isolation.

        E -> I at rate sigma_rate, I -> R at rate gamma, exposed individuals are isolated
        at rate v1 and infectious individuals at rate v2. An isolated individual is
        released after isolation_duration days or when recovered. isolation_time grows
        by dt per call while the individual is isolated.
        """
        if self.state == "E":
            if _event_occurs(sigma_rate, dt):
                self.state = "I"
            elif not self.is_isolated and _event_occurs(v1, dt):
                self._start_isolation()
        elif self.state == "I":
            if _event_occurs(gamma, dt):
                self.state = "R"
            elif not self.is_isolated and _event_occurs(v2, dt):
                self._start_isolation()

        if self.is_isolated:
            if self.state == "R":
                self._end_isolation()
            else:
                self.isolation_time += dt
                if self.isolation_time >= isolation_duration:
                    self._end_isolation()

    def _start_isolation(self):
        self.is_isolated = True
        self.isolation_time = 0.0

    def _end_isolation(self):
        self.is_isolated = False
        self.isolation_time = 0.0


class SpatialBrownianModel:
    """Agent-based spatial SEIR model with Brownian motion and isolation strategies."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
        self.model_name = "SpatialBrownianSEIR"
        self.grid_size = require_positive_int("grid_size", cfg["grid_size"])
        self.num_individuals = require_positive_int("num_individuals", cfg["num_individuals"])
        self.sigma = require_positive("sigma", cfg["sigma"])
        self.beta = require_non_negative("beta", cfg["beta"])
        if self.beta > 1.0:
            raise ValueError("beta must be a probability in [0, 1]")
        self.sigma_rate = require_non_negative("sigma_rate", cfg["sigma_rate"])
        self.gamma = require_non_negative("gamma", cfg["gamma"])
        self.v1 = require_non_negative("v1", cfg["v1"])
        self.v2 = require_non_negative("v2", cfg["v2"])
        self.isolation_duration = require_positive("isolation_duration",
                                                   cfg["isolation_duration"])
        self.days = require_positive_int("days", cfg["days"])
        self.dt = require_positive("dt", cfg["dt"])
        if abs(self.dt - 1.0) > 1e-12:
            raise ValueError("dt must be 1.0: the spatial model advances one day per step")
        initial = int(cfg["initial_infected"])
        if initial < 0 or initial > self.num_individuals:
            raise ValueError("initial_infected must be between 0 and num_individuals")
        self.initial_infected = initial
        self.seed = int(cfg["seed"])
        np.random.seed(self.seed)
        self.individuals = self._create_population()

    def _create_population(self):
        """Place individuals uniformly on the grid and infect a random subset."""
        n = self.num_individuals
        xs = np.random.uniform(0.0, self.grid_size, n)
        ys = np.random.uniform(0.0, self.grid_size, n)
        infected = set(np.random.choice(n, size=self.initial_infected,
                                        replace=False).tolist())
        return [Individual(xs[i], ys[i], "I" if i in infected else "S") for i in range(n)]

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals on the grid."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step: infected susceptibles become exposed ("E").

        Each susceptible non-isolated individual is infected by the infectious,
        non-isolated individuals with probability 1 - prod(1 - beta*k_ij), where
        k_ij = exp(-d_ij^2 / (2 sigma^2)). Returns the number of new exposures.
        """
        susceptible = [ind for ind in self.individuals
                       if ind.state == "S" and not ind.is_isolated]
        infectious = [ind for ind in self.individuals
                      if ind.state == "I" and not ind.is_isolated]
        if not susceptible or not infectious or self.beta == 0.0:
            return 0
        sx = np.array([ind.x for ind in susceptible])
        sy = np.array([ind.y for ind in susceptible])
        ix = np.array([ind.x for ind in infectious])
        iy = np.array([ind.y for ind in infectious])
        dx = sx[:, None] - ix[None, :]
        dy = sy[:, None] - iy[None, :]
        kernel = np.exp(-(dx * dx + dy * dy) / (2.0 * self.sigma ** 2))
        escape = np.prod(1.0 - self.beta * kernel, axis=1)
        infection_probability = 1.0 - escape
        draws = np.random.random(len(susceptible)) < infection_probability
        new_exposures = 0
        for individual, infected in zip(susceptible, draws):
            if infected:
                individual.state = "E"
                new_exposures += 1
        return new_exposures

    def _record(self, day, history, snapshots):
        """Store daily counts and a snapshot of positions and states."""
        states = np.array([ind.state for ind in self.individuals])
        isolated = np.array([ind.is_isolated for ind in self.individuals], dtype=bool)
        history["time"].append(day)
        for state in VALID_STATES:
            history[state].append(int(np.sum(states == state)))
        history["isolated"].append(int(np.sum(isolated)))
        snapshots.append({
            "day": day,
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "state": states,
            "isolated": isolated,
        })

    def run_simulation(self):
        """Run the simulation for ``days`` days.

        Returns a dict with "time", "S", "E", "I", "R", "isolated" (daily counts as
        arrays) and "snapshots" (list of per-day position and state arrays for animation).
        """
        history = {"time": [], "S": [], "E": [], "I": [], "R": [], "isolated": []}
        snapshots = []
        self._record(0, history, snapshots)
        for day in range(1, self.days + 1):
            self.transmission_step()
            for individual in self.individuals:
                individual.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                        self.isolation_duration, self.dt)
            for individual in self.individuals:
                individual.move(self.sigma, self.grid_size)
            self._record(day, history, snapshots)
        result = {key: np.array(values) for key, values in history.items()}
        result["snapshots"] = snapshots
        return result
