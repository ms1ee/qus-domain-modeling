"""Spatial SEIR model on a 2-D grid with Brownian-motion movement and isolation."""

import logging
import math
from collections import Counter
from dataclasses import dataclass

import numpy as np

from ._common import build_config, require_integer, require_number, steps_per_day

logger = logging.getLogger(__name__)

STATES = ("S", "E", "I", "R")
STATE_CODES = {"S": 0, "E": 1, "I": 2, "R": 3}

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
    "days": 120,
    "dt": 1.0,
    "initial_infected": 10,
    "transmission_distance": 4.0,
    "seed": None,
}

_rng = np.random.default_rng()


def set_random_seed(seed):
    """Re-seed the module random generator used by all individuals."""
    global _rng
    _rng = np.random.default_rng(seed)


def _reflect(value, length):
    """Reflect a coordinate back into [0, length] at the grid boundaries."""
    if length <= 0:
        return 0.0
    period = 2.0 * length
    value = math.fmod(value, period)
    if value < 0:
        value += period
    if value > length:
        value = period - value
    return value


def _event_probability(rate, dt):
    """Discrete-time probability that an event with the given rate occurs in dt.

    Uses min(1, rate * dt), so a rate of 1 per day with dt = 1 is certain.
    """
    if rate <= 0:
        return 0.0
    return min(1.0, rate * dt)


class Grid:
    """Rectangular simulation domain."""

    def __init__(self, width, height):
        self.width = require_integer("width", width, 1)
        self.height = require_integer("height", height, 1)

    def contains(self, x, y):
        """Return True when the point lies inside the grid."""
        return 0.0 <= x <= self.width and 0.0 <= y <= self.height


