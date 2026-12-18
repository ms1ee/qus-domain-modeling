"""Spatial SEIR model with Brownian motion and isolation strategies.

Individuals live on a square grid [0, grid_size] x [0, grid_size]. Each day
every non-isolated individual performs a Brownian step with standard
deviation ``sigma``, reflected at the borders. Infection of a susceptible
individual depends on distance to infectious individuals through the kernel
exp(-d^2 / (2 * CONTACT_SCALE^2)). Exposed and infectious individuals may be
isolated with rates v1 and v2; isolation lasts ``isolation_duration`` days.
"""

from __future__ import annotations

import math
from typing import Dict, List, Optional

import numpy as np

from models.base import check_non_negative, check_positive_int, merge_config

CONTACT_SCALE = 1.0
VALID_STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "sigma_rate": 0.2,
    "gamma": 0.1,
    "v1": 0.2,
    "v2": 1.0 / 3.0,
    "isolation_duration": 14,
    "days": 160,
    "dt": 1.0,
    "initial_infected": 10,
    "seed": None,
}


def _event_occurs(rate: float, dt: float) -> bool:
    """Bernoulli trial with probability 1 - exp(-rate * dt)."""
    if rate <= 0:
        return False
    probability = -math.expm1(-rate * dt)
    return bool(np.random.random() < probability)


def _reflect(position: float, upper: float) -> float:
    """Reflect a coordinate back into [0, upper]."""
    value = abs(position)
    if value > upper:
        value = 2.0 * upper - value
    return min(max(value, 0.0), upper)


class Individual:
    """One person on the spatial grid.

    Attributes:
        x, y: coordinates.
        state: "S", "E", "I" or "R".
        is_isolated: True while the person is in isolation.
        isolation_time: days spent in the current isolation episode.
        has_been_isolated: True once the person has ever been isolated
            (prevents repeated isolation episodes).
    """

    def __init__(self, x: float, y: float, state: str) -> None:
        if state not in VALID_STATES:
            raise ValueError(f"invalid health state {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0
        self.has_been_isolated = False

    def move(self, sigma: float, grid_size: float) -> None:
        """One Brownian motion step; isolated individuals stay still."""
        if self.is_isolated:
            return
        if sigma < 0:
            raise ValueError("sigma must be non-negative")
        step_x, step_y = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + float(step_x), float(grid_size))
        self.y = _reflect(self.y + float(step_y), float(grid_size))

    def _release(self) -> None:
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate: float, gamma: float, v1: float,
                     v2: float, isolation_duration: float, dt: float) -> None:
        """One time step of health-state progression and isolation.

        Args:
            sigma_rate: E -> I rate.
            gamma: I -> R rate.
            v1: isolation rate for exposed individuals.
            v2: isolation rate for infectious individuals.
            isolation_duration: isolation length in days.
            dt: time step in days.
        """
        if self.state == "E" and _event_occurs(sigma_rate, dt):
            self.state = "I"
        elif self.state == "I" and _event_occurs(gamma, dt):
            self.state = "R"

        if self.state == "R":
            self._release()
            return

        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release()
            return

        if self.has_been_isolated:
            return
        if self.state == "E":
            rate = v1
        elif self.state == "I":
            rate = v2
        else:
            return
        if _event_occurs(rate, dt):
            self.is_isolated = True
            self.isolation_time = 0.0
            self.has_been_isolated = True


