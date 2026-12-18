"""Spatial SEIR model with Brownian motion on a 2D grid.

Individuals move on a square grid (reflecting boundaries) following Brownian
motion. An infectious individual can infect a susceptible individual when their
Euclidean distance d is within the transmission distance threshold; the
infection probability is beta * (1 - d / threshold) per infectious contact.
Isolation strategies: exposed individuals are isolated at rate v1 and infectious
individuals at rate v2; isolated individuals do not move, do not transmit and
are released after ``isolation_duration`` days.
"""

import logging
import math
import random
from collections import defaultdict

import numpy as np

from models.common import (merge_config, require_days, require_int,
                           require_nonnegative, require_number, require_positive,
                           steps_per_day)

logger = logging.getLogger(__name__)

VALID_STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "transmission_threshold": 4.0,
    "sigma_rate": 0.2,
    "gamma": 0.1,
    "v1": 1.0 / 5.0,
    "v2": 1.0 / 3.0,
    "isolation_duration": 14,
    "days": 100,
    "dt": 1.0,
    "initial_infected": 10,
    "seed": 42,
}


def _reflect(value: float, upper: float) -> float:
    """Reflect a coordinate back into [0, upper] at the boundaries."""
    if upper <= 0:
        return 0.0
    period = 2.0 * upper
    v = math.fmod(value, period)
    if v < 0:
        v += period
    if v > upper:
        v = period - v
    return v


class Individual:
    """A single individual moving on the grid with an epidemiological state."""

    def __init__(self, x: float, y: float, state: str = "S"):
        if state not in VALID_STATES:
            raise ValueError(f"state must be one of {VALID_STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma: float, grid_size: float) -> None:
        """One Brownian motion step; isolated individuals do not move."""
        if self.is_isolated or sigma <= 0:
            return
        self.x = _reflect(self.x + random.gauss(0.0, sigma), grid_size)
        self.y = _reflect(self.y + random.gauss(0.0, sigma), grid_size)

    def _isolate(self) -> None:
        self.is_isolated = True
        self.isolation_time = 0.0

    def _release(self) -> None:
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate: float, gamma: float, v1: float, v2: float,
                     isolation_duration: float, dt: float) -> None:
        """One time step of disease progression and isolation management."""
        # Disease progression: E -> I at sigma_rate, I -> R at gamma.
        if self.state == "E" and random.random() < min(1.0, sigma_rate * dt):
            self.state = "I"
        elif self.state == "I" and random.random() < min(1.0, gamma * dt):
            self.state = "R"

        # Isolation management.
        if self.is_isolated:
            self.isolation_time += dt
            if self.state == "R" or self.isolation_time >= isolation_duration:
                self._release()
        elif self.state == "E" and v1 > 0 and random.random() < min(1.0, v1 * dt):
            self._isolate()
        elif self.state == "I" and v2 > 0 and random.random() < min(1.0, v2 * dt):
            self._isolate()


