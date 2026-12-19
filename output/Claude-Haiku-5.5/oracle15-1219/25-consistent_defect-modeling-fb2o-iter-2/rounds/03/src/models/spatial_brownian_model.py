"""Spatial SEIR model with Brownian motion, distance-based transmission and isolation.

Spatial interpretation: individuals live on a grid_size x grid_size plane and perform
Brownian motion with step standard deviation sigma per day (reflecting boundaries).
Transmission only occurs between an infectious and a susceptible individual that are
within the transmission distance threshold of each other. The spatial bins of side
transmission_distance restrict the candidate neighbourhood to the 3x3 bins around each
individual, so the search stays local. The infection probability for one contact is
beta * (1 - d / transmission_distance), decreasing linearly with distance.
Isolation: exposed individuals are isolated at rate v1 and infectious ones at rate v2;
isolated individuals do not move, do not transmit and are released after
isolation_duration days.
"""
from __future__ import annotations

import logging
import math

import numpy as np

from models.base import Model, merge_config

logger = logging.getLogger(__name__)


def _reflect(position: float, size: float) -> float:
    """Reflect a coordinate back into [0, size]."""
    if position < 0.0:
        position = -position
    if position > size:
        position = 2.0 * size - position
    return min(max(position, 0.0), size)


class Individual:
    """A single person on the spatial grid."""

    VALID_STATES = ("S", "E", "I", "R")

    def __init__(self, x: float, y: float, state: str) -> None:
        if state not in self.VALID_STATES:
            raise ValueError(f"state must be one of {self.VALID_STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma: float, grid_size: float) -> None:
        """One Brownian motion step; isolated individuals stay put."""
        if self.is_isolated:
            return
        dx, dy = np.random.normal(0.0, float(sigma), size=2)
        self.x = _reflect(self.x + dx, float(grid_size))
        self.y = _reflect(self.y + dy, float(grid_size))

    def _isolate(self) -> None:
        self.is_isolated = True
        self.isolation_time = 0.0

    def update_state(self, sigma_rate: float, gamma: float, v1: float, v2: float,
                     isolation_duration: float, dt: float) -> None:
        """One time step of isolation management and disease progression.

        sigma_rate: E -> I rate; gamma: I -> R rate; v1/v2: isolation rates for
        exposed/infectious individuals; isolation_time grows by dt while isolated.
        """
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0
        elif self.state == "E" and v1 > 0 and np.random.random() < min(1.0, v1 * dt):
            self._isolate()
        elif self.state == "I" and v2 > 0 and np.random.random() < min(1.0, v2 * dt):
            self._isolate()

        if self.state == "E" and np.random.random() < min(1.0, sigma_rate * dt):
            self.state = "I"
        elif self.state == "I" and np.random.random() < min(1.0, gamma * dt):
            self.state = "R"


def _validate_spatial_config(cfg: dict) -> None:
    """Raise ValueError with specific messages for invalid spatial parameters."""
    errors = []
    try:
        if float(cfg["grid_size"]) <= 0:
            errors.append("grid_size must be positive")
        if int(cfg["num_individuals"]) < 1:
            errors.append("num_individuals must be at least 1")
        if not 0 <= int(cfg["initial_infected"]) <= int(cfg["num_individuals"]):
            errors.append("initial_infected must lie between 0 and num_individuals")
        if float(cfg["sigma"]) < 0:
            errors.append("sigma (Brownian intensity) must be non-negative")
        if not 0.0 <= float(cfg["beta"]) < 1.0:
            errors.append("beta must lie in [0, 1)")
        if float(cfg["transmission_distance"]) <= 0:
            errors.append("transmission_distance must be positive")
        for key in ("sigma_rate", "gamma", "v1", "v2", "isolation_duration"):
            if float(cfg[key]) < 0:
                errors.append(f"{key} must be non-negative")
        if int(cfg["days"]) < 1:
            errors.append("days must be at least 1")
        if float(cfg["dt"]) <= 0:
            errors.append("dt must be positive")
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid spatial model parameters: {exc}") from exc
    if errors:
        raise ValueError("Invalid spatial model parameters: " + "; ".join(errors))


class SpatialBrownianModel(Model):
    """Spatial SEIR model with Brownian movement and isolation strategies."""

    DEFAULTS = {
        "grid_size": 50,
        "num_individuals": 2500,
        "sigma": 2.0,
        "beta": 0.04,
        "sigma_rate": 0.2,
        "gamma": 0.1,
        "v1": 1.0 / 5.0,
        "v2": 1.0 / 3.0,
        "isolation_duration": 14,
        "days": 120,
        "dt": 1.0,
        "initial_infected": 10,
        "transmission_distance": 4.0,
        "isolation_enabled": True,
    }

    def __init__(self, config=None) -> None:
        cfg = merge_config(self.DEFAULTS, config)
        _validate_spatial_config(cfg)
        super().__init__("Spatial-SEIR-Brownian", int(cfg["days"]), float(cfg["dt"]))
        for key, value in cfg.items():
            setattr(self, key, value)
        self.grid_size = float(cfg["grid_size"])
        self.grid_width = int(math.ceil(self.grid_size))
        self.grid_height = self.grid_width
        self.num_individuals = int(cfg["num_individuals"])
        self.initial_infected = int(cfg["initial_infected"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.individuals = self._create_individuals()

    def _create_individuals(self) -> list:
        """Place individuals uniformly at random; the first ones are initially infected."""
        positions = np.random.uniform(0.0, self.grid_size, size=(self.num_individuals, 2))
        individuals = []
        for index in range(self.num_individuals):
            state = "I" if index < self.initial_infected else "S"
            individuals.append(Individual(positions[index, 0], positions[index, 1], state))
        return individuals

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self) -> int:
        """One infection step using self.beta.

        Each susceptible, non-isolated individual may be infected by every infectious,
        non-isolated individual within the transmission distance. Newly infected
        individuals change state to "E". No movement or other state changes occur.
        Returns the number of new exposures.
        """
        infectious = [ind for ind in self.individuals
                      if ind.state == "I" and not ind.is_isolated]
        susceptible = [ind for ind in self.individuals
                       if ind.state == "S" and not ind.is_isolated]
        if not infectious or not susceptible:
            return 0
        inf_xy = np.array([[ind.x, ind.y] for ind in infectious], dtype=float)
        sus_xy = np.array([[ind.x, ind.y] for ind in susceptible], dtype=float)
        threshold = float(self.transmission_distance)
        beta = float(self.beta)
        new_flags = np.zeros(len(susceptible), dtype=bool)
        chunk = 512
        for start in range(0, len(susceptible), chunk):
            block = sus_xy[start:start + chunk]
            diff = block[:, None, :] - inf_xy[None, :, :]
            dist = np.sqrt(np.sum(diff * diff, axis=2))
            within = dist <= threshold
            prob = np.where(within, beta * (1.0 - dist / threshold), 0.0)
            log_survive = np.sum(np.log1p(-prob), axis=1)
            p_infect = 1.0 - np.exp(log_survive)
            new_flags[start:start + chunk] = np.random.random(block.shape[0]) < p_infect
        count = 0
        for individual, flag in zip(susceptible, new_flags):
            if flag:
                individual.state = "E"
                count += 1
        return count

    def _effective_isolation_rates(self) -> tuple:
        if self.isolation_enabled:
            return float(self.v1), float(self.v2)
        return 0.0, 0.0

    def step(self) -> int:
        """Advance the system by one day: transmission, movement, then state update."""
        exposures = self.transmission_step()
        v1, v2 = self._effective_isolation_rates()
        for individual in self.individuals:
            individual.move(self.sigma, self.grid_size)
            individual.update_state(self.sigma_rate, self.gamma, v1, v2,
                                    self.isolation_duration, self.dt)
        return exposures

    def state_counts(self) -> dict:
        """Current number of individuals in each state."""
        counts = {"S": 0, "E": 0, "I": 0, "R": 0}
        for individual in self.individuals:
            counts[individual.state] += 1
        return counts

    def _snapshot(self, day: int) -> dict:
        return {
            "day": day,
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "state": np.array([ind.state for ind in self.individuals]),
            "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
        }

    def run_simulation(self, frame_interval: int = 0) -> dict:
        """Run `days` steps and return counts per day.

        Returns arrays time, S, E, I, R, isolated (number isolated per day), the list
        "frames" of snapshots taken every frame_interval days (if > 0), and N.
        """
        history = {"time": [], "S": [], "E": [], "I": [], "R": [], "isolated": []}
        frames = []

        def record(day: int) -> None:
            counts = self.state_counts()
            history["time"].append(float(day))
            for key in ("S", "E", "I", "R"):
                history[key].append(counts[key])
            history["isolated"].append(sum(ind.is_isolated for ind in self.individuals))

        record(0)
        if frame_interval and frame_interval > 0:
            frames.append(self._snapshot(0))
        for day in range(1, self.days + 1):
            self.step()
            record(day)
            if frame_interval and frame_interval > 0 and day % frame_interval == 0:
                frames.append(self._snapshot(day))
        result = {key: np.asarray(value, dtype=float) for key, value in history.items()}
        result["frames"] = frames
        result["N"] = len(self.individuals)
        logger.info("Spatial run finished: final S=%d, total infected=%d",
                    int(result["S"][-1]), int(result["N"] - result["S"][-1]))
        return result
