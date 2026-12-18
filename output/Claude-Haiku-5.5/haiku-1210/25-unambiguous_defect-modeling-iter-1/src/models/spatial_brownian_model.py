"""Spatial SEIR model with Brownian motion, proximity-based transmission and isolation.

Individuals move on a square grid of side ``grid_size``.  Every day each free
individual takes an independent Brownian step (Gaussian increments with
standard deviation ``sigma``) that is reflected at the grid boundary.
Susceptible individuals are infected by each infectious individual with a
probability that decays with distance:

    p_ij = beta * exp(-(d_ij / transmission_distance) ** 2)

Exposed and infectious individuals may be placed in isolation.  Isolated
individuals stop moving and take part in neither transmission nor infection.
They are released after ``isolation_duration`` days.
"""

from __future__ import annotations

import logging
import math
from typing import Callable, Optional

import numpy as np

from config import SPATIAL_DEFAULTS
from models.base import merge_config, require_non_negative, require_positive, validate_time_settings

logger = logging.getLogger(__name__)

VALID_STATES = ("S", "E", "I", "R")
TRANSMISSION_BLOCK = 1000  # number of susceptibles processed per vectorised block


def _reflect(position: float, upper: float) -> float:
    """Reflect a coordinate back into [0, upper] at the walls."""
    if position < 0.0:
        position = -position
    if position > upper:
        position = 2.0 * upper - position
    return min(max(position, 0.0), upper)


def _probability(rate: float, dt: float) -> float:
    """Convert a per-day rate into a probability for a step of length dt."""
    return min(1.0, max(0.0, rate * dt))


