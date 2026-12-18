"""Spatial SEIR-type model with Brownian motion on a 2D grid.

Individuals live on a grid_size x grid_size domain and perform independent
Brownian motion (Gaussian steps of standard deviation sigma per step, with
reflecting boundaries). Transmission is only possible between a susceptible
and an infectious individual located in the same transmission cell, which is
a transmission_threshold x transmission_threshold block of the grid, and whose
distance does not exceed transmission_threshold. The infection probability
decreases linearly with distance: p = beta * (1 - d / threshold).

Isolation: exposed individuals are isolated with rate v1 and infectious ones
with rate v2. Isolated individuals do not move and do not transmit. The
isolation lasts isolation_duration days and is ended early if the individual
recovers.
"""

import math
from collections import defaultdict

import numpy as np

from .param_checks import (check_time_parameters, require_in_range, require_non_negative,
                           require_positive, to_float)

STATES = ("S", "E", "I", "R")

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
    "transmission_threshold": 4.0,
    "initial_infected": 10,
    "days": 100,
    "dt": 1.0,
    "seed": None,
}


def _event_probability(rate, dt):
    """Probability that an event with the given per-day rate occurs in dt days."""
    return 1.0 - math.exp(-rate * dt)


def _reflect(position, size):
    """Reflect a coordinate back into [0, size) at the domain boundaries."""
    period = 2.0 * size
    p = position % period
    if p > size:
        p = period - p
    return min(max(p, 0.0), size - 1e-9)


class Individual:
    """A single person on the grid."""

    def __init__(self, x, y, state):
        if state not in STATES:
            raise ValueError(f"Invalid state {state!r}: must be one of {STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """One Brownian motion step; isolated individuals stay in place."""
        if self.is_isolated:
            return
        self.x = _reflect(self.x + np.random.normal(0.0, sigma), grid_size)
        self.y = _reflect(self.y + np.random.normal(0.0, sigma), grid_size)

    def _start_isolation(self):
        self.is_isolated = True
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression and isolation management.

        sigma_rate: E -> I rate; gamma: I -> R rate; v1 / v2: isolation rates for
        exposed / infectious individuals; isolation_time grows by dt while isolated.
        """
        # 1. Disease progression
        if self.state == "E":
            if np.random.random() < _event_probability(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if np.random.random() < _event_probability(gamma, dt):
                self.state = "R"

        # 2. Start of isolation
        if not self.is_isolated:
            if self.state == "E" and np.random.random() < _event_probability(v1, dt):
                self._start_isolation()
            elif self.state == "I" and np.random.random() < _event_probability(v2, dt):
                self._start_isolation()

        # 3. Progress and end of isolation
        if self.is_isolated:
            self.isolation_time += dt
            if self.state == "R" or self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0


class SpatialBrownianModel:
    """Agent-based spatial SEIR model driven by Brownian motion."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.grid_size = require_positive("grid size", cfg["grid_size"])
        self.num_individuals = int(require_positive("number of individuals", cfg["num_individuals"]))
        self.sigma = require_non_negative("Brownian motion intensity sigma", cfg["sigma"])
        self.beta = require_in_range("transmission rate beta", cfg["beta"], 0.0, 1.0)
        self.sigma_rate = require_non_negative("E->I rate sigma_rate", cfg["sigma_rate"])
        self.gamma = require_non_negative("recovery rate gamma", cfg["gamma"])
        self.v1 = require_non_negative("exposed isolation rate v1", cfg["v1"])
        self.v2 = require_non_negative("infectious isolation rate v2", cfg["v2"])
        self.isolation_duration = require_non_negative("isolation duration", cfg["isolation_duration"])
        self.transmission_threshold = require_positive(
            "transmission distance threshold", cfg["transmission_threshold"])
        self.initial_infected = int(require_non_negative("initial infected count", cfg["initial_infected"]))
        if self.initial_infected > self.num_individuals:
            raise ValueError(f"Abnormal initial condition initial_infected={self.initial_infected}: "
                             f"exceeds num_individuals={self.num_individuals}")
        self.days, self.dt = check_time_parameters(cfg["days"], cfg["dt"])
        self.seed = cfg.get("seed")
        if self.seed is not None:
            np.random.seed(int(self.seed))
        self.individuals = self._create_population()

    # ------------------------------------------------------------------
    def _create_population(self):
        n = self.num_individuals
        xs = np.random.uniform(0.0, self.grid_size, n)
        ys = np.random.uniform(0.0, self.grid_size, n)
        individuals = [Individual(xs[i], ys[i], "S") for i in range(n)]
        for index in np.random.choice(n, self.initial_infected, replace=False):
            individuals[index].state = "I"
        return individuals

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def _cell_of(self, ind):
        size = self.transmission_threshold
        return (int(ind.x // size), int(ind.y // size))

    def transmission_step(self):
        """Infect susceptibles near infectious individuals.

        Returns the number of new exposures. Only the state of susceptible
        individuals changes (S -> E); nothing moves.
        """
        sources = defaultdict(list)
        for ind in self.individuals:
            if ind.state == "I" and not ind.is_isolated:
                sources[self._cell_of(ind)].append(ind)
        if not sources:
            return 0

        newly_exposed = []
        for ind in self.individuals:
            if ind.state != "S":
                continue
            neighbours = sources.get(self._cell_of(ind))
            if not neighbours:
                continue
            survive = 1.0
            for source in neighbours:
                distance = self.calculate_distance(ind, source)
                if distance > self.transmission_threshold:
                    continue
                probability = self.beta * (1.0 - distance / self.transmission_threshold)
                survive *= (1.0 - probability)
            if survive < 1.0 and np.random.random() < 1.0 - survive:
                newly_exposed.append(ind)
        for ind in newly_exposed:
            ind.state = "E"
        return len(newly_exposed)

    def step(self):
        """Advance the system by one time step dt."""
        for ind in self.individuals:
            ind.move(self.sigma, self.grid_size)
        self.transmission_step()
        for ind in self.individuals:
            ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                             self.isolation_duration, self.dt)

    def _record(self, history):
        counts = {state: 0 for state in STATES}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        for state in STATES:
            history[state].append(counts[state])
        history["isolated"].append(isolated)

    def snapshot(self, time_point):
        """Positions and states of all individuals at the given time."""
        return {
            "day": float(time_point),
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "state": np.array([ind.state for ind in self.individuals]),
            "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
        }

    def run_simulation(self, snapshot_interval=0):
        """Run the simulation.

        Returns a dictionary with arrays "time", "S", "E", "I", "R" and
        "isolated" (counts at each time step), and "snapshots": a list of
        snapshot dictionaries taken every ``snapshot_interval`` steps
        (empty when snapshot_interval is 0).
        """
        n_steps = int(round(self.days / self.dt))
        history = {"S": [], "E": [], "I": [], "R": [], "isolated": []}
        snapshots = []
        self._record(history)
        if snapshot_interval:
            snapshots.append(self.snapshot(0.0))
        for step_index in range(1, n_steps + 1):
            self.step()
            self._record(history)
            if snapshot_interval and step_index % int(snapshot_interval) == 0:
                snapshots.append(self.snapshot(step_index * self.dt))
        result = {"time": np.arange(n_steps + 1) * self.dt}
        for key, values in history.items():
            result[key] = np.asarray(values, dtype=float)
        result["snapshots"] = snapshots
        return result
