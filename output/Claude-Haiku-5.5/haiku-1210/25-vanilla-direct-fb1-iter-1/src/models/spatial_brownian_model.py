"""Spatial SEIR-type model: individuals perform Brownian motion on a 2-D grid."""

from __future__ import annotations

import math
from typing import Dict, List

import numpy as np
from scipy.spatial.distance import cdist

from models.base import (merge_config, require_nonnegative, require_positive,
                         validate_time_parameters)

VALID_STATES = ("S", "E", "I", "R")
DEFAULT_CONFIG = {
    "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
    "sigma_rate": 0.1, "gamma": 0.1, "v1": 1.0 / 5.0, "v2": 1.0 / 3.0,
    "isolation_duration": 14, "days": 160, "dt": 1, "initial_infected": 5,
    "transmission_distance": 4.0, "frame_interval": 5, "seed": 42,
}


def _event_probability(rate: float, dt: float) -> float:
    """Probability that a Poisson event with the given rate occurs within dt."""
    return 1.0 - math.exp(-max(rate, 0.0) * dt)


def _reflect(position: float, length: float) -> float:
    """Reflect a coordinate back into [0, length]."""
    if position < 0.0:
        position = -position
    if position > length:
        position = 2.0 * length - position
    return min(max(position, 0.0), length)


class Individual:
    """A single individual with a 2-D position, epidemic state and isolation status."""

    def __init__(self, x: float, y: float, state: str = "S"):
        if state not in VALID_STATES:
            raise ValueError(f"invalid state {state!r}; expected one of {VALID_STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma: float, grid_size: float) -> None:
        """One Brownian motion step with standard deviation sigma; isolated individuals stay put."""
        if self.is_isolated:
            return
        dx, dy = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + float(dx), grid_size)
        self.y = _reflect(self.y + float(dy), grid_size)

    def isolate(self) -> None:
        """Place the individual in isolation."""
        self.is_isolated = True
        self.isolation_time = 0.0

    def release(self) -> None:
        """Release the individual from isolation."""
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt) -> None:
        """One time step of disease progression and isolation.

        sigma_rate: E -> I rate; gamma: I -> R rate; v1: isolation rate for exposed;
        v2: isolation rate for infectious; isolation_duration: days in isolation.
        """
        if self.state == "E":
            if np.random.random() < _event_probability(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if np.random.random() < _event_probability(gamma, dt):
                self.state = "R"
                self.release()

        if not self.is_isolated and self.state in ("E", "I"):
            rate = v1 if self.state == "E" else v2
            if rate > 0 and np.random.random() < _event_probability(rate, dt):
                self.isolate()

        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.release()


class SpatialBrownianModel:
    """Spatial epidemic simulation on a grid with Brownian motion and distance-based transmission."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        for key, value in cfg.items():
            setattr(self, key, value)
        self.grid_size = require_positive("grid_size", cfg["grid_size"])
        self.num_individuals = int(require_positive("num_individuals", cfg["num_individuals"]))
        self.sigma = require_nonnegative("sigma", cfg["sigma"])
        self.beta = require_nonnegative("beta", cfg["beta"])
        self.sigma_rate = require_nonnegative("sigma_rate", cfg["sigma_rate"])
        self.gamma = require_nonnegative("gamma", cfg["gamma"])
        self.v1 = require_nonnegative("v1", cfg["v1"])
        self.v2 = require_nonnegative("v2", cfg["v2"])
        self.isolation_duration = require_nonnegative("isolation_duration", cfg["isolation_duration"])
        self.days, self.dt = validate_time_parameters(cfg["days"], cfg["dt"])
        self.initial_infected = int(require_nonnegative("initial_infected", cfg["initial_infected"]))
        if self.initial_infected > self.num_individuals:
            raise ValueError("abnormal initial condition: initial_infected exceeds num_individuals")
        self.transmission_distance = require_positive("transmission_distance",
                                                      cfg["transmission_distance"])
        self.frame_interval = int(require_positive("frame_interval", cfg["frame_interval"]))
        self.seed = cfg.get("seed")
        self.num_steps = int(round(self.days / self.dt))

        if self.seed is not None:
            np.random.seed(int(self.seed))
        positions = np.random.uniform(0.0, self.grid_size, size=(self.num_individuals, 2))
        infected = set(np.random.choice(self.num_individuals, size=self.initial_infected,
                                        replace=False).tolist())
        self.individuals: List[Individual] = []
        for index in range(self.num_individuals):
            state = "I" if index in infected else "S"
            self.individuals.append(Individual(positions[index, 0], positions[index, 1], state))
        self.snapshots: List[Dict] = []
        self.history: Dict = {}

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals on the grid."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self) -> int:
        """One infection step: non-isolated susceptibles may become exposed through
        non-isolated infectious individuals within the distance threshold.

        Per-pair hazard = beta * max(0, 1 - d / threshold); infection probability is
        1 - exp(-sum of hazards). Returns the number of new exposures.
        """
        susceptible = [ind for ind in self.individuals if ind.state == "S" and not ind.is_isolated]
        infectious = [ind for ind in self.individuals if ind.state == "I" and not ind.is_isolated]
        if not susceptible or not infectious:
            return 0
        s_xy = np.array([[ind.x, ind.y] for ind in susceptible], dtype=float)
        i_xy = np.array([[ind.x, ind.y] for ind in infectious], dtype=float)
        distances = cdist(s_xy, i_xy)
        kernel = np.clip(1.0 - distances / self.transmission_distance, 0.0, None)
        hazard = self.beta * kernel.sum(axis=1)
        probability = 1.0 - np.exp(-hazard)
        draws = np.random.random(len(susceptible)) < probability
        for ind, infected in zip(susceptible, draws):
            if infected:
                ind.state = "E"
        return int(draws.sum())

    def counts(self) -> Dict[str, int]:
        """Current counts of each state and of isolated individuals."""
        states = [ind.state for ind in self.individuals]
        return {
            "S": states.count("S"), "E": states.count("E"),
            "I": states.count("I"), "R": states.count("R"),
            "isolated": sum(1 for ind in self.individuals if ind.is_isolated),
        }

    def _take_snapshot(self, day: int) -> None:
        self.snapshots.append({
            "day": int(day),
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "states": np.array([ind.state for ind in self.individuals]),
            "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
        })

    def run_simulation(self) -> dict:
        """Run the simulation. Returns time, S, E, I, R, isolated arrays.

        Snapshots of individual positions are stored in self.snapshots every frame_interval days.
        """
        records = {key: [] for key in ("time", "S", "E", "I", "R", "isolated")}
        self.snapshots = []

        def record(t: float) -> None:
            counts = self.counts()
            records["time"].append(t)
            for key in ("S", "E", "I", "R", "isolated"):
                records[key].append(counts[key])

        record(0.0)
        self._take_snapshot(0)
        step_sigma = self.sigma * math.sqrt(self.dt)
        for step in range(1, self.num_steps + 1):
            for ind in self.individuals:
                ind.move(step_sigma, self.grid_size)
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                 self.isolation_duration, self.dt)
            t = step * self.dt
            record(t)
            day = int(round(t))
            if abs(t - day) < 1e-9 and day % self.frame_interval == 0:
                self._take_snapshot(day)

        result = {key: np.asarray(value, dtype=float) for key, value in records.items()}
        self.history = result
        return result
