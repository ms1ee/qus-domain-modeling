"""Spatial SEIR model with Brownian motion on a 2D grid.

Individuals live on a square grid of side ``grid_size``. Each day they:
  1. receive infection from nearby infectious individuals (transmission_step),
  2. progress through E -> I -> R and enter or leave isolation (update_state),
  3. move by a Brownian step with intensity ``sigma`` (move).

Isolated individuals neither move nor transmit or receive infection.
"""

import math

import numpy as np

from models.common import (
    check_days,
    check_dt,
    check_nonnegative,
    check_positive,
    check_probability,
)

STATES = ("S", "E", "I", "R")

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
    "seed": 42,
    "snapshot_interval": 10,
}


def _event_probability(rate, dt):
    """Probability that an event with exponential rate occurs within dt."""
    if rate <= 0 or dt <= 0:
        return 0.0
    return 1.0 - math.exp(-rate * dt)


def _reflect(position, limit):
    """Reflect a coordinate back into [0, limit] at the boundaries."""
    if position < 0:
        position = -position
    if position > limit:
        position = 2.0 * limit - position
    return min(max(position, 0.0), limit)


class Individual:
    """A single person on the spatial grid."""

    def __init__(self, x, y, state):
        if state not in STATES:
            raise ValueError(f"state must be one of {STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """Take one Brownian motion step (one day). Isolated individuals stay put."""
        if self.is_isolated:
            return
        dx, dy = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + float(dx), grid_size)
        self.y = _reflect(self.y + float(dy), grid_size)

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression and isolation management.

        Args:
            sigma_rate: E -> I rate.
            gamma: I -> R rate.
            v1: exposed isolation rate (applies to E individuals).
            v2: infectious isolation rate (applies to I individuals).
            isolation_duration: days an individual stays isolated.
            dt: time increment (days).
        """
        # Disease progression.
        if self.state == "E":
            if np.random.random() < _event_probability(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if np.random.random() < _event_probability(gamma, dt):
                self.state = "R"

        # Isolation management.
        if self.is_isolated:
            self.isolation_time += dt
            if self.state == "R" or self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0
        else:
            if self.state == "E" and np.random.random() < _event_probability(v1, dt):
                self._start_isolation()
            elif self.state == "I" and np.random.random() < _event_probability(v2, dt):
                self._start_isolation()

    def _start_isolation(self):
        self.is_isolated = True
        self.isolation_time = 0.0


class SpatialBrownianModel:
    """Spatial SEIR model with Brownian motion and isolation strategies."""

    def __init__(self, config=None):
        user = dict(config or {})
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(user)

        self.grid_size = check_positive("grid_size", cfg["grid_size"])
        self.num_individuals = int(check_positive("num_individuals", cfg["num_individuals"]))
        self.sigma = check_nonnegative("sigma", cfg["sigma"])
        self.beta = check_probability("beta", cfg["beta"])
        self.transmission_distance = check_positive(
            "transmission_distance", cfg["transmission_distance"]
        )
        self.sigma_rate = check_nonnegative("sigma_rate", cfg["sigma_rate"])
        self.gamma = check_nonnegative("gamma", cfg["gamma"])
        self.v1 = check_nonnegative("v1", cfg["v1"])
        self.v2 = check_nonnegative("v2", cfg["v2"])
        self.isolation_duration = check_nonnegative(
            "isolation_duration", cfg["isolation_duration"]
        )
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])
        self.initial_infected = int(check_nonnegative("initial_infected", cfg["initial_infected"]))
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.snapshot_interval = int(check_nonnegative("snapshot_interval", cfg["snapshot_interval"]))
        self.seed = cfg["seed"]

        if self.seed is not None:
            np.random.seed(int(self.seed))
        self.time = 0
        self.individuals = self._create_individuals()

    def _create_individuals(self):
        """Place individuals uniformly at random; the first ones are infectious."""
        positions = np.random.uniform(0.0, self.grid_size, size=(self.num_individuals, 2))
        individuals = []
        for idx in range(self.num_individuals):
            state = "I" if idx < self.initial_infected else "S"
            individuals.append(Individual(positions[idx, 0], positions[idx, 1], state))
        return individuals

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals (grid units)."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step using self.beta.

        Each susceptible (non-isolated) individual is exposed to every infectious
        (non-isolated) individual within transmission_distance. The per-contact
        probability is beta * (1 - d / transmission_distance). Infected
        susceptibles become "E". Returns the number of new exposures.
        """
        susceptible = [ind for ind in self.individuals
                       if ind.state == "S" and not ind.is_isolated]
        infectious = [ind for ind in self.individuals
                      if ind.state == "I" and not ind.is_isolated]
        if not susceptible or not infectious:
            return 0

        sx = np.array([ind.x for ind in susceptible])
        sy = np.array([ind.y for ind in susceptible])
        ix = np.array([ind.x for ind in infectious])
        iy = np.array([ind.y for ind in infectious])

        dist = np.hypot(sx[:, None] - ix[None, :], sy[:, None] - iy[None, :])
        p_each = self.beta * np.clip(1.0 - dist / self.transmission_distance, 0.0, None)
        p_infect = 1.0 - np.prod(1.0 - p_each, axis=1)

        draws = np.random.random(len(susceptible)) < p_infect
        new_cases = 0
        for ind, infected in zip(susceptible, draws):
            if infected:
                ind.state = "E"
                new_cases += 1
        return new_cases

    def step(self):
        """Advance the model by one day: infection, state update, movement."""
        self.transmission_step()
        for ind in self.individuals:
            ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                             self.isolation_duration, self.dt)
        for ind in self.individuals:
            ind.move(self.sigma, self.grid_size)
        self.time += 1

    def _counts(self):
        counts = {state: 0 for state in STATES}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        return counts, isolated

    def _snapshot(self, day):
        return {
            "day": day,
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "state": np.array([ind.state for ind in self.individuals]),
            "is_isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
        }

    def run_simulation(self):
        """Run the full simulation.

        Returns:
            dict with "time", "S", "E", "I", "R", "isolated" numpy arrays
            (one value per day) and "snapshots", a list of position/state
            snapshots taken every snapshot_interval days (for animation frames).
        """
        n_days = self.days
        series = {state: np.zeros(n_days + 1) for state in STATES}
        isolated = np.zeros(n_days + 1)
        snapshots = []

        def record(day):
            counts, iso = self._counts()
            for state in STATES:
                series[state][day] = counts[state]
            isolated[day] = iso

        record(0)
        if self.snapshot_interval > 0:
            snapshots.append(self._snapshot(0))

        for day in range(1, n_days + 1):
            self.step()
            record(day)
            if self.snapshot_interval > 0 and day % self.snapshot_interval == 0:
                snapshots.append(self._snapshot(day))

        result = {"time": np.arange(n_days + 1, dtype=float), "isolated": isolated,
                  "snapshots": snapshots}
        result.update(series)
        return result
