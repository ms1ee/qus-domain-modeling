"""Spatial SEIR model with Brownian motion and isolation on a 2D grid.

Individuals move on a square grid of side grid_size with independent
Gaussian (Brownian) increments of standard deviation sigma per day. Infection
from an infectious individual to a susceptible one depends on their Euclidean
distance through p = beta * exp(-d / CONTACT_RADIUS). Exposed and infectious
individuals can be placed in isolation with daily probabilities v1 and v2;
isolated individuals neither move nor transmit and are released after
isolation_duration days.
"""

import math
from collections import Counter
from typing import Any, Dict, List, Optional

import numpy as np
from scipy.spatial.distance import cdist

from models.common import check_days, check_number, merge_config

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
    "initial_infected": 5,
}

CONTACT_RADIUS = 1.0  # spatial scale (grid units) of the transmission kernel


def _reflect(value: float, upper: float) -> float:
    """Reflect a coordinate back into [0, upper] at the grid boundary."""
    if value < 0.0:
        value = -value
    if value > upper:
        value = 2.0 * upper - value
    return min(max(value, 0.0), upper)


def _event_probability(rate: float, dt: float) -> float:
    """Probability that an event with the given per-day rate occurs in dt."""
    return 1.0 - math.exp(-max(rate, 0.0) * dt)


class Individual:
    """One person on the grid with a disease state and isolation status."""

    def __init__(self, x: float, y: float, state: str = "S"):
        if state not in VALID_STATES:
            raise ValueError(f"state must be one of {VALID_STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma: float, grid_size: float):
        """One Brownian motion step (one day). Isolated individuals stay put."""
        if self.is_isolated:
            return
        self.x = _reflect(self.x + np.random.normal(0.0, sigma), grid_size)
        self.y = _reflect(self.y + np.random.normal(0.0, sigma), grid_size)

    def update_state(self, sigma_rate: float, gamma: float, v1: float, v2: float,
                     isolation_duration: float, dt: float):
        """One time step of isolation management and disease progression.

        1. An isolated individual's isolation_time grows by dt; the isolation
           ends once isolation_duration is reached.
        2. E -> I with rate sigma_rate; I -> R with rate gamma.
        3. A non-isolated exposed individual is isolated with rate v1, and a
           non-isolated infectious individual with rate v2.
        """
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0

        if self.state == "E":
            if np.random.random() < _event_probability(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if np.random.random() < _event_probability(gamma, dt):
                self.state = "R"
                self.is_isolated = False
                self.isolation_time = 0.0

        if not self.is_isolated:
            if self.state == "E":
                rate = v1
            elif self.state == "I":
                rate = v2
            else:
                rate = 0.0
            if rate > 0.0 and np.random.random() < _event_probability(rate, dt):
                self.is_isolated = True
                self.isolation_time = 0.0


class SpatialBrownianModel:
    """Spatial SEIR simulation with Brownian movement and isolation strategies."""

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        cfg = merge_config(DEFAULT_CONFIG, config, allow_extra=True)
        for key, value in cfg.items():
            setattr(self, key, value)
        self.grid_size = check_number("grid_size", cfg["grid_size"], minimum=0, strict=True)
        self.num_individuals = int(check_number(
            "num_individuals", cfg["num_individuals"], minimum=0, strict=True))
        self.sigma = check_number("sigma", cfg["sigma"], minimum=0)
        self.beta = check_number("beta", cfg["beta"], minimum=0, maximum=1)
        self.sigma_rate = check_number("sigma_rate", cfg["sigma_rate"], minimum=0)
        self.gamma = check_number("gamma", cfg["gamma"], minimum=0)
        self.v1 = check_number("v1", cfg["v1"], minimum=0)
        self.v2 = check_number("v2", cfg["v2"], minimum=0)
        self.isolation_duration = check_number(
            "isolation_duration", cfg["isolation_duration"], minimum=0)
        self.days, self.dt = check_days(cfg["days"], cfg["dt"])
        self.initial_infected = int(check_number(
            "initial_infected", cfg["initial_infected"], minimum=0))
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.contact_radius = CONTACT_RADIUS
        self.individuals: List[Individual] = self._create_population()
        self.snapshots: List[Dict[str, np.ndarray]] = []

    def _create_population(self) -> List[Individual]:
        """Place individuals uniformly at random and seed the infection."""
        n = self.num_individuals
        xs = np.random.uniform(0.0, self.grid_size, n)
        ys = np.random.uniform(0.0, self.grid_size, n)
        states = ["S"] * n
        for index in np.random.choice(n, self.initial_infected, replace=False):
            states[int(index)] = "I"
        return [Individual(float(xs[i]), float(ys[i]), states[i]) for i in range(n)]

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self) -> int:
        """One infection step: susceptibles near infectious people become E.

        Only non-isolated people take part. Returns the number of new exposures.
        """
        sources = [ind for ind in self.individuals
                   if ind.state == "I" and not ind.is_isolated]
        targets = [ind for ind in self.individuals
                   if ind.state == "S" and not ind.is_isolated]
        if not sources or not targets or self.beta == 0.0:
            return 0
        source_xy = np.array([[ind.x, ind.y] for ind in sources])
        target_xy = np.array([[ind.x, ind.y] for ind in targets])
        distances = cdist(target_xy, source_xy)
        escape = np.prod(1.0 - self.beta * np.exp(-distances / self.contact_radius), axis=1)
        infection_probability = 1.0 - escape
        draws = np.random.random(len(targets)) < infection_probability
        new_exposures = 0
        for target, infected in zip(targets, draws):
            if infected:
                target.state = "E"
                new_exposures += 1
        return new_exposures

    def _count_states(self) -> Dict[str, int]:
        counts = Counter(ind.state for ind in self.individuals)
        return {state: counts.get(state, 0) for state in VALID_STATES}

    def _save_snapshot(self):
        self.snapshots.append({
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "state": np.array([ind.state for ind in self.individuals]),
            "isolated": np.array([ind.is_isolated for ind in self.individuals]),
        })

    def run_simulation(self) -> Dict[str, np.ndarray]:
        """Run the spatial simulation for the configured number of days.

        Returns arrays S, E, I, R, isolated (number isolated per day) and time.
        Position snapshots for every day are stored in self.snapshots.
        """
        self.snapshots = []
        series = {key: [] for key in ("S", "E", "I", "R", "isolated")}

        def record():
            counts = self._count_states()
            for state in VALID_STATES:
                series[state].append(counts[state])
            series["isolated"].append(sum(ind.is_isolated for ind in self.individuals))
            self._save_snapshot()

        record()
        for _ in range(self.days):
            self.transmission_step()
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
                ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                 self.isolation_duration, self.dt)
            record()

        result = {key: np.asarray(values, dtype=float) for key, values in series.items()}
        result["time"] = np.arange(self.days + 1, dtype=float)
        return result
