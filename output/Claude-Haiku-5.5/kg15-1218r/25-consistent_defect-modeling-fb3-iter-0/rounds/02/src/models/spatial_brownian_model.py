"""Spatial SEIR model on a 2-D grid with Brownian motion and isolation.

Individuals perform independent Brownian motion on a grid_size x grid_size
domain. Infection can only pass between susceptible and infectious
individuals that are located within ``distance_threshold`` grid units of each
other (interaction is local on the grid). Isolated individuals neither move
nor take part in transmission.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional

import numpy as np

from .parameter_validator import ParameterValidator

STATES = ("S", "E", "I", "R")
STATE_CODES = {"S": 0, "E": 1, "I": 2, "R": 3}

DEFAULT_CONFIG: Dict[str, Any] = {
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
    "distance_threshold": 4.0,
}


def _reflect(value: float, upper: float) -> float:
    """Reflect a coordinate back into [0, upper]."""
    if value < 0.0:
        value = -value
    if value > upper:
        value = 2.0 * upper - value
    return min(max(value, 0.0), upper)


class Individual:
    """A single person located on the grid."""

    def __init__(self, x: float, y: float, state: str = "S") -> None:
        if state not in STATES:
            raise ValueError(f"invalid individual state {state!r}; expected one of {STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma: float, grid_size: float) -> None:
        """One Brownian motion step; isolated individuals stay still."""
        if self.is_isolated or sigma <= 0:
            return
        dx, dy = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + float(dx), grid_size)
        self.y = _reflect(self.y + float(dy), grid_size)

    def _release(self) -> None:
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate: float, gamma: float, v1: float, v2: float,
                     isolation_duration: float, dt: float) -> None:
        """One time step of state progression and isolation management.

        The day on which isolation starts counts as the first isolation day
        (isolation_time = dt); the individual is released once isolation_time
        reaches isolation_duration.

        Args:
            sigma_rate: E -> I rate (per day).
            gamma: I -> R rate (per day).
            v1: isolation rate for exposed individuals (per day).
            v2: isolation rate for infectious individuals (per day).
            isolation_duration: length of an isolation episode (days).
            dt: time step (days).
        """
        # State progression.
        if self.state == "E":
            if np.random.random() < min(1.0, sigma_rate * dt):
                self.state = "I"
        elif self.state == "I":
            if np.random.random() < min(1.0, gamma * dt):
                self.state = "R"

        # Recovered individuals leave isolation.
        if self.state == "R":
            self._release()
            return

        # Ongoing isolation: accumulate time and release when the episode ends.
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release()
            return

        # Start of isolation for exposed (v1) or infectious (v2) individuals.
        if self.state == "E":
            rate = v1
        elif self.state == "I":
            rate = v2
        else:
            return
        if np.random.random() < min(1.0, rate * dt):
            self.is_isolated = True
            self.isolation_time = dt
            if self.isolation_time >= isolation_duration:
                self._release()


class SpatialBrownianModel:
    """Spatial SEIR simulation with Brownian movement and isolation."""

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        user_cfg = dict(config or {})
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(user_cfg)
        result = ParameterValidator().validate_spatial(cfg)
        if not result.is_valid:
            raise ValueError(f"invalid spatial model parameters: {result.error_message}")
        if int(cfg["initial_infected"]) > int(cfg["num_individuals"]):
            raise ValueError("initial_infected cannot exceed num_individuals")
        for key, value in cfg.items():
            setattr(self, key, value)
        self.num_individuals = int(cfg["num_individuals"])
        self.initial_infected = int(cfg["initial_infected"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.individuals: List[Individual] = self._create_population()
        self.frames: List[Dict[str, np.ndarray]] = []
        self.history: Dict[str, np.ndarray] = {}

    def _create_population(self) -> List[Individual]:
        """Place individuals uniformly at random; the first ones are infected."""
        xs = np.random.uniform(0.0, self.grid_size, self.num_individuals)
        ys = np.random.uniform(0.0, self.grid_size, self.num_individuals)
        individuals = []
        for idx in range(self.num_individuals):
            state = "I" if idx < self.initial_infected else "S"
            individuals.append(Individual(xs[idx], ys[idx], state))
        return individuals

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals in grid units."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self) -> None:
        """One infection step: susceptibles near infectious individuals become E.

        The probability of infection from each infectious neighbour within
        ``distance_threshold`` is beta * (1 - d / threshold); the individual's
        total probability is 1 - prod(1 - p_k).
        """
        susceptible = [ind for ind in self.individuals
                       if ind.state == "S" and not ind.is_isolated]
        infectious = [ind for ind in self.individuals
                      if ind.state == "I" and not ind.is_isolated]
        if not susceptible or not infectious:
            return
        s_x = np.array([ind.x for ind in susceptible])
        s_y = np.array([ind.y for ind in susceptible])
        i_x = np.array([ind.x for ind in infectious])
        i_y = np.array([ind.y for ind in infectious])
        dist = np.hypot(s_x[:, None] - i_x[None, :], s_y[:, None] - i_y[None, :])
        threshold = float(self.distance_threshold)
        prob = np.where(dist <= threshold, float(self.beta) * (1.0 - dist / threshold), 0.0)
        prob = np.clip(prob, 0.0, 1.0)
        p_infect = 1.0 - np.prod(1.0 - prob, axis=1)
        draws = np.random.random(len(susceptible)) < p_infect
        for ind, hit in zip(susceptible, draws):
            if hit:
                ind.state = "E"

    def _record(self, counts: Dict[str, List[int]], isolated: List[int]) -> None:
        """Store a snapshot of positions and states for the current day."""
        codes = np.array([STATE_CODES[ind.state] for ind in self.individuals], dtype=np.int8)
        xs = np.array([ind.x for ind in self.individuals])
        ys = np.array([ind.y for ind in self.individuals])
        iso = np.array([ind.is_isolated for ind in self.individuals], dtype=bool)
        self.frames.append({"x": xs, "y": ys, "state": codes, "isolated": iso})
        for state in STATES:
            counts[state].append(int(np.sum(codes == STATE_CODES[state])))
        isolated.append(int(iso.sum()))

    def run_simulation(self) -> Dict[str, np.ndarray]:
        """Run the spatial simulation for ``days`` days.

        Returns:
            dict of numpy arrays "S", "E", "I", "R", "isolated", "time".
        """
        self.frames = []
        counts: Dict[str, List[int]] = {s: [] for s in STATES}
        isolated: List[int] = []
        self._record(counts, isolated)
        for _ in range(self.days):
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                 self.isolation_duration, self.dt)
            self._record(counts, isolated)
        self.history = {s: np.asarray(counts[s], dtype=float) for s in STATES}
        self.history["isolated"] = np.asarray(isolated, dtype=float)
        self.history["time"] = np.arange(self.days + 1, dtype=float)
        return dict(self.history)