class Individual:
    """One agent with a position, a health state and an isolation status."""

    def __init__(self, x: float, y: float, state: str):
        if state not in VALID_STATES:
            raise ValueError(f"invalid health state {state!r}; expected one of {VALID_STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0  # days spent in the current isolation

    def move(self, sigma: float, grid_size: float) -> None:
        """Perform one Brownian motion step.  Isolated individuals do not move."""
        if self.is_isolated or sigma <= 0:
            return
        self.x = _reflect(self.x + np.random.normal(0.0, sigma), grid_size)
        self.y = _reflect(self.y + np.random.normal(0.0, sigma), grid_size)

    def update_state(
        self,
        sigma_rate: float,
        gamma: float,
        v1: float,
        v2: float,
        isolation_duration: float,
        dt: float,
    ) -> None:
        """Advance the health state and isolation status by one time step.

        Args:
            sigma_rate: E -> I rate (per day).
            gamma: I -> R rate (per day).
            v1: isolation rate of exposed individuals (per day).
            v2: isolation rate of infectious individuals (per day).
            isolation_duration: number of days an individual stays isolated.
            dt: length of the time step in days.
        """
        # Disease progression.
        if self.state == "E":
            if np.random.random() < _probability(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if np.random.random() < _probability(gamma, dt):
                self.state = "R"
                self._release()

        # Isolation of exposed (v1) or infectious (v2) individuals.
        if not self.is_isolated:
            if self.state == "E" and np.random.random() < _probability(v1, dt):
                self._isolate()
            elif self.state == "I" and np.random.random() < _probability(v2, dt):
                self._isolate()

        # Isolation timer.
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release()

    def _isolate(self) -> None:
        self.is_isolated = True
        self.isolation_time = 0.0

    def _release(self) -> None:
        self.is_isolated = False
        self.isolation_time = 0.0


class SpatialBrownianModel:
    """Agent-based spatial SEIR model driven by Brownian motion.

    Config keys (defaults in config.SPATIAL_DEFAULTS): grid_size, num_individuals,
    sigma, beta, transmission_distance, sigma_rate, gamma, v1, v2,
    isolation_duration, days, dt, initial_infected, seed.
    """

    def __init__(self, config=None):
        cfg = merge_config(SPATIAL_DEFAULTS, config)
        # Every configuration value is stored under the same attribute name.
        for key, value in cfg.items():
            setattr(self, key, value)

        self.model_name = "Spatial SEIR with Brownian motion"
        self.grid_size = require_positive("grid_size", self.grid_size)
        population = require_positive("num_individuals", self.num_individuals)
        if population != int(population):
            raise ValueError(f"num_individuals must be an integer, got {self.num_individuals}")
        self.num_individuals = int(population)
        self.sigma = require_non_negative("sigma", self.sigma)
        self.beta = require_non_negative("beta", self.beta)
        if self.beta > 1.0:
            raise ValueError("beta is a per-contact probability and must not exceed 1")
        self.transmission_distance = require_positive("transmission_distance", self.transmission_distance)
        self.sigma_rate = require_non_negative("sigma_rate", self.sigma_rate)
        self.gamma = require_non_negative("gamma", self.gamma)
        self.v1 = require_non_negative("v1", self.v1)
        self.v2 = require_non_negative("v2", self.v2)
        self.isolation_duration = require_non_negative("isolation_duration", self.isolation_duration)
        self.days, self.dt = validate_time_settings(self.days, self.dt)
        infected = require_non_negative("initial_infected", self.initial_infected)
        if infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.initial_infected = int(infected)

        self.history: Optional[dict] = None
        if self.seed is not None:
            np.random.seed(int(self.seed))
        self.individuals: list[Individual] = self._initialise_population()

    # ------------------------------------------------------------------ setup
    def _initialise_population(self) -> list[Individual]:
        """Place individuals uniformly at random; infect a random subset."""
        n = self.num_individuals
        xs = np.random.uniform(0.0, self.grid_size, n)
        ys = np.random.uniform(0.0, self.grid_size, n)
        infected = set(np.random.choice(n, self.initial_infected, replace=False).tolist())
        return [
            Individual(xs[i], ys[i], "I" if i in infected else "S") for i in range(n)
        ]

    # --------------------------------------------------------------- dynamics
    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self) -> int:
        """Infect susceptible individuals near infectious ones.

        Only non-isolated infectious individuals transmit and only non-isolated
        susceptibles can be infected.  Newly infected individuals become "E".
        No movement or other state changes happen here.

        Returns:
            Number of new infections in this step.
        """
        sources = [ind for ind in self.individuals if ind.state == "I" and not ind.is_isolated]
        targets = [ind for ind in self.individuals if ind.state == "S" and not ind.is_isolated]
        if not sources or not targets or self.beta == 0.0:
            return 0

        sx = np.array([ind.x for ind in sources])
        sy = np.array([ind.y for ind in sources])
        newly_infected: list[Individual] = []
        for start in range(0, len(targets), TRANSMISSION_BLOCK):
            block = targets[start:start + TRANSMISSION_BLOCK]
            tx = np.array([ind.x for ind in block])
            ty = np.array([ind.y for ind in block])
            distances = np.hypot(tx[:, None] - sx[None, :], ty[:, None] - sy[None, :])
            escape_prob = self.beta * np.exp(-(distances / self.transmission_distance) ** 2)
            infection_prob = 1.0 - np.prod(1.0 - escape_prob, axis=1)
            draws = np.random.random(len(block))
            for idx in np.nonzero(draws < infection_prob)[0]:
                newly_infected.append(block[idx])

        for ind in newly_infected:
            ind.state = "E"
        return len(newly_infected)

    def state_counts(self) -> dict:
        """Count individuals in each health state and the number isolated."""
        counts = {"S": 0, "E": 0, "I": 0, "R": 0, "isolated": 0}
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                counts["isolated"] += 1
        return counts

    def run_simulation(
        self,
        snapshot_callback: Optional[Callable[[int, list], None]] = None,
    ) -> dict:
        """Simulate the epidemic from a fresh population.

        Args:
            snapshot_callback: optional function called as f(day, individuals)
                at the start of every day (used to draw animation frames).

        Returns:
            dict with arrays "time", "S", "E", "I", "R", "isolated" (length days + 1).
        """
        self.individuals = self._initialise_population()
        logger.info(
            "Running spatial model: %d individuals, %d days", self.num_individuals, self.days
        )
        history = {key: np.zeros(self.days + 1) for key in ("S", "E", "I", "R", "isolated")}
        for day in range(self.days + 1):
            counts = self.state_counts()
            for key in history:
                history[key][day] = counts[key]
            if snapshot_callback is not None:
                snapshot_callback(day, self.individuals)
            if day == self.days:
                break
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(
                    self.sigma_rate, self.gamma, self.v1, self.v2,
                    self.isolation_duration, self.dt,
                )
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
        history["time"] = np.arange(self.days + 1, dtype=float)
        self.history = history
        return history
