"""Spatial SEIR model on a 2-D grid with Brownian motion and isolation.

Individuals perform Brownian motion on a square domain of side ``grid_size``.
Infection spreads between nearby susceptible and infectious individuals with a
probability that decays linearly with distance up to ``transmission_distance``.
Exposed and infectious individuals may be isolated (rates v1 and v2); isolated
individuals neither move nor take part in transmission, and are released after
``isolation_duration`` days.
"""

import math

import numpy as np

from .numerics import (merge_config, require_days, require_non_negative,
                       require_positive)

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "transmission_distance": 4.0,
    "sigma_rate": 0.2,
    "gamma": 0.1,
    "v1": 1.0 / 5.0,
    "v2": 1.0 / 3.0,
    "isolation_duration": 14,
    "days": 100,
    "dt": 1.0,
    "initial_infected": 5,
    "seed": 2024,
    "isolation_enabled": True,
}

VALID_STATES = ("S", "E", "I", "R")


def _reflect(coord, size):
    """Reflect a coordinate back into [0, size] at the domain boundary."""
    if coord < 0.0:
        coord = -coord
    if coord > size:
        coord = 2.0 * size - coord
    return min(max(coord, 0.0), size)


def _occurs(rate, dt):
    """Return True if an event with Poisson rate ``rate`` happens in time ``dt``."""
    if rate <= 0.0 or dt <= 0.0:
        return False
    probability = 1.0 - math.exp(-rate * dt)
    return np.random.random() < probability