class Individual:
    """One person with a 2-D position, an SEIR state and isolation status."""

    def __init__(self, x, y, state):
        if state not in STATES:
            raise ValueError(f"state must be one of {STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """Perform one Brownian motion step; isolated individuals stay still."""
        if self.is_isolated:
            return
        if sigma < 0:
            raise ValueError("sigma must be non-negative")
        dx, dy = _rng.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + dx, grid_size)
        self.y = _reflect(self.y + dy, grid_size)

    def isolate(self):
        """Place the individual in isolation and reset the isolation timer."""
        self.is_isolated = True
        self.isolation_time = 0.0

    def release(self):
        """End isolation."""
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of state progression and isolation.

        * E -> I with rate sigma_rate; exposed individuals are isolated at rate v1.
        * I -> R with rate gamma; infectious individuals are isolated at rate v2.
        * Isolation lasts ``isolation_duration`` days; isolation_time grows by dt
          per call while isolated, and isolation ends when it reaches the duration.
        """
        if self.state == "E":
            if _rng.random() < _event_probability(sigma_rate, dt):
                self.state = "I"
            if (self.state == "E" and not self.is_isolated
                    and _rng.random() < _event_probability(v1, dt)):
                self.isolate()
        elif self.state == "I":
            if _rng.random() < _event_probability(gamma, dt):
                self.state = "R"
                self.release()
            elif (not self.is_isolated
                  and _rng.random() < _event_probability(v2, dt)):
                self.isolate()

        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.release()


@dataclass
class IsolationStrategy:
    """An isolation policy: rates for exposed and infectious individuals and duration."""

    name: str
    exposed_isolation_rate: float = 1.0 / 5.0
    infectious_isolation_rate: float = 1.0 / 3.0
    isolation_duration_days: int = 14

    def validate(self):
        """Check the strategy parameters and convert them to numbers."""
        self.exposed_isolation_rate = require_number(
            "exposed_isolation_rate", self.exposed_isolation_rate, 0)
        self.infectious_isolation_rate = require_number(
            "infectious_isolation_rate", self.infectious_isolation_rate, 0)
        self.isolation_duration_days = require_number(
            "isolation_duration_days", self.isolation_duration_days, 0)

    def apply_to(self, config):
        """Return a copy of a spatial-model configuration using this strategy."""
        self.validate()
        cfg = dict(config)
        cfg["v1"] = self.exposed_isolation_rate
        cfg["v2"] = self.infectious_isolation_rate
        cfg["isolation_duration"] = self.isolation_duration_days
        return cfg


class SpatialBrownianModel:
    """Agent-based spatial SEIR model with Brownian motion and isolation.

    Each day (or sub-step when dt < 1): individuals move, susceptibles near
    infectious (non-isolated) individuals may become exposed, and states and
    isolation are updated.
    """

    def __init__(self, config=None):
        cfg = build_config(DEFAULT_CONFIG, config)
        for key, value in cfg.items():
            setattr(self, key, value)
        self._validate()
        if self.seed is not None:
            set_random_seed(self.seed)
        self.grid = Grid(self.grid_size, self.grid_size)
        self.individuals = self._initialize_individuals()
        self.results = None

    def _validate(self):
        """Check parameters and convert them to numeric types."""
        self.grid_size = require_integer("grid_size", self.grid_size, 1)
        self.num_individuals = require_integer("num_individuals", self.num_individuals, 1)
        self.initial_infected = require_integer("initial_infected", self.initial_infected, 0)
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.sigma = require_number("sigma", self.sigma, 0)
        self.beta = require_number("beta", self.beta, 0)
        self.sigma_rate = require_number("sigma_rate", self.sigma_rate, 0)
        self.gamma = require_number("gamma", self.gamma, 0)
        self.v1 = require_number("v1", self.v1, 0)
        self.v2 = require_number("v2", self.v2, 0)
        self.isolation_duration = require_number("isolation_duration", self.isolation_duration, 0)
        self.days = require_integer("days", self.days, 1)
        steps_per_day(self.dt)
        self.dt = require_number("dt", self.dt, 0, strict=True)
        self.transmission_distance = require_number(
            "transmission_distance", self.transmission_distance, 0)
        if self.seed is not None:
            self.seed = require_integer("seed", self.seed)

    def _initialize_individuals(self):
        """Place individuals uniformly at random; mark initial infections."""
        n = self.num_individuals
        positions = _rng.uniform(0.0, self.grid_size, size=(n, 2))
        infected = set(_rng.choice(n, size=self.initial_infected, replace=False).tolist())
        return [
            Individual(positions[i, 0], positions[i, 1], "I" if i in infected else "S")
            for i in range(n)
        ]

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self, step_length=1.0):
        """Infect susceptibles near infectious individuals.

        Each susceptible has infection probability 1 - exp(-beta * step_length * k),
        where k is the number of non-isolated infectious individuals within
        ``transmission_distance``. Newly infected individuals become "E".
        Returns the number of new infections.
        """
        infectious = [ind for ind in self.individuals
                      if ind.state == "I" and not ind.is_isolated]
        susceptible = [ind for ind in self.individuals if ind.state == "S"]
        if not infectious or not susceptible or self.beta == 0:
            return 0

        inf_xy = np.array([[ind.x, ind.y] for ind in infectious])
        sus_xy = np.array([[ind.x, ind.y] for ind in susceptible])
        radius2 = self.transmission_distance ** 2
        counts = np.zeros(len(susceptible), dtype=float)
        chunk = 500
        for start in range(0, len(susceptible), chunk):
            block = sus_xy[start:start + chunk]
            diff = block[:, None, :] - inf_xy[None, :, :]
            d2 = np.einsum("ijk,ijk->ij", diff, diff)
            counts[start:start + chunk] = np.count_nonzero(d2 <= radius2, axis=1)

        probabilities = 1.0 - np.exp(-self.beta * step_length * counts)
        draws = _rng.random(len(susceptible)) < probabilities
        new_cases = 0
        for ind, hit in zip(susceptible, draws):
            if hit:
                ind.state = "E"
                new_cases += 1
        return new_cases

    def snapshot(self):
        """Array of shape (N, 4): x, y, state code (S=0,E=1,I=2,R=3), isolated flag."""
        return np.array([[ind.x, ind.y, STATE_CODES[ind.state], float(ind.is_isolated)]
                         for ind in self.individuals])

    def run_simulation(self, record_frames=False):
        """Run the simulation.

        Returns a dict with arrays "time", "S", "E", "I", "R", "isolated"
        (one value per day, including day 0). If ``record_frames`` is True the
        dict also contains "frames": a list with one snapshot per day.
        """
        self._validate()
        days = self.days
        spd = steps_per_day(self.dt)
        h = 1.0 / spd
        series = {state: np.zeros(days + 1) for state in STATES}
        isolated = np.zeros(days + 1)
        frames = []

        def record(day):
            counts = Counter(ind.state for ind in self.individuals)
            for state in STATES:
                series[state][day] = counts.get(state, 0)
            isolated[day] = sum(1 for ind in self.individuals if ind.is_isolated)
            if record_frames:
                frames.append(self.snapshot())

        record(0)
        for day in range(1, days + 1):
            for _ in range(spd):
                sigma_step = self.sigma * math.sqrt(h)
                for ind in self.individuals:
                    ind.move(sigma_step, self.grid_size)
                self.transmission_step(step_length=h)
                for ind in self.individuals:
                    ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                     self.isolation_duration, h)
            record(day)

        result = {
            "time": np.arange(days + 1),
            "S": series["S"],
            "E": series["E"],
            "I": series["I"],
            "R": series["R"],
            "isolated": isolated,
        }
        if record_frames:
            result["frames"] = frames
        self.results = result
        logger.info("spatial simulation finished: peak infected %.0f",
                    float(np.max(series["I"])))
        return result
