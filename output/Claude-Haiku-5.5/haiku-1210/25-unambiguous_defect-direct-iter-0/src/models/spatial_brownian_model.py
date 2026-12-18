"""Spatial SEIR-type model with Brownian motion, transmission and isolation.

Individuals move on a square grid of ``grid_size`` x ``grid_size`` units by
independent Brownian steps (Gaussian increments with standard deviation
``sigma`` per day, reflected at the boundary). Infection of a susceptible
individual depends on the proximity of infectious neighbours:

    p_ij = beta * max(0, 1 - d_ij / transmission_distance)

and the infection probability of a susceptible individual is the complement
of the probability that no infectious neighbour transmits.

Isolation: exposed individuals are isolated at rate ``v1`` and infectious
individuals at rate ``v2``. Isolated individuals stop moving and do not
transmit; they are released after ``isolation_duration`` days.
"""

import math
import random
from collections import Counter

import numpy as np

from validation import (require_nonnegative, require_nonnegative_integer,
                        require_positive, require_positive_integer)

STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,                    # Brownian motion intensity (std per day)
    "beta": 0.04,                    # transmission rate per contact
    "transmission_distance": 4.0,    # relevant transmission distance (grid units)
    "sigma_rate": 0.2,               # E -> I rate (incubation period of 5 days)
    "gamma": 0.1,                    # I -> R recovery rate
    "v1": 1.0 / 5.0,                 # exposed isolation rate
    "v2": 1.0 / 3.0,                 # infectious isolation rate
    "isolation_duration": 14,        # days in isolation
    "days": 100,
    "dt": 1.0,
    "initial_infected": 10,
    "seed": None,
}


def _reflect(value, length):
    """Reflect a coordinate back into the interval [0, length]."""
    period = 2.0 * length
    value = value % period
    if value > length:
        value = period - value
    return float(value)