class Individual:
    """A single person on the grid.

    Attributes
    ----------
    x, y : float
        Position on the grid.
    state : str
        One of "S", "E", "I", "R".
    is_isolated : bool
        Whether the individual is currently isolated.
    isolation_time : float
        Days spent in the current isolation episode.
    """

    def __init__(self, x, y, state):
        if state not in VALID_STATES:
            raise ValueError(f"invalid state {state!r}; expected one of {VALID_STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """One Brownian motion step; isolated individuals stay put."""
        if self.is_isolated or sigma <= 0.0:
            return
        dx, dy = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + dx, grid_size)
        self.y = _reflect(self.y + dy, grid_size)

    def _release(self):
        """End the current isolation episode."""
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of state progression and isolation management.

        Parameters
        ----------
        sigma_rate : float
            Rate of E -> I progression.
        gamma : float
            Recovery rate of I -> R.
        v1 : float
            Isolation rate for exposed individuals.
        v2 : float
            Isolation rate for infectious individuals.
        isolation_duration : float
            Length of an isolation episode in days.
        dt : float
            Length of the time step in days.
        """
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release()

        if self.state == "E":
            if _occurs(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if _occurs(gamma, dt):
                self.state = "R"

        if self.state == "R" and self.is_isolated:
            self._release()

        if not self.is_isolated:
            if self.state == "E":
                rate = v1
            elif self.state == "I":
                rate = v2
            else:
                rate = 0.0
            if _occurs(rate, dt):
                self.is_isolated = True
                self.isolation_time = 0.0


class SpatialBrownianModel:
    """Agent-based spatial SEIR model driven by Brownian motion.

    Every configuration value is stored as an attribute under the same name.
    ``individuals`` is a list of Individual objects; ``history`` holds the
    snapshot of every recorded step (positions, states, isolation flags).
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        for key, value in cfg.items():
            setattr(self, key, value)
        self._validate()
        np.random.seed(int(self.seed))
        self.individuals = []
        self.history = []
        self._counts = []
        self._initialize_population()

    def _validate(self):
        """Check and normalise all parameters; raise ValueError when invalid."""
        self.grid_size = require_positive("grid_size", self.grid_size)
        self.num_individuals = int(require_positive("num_individuals", self.num_individuals))
        self.sigma = require_non_negative("sigma", self.sigma)
        self.beta = require_non_negative("beta", self.beta)
        if self.beta > 1.0:
            raise ValueError("beta is a per-contact probability and must be <= 1")
        self.transmission_distance = require_positive(
            "transmission_distance", self.transmission_distance)
        self.sigma_rate = require_non_negative("sigma_rate", self.sigma_rate)
        self.gamma = require_non_negative("gamma", self.gamma)
        self.v1 = require_non_negative("v1", self.v1)
        self.v2 = require_non_negative("v2", self.v2)
        self.isolation_duration = require_non_negative(
            "isolation_duration", self.isolation_duration)
        self.days = require_days(self.days)
        self.dt = require_positive("dt", self.dt)
        self.initial_infected = int(require_non_negative(
            "initial_infected", self.initial_infected))
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.seed = int(self.seed)
        self.isolation_enabled = bool(self.isolation_enabled)

    def _initialize_population(self):
        """Place individuals uniformly at random; seed the initial infections."""
        n = self.num_individuals
        positions = np.random.uniform(0.0, self.grid_size, size=(n, 2))
        infected = set(np.random.choice(n, size=self.initial_infected,
                                        replace=False).tolist())
        self.individuals = [
            Individual(positions[k, 0], positions[k, 1], "I" if k in infected else "S")
            for k in range(n)
        ]

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step: susceptible, non-isolated individuals close to
        infectious, non-isolated individuals may become exposed.

        The contact probability of a pair at distance d is
        beta * (1 - d / transmission_distance) for d < transmission_distance;
        the infection probability of a susceptible is 1 - prod(1 - p_contact).

        Returns
        -------
        int
            Number of new exposures in this step.
        """
        if not self.individuals:
            return 0
        xs = np.array([ind.x for ind in self.individuals])
        ys = np.array([ind.y for ind in self.individuals])
        states = np.array([ind.state for ind in self.individuals])
        isolated = np.array([ind.is_isolated for ind in self.individuals], dtype=bool)
        susceptible = np.where((states == "S") & ~isolated)[0]
        infectious = np.where((states == "I") & ~isolated)[0]
        if susceptible.size == 0 or infectious.size == 0:
            return 0
        dx = xs[susceptible][:, None] - xs[infectious][None, :]
        dy = ys[susceptible][:, None] - ys[infectious][None, :]
        dist = np.hypot(dx, dy)
        p_contact = np.where(
            dist < self.transmission_distance,
            self.beta * (1.0 - dist / self.transmission_distance),
            0.0,
        )
        p_contact = np.clip(p_contact, 0.0, 1.0 - 1e-12)
        p_infection = 1.0 - np.exp(np.sum(np.log1p(-p_contact), axis=1))
        draws = np.random.random(susceptible.size)
        newly_exposed = susceptible[draws < p_infection]
        for index in newly_exposed:
            self.individuals[index].state = "E"
        return int(newly_exposed.size)

    def _record(self, time_value):
        """Store a snapshot and the state counts for the current step."""
        states = np.array([ind.state for ind in self.individuals])
        isolated = np.array([ind.is_isolated for ind in self.individuals], dtype=bool)
        xs = np.array([ind.x for ind in self.individuals])
        ys = np.array([ind.y for ind in self.individuals])
        self.history.append({
            "time": float(time_value), "x": xs, "y": ys,
            "state": states, "isolated": isolated,
        })
        self._counts.append((
            int(np.sum(states == "S")), int(np.sum(states == "E")),
            int(np.sum(states == "I")), int(np.sum(states == "R")),
            int(np.sum(isolated)),
        ))

    def run_simulation(self):
        """Run the simulation over ``days`` (in steps of ``dt`` days).

        Returns
        -------
        dict
            "time", "S", "E", "I", "R", "isolated": arrays with one value per
            recorded step (one per day when dt = 1).
        """
        steps = max(1, int(round(self.days / self.dt)))
        v1 = self.v1 if self.isolation_enabled else 0.0
        v2 = self.v2 if self.isolation_enabled else 0.0
        move_sigma = self.sigma * math.sqrt(self.dt)
        self.history = []
        self._counts = []
        self._record(0.0)
        for step in range(1, steps + 1):
            for ind in self.individuals:
                ind.move(move_sigma, self.grid_size)
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(self.sigma_rate, self.gamma, v1, v2,
                                 self.isolation_duration, self.dt)
            self._record(step * self.dt)
        counts = np.array(self._counts, dtype=float)
        return {
            "time": np.array([snap["time"] for snap in self.history]),
            "S": counts[:, 0],
            "E": counts[:, 1],
            "I": counts[:, 2],
            "R": counts[:, 3],
            "isolated": counts[:, 4],
        }
