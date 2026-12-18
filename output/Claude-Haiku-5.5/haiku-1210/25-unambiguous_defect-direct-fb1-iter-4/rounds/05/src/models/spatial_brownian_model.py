"""Spatial epidemic model with Brownian motion on a 2-D grid.

Individuals perform reflected Brownian motion on a ``grid_size`` x ``grid_size``
domain. Infection occurs between susceptible and infectious individuals that
lie within ``transmission_distance`` grid units of each other; each infectious
neighbour independently transmits with probability ``beta`` per step.
Exposed individuals become infectious at rate ``sigma_rate``; infectious
individuals recover at rate ``gamma``. Exposed and infectious individuals may
be placed in isolation (rates v1 and v2); isolated individuals do not move,
neither transmit nor receive infection, and are released after
``isolation_duration`` days.
"""

import math
import random

import numpy as np
from scipy.spatial import cKDTree

from models.ode_utils import (check_nonnegative, check_positive,
                              check_time_settings)

VALID_STATES = ("S", "E", "I", "R")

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
    "initial_infected": 10,
    "transmission_distance": 4.0,
    "seed": 42,
}


def _reflect(position, size):
    """Reflect a coordinate back into the interval [0, size]."""
    period = 2.0 * size
    folded = position % period
    return folded if folded <= size else period - folded


def _event_probability(rate, dt):
    """Probability that an event with the given rate occurs within dt."""
    return 1.0 - math.exp(-max(rate, 0.0) * dt)


