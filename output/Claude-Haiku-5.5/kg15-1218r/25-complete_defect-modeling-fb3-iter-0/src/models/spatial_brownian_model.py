"""Spatial SEIR model with Brownian motion on a two-dimensional grid.

Individuals move on a square grid following independent Brownian motion
(Gaussian increments with standard deviation ``sigma`` per day, reflected at
the borders). For every susceptible individual and every infectious,
non-isolated individual, the transmission probability decays with their
Euclidean distance d:

    p = beta * exp(-d / sigma)

A susceptible individual is checked against each infectious neighbour in turn
and becomes exposed on the first successful draw. Exposed individuals become
infectious with rate ``sigma_rate``. Isolation is triggered for exposed
individuals with rate ``v1`` and for infectious individuals with rate ``v2``;
isolated individuals stop moving and do not transmit, and are released after
``isolation_duration`` days.

Random numbers come from NumPy's global random state so that
``np.random.seed`` controls reproducibility; the ``seed`` config key calls it.
"""

import math
import time
from dataclasses import dataclass

import numpy as np

from models.numerics import check_nonnegative, check_positive, check_time_settings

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
    "seed": None,
}


def set_random_seed(seed):
    """Seed NumPy's global random state used by the spatial model."""
    np.random.seed(int(seed))


def _event_probability(rate, dt):
    """Probability that a Poisson event with ``rate`` occurs within ``dt``."""
    if rate <= 0.0:
        return 0.0
    return 1.0 - math.exp(-rate * dt)


def _reflect(value, upper):
    """Reflect a coordinate back into [0, upper]."""
    if value < 0.0:
        value = -value
    if value > upper:
        value = 2.0 * upper - value
    return min(max(value, 0.0), upper)


@dataclass
class SpatialGrid:
    """Rectangular grid on which individuals move."""

    width: int
    height: int


@dataclass
class IsolationStrategy:
    """Isolation policy: exposed/infectious isolation rates and duration."""

    exposed_isolation_rate: float = 1.0 / 5.0
    infectious_isolation_rate: float = 1.0 / 3.0
    duration_days: int = 14

    def to_config(self):
        """Return the config keys understood by SpatialBrownianModel."""
        return {
            "v1": self.exposed_isolation_rate,
            "v2": self.infectious_isolation_rate,
            "isolation_duration": self.duration_days,
        }


