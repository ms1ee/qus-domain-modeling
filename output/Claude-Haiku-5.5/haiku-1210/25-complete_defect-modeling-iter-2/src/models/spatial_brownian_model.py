"""Spatial SEIR-type model: individuals perform Brownian motion on a 2D grid.

Infection occurs between susceptible and infectious individuals with a probability that
decays with their Euclidean distance. Individuals may be placed in isolation: exposed
individuals are isolated with rate v1, infectious individuals with rate v2, and an
isolated individual stays isolated for ``isolation_duration`` days, does not move, and
takes part in no transmission.
"""

from __future__ import annotations

import math
import random

import numpy as np

from config import SPATIAL_DEFAULTS, merge_config
from validation import (check_days, check_non_negative, check_positive,
                        check_probability, check_time_step, steps_per_day)

VALID_STATES = ("S", "E", "I", "R")
_TRANSMISSION_CHUNK = 512


def _event_probability(rate: float, dt: float) -> float:
    """Probability that an event with the given rate occurs within a time step ``dt``."""
    if rate <= 0.0:
        return 0.0
    return 1.0 - math.exp(-rate * dt)


def _reflect(coord: float, upper: float) -> float:
    """Reflect a coordinate back into the interval [0, upper]."""
    if coord < 0.0:
        coord = -coord
    if coord > upper:
        coord = 2.0 * upper - coord
    return min(max(coord, 0.0), upper)


