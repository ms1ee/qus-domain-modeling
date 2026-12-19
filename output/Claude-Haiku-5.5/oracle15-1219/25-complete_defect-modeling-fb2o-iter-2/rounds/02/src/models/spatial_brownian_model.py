"""Spatial SEIR-type model with Brownian motion on a periodic grid.

Individuals live on a square torus of side ``grid_size`` (periodic boundaries)
and perform two-dimensional Brownian motion. Distances use the minimum-image
convention, so individuals near opposite edges are neighbours. A susceptible
individual can be infected by each non-isolated infectious individual with a
probability that decays as a Gaussian kernel of their distance, scaled by the
time step:
    p_ij = beta * h * exp(-d_ij^2 / (2 * sigma^2)).
Exposed individuals become infectious at ``sigma_rate``; infectious ones
recover at ``gamma``. Exposed individuals are isolated with probability
1 - exp(-v1 * h) per step and infectious ones with 1 - exp(-v2 * h).
An isolated individual stops moving and does not transmit; isolation ends
after ``isolation_duration`` days. Each day is split into round(1/dt)
sub-steps of length h = 1/round(1/dt) days (h = 1 for the default dt = 1).
"""

from __future__ import annotations

import math
import random

import numpy as np

from models.numerics import (merge_config, require_days, require_dt,
                             require_nonnegative, require_positive)

HEALTH_STATES = ("S", "E", "I", "R")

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
    "days": 160,
    "dt": 1.0,
    "initial_infected": 5,
}


def _wrap(coord: float, length: float) -> float:
    """Map a coordinate into [0, length) using periodic boundaries."""
    return float(coord) % float(length)


def _periodic_delta(delta, length: float):
    """Minimum-image difference on a periodic domain of side ``length``."""
    return delta - length * np.round(delta / length)


def _event_probability(rate: float, dt: float) -> float:
    """Probability that an event with the given per-day rate occurs in dt."""
    return 1.0 - math.exp(-rate * dt)


