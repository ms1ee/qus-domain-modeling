"""Spatial SEIR-type model with Brownian motion of individuals and isolation strategies."""

import logging
import math

import numpy as np

from models.base import merge_config
from validation import (require_non_negative, require_non_negative_int, require_positive,
                        require_positive_int, require_probability)

logger = logging.getLogger(__name__)

STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "transmission_distance": 4.0,
    "sigma_rate": 0.1,
    "gamma": 0.1,
    "v1": 1.0 / 5.0,
    "v2": 1.0 / 3.0,
    "isolation_duration": 14,
    "days": 100,
    "dt": 1.0,
    "initial_infected": 10,
    "seed": None,
}


class IsolationStrategy:
    """A named isolation policy: rates for exposed and infectious individuals and duration."""

    def __init__(self, name, exposed_isolation_rate, infectious_isolation_rate,
                 isolation_duration_days):
        self.name = str(name)
        self.exposed_isolation_rate = require_non_negative("exposed_isolation_rate",
                                                           exposed_isolation_rate)
        self.infectious_isolation_rate = require_non_negative("infectious_isolation_rate",
                                                              infectious_isolation_rate)
        self.isolation_duration_days = require_positive("isolation_duration_days",
                                                        isolation_duration_days)

    def to_config(self):
        """Return the model configuration keys corresponding to this strategy."""
        return {"v1": self.exposed_isolation_rate,
                "v2": self.infectious_isolation_rate,
                "isolation_duration": self.isolation_duration_days}


PRESET_STRATEGIES = (
    IsolationStrategy("no_isolation", 0.0, 0.0, 14),
    IsolationStrategy("standard", 1.0 / 5.0, 1.0 / 3.0, 14),
    IsolationStrategy("early_strict", 1.0, 1.0, 14),
    IsolationStrategy("late_weak", 1.0 / 10.0, 1.0 / 10.0, 14),
    IsolationStrategy("short_duration", 1.0 / 5.0, 1.0 / 3.0, 7),
)


def _event(rate, dt):
    """Return True if a Poisson event with ``rate`` per day happens in a step of ``dt``."""
    if rate <= 0:
        return False
    return np.random.random() < 1.0 - math.exp(-rate * dt)


def _reflect(coordinate, size):
    """Reflect a coordinate back into [0, size] at the grid boundaries."""
    while coordinate < 0 or coordinate > size:
        if coordinate < 0:
            coordinate = -coordinate
        if coordinate > size:
            coordinate = 2.0 * size - coordinate
    return coordinate


