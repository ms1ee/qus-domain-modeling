"""Spatial SEIR-type model with Brownian motion on a 2D grid.

Individuals move on a continuous square domain [0, grid_size) x [0, grid_size) with
Brownian increments (standard deviation ``sigma`` per day) and reflecting boundaries.
Transmission only occurs between a susceptible and an infectious individual that
share the same grid cell; within that cell the per-pair infection probability is
``beta * dt * (1 - d / transmission_distance)`` for distances ``d`` below the
transmission distance threshold.

Isolation: exposed individuals are isolated with rate ``v1`` and infectious individuals
with rate ``v2``. Isolated individuals do not move, neither infect nor get infected, and
are released after ``isolation_duration`` days.
"""
from __future__ import annotations

import logging
import math
from collections import defaultdict
from typing import Dict, List, Mapping, Optional

import numpy as np

from models._common import check_non_negative, check_time_parameters, is_real_number, raise_if_errors

logger = logging.getLogger(__name__)

VALID_STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "transmission_distance": 4.0,
    "sigma_rate": 0.1,
    "gamma": 0.1,
    "v1": 1.0 / 5.0,
    "v2": 1.0 / 3.0,
    "isolation_duration": 14,
    "isolation_enabled": True,
    "days": 160,
    "dt": 1.0,
    "initial_infected": 10,
    "frame_interval": 10,
    "seed": None,
}


def _event_occurs(rate: float, dt: float) -> bool:
    """Return True if a Poisson event with ``rate`` happens within time ``dt``."""
    if rate <= 0:
        return False
    probability = 1.0 - math.exp(-rate * dt)
    return bool(np.random.random() < probability)


def _reflect(position: float, size: float) -> float:
    """Reflect a coordinate back into [0, size] (reflecting boundary)."""
    period = 2.0 * size
    p = position % period
    if p > size:
        p = period - p
    return float(min(max(p, 0.0), size))


def _is_positive_integer(value) -> bool:
    return is_real_number(value) and float(value).is_integer() and value > 0


class Individual:
    """A single agent with a position, epidemiological state and isolation status."""

    def __init__(self, x, y, state: str = "S"):
        if state not in VALID_STATES:
            raise ValueError(f"[invalid value] state must be one of {VALID_STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma: float, grid_size: float) -> None:
        """Perform one Brownian motion step; isolated individuals stay still."""
        if self.is_isolated or sigma <= 0:
            return
        step = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + float(step[0]), grid_size)
        self.y = _reflect(self.y + float(step[1]), grid_size)

    def _start_isolation(self) -> None:
        self.is_isolated = True
        self.isolation_time = 0.0

    def _end_isolation(self) -> None:
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt) -> None:
        """One time step of disease progression and isolation.

        sigma_rate: E -> I rate; gamma: I -> R rate; v1: isolation rate for exposed;
        v2: isolation rate for infectious; isolation_duration in days.
        """
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._end_isolation()

        if self.state == "E":
            if _event_occurs(sigma_rate, dt):
                self.state = "I"
            elif not self.is_isolated and _event_occurs(v1, dt):
                self._start_isolation()
        elif self.state == "I":
            if _event_occurs(gamma, dt):
                self.state = "R"
                self._end_isolation()
            elif not self.is_isolated and _event_occurs(v2, dt):
                self._start_isolation()


