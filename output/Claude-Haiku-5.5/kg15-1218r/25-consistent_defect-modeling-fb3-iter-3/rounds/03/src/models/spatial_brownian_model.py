"""Spatial SEIR-type model with Brownian-motion mobility and isolation strategies.

Individuals live on a 50 x 50 grid (grid_size x grid_size unit cells) and perform
Brownian motion (Gaussian steps with standard deviation sigma per day, reflected
at the boundary). Transmission only happens between individuals located in the
same grid cell (cell index = floor(x), floor(y)). Within a cell, an infectious
and a susceptible individual at Euclidean distance d <= transmission distance
threshold transmit with probability beta * (1 - d / threshold) per infectious
neighbour.

Isolation: exposed individuals are isolated with rate v1 and infectious ones
with rate v2. Isolated individuals do not move, do not transmit, and are
released after isolation_duration days.

Randomness is drawn from a per-model numpy Generator seeded from the config
(default seed 42), so repeated runs with the same configuration are reproducible.
"""

from __future__ import annotations

import logging
import math
from collections import defaultdict
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional

import numpy as np

from models.base import merge_config
from validation import ParameterValidator, raise_on_errors

logger = logging.getLogger(__name__)

VALID_STATES = ("S", "E", "I", "R")

DEFAULT_SEED = 42

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,  # Brownian motion intensity (grid units per day)
    "beta": 0.04,  # transmission rate
    "sigma_rate": 0.1,  # E -> I rate
    "gamma": 0.1,  # I -> R rate
    "v1": 1 / 5,  # exposed isolation rate
    "v2": 1 / 3,  # infectious isolation rate
    "isolation_duration": 14,  # days
    "days": 200,
    "dt": 1.0,
    "initial_infected": 10,
    "transmission_distance_threshold": 4.0,
    "seed": DEFAULT_SEED,
}


@dataclass
class IsolationStrategy:
    """Isolation strategy configuration."""

    exposed_isolation_rate: float
    infectious_isolation_rate: float
    isolation_duration_days: int

    def validate(self) -> None:
        """Raise ValueError when the strategy has invalid values."""
        for name, value in (
            ("exposed_isolation_rate", self.exposed_isolation_rate),
            ("infectious_isolation_rate", self.infectious_isolation_rate),
        ):
            if value < 0 or value > 1 or not math.isfinite(value):
                raise ValueError(f"{name} must lie in [0, 1], got {value}")
        if self.isolation_duration_days <= 0:
            raise ValueError(f"isolation_duration_days must be positive, got {self.isolation_duration_days}")


def _reflect(coord: float, upper: float) -> float:
    """Reflect a coordinate back into [0, upper] at the domain boundary."""
    period = 2.0 * upper
    c = math.fmod(coord, period)
    if c < 0:
        c += period
    if c > upper:
        c = period - c
    return min(max(c, 0.0), upper)


class Individual:
    """A single agent with position, health state and isolation status."""

    def __init__(self, x: float, y: float, state: str) -> None:
        if state not in VALID_STATES:
            raise ValueError(f"state must be one of {VALID_STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma: float, grid_size: float, rng: Optional[np.random.Generator] = None) -> None:
        """One Brownian motion step (one day). Isolated individuals stay put."""
        if self.is_isolated:
            return
        gen = rng if rng is not None else np.random.default_rng()
        self.x = _reflect(self.x + float(gen.normal(0.0, sigma)), grid_size)
        self.y = _reflect(self.y + float(gen.normal(0.0, sigma)), grid_size)

    def _start_isolation(self) -> None:
        self.is_isolated = True
        self.isolation_time = 0.0

    def _release(self) -> None:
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
        rng: Optional[np.random.Generator] = None,
    ) -> None:
        """One time step of disease progression and isolation management."""
        gen = rng if rng is not None else np.random.default_rng()
        # Disease progression
        if self.state == "E" and gen.random() < 1.0 - math.exp(-sigma_rate * dt):
            self.state = "I"
        elif self.state == "I" and gen.random() < 1.0 - math.exp(-gamma * dt):
            self.state = "R"

        # Isolation management
        if self.state == "R":
            if self.is_isolated:
                self._release()
        elif self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release()
        elif self.state == "E" and gen.random() < 1.0 - math.exp(-v1 * dt):
            self._start_isolation()
        elif self.state == "I" and gen.random() < 1.0 - math.exp(-v2 * dt):
            self._start_isolation()