class Individual:
    """A single agent with position, epidemiological state and isolation status."""

    def __init__(self, x, y, state="S"):
        if state not in VALID_STATES:
            raise ValueError(f"invalid state {state!r}; expected one of {VALID_STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """Perform one Brownian motion step; isolated individuals stay still."""
        if self.is_isolated:
            return
        if sigma < 0 or grid_size <= 0:
            raise ValueError("sigma must be non-negative and grid_size positive")
        self.x = _reflect(self.x + random.gauss(0.0, sigma), grid_size)
        self.y = _reflect(self.y + random.gauss(0.0, sigma), grid_size)

    def _release(self):
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression and isolation management.

        E -> I occurs with rate ``sigma_rate``; I -> R with rate ``gamma``.
        Exposed individuals enter isolation at rate ``v1``, infectious ones at
        rate ``v2``. The isolation clock grows by ``dt`` per call while isolated.
        An individual released from isolation in this call is not re-isolated
        until the next call.
        """
        released_now = False
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release()
                released_now = True

        if self.state == "E" and random.random() < _event_probability(sigma_rate, dt):
            self.state = "I"
        elif self.state == "I" and random.random() < _event_probability(gamma, dt):
            self.state = "R"

        if self.state == "R":
            self._release()
            return

        if released_now:
            return

        if not self.is_isolated and self.state in ("E", "I"):
            rate = v1 if self.state == "E" else v2
            if random.random() < _event_probability(rate, dt):
                self.is_isolated = True
                self.isolation_time = 0.0


class SpatialBrownianModel:
    """Agent-based spatial SEIR model driven by Brownian motion."""

    def __init__(self, config=None):
        user_config = dict(config or {})
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(user_config)

        self.grid_size = check_positive("grid_size", cfg["grid_size"])
        self.num_individuals = int(check_positive("num_individuals", cfg["num_individuals"]))
        self.sigma = check_nonnegative("sigma", cfg["sigma"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        if self.beta > 1.0:
            raise ValueError("beta is a per-step probability and must not exceed 1")
        self.sigma_rate = check_nonnegative("sigma_rate", cfg["sigma_rate"])
        self.gamma = check_nonnegative("gamma", cfg["gamma"])
        self.v1 = check_nonnegative("v1", cfg["v1"])
        self.v2 = check_nonnegative("v2", cfg["v2"])
        self.isolation_duration = check_nonnegative("isolation_duration",
                                                    cfg["isolation_duration"])
        self.days, self.dt = check_time_settings(cfg["days"], cfg["dt"])
        self.initial_infected = int(check_nonnegative("initial_infected",
                                                      cfg["initial_infected"]))
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.transmission_distance = check_positive("transmission_distance",
                                                    cfg["transmission_distance"])
        self.seed = cfg.get("seed")

        # Expose every remaining configuration value under its own name.
        for key, value in cfg.items():
            if not hasattr(self, key):
                setattr(self, key, value)

        self.individuals = self._create_population()

    def _create_population(self):
        """Create individuals at uniform random positions with initial infections."""
        if self.seed is not None:
            random.seed(self.seed)
        people = [
            Individual(random.uniform(0.0, self.grid_size),
                       random.uniform(0.0, self.grid_size), "S")
            for _ in range(self.num_individuals)
        ]
        for idx in random.sample(range(self.num_individuals), self.initial_infected):
            people[idx].state = "I"
        return people

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals in grid units."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step: infected susceptibles become exposed ("E").

        Only non-isolated susceptibles and non-isolated infectious individuals
        take part. Returns the number of new exposures.
        """
        susceptible = [p for p in self.individuals
                       if p.state == "S" and not p.is_isolated]
        infectious = [p for p in self.individuals
                      if p.state == "I" and not p.is_isolated]
        if not susceptible or not infectious or self.beta == 0.0:
            return 0

        tree = cKDTree(np.array([[p.x, p.y] for p in infectious], dtype=float))
        sus_xy = np.array([[p.x, p.y] for p in susceptible], dtype=float)
        counts = np.atleast_1d(tree.query_ball_point(
            sus_xy, r=self.transmission_distance, return_length=True))
        probabilities = 1.0 - (1.0 - self.beta) ** counts

        new_exposures = 0
        for person, prob in zip(susceptible, probabilities):
            if prob > 0.0 and random.random() < prob:
                person.state = "E"
                new_exposures += 1
        return new_exposures

    def step(self):
        """Advance the system by one step: movement, infection, progression."""
        for person in self.individuals:
            person.move(self.sigma, self.grid_size)
        self.transmission_step()
        for person in self.individuals:
            person.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                self.isolation_duration, self.dt)

    def state_counts(self):
        """Return the number of individuals per state and in isolation."""
        counts = {state: 0 for state in VALID_STATES}
        isolated = 0
        for person in self.individuals:
            counts[person.state] += 1
            if person.is_isolated:
                isolated += 1
        counts["isolated"] = isolated
        return counts

    def _snapshot(self, time_value):
        """Capture positions and states for animation frames."""
        return {
            "time": time_value,
            "x": np.array([p.x for p in self.individuals], dtype=float),
            "y": np.array([p.y for p in self.individuals], dtype=float),
            "state": np.array([p.state for p in self.individuals]),
            "isolated": np.array([p.is_isolated for p in self.individuals], dtype=bool),
        }

    def run_simulation(self, record_snapshots=True):
        """Run the simulation from a freshly created population.

        Returns a dict with arrays "time", "S", "E", "I", "R", "isolated" (one
        value per step including step 0) and "snapshots" (list of frame dicts
        when ``record_snapshots`` is True).
        """
        self.individuals = self._create_population()
        n_steps = max(1, int(round(self.days / self.dt)))
        history = {key: [] for key in ("time", "S", "E", "I", "R", "isolated")}
        snapshots = []
        for k in range(n_steps + 1):
            if k > 0:
                self.step()
            counts = self.state_counts()
            time_value = k * self.dt
            history["time"].append(time_value)
            for key in ("S", "E", "I", "R", "isolated"):
                history[key].append(counts[key])
            if record_snapshots:
                snapshots.append(self._snapshot(time_value))
        result = {key: np.array(values, dtype=float) for key, values in history.items()}
        result["snapshots"] = snapshots
        return result