def _event_probability(rate, dt):
    """Probability that an event with the given rate occurs within ``dt``."""
    if rate <= 0 or dt <= 0:
        return 0.0
    return 1.0 - math.exp(-rate * dt)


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
        """Perform one Brownian motion step (one day). Isolated people stay put."""
        if self.is_isolated:
            return
        self.x = _reflect(self.x + random.gauss(0.0, sigma), grid_size)
        self.y = _reflect(self.y + random.gauss(0.0, sigma), grid_size)

    def _isolate(self):
        self.is_isolated = True
        self.isolation_time = 0.0

    def _release(self):
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """Advance the individual's state by one time step ``dt`` (in days).

        * E: may be isolated (rate v1) and may progress to I (rate sigma_rate).
        * I: may recover to R (rate gamma) or be isolated (rate v2).
        * Isolation time grows by ``dt`` per call; people are released after
          ``isolation_duration`` days.
        """
        if self.state == "E":
            if not self.is_isolated and random.random() < _event_probability(v1, dt):
                self._isolate()
            if random.random() < _event_probability(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if random.random() < _event_probability(gamma, dt):
                self.state = "R"
                self._release()
            elif not self.is_isolated and random.random() < _event_probability(v2, dt):
                self._isolate()

        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release()


class SpatialBrownianModel:
    """Agent-based SEIR-type model on a 2D grid with Brownian movement."""

    def __init__(self, config=None):
        self.config = dict(DEFAULT_CONFIG)
        self.config.update(config or {})
        for key, value in self.config.items():
            setattr(self, key, value)
        self._validate()
        self.rng = np.random.default_rng(self.seed)
        if self.seed is not None:
            random.seed(self.seed)
        self.individuals = []
        self.history = None
        self.snapshots = []
        self._initialize_population()

    def _validate(self):
        """Raise ``ValueError`` for invalid spatial or epidemiological parameters."""
        self.grid_size = require_positive("grid_size", self.grid_size)
        self.num_individuals = require_positive_integer("num_individuals", self.num_individuals)
        self.days = require_positive_integer("days", self.days)
        self.sigma = require_nonnegative("sigma", self.sigma)
        self.beta = require_nonnegative("beta", self.beta)
        self.transmission_distance = require_positive("transmission_distance",
                                                      self.transmission_distance)
        self.sigma_rate = require_nonnegative("sigma_rate", self.sigma_rate)
        self.gamma = require_nonnegative("gamma", self.gamma)
        self.v1 = require_nonnegative("v1", self.v1)
        self.v2 = require_nonnegative("v2", self.v2)
        self.isolation_duration = require_nonnegative("isolation_duration",
                                                      self.isolation_duration)
        self.dt = require_positive("dt", self.dt)
        self.initial_infected = require_nonnegative_integer("initial_infected",
                                                            self.initial_infected)
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")

    def _initialize_population(self):
        """Place individuals uniformly at random and seed initial infections."""
        n = self.num_individuals
        xs = self.rng.uniform(0.0, self.grid_size, n)
        ys = self.rng.uniform(0.0, self.grid_size, n)
        infected = set(self.rng.choice(n, size=self.initial_infected, replace=False).tolist())
        self.individuals = [
            Individual(xs[i], ys[i], "I" if i in infected else "S") for i in range(n)
        ]

    def calculate_distance(self, ind1, ind2):
        """Return the Euclidean distance between two individuals (grid units)."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """Run one infection step using ``self.beta``.

        Susceptible individuals are exposed ("E") with a probability that
        depends on the distances to non-isolated infectious individuals.
        No movement or other state changes happen here.

        Returns
        -------
        int
            Number of new exposures in this step.
        """
        susceptible = [ind for ind in self.individuals if ind.state == "S"]
        infectious = [ind for ind in self.individuals
                      if ind.state == "I" and not ind.is_isolated]
        if not susceptible or not infectious:
            return 0

        sx = np.array([ind.x for ind in susceptible])
        sy = np.array([ind.y for ind in susceptible])
        ix = np.array([ind.x for ind in infectious])
        iy = np.array([ind.y for ind in infectious])
        dist = np.hypot(sx[:, None] - ix[None, :], sy[:, None] - iy[None, :])
        prob_pair = self.beta * np.clip(1.0 - dist / self.transmission_distance, 0.0, None)
        prob_pair = np.clip(prob_pair, 0.0, 1.0 - 1e-12)
        log_escape = np.sum(np.log1p(-prob_pair), axis=1)
        infection_prob = -np.expm1(log_escape)

        hits = self.rng.random(len(susceptible)) < infection_prob
        for ind, hit in zip(susceptible, hits):
            if hit:
                ind.state = "E"
        return int(hits.sum())

    def _record(self, counts, day):
        """Store compartment and isolation counts for ``day``."""
        tally = Counter(ind.state for ind in self.individuals)
        for state in STATES:
            counts[state][day] = tally.get(state, 0)
        counts["isolated"][day] = sum(1 for ind in self.individuals if ind.is_isolated)

    def _snapshot(self):
        """Return the current positions and states as numpy arrays."""
        return {
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "state": np.array([ind.state for ind in self.individuals]),
            "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
        }

    def run_simulation(self):
        """Simulate the population for ``days`` days.

        Each day: Brownian movement, transmission, then state/isolation update.

        Returns
        -------
        dict
            Arrays ``"time"``, ``"S"``, ``"E"``, ``"I"``, ``"R"`` and ``"isolated"``
            (number of isolated individuals), one value per day from day 0.
            Per-day position snapshots are stored in ``self.snapshots``.
        """
        self._validate()
        self._initialize_population()
        days = int(self.days)
        counts = {key: np.zeros(days + 1, dtype=int) for key in STATES + ("isolated",)}
        self.snapshots = []
        self._record(counts, 0)
        self.snapshots.append(self._snapshot())

        for day in range(1, days + 1):
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                 self.isolation_duration, self.dt)
            self._record(counts, day)
            self.snapshots.append(self._snapshot())

        self.history = {"time": np.arange(days + 1), **counts}
        return dict(self.history)