class SpatialBrownianModel:
    """Agent-based SEIR model on a 2D grid with Brownian movement."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.name = "SpatialSEIR"
        self.grid_size = require_positive("grid_size", cfg["grid_size"])
        self.num_individuals = require_int("num_individuals", cfg["num_individuals"], 1)
        self.sigma = require_nonnegative("Brownian intensity sigma", cfg["sigma"])
        self.beta = require_nonnegative("transmission rate beta", cfg["beta"])
        if self.beta > 1:
            raise ValueError("transmission rate beta must not exceed 1")
        self.transmission_threshold = require_positive("transmission_threshold",
                                                       cfg["transmission_threshold"])
        self.sigma_rate = require_nonnegative("sigma_rate", cfg["sigma_rate"])
        self.gamma = require_nonnegative("gamma", cfg["gamma"])
        self.v1 = require_nonnegative("v1", cfg["v1"])
        self.v2 = require_nonnegative("v2", cfg["v2"])
        self.isolation_duration = require_positive("isolation_duration",
                                                   cfg["isolation_duration"])
        self.days = require_days(cfg["days"])
        self.dt = require_number("time step dt", cfg["dt"])
        self.steps_per_day = steps_per_day(self.dt)
        self.initial_infected = require_int("initial_infected", cfg["initial_infected"], 0)
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")

        seed = cfg.get("seed")
        if seed is not None:
            random.seed(int(seed))
        for key, value in cfg.items():
            if not hasattr(self, key):
                setattr(self, key, value)

        self.individuals = self._create_population()
        self.history = None

    def _create_population(self) -> list:
        """Place individuals uniformly at random and seed the initial infections."""
        g = self.grid_size
        people = [Individual(random.uniform(0.0, g), random.uniform(0.0, g), "S")
                  for _ in range(self.num_individuals)]
        for idx in random.sample(range(self.num_individuals), self.initial_infected):
            people[idx].state = "I"
        return people

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_probability(self, distance: float) -> float:
        """Per-contact infection probability at a given distance.

        Returns beta * (1 - d / threshold) for d <= threshold, and 0 otherwise.
        """
        if distance > self.transmission_threshold:
            return 0.0
        return self.beta * (1.0 - distance / self.transmission_threshold)

    def _bucket(self, ind: Individual) -> tuple:
        """Bucket index with bucket side equal to the transmission threshold."""
        size = self.transmission_threshold
        return (int(ind.x // size), int(ind.y // size))

    def transmission_step(self) -> None:
        """One infection step: each susceptible (not isolated) individual becomes
        exposed with probability 1 - prod(1 - p_k) over all infectious, non-isolated
        individuals k within the transmission distance threshold."""
        sources = [ind for ind in self.individuals
                   if ind.state == "I" and not ind.is_isolated]
        if not sources:
            return
        buckets = defaultdict(list)
        for src in sources:
            buckets[self._bucket(src)].append(src)

        newly_exposed = []
        for sus in self.individuals:
            if sus.state != "S" or sus.is_isolated:
                continue
            bx, by = self._bucket(sus)
            escape = 1.0
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for src in buckets.get((bx + dx, by + dy), ()):
                        dist = self.calculate_distance(sus, src)
                        prob = self.transmission_probability(dist)
                        if prob > 0:
                            escape *= (1.0 - prob)
            if random.random() < 1.0 - escape:
                newly_exposed.append(sus)
        for ind in newly_exposed:
            ind.state = "E"

    def _snapshot(self, history: dict, index: int) -> None:
        """Record state counts and isolated count at a given day index."""
        counts = {state: 0 for state in VALID_STATES}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        for state in VALID_STATES:
            history[state][index] = counts[state]
        history["isolated"][index] = isolated

    def run_simulation(self, frame_callback=None) -> dict:
        """Run the simulation.

        frame_callback(day, model), if given, is called on day 0 and after each
        day (used to render spatial frames). Returns arrays "time", "S", "E",
        "I", "R", "isolated" with one value per day.
        """
        size = self.days + 1
        history = {key: np.zeros(size) for key in ("S", "E", "I", "R", "isolated")}
        history["time"] = np.arange(size, dtype=float)
        h = 1.0 / self.steps_per_day
        sigma_step = self.sigma * math.sqrt(h)

        self._snapshot(history, 0)
        if frame_callback is not None:
            frame_callback(0, self)

        for day in range(1, self.days + 1):
            for _ in range(self.steps_per_day):
                self.transmission_step()
                for ind in self.individuals:
                    ind.move(sigma_step, self.grid_size)
                    ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                     self.isolation_duration, h)
            self._snapshot(history, day)
            if frame_callback is not None:
                frame_callback(day, self)

        self.history = history
        logger.info("Spatial simulation finished: %d days, %d individuals",
                    self.days, self.num_individuals)
        return history
