"""Spatial SEIR-type model: individuals perform Brownian motion on a 2-D grid."""

from __future__ import annotations

import math
from collections import defaultdict
from typing import Dict, List, Optional

import numpy as np

from models.base import check_days, check_dt, check_nonnegative, check_positive, merge_config

HEALTH_STATES = ("S", "E", "I", "R")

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
    "initial_infected": 50,
    "transmission_distance_threshold": 4.0,
    "seed": 42,
}

_rng = np.random.default_rng()


def set_random_seed(seed: Optional[int] = None) -> None:
    """Re-seed the module random generator used by individuals and the model."""
    global _rng
    _rng = np.random.default_rng(seed)


def _probability(rate: float, dt: float) -> float:
    """Probability of a rate-driven event within one time step of length dt."""
    return 1.0 - math.exp(-rate * dt)


def _reflect(position: float, upper: float) -> float:
    """Reflect a coordinate back into [0, upper] at the domain boundaries."""
    period = 2.0 * upper
    folded = position % period
    if folded > upper:
        folded = period - folded
    return min(max(folded, 0.0), upper - 1e-9)


class Individual:
    """One person on the grid with a health state and optional isolation."""

    def __init__(self, x: float, y: float, state: str = "S") -> None:
        if state not in HEALTH_STATES:
            raise ValueError(f"state must be one of {HEALTH_STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def cell(self) -> tuple:
        """Integer grid cell containing the individual."""
        return int(math.floor(self.x)), int(math.floor(self.y))

    def move(self, sigma: float, grid_size: float) -> None:
        """One Brownian motion step with standard deviation ``sigma``.

        Isolated individuals stay put. Positions reflect at the grid boundaries.
        """
        if self.is_isolated or sigma <= 0:
            return
        dx, dy = _rng.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + dx, grid_size)
        self.y = _reflect(self.y + dy, grid_size)

    def _end_isolation(self) -> None:
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(
        self,
        sigma_rate: float,
        gamma: float,
        v1: float,
        v2: float,
        isolation_duration: float,
        dt: float,
    ) -> None:
        """One time step of disease progression and isolation management.

        * E -> I with rate ``sigma_rate``; I -> R with rate ``gamma``.
        * Exposed individuals are isolated with rate ``v1``; infectious with rate ``v2``.
        * ``isolation_time`` grows by ``dt`` per call while isolated; isolation ends
          after ``isolation_duration`` days or on recovery.
        """
        if self.state == "E":
            if _rng.random() < _probability(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if _rng.random() < _probability(gamma, dt):
                self.state = "R"

        if self.state == "R":
            self._end_isolation()
            return

        if not self.is_isolated:
            if self.state == "E":
                rate = v1
            elif self.state == "I":
                rate = v2
            else:
                rate = 0.0
            if rate > 0 and _rng.random() < _probability(rate, dt):
                self.is_isolated = True
                self.isolation_time = 0.0

        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._end_isolation()


class SpatialBrownianModel:
    """Agent-based spatial epidemic model on a square grid with Brownian movement.

    Transmission only occurs between non-isolated individuals located in the same
    grid cell whose Euclidean distance does not exceed
    ``transmission_distance_threshold``. Each such infectious-susceptible pair
    transmits with probability ``beta``.
    """

    def __init__(self, config: Optional[dict] = None) -> None:
        cfg = merge_config(DEFAULT_CONFIG, config)
        if config is not None and "initial_infected" not in config:
            # Default seed count cannot exceed the population of a small custom run.
            population = int(float(cfg["num_individuals"]))
            cfg["initial_infected"] = min(DEFAULT_CONFIG["initial_infected"], max(population, 0))
        self.grid_size = self._check_int("grid_size", cfg["grid_size"])
        self.num_individuals = self._check_int("num_individuals", cfg["num_individuals"])
        self.sigma = check_nonnegative("sigma", cfg["sigma"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        if self.beta > 1.0:
            raise ValueError("beta is a per-contact probability and must be in [0, 1]")
        self.sigma_rate = check_nonnegative("sigma_rate", cfg["sigma_rate"])
        self.gamma = check_nonnegative("gamma", cfg["gamma"])
        self.v1 = check_nonnegative("v1", cfg["v1"])
        self.v2 = check_nonnegative("v2", cfg["v2"])
        self.isolation_duration = check_nonnegative(
            "isolation_duration", cfg["isolation_duration"]
        )
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])
        self.initial_infected = self._check_int("initial_infected", cfg["initial_infected"])
        if not 0 <= self.initial_infected <= self.num_individuals:
            raise ValueError("initial_infected must be between 0 and num_individuals")
        self.transmission_distance_threshold = check_positive(
            "transmission_distance_threshold", cfg["transmission_distance_threshold"]
        )
        self.seed = cfg.get("seed")
        if self.seed is not None:
            set_random_seed(int(self.seed))
        self.individuals: List[Individual] = self._create_individuals()

    @staticmethod
    def _check_int(name: str, value) -> int:
        number = check_nonnegative(name, value)
        if not float(number).is_integer():
            raise ValueError(f"{name} must be an integer, got {value!r}")
        return int(number)

    def _create_individuals(self) -> List[Individual]:
        """Place individuals uniformly at random; a random subset is infected."""
        xs = _rng.uniform(0.0, self.grid_size, self.num_individuals)
        ys = _rng.uniform(0.0, self.grid_size, self.num_individuals)
        infected = set(
            _rng.choice(self.num_individuals, size=self.initial_infected, replace=False).tolist()
        )
        return [
            Individual(xs[k], ys[k], "I" if k in infected else "S")
            for k in range(self.num_individuals)
        ]

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals in grid units."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self) -> int:
        """One infection step: infected susceptibles become exposed ("E").

        A susceptible is exposed with probability ``beta`` per infectious,
        non-isolated individual that shares its grid cell and lies within
        ``transmission_distance_threshold``. Returns the number of newly exposed
        individuals. No movement or other state changes happen here.
        """
        cells: Dict[tuple, Dict[str, List[Individual]]] = defaultdict(
            lambda: {"S": [], "I": []}
        )
        for individual in self.individuals:
            if individual.is_isolated:
                continue
            if individual.state in ("S", "I"):
                cells[individual.cell()][individual.state].append(individual)

        threshold = self.transmission_distance_threshold
        newly_exposed: List[Individual] = []
        for groups in cells.values():
            if not groups["S"] or not groups["I"]:
                continue
            for susceptible in groups["S"]:
                survive = 1.0
                for infectious in groups["I"]:
                    distance = self.calculate_distance(susceptible, infectious)
                    if distance > threshold:
                        continue
                    survive *= 1.0 - self.beta
                infection_probability = 1.0 - survive
                if infection_probability > 0 and _rng.random() < infection_probability:
                    newly_exposed.append(susceptible)

        for individual in newly_exposed:
            individual.state = "E"
        return len(newly_exposed)

    def snapshot(self, day: int) -> dict:
        """Positions, states and isolation flags of all individuals on ``day``."""
        return {
            "day": int(day),
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "states": [ind.state for ind in self.individuals],
            "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
        }

    def _record(self, history: Dict[str, list], day: int) -> None:
        states = [ind.state for ind in self.individuals]
        history["time"].append(float(day))
        for state in HEALTH_STATES:
            history[state].append(sum(1 for value in states if value == state))
        history["isolated"].append(sum(1 for ind in self.individuals if ind.is_isolated))

    def run_simulation(self, record_frames_every: int = 0) -> Dict[str, object]:
        """Run the agent-based simulation for ``days`` steps.

        Each step: Brownian movement, transmission, then state/isolation update.
        Returns the daily counts (time, S, E, I, R, isolated) and optional frames.
        """
        step_sigma = self.sigma * math.sqrt(self.dt)
        history: Dict[str, list] = {key: [] for key in ("time", *HEALTH_STATES, "isolated")}
        frames: List[dict] = []
        self._record(history, 0)
        if record_frames_every > 0:
            frames.append(self.snapshot(0))

        for day in range(1, self.days + 1):
            for individual in self.individuals:
                individual.move(step_sigma, self.grid_size)
            self.transmission_step()
            for individual in self.individuals:
                individual.update_state(
                    self.sigma_rate,
                    self.gamma,
                    self.v1,
                    self.v2,
                    self.isolation_duration,
                    self.dt,
                )
            self._record(history, day)
            if record_frames_every > 0 and day % record_frames_every == 0:
                frames.append(self.snapshot(day))

        result: Dict[str, object] = {
            "time": np.asarray(history["time"], dtype=float),
            "isolated": np.asarray(history["isolated"], dtype=float),
            "frames": frames,
        }
        for state in HEALTH_STATES:
            result[state] = np.asarray(history[state], dtype=float)
        return result
