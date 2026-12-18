"""Spatial SEIR-type model with Brownian motion, transmission by proximity and isolation."""

import math

import numpy as np

from validation import (
    require_days,
    require_nonnegative,
    require_positive,
    require_probability,
    require_time_step,
)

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
}


def _probability(rate, dt):
    """Convert a per-day rate into an event probability for one step of length dt."""
    return min(1.0, max(0.0, rate * dt))


def _reflect(coord, size):
    """Reflect a coordinate back into [0, size] at the grid boundary."""
    if coord < 0.0:
        coord = -coord
    if coord > size:
        coord = 2.0 * size - coord
    return min(max(coord, 0.0), size)


class Individual:
    """A single person moving on the grid with an SEIR state and isolation flag."""

    def __init__(self, x, y, state):
        if state not in STATES:
            raise ValueError(f"state must be one of {STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """One Brownian motion step; isolated individuals stay in place."""
        if self.is_isolated or sigma <= 0:
            return
        self.x = _reflect(self.x + np.random.normal(0.0, sigma), grid_size)
        self.y = _reflect(self.y + np.random.normal(0.0, sigma), grid_size)

    def _isolate(self):
        self.is_isolated = True
        self.isolation_time = 0.0

    def _release(self):
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of state progression and isolation management.

        * E -> I with probability sigma_rate*dt. An exposed individual that is
          not yet isolated is isolated with probability v1*dt.
        * I -> R with probability gamma*dt (this releases isolation). An
          infectious individual that is not yet isolated is isolated with
          probability v2*dt.
        * An individual that was already isolated at the start of the call
          accumulates isolation_time by dt and is released once isolation_time
          reaches isolation_duration days.

        Isolation decisions use the state and isolation status at the start of
        the call, so progression and isolation are evaluated independently.
        """
        was_isolated = self.is_isolated
        start_state = self.state

        if start_state == "E":
            if np.random.random() < _probability(sigma_rate, dt):
                self.state = "I"
            if not was_isolated and np.random.random() < _probability(v1, dt):
                self._isolate()
        elif start_state == "I":
            if np.random.random() < _probability(gamma, dt):
                self.state = "R"
                self._release()
            elif not was_isolated and np.random.random() < _probability(v2, dt):
                self._isolate()

        if was_isolated and self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release()


class SpatialBrownianModel:
    """Agent-based SEIR model on a square grid with Brownian movement.

    Each day: individuals move, susceptibles near infectious individuals may
    become exposed, and states / isolation are updated.
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.grid_size = int(require_positive("grid_size", cfg["grid_size"]))
        self.num_individuals = int(require_positive("num_individuals", cfg["num_individuals"]))
        self.sigma = require_nonnegative("sigma", cfg["sigma"])
        self.beta = require_probability("beta", cfg["beta"])
        self.transmission_distance = require_positive(
            "transmission_distance", cfg["transmission_distance"])
        self.sigma_rate = require_nonnegative("sigma_rate", cfg["sigma_rate"])
        self.gamma = require_nonnegative("gamma", cfg["gamma"])
        self.v1 = require_nonnegative("v1", cfg["v1"])
        self.v2 = require_nonnegative("v2", cfg["v2"])
        self.isolation_duration = require_nonnegative("isolation_duration", cfg["isolation_duration"])
        self.days = require_days(cfg["days"])
        self.dt = require_time_step(cfg["dt"])
        self.initial_infected = int(require_nonnegative("initial_infected", cfg["initial_infected"]))
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.individuals = self._initialize_population()
        self.history = None

    def _initialize_population(self):
        """Place individuals uniformly at random; seed the initial infections."""
        n = self.num_individuals
        xs = np.random.uniform(0.0, self.grid_size, n)
        ys = np.random.uniform(0.0, self.grid_size, n)
        infected = set(np.random.choice(n, self.initial_infected, replace=False).tolist())
        return [Individual(xs[i], ys[i], "I" if i in infected else "S") for i in range(n)]

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals on the grid."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """Infect susceptibles near infectious individuals.

        Contact probability per infectious neighbour is beta*(1 - d/d0) for
        d < d0 (d0 = transmission_distance); infection probability combines
        contacts as 1 - prod(1 - p). Isolated individuals neither infect nor
        get infected. Newly infected susceptibles become "E".

        Returns the number of new infections.
        """
        susceptible = [i for i in self.individuals if i.state == "S" and not i.is_isolated]
        infectious = [i for i in self.individuals if i.state == "I" and not i.is_isolated]
        if not susceptible or not infectious:
            return 0
        sx = np.array([i.x for i in susceptible])
        sy = np.array([i.y for i in susceptible])
        ix = np.array([i.x for i in infectious])
        iy = np.array([i.y for i in infectious])
        dist = np.hypot(sx[:, None] - ix[None, :], sy[:, None] - iy[None, :])
        contact_prob = np.where(
            dist < self.transmission_distance,
            self.beta * (1.0 - dist / self.transmission_distance),
            0.0,
        )
        p_infect = 1.0 - np.prod(1.0 - contact_prob, axis=1)
        newly = np.random.random(len(susceptible)) < p_infect
        for ind, flag in zip(susceptible, newly):
            if flag:
                ind.state = "E"
        return int(np.count_nonzero(newly))

    def _record(self, day, history, snapshots):
        states = np.array([i.state for i in self.individuals])
        history["time"].append(day)
        for state in STATES:
            history[state].append(int(np.count_nonzero(states == state)))
        history["isolated"].append(int(sum(i.is_isolated for i in self.individuals)))
        xs = np.array([i.x for i in self.individuals])
        ys = np.array([i.y for i in self.individuals])
        snapshots.append((xs, ys, states))

    def run_simulation(self):
        """Run ``days`` steps and return history arrays plus position snapshots.

        Returned keys: time, S, E, I, R, isolated (arrays of length days + 1)
        and snapshots (list of (x, y, states) tuples, one per recorded day).
        """
        history = {"time": [], "S": [], "E": [], "I": [], "R": [], "isolated": []}
        snapshots = []
        self._record(0, history, snapshots)
        for day in range(1, self.days + 1):
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                 self.isolation_duration, self.dt)
            self._record(day, history, snapshots)
        result = {key: np.asarray(values) for key, values in history.items()}
        result["snapshots"] = snapshots
        self.history = result
        return result