class Individual:
    """A single person on the spatial grid."""

    def __init__(self, x, y, state):
        if state not in VALID_STATES:
            raise ValueError(f"state must be one of {VALID_STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """Perform one Brownian motion step (one day).

        Isolated individuals do not move.
        """
        if self.is_isolated:
            return
        dx, dy = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + float(dx), grid_size)
        self.y = _reflect(self.y + float(dy), grid_size)

    def _start_isolation(self):
        self.is_isolated = True
        self.isolation_time = 0.0

    def _end_isolation(self):
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of isolation bookkeeping, disease progression and isolation.

        Parameters
        ----------
        sigma_rate : float
            E -> I transition rate (per day).
        gamma : float
            I -> R recovery rate (per day).
        v1 : float
            Isolation rate for exposed individuals (per day).
        v2 : float
            Isolation rate for infectious individuals (per day).
        isolation_duration : float
            Isolation length in days.
        dt : float
            Time step in days; isolation_time grows by dt per call while
            the individual is already isolated.
        """
        # Isolation time advances for individuals isolated before this call.
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._end_isolation()

        if self.state == "E":
            if np.random.random() < _event_probability(sigma_rate, dt):
                self.state = "I"
            elif not self.is_isolated and np.random.random() < _event_probability(v1, dt):
                self._start_isolation()
        elif self.state == "I":
            if np.random.random() < _event_probability(gamma, dt):
                self.state = "R"
                self._end_isolation()
            elif not self.is_isolated and np.random.random() < _event_probability(v2, dt):
                self._start_isolation()
        elif self.state == "R" and self.is_isolated:
            self._end_isolation()


class SpatialBrownianModel:
    """Spatial SEIR simulation with Brownian movement and isolation."""

    def __init__(self, config=None):
        user_config = dict(config or {})
        cfg = {**DEFAULT_CONFIG, **user_config}
        self.grid_size = int(check_positive("grid_size", cfg["grid_size"]))
        self.num_individuals = int(check_positive("num_individuals", cfg["num_individuals"]))
        self.sigma = check_positive("sigma", cfg["sigma"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        if self.beta > 1.0:
            raise ValueError("beta is a probability scale and must be <= 1")
        self.sigma_rate = check_nonnegative("sigma_rate", cfg["sigma_rate"])
        self.gamma = check_nonnegative("gamma", cfg["gamma"])
        self.v1 = check_nonnegative("v1", cfg["v1"])
        self.v2 = check_nonnegative("v2", cfg["v2"])
        self.isolation_duration = check_nonnegative(
            "isolation_duration", cfg["isolation_duration"])
        self.days, self.dt = check_time_settings(cfg["days"], cfg["dt"])
        self.initial_infected = int(check_nonnegative(
            "initial_infected", cfg["initial_infected"]))
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.seed = cfg["seed"]
        for key, value in cfg.items():
            if not hasattr(self, key):
                setattr(self, key, value)
        if self.seed is not None:
            set_random_seed(self.seed)
        self.grid = SpatialGrid(self.grid_size, self.grid_size)
        self.individuals = self._create_individuals()
        self.last_run_seconds = 0.0

    def _create_individuals(self):
        """Place individuals uniformly at random; the first ones are infectious."""
        positions = np.random.uniform(0.0, self.grid_size, size=(self.num_individuals, 2))
        individuals = []
        for index, (x, y) in enumerate(positions):
            state = "I" if index < self.initial_infected else "S"
            individuals.append(Individual(float(x), float(y), state))
        return individuals

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_probability(self, distance):
        """Infection probability for one susceptible-infectious pair at ``distance``."""
        return self.beta * math.exp(-distance / self.sigma)

    def transmission_step(self):
        """One infection step over ``self.individuals`` using ``self.beta``.

        Each susceptible individual is tested against every infectious,
        non-isolated individual; it becomes exposed ("E") on the first
        successful draw. Returns the number of newly exposed individuals.
        No movement or other state changes happen here.
        """
        infectious = [ind for ind in self.individuals
                      if ind.state == "I" and not ind.is_isolated]
        if not infectious or self.beta == 0.0:
            return 0
        new_exposed = 0
        for individual in self.individuals:
            if individual.state != "S":
                continue
            for source in infectious:
                probability = self.transmission_probability(
                    self.calculate_distance(individual, source))
                if np.random.random() < probability:
                    individual.state = "E"
                    new_exposed += 1
                    break
        return new_exposed

    def advance_one_step(self):
        """Transmission, Brownian movement and state update for one step."""
        self.transmission_step()
        for individual in self.individuals:
            individual.move(self.sigma, self.grid_size)
        for individual in self.individuals:
            individual.update_state(self.sigma_rate, self.gamma, self.v1,
                                    self.v2, self.isolation_duration, self.dt)

    def state_counts(self):
        """Counts of S, E, I, R and isolated individuals."""
        counts = {"S": 0, "E": 0, "I": 0, "R": 0, "isolated": 0}
        for individual in self.individuals:
            counts[individual.state] += 1
            if individual.is_isolated:
                counts["isolated"] += 1
        return counts

    def run_simulation(self, frame_callback=None):
        """Run the simulation for ``days`` days (``days / dt`` steps).

        Parameters
        ----------
        frame_callback : callable, optional
            Called as ``frame_callback(step, model)`` after every recorded step,
            used to render animation frames.

        Returns
        -------
        dict
            Count arrays ``"S", "E", "I", "R", "isolated"`` and ``"time"``.
        """
        start = time.perf_counter()
        n_steps = int(round(self.days / self.dt))
        keys = ("S", "E", "I", "R", "isolated")
        history = {key: np.zeros(n_steps + 1, dtype=int) for key in keys}

        def record(step):
            counts = self.state_counts()
            for key in keys:
                history[key][step] = counts[key]
            if frame_callback is not None:
                frame_callback(step, self)

        record(0)
        for step in range(1, n_steps + 1):
            self.advance_one_step()
            record(step)
        history["time"] = np.arange(n_steps + 1) * self.dt
        self.last_run_seconds = time.perf_counter() - start
        return history