class SpatialBrownianModel:
    """Agent-based spatial epidemic model with Brownian mobility."""

    def __init__(self, config=None) -> None:
        cfg = merge_config(DEFAULT_CONFIG, config)
        validator = ParameterValidator()
        validator.validate_config(
            cfg,
            rate_bounds={
                "beta": 1.0,
                "sigma": None,
                "sigma_rate": None,
                "gamma": 1.0,
                "v1": 1.0,
                "v2": 1.0,
            },
            population_key=None,
        )
        validator.check_positive_int("grid_size", cfg["grid_size"])
        validator.check_positive_int("num_individuals", cfg["num_individuals"])
        validator.check_positive("transmission_distance_threshold", cfg["transmission_distance_threshold"])
        validator.check_positive("isolation_duration", cfg["isolation_duration"])
        try:
            infected = cfg["initial_infected"]
            if not (0 <= infected <= cfg["num_individuals"]):
                validator.add_error(
                    "out_of_range",
                    f"initial_infected must lie in [0, num_individuals], got {infected}",
                )
        except TypeError:
            validator.add_error("out_of_range", f"initial_infected must be a number, got {cfg['initial_infected']!r}")
        errors = list(validator.error_messages)
        raise_on_errors("spatial Brownian", errors)

        self.grid_size = int(cfg["grid_size"])
        self.num_individuals = int(cfg["num_individuals"])
        self.sigma = float(cfg["sigma"])
        self.beta = float(cfg["beta"])
        self.sigma_rate = float(cfg["sigma_rate"])
        self.gamma = float(cfg["gamma"])
        self.v1 = float(cfg["v1"])
        self.v2 = float(cfg["v2"])
        self.isolation_duration = float(cfg["isolation_duration"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.initial_infected = int(cfg["initial_infected"])
        self.transmission_distance_threshold = float(cfg["transmission_distance_threshold"])
        self.seed = cfg["seed"] if cfg["seed"] is not None else DEFAULT_SEED

        self.rng = np.random.default_rng(int(self.seed))
        self.individuals: List[Individual] = self._initialize_individuals()
        self.history: Optional[Dict[str, np.ndarray]] = None

    def _initialize_individuals(self) -> List[Individual]:
        """Place individuals uniformly at random; the first ones are infectious."""
        xs = self.rng.uniform(0.0, self.grid_size, size=self.num_individuals)
        ys = self.rng.uniform(0.0, self.grid_size, size=self.num_individuals)
        individuals = []
        for idx in range(self.num_individuals):
            state = "I" if idx < self.initial_infected else "S"
            individuals.append(Individual(xs[idx], ys[idx], state))
        return individuals

    def apply_strategy(self, strategy: IsolationStrategy) -> None:
        """Configure isolation parameters from an IsolationStrategy."""
        strategy.validate()
        self.v1 = float(strategy.exposed_isolation_rate)
        self.v2 = float(strategy.infectious_isolation_rate)
        self.isolation_duration = float(strategy.isolation_duration_days)

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def _contact_cell(self, ind: Individual) -> tuple:
        """Index (floor(x), floor(y)) of the unit grid cell containing an individual."""
        max_index = self.grid_size - 1
        cx = min(max(int(math.floor(ind.x)), 0), max_index)
        cy = min(max(int(math.floor(ind.y)), 0), max_index)
        return cx, cy

    def transmission_probability(self, target: Individual, sources: List[Individual]) -> float:
        """Probability that target is infected by the given infectious sources in one step.

        Each source at distance d <= threshold contributes beta * (1 - d / threshold);
        contributions combine as 1 - prod(1 - p_i). Sources beyond the threshold add nothing.
        """
        threshold = self.transmission_distance_threshold
        escape = 1.0
        for src in sources:
            d = self.calculate_distance(target, src)
            if d <= threshold:
                escape *= 1.0 - self.beta * (1.0 - d / threshold)
        return 1.0 - escape

    def transmission_step(self) -> None:
        """One infection step: susceptibles in the same grid cell may become exposed."""
        buckets: Dict[tuple, List[Individual]] = defaultdict(list)
        for ind in self.individuals:
            buckets[self._contact_cell(ind)].append(ind)

        newly_exposed: List[Individual] = []
        for members in buckets.values():
            sources = [m for m in members if m.state == "I" and not m.is_isolated]
            if not sources:
                continue
            for target in members:
                if target.state != "S" or target.is_isolated:
                    continue
                p = self.transmission_probability(target, sources)
                if p > 0.0 and self.rng.random() < p:
                    newly_exposed.append(target)
        for target in newly_exposed:
            target.state = "E"

    def _counts(self) -> Dict[str, int]:
        counts = {s: 0 for s in VALID_STATES}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        counts["isolated"] = isolated
        return counts

    def run_simulation(self, frame_callback: Optional[Callable[[int, List[Individual]], None]] = None) -> dict:
        """Run the simulation day by day.

        Each day: Brownian motion, transmission, then state/isolation update.
        frame_callback(day, individuals) is called for day 0 and after each day.
        Returns arrays time, S, E, I, R, isolated (one value per day).
        """
        days = self.days
        history = {key: np.zeros(days + 1) for key in ("S", "E", "I", "R", "isolated")}
        history["time"] = np.arange(days + 1, dtype=float)

        def record(day: int) -> None:
            counts = self._counts()
            for key in ("S", "E", "I", "R", "isolated"):
                history[key][day] = counts[key]

        record(0)
        if frame_callback is not None:
            frame_callback(0, self.individuals)
        for day in range(1, days + 1):
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size, self.rng)
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(
                    self.sigma_rate, self.gamma, self.v1, self.v2, self.isolation_duration, self.dt, self.rng
                )
            record(day)
            if frame_callback is not None:
                frame_callback(day, self.individuals)
        self.history = history
        return history
