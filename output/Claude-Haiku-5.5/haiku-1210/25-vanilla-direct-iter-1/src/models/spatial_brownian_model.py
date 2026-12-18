"""Spatial SEIR-type model on a 2-D grid with Brownian-motion population movement."""

import math

import numpy as np
from scipy.spatial import cKDTree

from .common import (
    is_number,
    require_in_range,
    require_non_negative,
    require_number,
    require_positive,
    validate_time,
)

STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "sigma_rate": 0.2,
    "gamma": 0.1,
    "v1": 1 / 5,
    "v2": 1 / 3,
    "isolation_duration": 14,
    "days": 100,
    "dt": 1,
    "initial_infected": 5,
    "distance_threshold": 4.0,
    "isolation_enabled": True,
    "seed": 42,
}


def _event_probability(rate, dt):
    """Probability that an exponential event with ``rate`` occurs within ``dt``."""
    return 1.0 - math.exp(-rate * dt)


def _reflect(position, grid_size):
    """Reflect a coordinate back into [0, grid_size] at the boundary."""
    if position < 0.0:
        position = -position
    if position > grid_size:
        position = 2.0 * grid_size - position
    return min(max(position, 0.0), grid_size)


class Individual:
    """One person on the grid with a disease state and isolation status."""

    def __init__(self, x, y, state):
        if state not in STATES:
            raise ValueError(f"invalid individual state {state!r}; expected one of {STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0
        self.isolation_completed = False

    def move(self, sigma, grid_size):
        """One Brownian motion step (one day); isolated individuals stay still."""
        if self.is_isolated:
            return
        step_x, step_y = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + step_x, grid_size)
        self.y = _reflect(self.y + step_y, grid_size)

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression and isolation management.

        sigma_rate: E -> I rate; gamma: I -> R rate; v1: isolation rate of exposed
        individuals; v2: isolation rate of infectious individuals.
        """
        if self.state == "E":
            if np.random.random() < _event_probability(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if np.random.random() < _event_probability(gamma, dt):
                self.state = "R"

        if self.state == "R":
            # Recovered individuals leave isolation.
            self.is_isolated = False
            return

        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_completed = True
            return

        if self.isolation_completed:
            return

        rate = v1 if self.state == "E" else (v2 if self.state == "I" else 0.0)
        if rate > 0 and np.random.random() < _event_probability(rate, dt):
            self.is_isolated = True
            self.isolation_time = 0.0


class SpatialBrownianModel:
    """Agent-based SEIR model on a grid with Brownian movement and distance-based infection."""

    def __init__(self, config=None):
        user_config = dict(config or {})
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(user_config)
        for key, value in cfg.items():
            setattr(self, key, value)
        self.validate()
        if self.seed is not None:
            np.random.seed(int(self.seed))
        self.individuals = self._create_population()
        self.history = []
        self.result = None

    def validate(self):
        """Validate configuration values and raise ValueError on anomalies."""
        self.grid_size = require_positive("grid_size", self.grid_size)
        n = self.num_individuals
        if not is_number(n) or float(n) != int(float(n)) or n <= 0:
            raise ValueError(
                f"abnormal population value num_individuals={n!r}: must be a positive integer"
            )
        self.num_individuals = int(n)
        k = self.initial_infected
        if not is_number(k) or float(k) != int(float(k)) or not 0 <= k <= self.num_individuals:
            raise ValueError(
                f"initial_infected={k!r} out of range [0, {self.num_individuals}]"
            )
        self.initial_infected = int(k)
        self.sigma = require_non_negative("sigma", self.sigma)
        self.beta = require_non_negative("beta", self.beta)
        self.sigma_rate = require_non_negative("sigma_rate", self.sigma_rate)
        self.gamma = require_non_negative("gamma", self.gamma)
        self.v1 = require_in_range("v1", self.v1, 0.0, 1.0)
        self.v2 = require_in_range("v2", self.v2, 0.0, 1.0)
        self.isolation_duration = require_positive("isolation_duration", self.isolation_duration)
        self.distance_threshold = require_positive("distance_threshold", self.distance_threshold)
        self.days, self.dt = validate_time(self.days, self.dt)
        if self.dt != 1.0:
            raise ValueError("spatial model advances one day per step: dt must equal 1")
        self.isolation_enabled = bool(self.isolation_enabled)
        require_number("sigma_rate", self.sigma_rate)

    def _create_population(self):
        """Place individuals uniformly at random and seed the initial infections."""
        n = self.num_individuals
        xs = np.random.uniform(0.0, self.grid_size, n)
        ys = np.random.uniform(0.0, self.grid_size, n)
        individuals = [Individual(float(x), float(y), "S") for x, y in zip(xs, ys)]
        if self.initial_infected > 0:
            chosen = np.random.choice(n, size=self.initial_infected, replace=False)
            for idx in chosen:
                individuals[int(idx)].state = "I"
        return individuals

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals on the grid."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step: susceptibles near non-isolated infectious individuals become E.

        Per-contact infection probability is beta * (1 - d / threshold) for d < threshold.
        A susceptible is infected with probability 1 - prod(1 - p_contact).
        """
        susceptible = [ind for ind in self.individuals if ind.state == "S"]
        infectious = [ind for ind in self.individuals if ind.state == "I" and not ind.is_isolated]
        if not susceptible or not infectious or self.beta == 0:
            return
        infectious_pos = np.array([[ind.x, ind.y] for ind in infectious])
        susceptible_pos = np.array([[ind.x, ind.y] for ind in susceptible])
        tree = cKDTree(infectious_pos)
        neighbour_lists = tree.query_ball_point(susceptible_pos, r=self.distance_threshold)
        for k, neighbours in enumerate(neighbour_lists):
            if not neighbours:
                continue
            idx = np.asarray(neighbours, dtype=int)
            dx = susceptible_pos[k, 0] - infectious_pos[idx, 0]
            dy = susceptible_pos[k, 1] - infectious_pos[idx, 1]
            dist = np.hypot(dx, dy)
            p_contact = np.clip(self.beta * (1.0 - dist / self.distance_threshold), 0.0, 1.0)
            p_infect = 1.0 - float(np.prod(1.0 - p_contact))
            if np.random.random() < p_infect:
                susceptible[k].state = "E"

    def _record(self, day, counts, isolated_counts):
        """Store state counts and a snapshot of positions for the given day."""
        states = np.array([ind.state for ind in self.individuals])
        isolated = np.array([ind.is_isolated for ind in self.individuals], dtype=bool)
        for state in STATES:
            counts[state].append(int(np.sum(states == state)))
        isolated_counts.append(int(isolated.sum()))
        self.history.append(
            {
                "day": day,
                "x": np.array([ind.x for ind in self.individuals]),
                "y": np.array([ind.y for ind in self.individuals]),
                "states": states,
                "isolated": isolated,
            }
        )

    def run_simulation(self):
        """Run the day-by-day simulation.

        Returns
        -------
        dict with "time", "S", "E", "I", "R" and "isolated" arrays (one value per day).
        """
        self.validate()
        self.history = []
        counts = {state: [] for state in STATES}
        isolated_counts = []
        self._record(0, counts, isolated_counts)
        v1 = self.v1 if self.isolation_enabled else 0.0
        v2 = self.v2 if self.isolation_enabled else 0.0
        for day in range(1, self.days + 1):
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(
                    self.sigma_rate, self.gamma, v1, v2, self.isolation_duration, self.dt
                )
            self._record(day, counts, isolated_counts)
        self.result = {
            "time": np.arange(self.days + 1),
            "S": np.array(counts["S"]),
            "E": np.array(counts["E"]),
            "I": np.array(counts["I"]),
            "R": np.array(counts["R"]),
            "isolated": np.array(isolated_counts),
        }
        return self.result
