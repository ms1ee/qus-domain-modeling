"""Spatial SEIR model with Brownian motion, distance-based transmission and isolation."""

import math

import numpy as np
from scipy.spatial import cKDTree

from validation import (
    require_int_at_least,
    require_nonnegative,
    require_positive,
)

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
    "contact_radius": 2.0,
}


def _rate_to_probability(rate, dt):
    """Convert a per-day rate into the probability of an event within dt."""
    return 1.0 - math.exp(-rate * dt)


def _reflect(position, upper):
    """Reflect a coordinate at the boundaries 0 and upper of the grid."""
    if position < 0.0:
        position = -position
    if position > upper:
        position = 2.0 * upper - position
    return float(min(max(position, 0.0), upper))


class Individual:
    """A single agent living on the 2D grid."""

    def __init__(self, x, y, state):
        if state not in VALID_STATES:
            raise ValueError(f"state must be one of {VALID_STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """Perform one Brownian motion step; isolated individuals stay still."""
        if self.is_isolated:
            return
        dx, dy = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + dx, grid_size)
        self.y = _reflect(self.y + dy, grid_size)

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """Advance disease state and isolation status by one time step of length dt."""
        released_now = False
        # Release from isolation once the isolation period has elapsed.
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0
                released_now = True

        # Disease progression: E -> I and I -> R.
        if self.state == "E":
            if np.random.random() < _rate_to_probability(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if np.random.random() < _rate_to_probability(gamma, dt):
                self.state = "R"
                self.is_isolated = False
                self.isolation_time = 0.0

        # Isolation entry: exposed with rate v1, infectious with rate v2.
        # An individual released in this call is not re-isolated immediately.
        if not self.is_isolated and not released_now and self.state in ("E", "I"):
            rate = v1 if self.state == "E" else v2
            if rate > 0 and np.random.random() < _rate_to_probability(rate, dt):
                self.is_isolated = True
                self.isolation_time = 0.0


class SpatialBrownianModel:
    """Agent-based SEIR model on a 2D grid with Brownian motion and isolation."""

    def __init__(self, config=None):
        merged = dict(DEFAULT_CONFIG)
        if config:
            merged.update(config)
        self.config = merged
        self._validate()
        self.grid_size = float(merged["grid_size"])
        self.num_individuals = int(merged["num_individuals"])
        self.sigma = float(merged["sigma"])
        self.beta = float(merged["beta"])
        self.sigma_rate = float(merged["sigma_rate"])
        self.gamma = float(merged["gamma"])
        self.v1 = float(merged["v1"])
        self.v2 = float(merged["v2"])
        self.isolation_duration = float(merged["isolation_duration"])
        self.days = int(merged["days"])
        self.dt = float(merged["dt"])
        self.initial_infected = int(merged["initial_infected"])
        self.contact_radius = float(merged["contact_radius"])
        self.individuals = self._initialize_individuals()
        self.history = None
        self.time = None

    def _validate(self):
        """Check parameter validity and raise ValueError on invalid input."""
        c = self.config
        require_positive("grid_size", c["grid_size"])
        num = require_int_at_least("num_individuals", c["num_individuals"], 1)
        require_nonnegative("sigma", c["sigma"])
        require_nonnegative("beta", c["beta"])
        require_nonnegative("sigma_rate", c["sigma_rate"])
        require_nonnegative("gamma", c["gamma"])
        require_nonnegative("v1", c["v1"])
        require_nonnegative("v2", c["v2"])
        require_nonnegative("isolation_duration", c["isolation_duration"])
        require_int_at_least("days", c["days"], 1)
        require_positive("dt", c["dt"])
        initial = require_int_at_least("initial_infected", c["initial_infected"], 0)
        if initial > num:
            raise ValueError("initial_infected cannot exceed num_individuals")
        require_positive("contact_radius", c["contact_radius"])

    def _initialize_individuals(self):
        """Place individuals uniformly at random; seed the initial infections."""
        n = self.num_individuals
        xs = np.random.uniform(0.0, self.grid_size, n)
        ys = np.random.uniform(0.0, self.grid_size, n)
        infected = set(
            np.random.choice(n, self.initial_infected, replace=False).tolist()
        )
        return [
            Individual(xs[i], ys[i], "I" if i in infected else "S")
            for i in range(n)
        ]

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals on the grid."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """Infect susceptibles near infectious individuals.

        For each infectious neighbour within contact_radius at distance d the
        transmission probability is beta * (1 - d / contact_radius); contributions
        are combined as 1 - prod(1 - p). Only the states change (S -> E).
        Returns the number of new exposures.
        """
        infectious = [ind for ind in self.individuals if ind.state == "I"]
        susceptible = [ind for ind in self.individuals if ind.state == "S"]
        if not infectious or not susceptible:
            return 0

        inf_xy = np.array([[ind.x, ind.y] for ind in infectious], dtype=float)
        sus_xy = np.array([[ind.x, ind.y] for ind in susceptible], dtype=float)
        tree = cKDTree(inf_xy)
        neighbour_lists = tree.query_ball_point(sus_xy, r=self.contact_radius)

        new_cases = 0
        draws = np.random.random(len(susceptible))
        for i, neighbours in enumerate(neighbour_lists):
            if not neighbours:
                continue
            idx = np.asarray(neighbours, dtype=int)
            diff = inf_xy[idx] - sus_xy[i]
            dist = np.sqrt(np.sum(diff * diff, axis=1))
            prob = self.beta * np.clip(1.0 - dist / self.contact_radius, 0.0, None)
            infect_prob = 1.0 - float(np.prod(1.0 - prob))
            if draws[i] < infect_prob:
                susceptible[i].state = "E"
                new_cases += 1
        return new_cases

    def _counts(self):
        """Return state counts and the number of isolated individuals."""
        counts = {state: 0 for state in VALID_STATES}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        return counts, isolated

    def run_simulation(self, frame_callback=None):
        """Run the simulation day by day.

        frame_callback(day, individuals) is called after every recorded day
        (including day 0) and can be used to render animation frames.
        Returns a dict of numpy arrays: S, E, I, R, isolated, new_infections, time.
        """
        days = self.days
        history = {key: np.zeros(days + 1, dtype=float)
                   for key in ("S", "E", "I", "R", "isolated", "new_infections")}

        def record(day, new_cases):
            counts, isolated = self._counts()
            for state in VALID_STATES:
                history[state][day] = counts[state]
            history["isolated"][day] = isolated
            history["new_infections"][day] = new_cases
            if frame_callback is not None:
                frame_callback(day, self.individuals)

        record(0, 0)
        for day in range(1, days + 1):
            new_cases = self.transmission_step()
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
                ind.update_state(
                    self.sigma_rate,
                    self.gamma,
                    self.v1,
                    self.v2,
                    self.isolation_duration,
                    self.dt,
                )
            record(day, new_cases)

        self.history = history
        self.time = np.arange(days + 1, dtype=float) * self.dt
        result = {key: value.copy() for key, value in history.items()}
        result["time"] = self.time.copy()
        return result