class Individual:
    """A person with a position, health state, and isolation status."""

    def __init__(self, x, y, state="S", individual_id=-1):
        if state not in HEALTH_STATES:
            raise ValueError(f"state must be one of {HEALTH_STATES}, got {state!r}")
        self.id = individual_id
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0
        self.infection_day = -1

    def move(self, sigma, grid_size):
        """One Brownian motion step on the periodic grid; isolated individuals stay."""
        if sigma < 0:
            raise ValueError("sigma must be non-negative")
        if grid_size <= 0:
            raise ValueError("grid_size must be positive")
        if self.is_isolated:
            return
        self.x = _wrap(self.x + random.gauss(0.0, sigma), grid_size)
        self.y = _wrap(self.y + random.gauss(0.0, sigma), grid_size)

    def _isolate(self):
        self.is_isolated = True
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of isolation management and disease progression."""
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0

        if self.state == "E":
            if random.random() < _event_probability(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if random.random() < _event_probability(gamma, dt):
                self.state = "R"

        if not self.is_isolated:
            if self.state == "E" and random.random() < _event_probability(v1, dt):
                self._isolate()
            elif self.state == "I" and random.random() < _event_probability(v2, dt):
                self._isolate()


class SpatialGrid:
    """Square grid used to locate individuals in cells."""

    def __init__(self, width, height, cell_size=1.0):
        self.width = int(require_positive("width", width))
        self.height = int(require_positive("height", height))
        self.cell_size = require_positive("cell_size", cell_size)

    def cell_of(self, individual: Individual):
        """Return the (column, row) cell containing an individual."""
        column = int(individual.x // self.cell_size)
        row = int(individual.y // self.cell_size)
        return (min(max(column, 0), self.width - 1),
                min(max(row, 0), self.height - 1))


class SpatialBrownianModel:
    """Agent-based spatial epidemic model driven by Brownian motion."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.grid_size = require_positive("grid_size", cfg["grid_size"])
        self.num_individuals = int(require_positive("num_individuals", cfg["num_individuals"]))
        self.sigma = require_nonnegative("sigma", cfg["sigma"])
        self.beta = require_nonnegative("beta", cfg["beta"])
        if self.beta > 1.0:
            raise ValueError("beta is a probability and must not exceed 1")
        self.sigma_rate = require_nonnegative("sigma_rate", cfg["sigma_rate"])
        self.gamma = require_nonnegative("gamma", cfg["gamma"])
        self.v1 = require_nonnegative("v1", cfg["v1"])
        self.v2 = require_nonnegative("v2", cfg["v2"])
        self.isolation_duration = require_nonnegative("isolation_duration",
                                                      cfg["isolation_duration"])
        self.days = require_days(cfg["days"])
        self.dt = require_dt(cfg["dt"])
        self.initial_infected = int(require_nonnegative("initial_infected",
                                                        cfg["initial_infected"]))
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.grid = SpatialGrid(self.grid_size, self.grid_size, 1.0)
        self.current_day = 0
        self.individuals = self._create_individuals()

    def _substep_plan(self):
        """Return (sub-steps per day, sub-step length in days)."""
        n_sub = max(1, int(round(1.0 / self.dt)))
        return n_sub, 1.0 / n_sub

    def _create_individuals(self) -> list:
        """Place individuals uniformly at random; the first ones are infectious."""
        individuals = []
        for index in range(self.num_individuals):
            x = random.uniform(0.0, self.grid_size)
            y = random.uniform(0.0, self.grid_size)
            state = "I" if index < self.initial_infected else "S"
            individuals.append(Individual(x, y, state, individual_id=index))
        return individuals

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Periodic (minimum-image) Euclidean distance between two individuals."""
        dx = float(_periodic_delta(ind1.x - ind2.x, self.grid_size))
        dy = float(_periodic_delta(ind1.y - ind2.y, self.grid_size))
        return math.hypot(dx, dy)

    def transmission_step(self) -> int:
        """Infect susceptibles near non-isolated infectious individuals.

        Each susceptible is infected with probability
        1 - prod_j (1 - beta * h * exp(-d_j^2 / (2 sigma^2))) over infectious j,
        where h is the sub-step length and d_j the periodic distance.
        Returns the number of new infections. No other state is changed.
        """
        susceptible = [ind for ind in self.individuals if ind.state == "S"]
        infectious = [ind for ind in self.individuals
                      if ind.state == "I" and not ind.is_isolated]
        if not susceptible or not infectious:
            return 0
        _, step = self._substep_plan()
        sx = np.array([ind.x for ind in susceptible])
        sy = np.array([ind.y for ind in susceptible])
        ix = np.array([ind.x for ind in infectious])
        iy = np.array([ind.y for ind in infectious])
        dx = _periodic_delta(sx[:, None] - ix[None, :], self.grid_size)
        dy = _periodic_delta(sy[:, None] - iy[None, :], self.grid_size)
        dist_sq = dx * dx + dy * dy
        width = max(self.sigma, 1e-9)
        pair_prob = self.beta * step * np.exp(-dist_sq / (2.0 * width ** 2))
        infection_prob = 1.0 - np.prod(1.0 - pair_prob, axis=1)
        draws = np.random.random(len(susceptible)) < infection_prob
        new_cases = 0
        for individual, infected in zip(susceptible, draws):
            if infected:
                individual.state = "E"
                individual.infection_day = self.current_day
                new_cases += 1
        return new_cases

    def _record(self, history: dict, day: int) -> None:
        """Append the state counts for ``day`` to the history."""
        counts = {state: 0 for state in HEALTH_STATES}
        isolated = 0
        for individual in self.individuals:
            counts[individual.state] += 1
            if individual.is_isolated:
                isolated += 1
        history["time"].append(day)
        for state in HEALTH_STATES:
            history[state].append(counts[state])
        history["isolated"].append(isolated)

    def _snapshot(self, day: int) -> dict:
        """Return positions and states of all individuals for plotting."""
        return {
            "day": day,
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "state": np.array([ind.state for ind in self.individuals]),
            "is_isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
        }

    def run_simulation(self, snapshot_interval: int = 0) -> dict:
        """Simulate ``days`` days from a fresh population.

        Returns arrays time, S, E, I, R, isolated (length days + 1) and the
        list "snapshots" with individual positions every ``snapshot_interval``
        days (none when the interval is 0).
        """
        interval = int(snapshot_interval)
        if interval < 0:
            raise ValueError("snapshot_interval must be non-negative")
        n_sub, h = self._substep_plan()
        self.individuals = self._create_individuals()
        self.current_day = 0
        history = {"time": [], "S": [], "E": [], "I": [], "R": [], "isolated": []}
        snapshots = []
        self._record(history, 0)
        if interval > 0:
            snapshots.append(self._snapshot(0))
        for day in range(self.days):
            self.current_day = day
            for _ in range(n_sub):
                for individual in self.individuals:
                    individual.move(self.sigma * math.sqrt(h), self.grid_size)
                self.transmission_step()
                for individual in self.individuals:
                    individual.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                            self.isolation_duration, h)
            self._record(history, day + 1)
            if interval > 0 and (day + 1) % interval == 0:
                snapshots.append(self._snapshot(day + 1))
        result = {key: np.array(value) for key, value in history.items()}
        result["snapshots"] = snapshots
        return result
