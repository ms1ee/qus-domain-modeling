"""Spatial SEIR-type model in which individuals perform Brownian motion on a 2D grid.

Infection spreads between individuals located within a transmission distance
threshold. Exposed and infectious individuals may be placed in isolation
according to exposed isolation rate v1, infectious isolation rate v2 and an
isolation duration. Isolated individuals do not move and infectious isolated
individuals do not transmit.
"""

from __future__ import annotations

import math
import numbers
import random
from typing import Any, Dict, List, Optional

import numpy as np

from models.validation import check_rate, check_time
from project_config import DEFAULT_SPATIAL_CONFIG


def _reflect(position: float, size: float) -> float:
    """Reflect a coordinate back into [0, size] at the grid boundaries."""
    if size <= 0:
        return 0.0
    period = 2.0 * size
    p = position % period
    if p > size:
        p = period - p
    return p


def _step_probability(rate: float, dt: float) -> float:
    """Probability of a Poisson event with the given rate during dt."""
    return 1.0 - math.exp(-max(rate, 0.0) * dt)


class Individual:
    """A person on the grid with position, health state and isolation status."""

    VALID_STATES = ("S", "E", "I", "R")

    def __init__(self, x: float, y: float, state: str = "S"):
        if state not in self.VALID_STATES:
            raise ValueError(f"invalid health state {state!r}; expected one of S, E, I, R")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma: float, grid_size: float) -> None:
        """One Brownian motion step (one day). Isolated individuals stay put."""
        if self.is_isolated:
            return
        self.x = _reflect(self.x + random.gauss(0.0, float(sigma)), float(grid_size))
        self.y = _reflect(self.y + random.gauss(0.0, float(sigma)), float(grid_size))

    def update_state(
        self,
        sigma_rate: float,
        gamma: float,
        v1: float,
        v2: float,
        isolation_duration: float,
        dt: float,
    ) -> None:
        """One time step of isolation management and health-state progression.

        Order of operations: isolation timer and release, entry into isolation
        (exposed with rate v1, infectious with rate v2), then E->I and I->R.
        """
        # 1. Isolation timer: grows by dt per call while isolated.
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0

        # 2. Entry into isolation.
        if not self.is_isolated and self.state in ("E", "I"):
            rate = v1 if self.state == "E" else v2
            if random.random() < _step_probability(rate, dt):
                self.is_isolated = True
                self.isolation_time = 0.0

        # 3. Health-state progression.
        if self.state == "E":
            if random.random() < _step_probability(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if random.random() < _step_probability(gamma, dt):
                self.state = "R"
                self.is_isolated = False
                self.isolation_time = 0.0


class SpatialBrownianModel:
    """Brownian-motion spatial epidemic model on a square grid.

    Each simulated step (one day by default) performs: movement of all
    non-isolated individuals, one transmission step, and one state update.
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        if config is not None and not isinstance(config, dict):
            raise ValueError("config must be a dictionary or None")
        cfg = {**DEFAULT_SPATIAL_CONFIG, **(config or {})}
        self._validate(cfg)

        for key, value in cfg.items():
            setattr(self, key, value)
        self.grid_size = int(cfg["grid_size"])
        self.num_individuals = int(cfg["num_individuals"])
        self.initial_infected = int(cfg["initial_infected"])
        self.days = int(cfg["days"])
        self.frame_interval = int(cfg["frame_interval"])
        self.sigma = float(cfg["sigma"])
        self.beta = float(cfg["beta"])
        self.sigma_rate = float(cfg["sigma_rate"])
        self.gamma = float(cfg["gamma"])
        self.v1 = float(cfg["v1"])
        self.v2 = float(cfg["v2"])
        self.isolation_duration = float(cfg["isolation_duration"])
        self.dt = float(cfg["dt"])
        self.transmission_distance_threshold = float(cfg["transmission_distance_threshold"])

        self.frames: List[Dict[str, Any]] = []
        self.results: Optional[Dict[str, np.ndarray]] = None
        if cfg.get("seed") is not None:
            random.seed(int(cfg["seed"]))
        self.individuals: List[Individual] = self._create_individuals()

    @staticmethod
    def _validate(cfg: Dict[str, Any]) -> None:
        """Validate spatial model parameters; raises ValueError listing all problems."""
        errors = []
        errors.append(check_rate("grid_size", cfg.get("grid_size"), allow_zero=False, upper=1e4))
        errors.append(check_rate("num_individuals", cfg.get("num_individuals"),
                                 allow_zero=False, upper=1e6))
        errors.append(check_rate("sigma", cfg.get("sigma"), allow_zero=True, upper=1e3))
        errors.append(check_rate("beta", cfg.get("beta"), allow_zero=True, upper=1.0))
        errors.append(check_rate("sigma_rate", cfg.get("sigma_rate"), allow_zero=True))
        errors.append(check_rate("gamma", cfg.get("gamma"), allow_zero=True))
        errors.append(check_rate("v1", cfg.get("v1"), allow_zero=True, upper=1.0))
        errors.append(check_rate("v2", cfg.get("v2"), allow_zero=True, upper=1.0))
        errors.append(check_rate("isolation_duration", cfg.get("isolation_duration"),
                                 allow_zero=True, upper=1e4))
        errors.append(check_rate("transmission_distance_threshold",
                                 cfg.get("transmission_distance_threshold"),
                                 allow_zero=False, upper=1e4))
        errors.append(check_time(cfg.get("days"), cfg.get("dt")))

        count = cfg.get("num_individuals")
        infected = cfg.get("initial_infected")
        if isinstance(count, numbers.Integral) and not isinstance(count, bool):
            if isinstance(infected, numbers.Integral) and not isinstance(infected, bool):
                if not 0 <= infected <= count:
                    errors.append(f"initial_infected={infected} must lie in [0, {count}]")
            else:
                errors.append(f"initial_infected must be an integer, got {infected!r}")
        frame_interval = cfg.get("frame_interval")
        if not (isinstance(frame_interval, numbers.Integral) and frame_interval >= 1):
            errors.append(f"frame_interval must be a positive integer, got {frame_interval!r}")

        messages = [e for e in errors if e]
        if messages:
            raise ValueError("; ".join(messages))

    def _create_individuals(self) -> List[Individual]:
        """Place individuals uniformly at random and seed initial infections."""
        individuals = [
            Individual(random.uniform(0, self.grid_size),
                       random.uniform(0, self.grid_size), "S")
            for _ in range(self.num_individuals)
        ]
        for index in random.sample(range(self.num_individuals), self.initial_infected):
            individuals[index].state = "I"
        return individuals

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals on the grid."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self) -> None:
        """One infection step.

        Each susceptible individual is infected with probability
        1 - prod(1 - p_ij), where p_ij = beta * (1 - d_ij / threshold) for every
        non-isolated infectious individual j with d_ij < threshold.
        Newly infected individuals become "E". No movement or other state
        changes occur in this step.
        """
        sources = [ind for ind in self.individuals if ind.state == "I" and not ind.is_isolated]
        targets = [ind for ind in self.individuals if ind.state == "S"]
        if not sources or not targets:
            return

        source_xy = np.array([[ind.x, ind.y] for ind in sources], dtype=float)
        target_xy = np.array([[ind.x, ind.y] for ind in targets], dtype=float)
        threshold = self.transmission_distance_threshold
        escape = np.ones(len(targets), dtype=float)

        chunk = 512  # limits the size of the pairwise distance block
        for start in range(0, len(targets), chunk):
            block = target_xy[start:start + chunk]
            diff = block[:, None, :] - source_xy[None, :, :]
            dist = np.sqrt(np.sum(diff ** 2, axis=2))
            prob = np.where(dist < threshold, self.beta * (1.0 - dist / threshold), 0.0)
            escape[start:start + chunk] = np.prod(1.0 - prob, axis=1)

        infection_probability = 1.0 - escape
        for target, prob in zip(targets, infection_probability):
            if random.random() < prob:
                target.state = "E"

    def state_counts(self) -> Dict[str, int]:
        """Number of individuals in each health state."""
        counts = {"S": 0, "E": 0, "I": 0, "R": 0}
        for ind in self.individuals:
            counts[ind.state] += 1
        return counts

    def isolated_count(self) -> int:
        """Number of individuals currently in isolation."""
        return sum(1 for ind in self.individuals if ind.is_isolated)

    def _store_frame(self, day: int) -> None:
        """Store a snapshot of positions and states for animation."""
        self.frames.append({
            "day": int(day),
            "x": np.array([ind.x for ind in self.individuals], dtype=float),
            "y": np.array([ind.y for ind in self.individuals], dtype=float),
            "state": np.array([ind.state for ind in self.individuals]),
            "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
        })

    def run_simulation(self) -> Dict[str, np.ndarray]:
        """Run the simulation for ``days`` steps.

        Returns arrays time, S, E, I, R and isolated (one value per day, day 0 included).
        Animation snapshots are stored in ``self.frames`` every ``frame_interval`` days.
        """
        self.frames = []
        history: Dict[str, List[int]] = {"time": [], "S": [], "E": [], "I": [], "R": [],
                                         "isolated": []}

        def record(day: int) -> None:
            counts = self.state_counts()
            history["time"].append(day)
            for key in ("S", "E", "I", "R"):
                history[key].append(counts[key])
            history["isolated"].append(self.isolated_count())
            if day % self.frame_interval == 0:
                self._store_frame(day)

        record(0)
        for day in range(1, self.days + 1):
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                 self.isolation_duration, self.dt)
            record(day)

        self.results = {key: np.asarray(values) for key, values in history.items()}
        return self.results