class Individual:
    """A single agent with a position, a health state and an isolation status."""

    def __init__(self, x: float, y: float, state: str):
        if state not in VALID_STATES:
            raise ValueError(f"state must be one of {VALID_STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma: float, grid_size: float) -> None:
        """Perform one Brownian motion step with standard deviation ``sigma``.

        Isolated individuals do not move. Positions are reflected at the grid edges.
        """
        if self.is_isolated or sigma <= 0.0:
            return
        self.x = _reflect(self.x + random.gauss(0.0, sigma), grid_size)
        self.y = _reflect(self.y + random.gauss(0.0, sigma), grid_size)

    def update_state(self, sigma_rate: float, gamma: float, v1: float, v2: float,
                     isolation_duration: float, dt: float) -> None:
        """Advance the health state and the isolation status by one time step ``dt``.

        Parameters
        ----------
        sigma_rate : float
            E -> I progression rate.
        gamma : float
            I -> R recovery rate.
        v1 : float
            Isolation rate for exposed individuals.
        v2 : float
            Isolation rate for infectious individuals.
        isolation_duration : float
            Number of days an individual stays isolated.
        dt : float
            Time step in days.
        """
        # Health state progression.
        if self.state == "E":
            if random.random() < _event_probability(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if random.random() < _event_probability(gamma, dt):
                self.state = "R"

        # Isolation management.
        if self.is_isolated:
            self.isolation_time += dt
            if self.state == "R" or self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0
        elif self.state == "E" and random.random() < _event_probability(v1, dt):
            self.is_isolated = True
            self.isolation_time = 0.0
        elif self.state == "I" and random.random() < _event_probability(v2, dt):
            self.is_isolated = True
            self.isolation_time = 0.0


class SpatialBrownianModel:
    """Spatial epidemic simulation with Brownian motion and distance-dependent infection."""

    def __init__(self, config=None):
        cfg = merge_config(SPATIAL_DEFAULTS, config)
        self.config = cfg
        self.grid_size = check_positive("grid_size", cfg["grid_size"])
        self.num_individuals = int(check_positive("num_individuals", cfg["num_individuals"]))
        self.sigma = check_non_negative("sigma", cfg["sigma"])
        self.beta = check_probability("beta", cfg["beta"])
        self.sigma_rate = check_non_negative("sigma_rate", cfg["sigma_rate"])
        self.gamma = check_non_negative("gamma", cfg["gamma"])
        self.v1 = check_probability("v1", cfg["v1"])
        self.v2 = check_probability("v2", cfg["v2"])
        self.isolation_duration = check_non_negative(
            "isolation_duration", cfg["isolation_duration"])
        self.days = check_days(cfg["days"])
        self.dt = check_time_step(cfg["dt"])
        self.initial_infected = int(check_non_negative(
            "initial_infected", cfg["initial_infected"]))
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.contact_radius = check_positive("contact_radius", cfg["contact_radius"])
        seed = cfg.get("seed")
        if seed is not None:
            random.seed(seed)
        # Remaining configuration values are also exposed under their own names.
        for key, value in cfg.items():
            if not hasattr(self, key):
                setattr(self, key, value)
        self.individuals: list[Individual] = self._create_population()

    def _create_population(self) -> list[Individual]:
        """Place individuals uniformly at random and seed the initial infections."""
        individuals = [
            Individual(random.uniform(0.0, self.grid_size),
                       random.uniform(0.0, self.grid_size), "S")
            for _ in range(self.num_individuals)
        ]
        for index in random.sample(range(self.num_individuals), self.initial_infected):
            individuals[index].state = "I"
        return individuals

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def _infect(self, beta_eff: float) -> int:
        """Infection step: susceptibles near infectious individuals become exposed.

        The infection probability of a susceptible is
        ``1 - prod_j(1 - beta_eff * exp(-d_j^2 / (2 L^2)))`` over infectious individuals j,
        with L the contact radius. Isolated individuals are excluded. Returns the number
        of new exposures.
        """
        susceptible = [ind for ind in self.individuals
                       if ind.state == "S" and not ind.is_isolated]
        infectious = [ind for ind in self.individuals
                      if ind.state == "I" and not ind.is_isolated]
        if not susceptible or not infectious or beta_eff <= 0.0:
            return 0

        sx = np.array([ind.x for ind in susceptible])
        sy = np.array([ind.y for ind in susceptible])
        ix = np.array([ind.x for ind in infectious])
        iy = np.array([ind.y for ind in infectious])
        length_sq = 2.0 * self.contact_radius ** 2

        log_escape = np.zeros(len(susceptible))
        for start in range(0, len(susceptible), _TRANSMISSION_CHUNK):
            stop = min(start + _TRANSMISSION_CHUNK, len(susceptible))
            dx = sx[start:stop, None] - ix[None, :]
            dy = sy[start:stop, None] - iy[None, :]
            prob = beta_eff * np.exp(-(dx * dx + dy * dy) / length_sq)
            prob = np.minimum(prob, 1.0 - 1e-12)
            log_escape[start:stop] = np.log1p(-prob).sum(axis=1)
        infection_prob = -np.expm1(log_escape)

        new_exposures = 0
        for ind, prob in zip(susceptible, infection_prob):
            if random.random() < prob:
                ind.state = "E"
                new_exposures += 1
        return new_exposures

    def transmission_step(self) -> int:
        """One infection step using ``self.beta``; infected susceptibles become ``"E"``.

        No movement or other state changes occur. Returns the number of new exposures.
        """
        return self._infect(self.beta)

    def _counts(self) -> np.ndarray:
        """Counts of S, E, I, R individuals."""
        counts = np.zeros(4)
        for ind in self.individuals:
            counts[VALID_STATES.index(ind.state)] += 1
        return counts

    def _snapshot(self) -> dict:
        """Copy of positions, states and isolation flags for visualisation."""
        return {
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "state": np.array([ind.state for ind in self.individuals]),
            "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
        }

    def run_simulation(self) -> dict:
        """Run the spatial simulation for ``days`` days.

        Returns
        -------
        dict
            ``"time"``, ``"S"``, ``"E"``, ``"I"``, ``"R"`` and ``"isolated"`` arrays (one value
            per day), and ``"snapshots"`` (list with one state snapshot per day).
        """
        n_sub = steps_per_day(self.dt)
        counts = np.zeros((self.days + 1, 4))
        isolated = np.zeros(self.days + 1)
        snapshots: list[dict] = []

        def record(day: int) -> None:
            counts[day] = self._counts()
            isolated[day] = sum(1 for ind in self.individuals if ind.is_isolated)
            snapshots.append(self._snapshot())

        record(0)
        move_sigma = self.sigma * math.sqrt(self.dt)
        for step in range(1, self.days * n_sub + 1):
            self._infect(self.beta * self.dt)
            for ind in self.individuals:
                ind.move(move_sigma, self.grid_size)
            for ind in self.individuals:
                ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                 self.isolation_duration, self.dt)
            if step % n_sub == 0:
                record(step // n_sub)

        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": counts[:, 0].copy(),
            "E": counts[:, 1].copy(),
            "I": counts[:, 2].copy(),
            "R": counts[:, 3].copy(),
            "isolated": isolated,
            "snapshots": snapshots,
        }