class Individual:
    """A person on the spatial grid with an epidemiological state and isolation status."""

    def __init__(self, x, y, state):
        if state not in STATES:
            raise ValueError(f"state must be one of {STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """One Brownian motion step (one day). Isolated individuals stay still."""
        if self.is_isolated:
            return
        dx, dy = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + dx, grid_size)
        self.y = _reflect(self.y + dy, grid_size)

    def _start_isolation(self):
        self.is_isolated = True
        self.isolation_time = 0.0

    def _end_isolation(self):
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of isolation management and state progression.

        Args:
            sigma_rate: E -> I rate per day.
            gamma: I -> R rate per day.
            v1: exposed isolation rate per day (E individuals).
            v2: infectious isolation rate per day (I individuals).
            isolation_duration: days of isolation before release.
            dt: time step in days.
        """
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._end_isolation()
        if not self.is_isolated:
            if self.state == "E" and _event(v1, dt):
                self._start_isolation()
            elif self.state == "I" and _event(v2, dt):
                self._start_isolation()
        if self.state == "E" and _event(sigma_rate, dt):
            self.state = "I"
        elif self.state == "I" and _event(gamma, dt):
            self.state = "R"
            self._end_isolation()


class SpatialBrownianModel:
    """Individuals perform Brownian motion on a square grid and transmit infection by proximity."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.grid_size = require_positive_int("grid_size", cfg["grid_size"])
        self.num_individuals = require_positive_int("num_individuals", cfg["num_individuals"])
        self.sigma = require_non_negative("sigma", cfg["sigma"])
        self.beta = require_probability("beta", cfg["beta"])
        self.transmission_distance = require_positive("transmission_distance",
                                                      cfg["transmission_distance"])
        self.sigma_rate = require_non_negative("sigma_rate", cfg["sigma_rate"])
        self.gamma = require_non_negative("gamma", cfg["gamma"])
        self.v1 = require_non_negative("v1", cfg["v1"])
        self.v2 = require_non_negative("v2", cfg["v2"])
        self.isolation_duration = require_positive("isolation_duration",
                                                   cfg["isolation_duration"])
        self.days = require_positive_int("days", cfg["days"])
        self.dt = require_positive("dt", cfg["dt"])
        self.initial_infected = require_non_negative_int("initial_infected",
                                                         cfg["initial_infected"])
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.seed = cfg.get("seed")
        if self.seed is not None:
            np.random.seed(int(self.seed))
        self.day = 0
        self.individuals = self._create_population()

    def _create_population(self):
        """Place individuals uniformly at random and infect the initial cases."""
        positions = np.random.uniform(0.0, self.grid_size, size=(self.num_individuals, 2))
        individuals = [Individual(positions[k, 0], positions[k, 1], "S")
                       for k in range(self.num_individuals)]
        for index in np.random.choice(self.num_individuals, size=self.initial_infected,
                                      replace=False):
            individuals[index].state = "I"
        return individuals

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals in grid units."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step: susceptible, non-isolated individuals near infectious,
        non-isolated individuals become exposed ("E").

        Per-contact transmission probability is beta * max(0, 1 - d / transmission_distance).
        Returns the number of new exposures.
        """
        susceptible = [ind for ind in self.individuals
                       if ind.state == "S" and not ind.is_isolated]
        infectious = [ind for ind in self.individuals
                      if ind.state == "I" and not ind.is_isolated]
        if not susceptible or not infectious:
            return 0
        s_x = np.array([ind.x for ind in susceptible])
        s_y = np.array([ind.y for ind in susceptible])
        i_x = np.array([ind.x for ind in infectious])
        i_y = np.array([ind.y for ind in infectious])
        distance = np.hypot(s_x[:, None] - i_x[None, :], s_y[:, None] - i_y[None, :])
        contact = self.beta * np.clip(1.0 - distance / self.transmission_distance, 0.0, None)
        p_infect = 1.0 - np.prod(1.0 - contact, axis=1)
        newly_exposed = np.random.random(len(susceptible)) < p_infect
        count = 0
        for ind, flag in zip(susceptible, newly_exposed):
            if flag:
                ind.state = "E"
                count += 1
        return count

    def _counts(self):
        """Return counts of each state and of isolated individuals."""
        counts = {state: 0 for state in STATES}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        counts["isolated"] = isolated
        return counts

    def snapshot(self):
        """Return a copy of positions, states and isolation flags for visualization."""
        return {
            "day": self.day,
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "state": np.array([ind.state for ind in self.individuals]),
            "is_isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
        }

    def run_simulation(self, snapshot_callback=None):
        """Run the spatial simulation.

        Args:
            snapshot_callback: optional callable(day, snapshot_dict) invoked on day 0 and
                after every simulated day.

        Returns:
            dict with arrays "time", "S", "E", "I", "R", "isolated" (days+1 entries each).
        """
        records = {key: [] for key in ("S", "E", "I", "R", "isolated")}

        def record():
            counts = self._counts()
            for key in records:
                records[key].append(counts[key])
            if snapshot_callback is not None:
                snapshot_callback(self.day, self.snapshot())

        record()
        for day in range(1, self.days + 1):
            self.transmission_step()
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            for ind in self.individuals:
                ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                 self.isolation_duration, self.dt)
            self.day = day
            record()

        result = {key: np.array(values, dtype=float) for key, values in records.items()}
        result["time"] = np.arange(self.days + 1, dtype=float)
        return result