class SpatialBrownianModel:
    """Agent-based spatial epidemic model driven by Brownian motion."""

    def __init__(self, config=None):
        cfg = self.validate_config(config)
        for key, value in cfg.items():
            setattr(self, key, value)
        self.days = int(cfg["days"])
        self.grid_size = int(cfg["grid_size"])
        self.num_individuals = int(cfg["num_individuals"])
        self.initial_infected = int(cfg["initial_infected"])
        self.frame_interval = int(cfg["frame_interval"])
        self.isolation_duration = float(cfg["isolation_duration"])
        self.steps_per_day = max(1, int(round(1.0 / float(cfg["dt"]))))
        self.step_dt = 1.0 / self.steps_per_day
        self.snapshots: List[dict] = []
        self.individuals: List[Individual] = []
        if self.seed is not None:
            np.random.seed(int(self.seed))
        self._initialize_population()

    @staticmethod
    def validate_config(config) -> dict:
        """Validate the configuration and return the merged parameter dictionary."""
        cfg = dict(DEFAULT_CONFIG)
        if config is not None:
            if not isinstance(config, Mapping):
                raise ValueError("[invalid value] config must be a mapping (dict) of parameters")
            cfg.update(config)
        errors: list = []
        for key in ("grid_size", "num_individuals", "frame_interval"):
            if not _is_positive_integer(cfg[key]):
                errors.append(f"[out-of-range parameter] {key} must be a positive integer, got {cfg[key]!r}")
        n_ok = _is_positive_integer(cfg["num_individuals"])
        init = cfg["initial_infected"]
        if not is_real_number(init) or not float(init).is_integer() or init < 0:
            errors.append(f"[out-of-range parameter] initial_infected must be a non-negative integer, got {init!r}")
        elif n_ok and init > cfg["num_individuals"]:
            errors.append(
                f"[out-of-range parameter] initial_infected={init} exceeds num_individuals={cfg['num_individuals']}"
            )
        check_non_negative(
            {
                "sigma": cfg["sigma"],
                "beta": cfg["beta"],
                "sigma_rate": cfg["sigma_rate"],
                "gamma": cfg["gamma"],
                "v1": cfg["v1"],
                "v2": cfg["v2"],
            },
            errors,
        )
        for key in ("isolation_duration", "transmission_distance"):
            if not is_real_number(cfg[key]):
                errors.append(f"[invalid value] {key} must be a finite number, got {cfg[key]!r}")
            elif cfg[key] <= 0:
                errors.append(f"[out-of-range parameter] {key} must be positive, got {cfg[key]}")
        check_time_parameters(cfg["days"], cfg["dt"], errors)
        raise_if_errors(errors)
        return cfg

    def _initialize_population(self) -> None:
        """Place individuals uniformly at random and infect the initial cases."""
        n = self.num_individuals
        positions = np.random.uniform(0.0, float(self.grid_size), size=(n, 2))
        if self.initial_infected > 0:
            infected = set(np.random.choice(n, size=self.initial_infected, replace=False).tolist())
        else:
            infected = set()
        self.individuals = [
            Individual(positions[i, 0], positions[i, 1], "I" if i in infected else "S") for i in range(n)
        ]

    def _cell(self, ind: Individual) -> tuple:
        """Return the integer grid cell (column, row) containing an individual."""
        cx = min(max(int(ind.x), 0), self.grid_size - 1)
        cy = min(max(int(ind.y), 0), self.grid_size - 1)
        return cx, cy

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals in grid units."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self) -> int:
        """Apply one infection step: infected susceptibles in the same cell become exposed.

        Returns the number of new exposures. States of other individuals are unchanged.
        """
        groups: Dict[tuple, dict] = defaultdict(lambda: {"S": [], "I": []})
        for ind in self.individuals:
            if ind.is_isolated:
                continue
            if ind.state == "S":
                groups[self._cell(ind)]["S"].append(ind)
            elif ind.state == "I":
                groups[self._cell(ind)]["I"].append(ind)

        threshold = float(self.transmission_distance)
        new_exposed = []
        for members in groups.values():
            if not members["S"] or not members["I"]:
                continue
            for susceptible in members["S"]:
                escape = 1.0
                for infectious in members["I"]:
                    d = self.calculate_distance(susceptible, infectious)
                    if d >= threshold:
                        continue
                    p = self.beta * self.step_dt * (1.0 - d / threshold)
                    p = min(max(p, 0.0), 1.0)
                    escape *= 1.0 - p
                if escape < 1.0 and np.random.random() < 1.0 - escape:
                    new_exposed.append(susceptible)

        for ind in new_exposed:
            ind.state = "E"
        return len(new_exposed)

    def _record(self, day: int, history: dict) -> None:
        counts = {"S": 0, "E": 0, "I": 0, "R": 0}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        for key in ("S", "E", "I", "R"):
            history[key][day] = counts[key]
        history["isolated"][day] = isolated

    def _take_snapshot(self, day: int) -> None:
        self.snapshots.append(
            {
                "day": int(day),
                "x": np.array([ind.x for ind in self.individuals], dtype=float),
                "y": np.array([ind.y for ind in self.individuals], dtype=float),
                "state": np.array([ind.state for ind in self.individuals]),
                "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
            }
        )

    def run_simulation(self) -> dict:
        """Run the stochastic simulation.

        Returns daily arrays "S", "E", "I", "R", "isolated" (number isolated) and
        "time". Snapshots of positions every ``frame_interval`` days are stored in
        ``self.snapshots``.
        """
        self.validate_config(self._config_view())
        self.snapshots = []
        days = self.days
        history = {k: np.zeros(days + 1, dtype=float) for k in ("S", "E", "I", "R", "isolated")}
        self._record(0, history)
        self._take_snapshot(0)

        enabled = bool(self.isolation_enabled)
        v1 = float(self.v1) if enabled else 0.0
        v2 = float(self.v2) if enabled else 0.0
        movement_sigma = float(self.sigma) * math.sqrt(self.step_dt)

        for day in range(1, days + 1):
            for _ in range(self.steps_per_day):
                for ind in self.individuals:
                    ind.move(movement_sigma, self.grid_size)
                for ind in self.individuals:
                    ind.update_state(
                        self.sigma_rate,
                        self.gamma,
                        v1,
                        v2,
                        self.isolation_duration,
                        self.step_dt,
                    )
                self.transmission_step()
            self._record(day, history)
            if day % self.frame_interval == 0 or day == days:
                self._take_snapshot(day)

        history["time"] = np.arange(days + 1, dtype=float)
        return history

    def _config_view(self) -> dict:
        """Current parameter values as a configuration dictionary."""
        keys = list(DEFAULT_CONFIG.keys())
        return {k: getattr(self, k) for k in keys}