class SpatialBrownianModel:
    """Agent-based spatial SEIR model driven by Brownian motion.

    Config keys: grid_size, num_individuals, sigma, beta, sigma_rate, gamma,
    v1, v2, isolation_duration, days, dt (must be 1: one day per step),
    initial_infected, seed (optional). Every config value is also set as an
    attribute of the same name.
    """

    def __init__(self, config=None) -> None:
        cfg = merge_config(DEFAULT_CONFIG, config)
        validated = {
            "grid_size": check_positive_int("grid_size", cfg["grid_size"]),
            "num_individuals": check_positive_int("num_individuals",
                                                  cfg["num_individuals"]),
            "sigma": check_non_negative("sigma", cfg["sigma"]),
            "beta": check_non_negative("beta", cfg["beta"]),
            "sigma_rate": check_non_negative("sigma_rate", cfg["sigma_rate"]),
            "gamma": check_non_negative("gamma", cfg["gamma"]),
            "v1": check_non_negative("v1", cfg["v1"]),
            "v2": check_non_negative("v2", cfg["v2"]),
            "isolation_duration": check_non_negative("isolation_duration",
                                                     cfg["isolation_duration"]),
            "days": check_positive_int("days", cfg["days"]),
            "dt": check_non_negative("dt", cfg["dt"]),
            "initial_infected": int(check_non_negative("initial_infected",
                                                       cfg["initial_infected"])),
        }
        if abs(validated["dt"] - 1.0) > 1e-12 or validated["dt"] <= 0:
            raise ValueError("the spatial model advances one day per step; dt must be 1")
        if validated["initial_infected"] > validated["num_individuals"]:
            raise ValueError("initial_infected cannot exceed num_individuals")
        for key, value in cfg.items():
            setattr(self, key, validated.get(key, value))

        if self.seed is not None:
            np.random.seed(int(self.seed))
        self.individuals: List[Individual] = self._create_individuals()

    def _create_individuals(self) -> List[Individual]:
        """Place individuals uniformly at random; initial infections are 'I'."""
        n = self.num_individuals
        positions = np.random.uniform(0.0, float(self.grid_size), size=(n, 2))
        infected_idx = set(np.random.choice(n, self.initial_infected,
                                            replace=False).tolist())
        people = []
        for i in range(n):
            state = "I" if i in infected_idx else "S"
            people.append(Individual(positions[i, 0], positions[i, 1], state))
        return people

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self) -> None:
        """Infect susceptible, non-isolated individuals near infectious ones.

        For each susceptible individual the hazard is
        beta * sum_j exp(-d_ij^2 / (2 * CONTACT_SCALE^2)) over non-isolated
        infectious individuals j; infection probability is 1 - exp(-hazard).
        Newly infected individuals become "E".
        """
        if not self.individuals:
            return
        states = np.array([ind.state for ind in self.individuals])
        isolated = np.array([ind.is_isolated for ind in self.individuals], dtype=bool)
        xs = np.array([ind.x for ind in self.individuals])
        ys = np.array([ind.y for ind in self.individuals])

        sources = np.flatnonzero((states == "I") & ~isolated)
        susceptible = np.flatnonzero((states == "S") & ~isolated)
        if sources.size == 0 or susceptible.size == 0:
            return

        dx = xs[susceptible][:, None] - xs[sources][None, :]
        dy = ys[susceptible][:, None] - ys[sources][None, :]
        kernel = np.exp(-(dx * dx + dy * dy) / (2.0 * CONTACT_SCALE ** 2))
        hazard = self.beta * kernel.sum(axis=1)
        probability = -np.expm1(-hazard)
        draws = np.random.random(susceptible.size)
        for idx in susceptible[draws < probability]:
            self.individuals[int(idx)].state = "E"

    def _counts(self) -> Dict[str, int]:
        counts = {"S": 0, "E": 0, "I": 0, "R": 0, "isolated": 0}
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                counts["isolated"] += 1
        return counts

    def _snapshot(self, day: int) -> dict:
        return {
            "day": day,
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "states": np.array([ind.state for ind in self.individuals]),
            "isolated": np.array([ind.is_isolated for ind in self.individuals],
                                 dtype=bool),
        }

    def run_simulation(self, frame_interval: int = 0) -> dict:
        """Run the agent-based simulation.

        Args:
            frame_interval: if > 0, store a position snapshot every
                ``frame_interval`` days (day 0 included).

        Returns:
            dict with arrays "time", "S", "E", "I", "R", "isolated" (one value
            per day, day 0 to ``days``) and "frames" (list of snapshot dicts).
        """
        if frame_interval < 0:
            raise ValueError("frame_interval must be non-negative")
        days = int(self.days)
        history = {key: np.zeros(days + 1)
                   for key in ("S", "E", "I", "R", "isolated")}
        history["time"] = np.arange(days + 1, dtype=float)
        frames: List[dict] = []

        def record(day: int) -> None:
            counts = self._counts()
            for key in ("S", "E", "I", "R", "isolated"):
                history[key][day] = counts[key]
            if frame_interval > 0 and day % frame_interval == 0:
                frames.append(self._snapshot(day))

        record(0)
        for day in range(1, days + 1):
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                 self.isolation_duration, self.dt)
            record(day)
        history["frames"] = frames
        return history
