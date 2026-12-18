"""Spatial SEIR model with Brownian motion on a 2-D grid.

Individuals perform independent Brownian motion (Gaussian steps with standard
deviation sigma per day) on a grid_size x grid_size domain with reflecting walls.
Infection depends on the proximity of infectious individuals within the
transmission distance. Exposed and infectious individuals can be placed in
isolation (rates v1 and v2 per day, isolation lasting isolation_duration days);
isolated individuals neither move nor transmit or receive infection.
"""

import math
import random
from collections import defaultdict

import numpy as np

from validators import (
    check_time_step,
    require_non_negative,
    require_positive,
    require_positive_int,
    require_probability,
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
    "days": 120,
    "dt": 1.0,
    "initial_infected": 10,
    "frame_interval": 5,
    "seed": 42,
}

_rng = random.Random(42)


def set_random_seed(seed):
    """Reseed the module random generator used by individuals and the model."""
    global _rng
    _rng = random.Random(seed)


def _reflect(value, upper):
    """Reflect a coordinate back into [0, upper]."""
    if value < 0.0:
        value = -value
    elif value > upper:
        value = 2.0 * upper - value
    return min(max(value, 0.0), upper)


def _event_probability(rate, dt):
    """Probability that a Poisson event with the given rate occurs within dt."""
    if rate <= 0.0:
        return 0.0
    return 1.0 - math.exp(-rate * dt)


class Individual:
    """A single agent with a position, an epidemiological state and isolation status."""

    def __init__(self, x, y, state="S"):
        if state not in STATES:
            raise ValueError(f"state must be one of {STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0
        # States in which the individual has already been isolated once.
        self._isolated_states = set()

    def move(self, sigma, grid_size):
        """Perform one Brownian motion step; isolated individuals stay put."""
        if self.is_isolated or sigma <= 0.0:
            return
        self.x = _reflect(self.x + _rng.gauss(0.0, sigma), grid_size)
        self.y = _reflect(self.y + _rng.gauss(0.0, sigma), grid_size)

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """Advance isolation and disease progression by one time step of length dt.

        sigma_rate: E -> I rate; gamma: I -> R rate; v1/v2: isolation rates for
        exposed/infectious individuals; isolation_duration: days of isolation.
        """
        if dt <= 0:
            raise ValueError("dt must be positive")
        # Isolation timer and release.
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0
        else:
            rate = 0.0
            if self.state == "E":
                rate = v1
            elif self.state == "I":
                rate = v2
            if rate > 0.0 and self.state not in self._isolated_states:
                if _rng.random() < _event_probability(rate, dt):
                    self.is_isolated = True
                    self.isolation_time = 0.0
                    self._isolated_states.add(self.state)
        # Disease progression.
        if self.state == "E":
            if _rng.random() < _event_probability(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if _rng.random() < _event_probability(gamma, dt):
                self.state = "R"
                self.is_isolated = False
                self.isolation_time = 0.0


class SpatialBrownianModel:
    """Agent-based SEIR-type model with Brownian motion and isolation."""

    def __init__(self, config=None):
        self.config = dict(DEFAULT_CONFIG)
        if config:
            self.config.update(config)
        cfg = self.config
        self.grid_size = require_positive("grid_size", cfg["grid_size"])
        self.num_individuals = require_positive_int("num_individuals", cfg["num_individuals"])
        self.sigma = require_non_negative("sigma", cfg["sigma"])
        self.beta = require_probability("beta", cfg["beta"])
        self.transmission_distance = require_positive(
            "transmission_distance", cfg["transmission_distance"]
        )
        self.sigma_rate = require_non_negative("sigma_rate", cfg["sigma_rate"])
        self.gamma = require_non_negative("gamma", cfg["gamma"])
        self.v1 = require_non_negative("v1", cfg["v1"])
        self.v2 = require_non_negative("v2", cfg["v2"])
        self.isolation_duration = require_non_negative(
            "isolation_duration", cfg["isolation_duration"]
        )
        self.days = require_positive_int("days", cfg["days"])
        self.dt = check_time_step(cfg["dt"])
        self.initial_infected = require_positive_int(
            "initial_infected", cfg["initial_infected"], allow_zero=True
        )
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.frame_interval = require_positive_int("frame_interval", cfg["frame_interval"])
        self.seed = cfg.get("seed")
        self.individuals = []
        self.history = None
        self.snapshots = {}
        if self.seed is not None:
            set_random_seed(int(self.seed))
        self.reset()

    def reset(self):
        """Create the population with uniform random positions and initial infections."""
        self.individuals = [
            Individual(_rng.uniform(0.0, self.grid_size), _rng.uniform(0.0, self.grid_size), "S")
            for _ in range(self.num_individuals)
        ]
        for individual in _rng.sample(self.individuals, self.initial_infected):
            individual.state = "I"
        self.history = None
        self.snapshots = {}

    @staticmethod
    def calculate_distance(ind1, ind2):
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def _cell_of(self, individual):
        """Grid cell (of side transmission_distance) containing an individual."""
        radius = self.transmission_distance
        return (int(math.floor(individual.x / radius)), int(math.floor(individual.y / radius)))

    def transmission_step(self):
        """One infection step: each susceptible may become exposed through nearby
        infectious individuals. The per-contact probability is beta * (1 - d / R)
        for distance d < R, combined over all contacts. No other changes are made.
        """
        radius = self.transmission_distance
        infectious_cells = defaultdict(list)
        for individual in self.individuals:
            if individual.state == "I" and not individual.is_isolated:
                infectious_cells[self._cell_of(individual)].append(individual)
        newly_exposed = []
        for individual in self.individuals:
            if individual.state != "S" or individual.is_isolated:
                continue
            cx, cy = self._cell_of(individual)
            p_none = 1.0
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for source in infectious_cells.get((cx + dx, cy + dy), ()):
                        distance = self.calculate_distance(individual, source)
                        if distance < radius:
                            p_none *= 1.0 - self.beta * (1.0 - distance / radius)
            if p_none < 1.0 and _rng.random() < 1.0 - p_none:
                newly_exposed.append(individual)
        for individual in newly_exposed:
            individual.state = "E"

    def _advance(self, step_sigma, step_dt):
        """One full model step: movement, infection, then state updates."""
        for individual in self.individuals:
            individual.move(step_sigma, self.grid_size)
        self.transmission_step()
        for individual in self.individuals:
            individual.update_state(
                self.sigma_rate, self.gamma, self.v1, self.v2,
                self.isolation_duration, step_dt,
            )

    def _counts(self):
        """Count individuals per state and the number currently isolated."""
        counts = {state: 0 for state in STATES}
        counts["isolated"] = 0
        for individual in self.individuals:
            counts[individual.state] += 1
            if individual.is_isolated:
                counts["isolated"] += 1
        return counts

    def _take_snapshot(self, day):
        """Store positions and states of all individuals for animation frames."""
        self.snapshots[day] = {
            "x": np.array([ind.x for ind in self.individuals], dtype=float),
            "y": np.array([ind.y for ind in self.individuals], dtype=float),
            "state": np.array([ind.state for ind in self.individuals]),
            "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
        }

    def run_simulation(self):
        """Run the simulation for ``days`` days and return per-day counts.

        Returned keys: time, S, E, I, R, isolated (arrays), cumulative_infected
        (E + I + R per day), peak_infected and peak_day.
        """
        if self.seed is not None:
            set_random_seed(int(self.seed))
        self.reset()
        steps = max(1, int(round(1.0 / self.dt)))
        step_dt = 1.0 / steps
        step_sigma = self.sigma * math.sqrt(step_dt)
        records = [self._counts()]
        self._take_snapshot(0)
        for day in range(1, self.days + 1):
            for _ in range(steps):
                self._advance(step_sigma, step_dt)
            records.append(self._counts())
            if day % self.frame_interval == 0 or day == self.days:
                self._take_snapshot(day)
        history = {
            "time": np.arange(self.days + 1),
            "S": np.array([r["S"] for r in records], dtype=float),
            "E": np.array([r["E"] for r in records], dtype=float),
            "I": np.array([r["I"] for r in records], dtype=float),
            "R": np.array([r["R"] for r in records], dtype=float),
            "isolated": np.array([r["isolated"] for r in records], dtype=float),
        }
        history["cumulative_infected"] = history["E"] + history["I"] + history["R"]
        history["peak_infected"] = float(history["I"].max())
        history["peak_day"] = int(np.argmax(history["I"]))
        self.history = history
        return history
