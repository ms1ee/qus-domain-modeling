"""Spatial SEIR model with Brownian motion, distance-based transmission and isolation.

Individuals move on a grid_size x grid_size domain with independent Brownian steps
(standard deviation sigma per day, reflecting boundaries). Infection happens between a
susceptible and a non-isolated infectious individual closer than the transmission
distance threshold. Grid cells are used only to find nearby individuals efficiently.
"""

from __future__ import annotations

import logging
import math
from typing import List, Optional, Tuple

import numpy as np

from models.common import (check_count, check_dt, check_in_range,
                           check_non_negative, check_positive, steps_per_day)

logger = logging.getLogger(__name__)

STATE_CODES = {"S": 0, "E": 1, "I": 2, "R": 3}
VALID_STATES = tuple(STATE_CODES)

DEFAULT_CONFIG = {
    "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
    "sigma_rate": 0.2, "gamma": 0.1, "v1": 1 / 5, "v2": 1 / 3,
    "isolation_duration": 14, "days": 100, "dt": 1.0, "initial_infected": 20,
    "transmission_distance": 4,
}


def _reflect(value: float, length: float) -> float:
    """Reflect a coordinate back into [0, length] at the domain boundaries."""
    period = 2.0 * length
    v = value % period
    if v >= length:
        v = period - v
    return min(max(v, 0.0), length - 1e-9)


def _prob(rate: float, dt: float) -> float:
    """Probability that an event with the given per-day rate occurs within dt."""
    return 1.0 - math.exp(-rate * dt)


class Individual:
    """A single agent with position, epidemiological state and isolation status."""

    def __init__(self, x: float, y: float, state: str = "S") -> None:
        if state not in VALID_STATES:
            raise ValueError(f"state must be one of {VALID_STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0
        self.isolation_completed = False

    def move(self, sigma: float, grid_size: float) -> None:
        """Perform one Brownian motion step; isolated individuals stay put."""
        if self.is_isolated:
            return
        self.x = _reflect(self.x + np.random.normal(0.0, sigma), grid_size)
        self.y = _reflect(self.y + np.random.normal(0.0, sigma), grid_size)

    def update_state(self, sigma_rate: float, gamma: float, v1: float, v2: float,
                     isolation_duration: float, dt: float) -> None:
        """Advance isolation and epidemiological state by one time step ``dt``.

        sigma_rate: E -> I rate; gamma: I -> R rate; v1/v2: isolation rates for
        exposed / infectious individuals; each isolation lasts isolation_duration days.
        """
        # Progress or end an ongoing isolation.
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release()

        # Possibly start isolation (each individual is isolated at most once).
        if not self.is_isolated and not self.isolation_completed:
            if self.state == "E":
                rate = v1
            elif self.state == "I":
                rate = v2
            else:
                rate = 0.0
            if rate > 0 and np.random.random() < _prob(rate, dt):
                self.is_isolated = True
                self.isolation_time = 0.0

        # Epidemiological progression.
        if self.state == "E":
            if np.random.random() < _prob(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if np.random.random() < _prob(gamma, dt):
                self.state = "R"
                if self.is_isolated:
                    self._release()

    def _release(self) -> None:
        """End isolation for this individual."""
        self.is_isolated = False
        self.isolation_completed = True


class SpatialBrownianModel:
    """Agent-based spatial epidemic model driven by Brownian motion."""

    def __init__(self, config: Optional[dict] = None) -> None:
        user = dict(config or {})
        cfg = {**DEFAULT_CONFIG, **user}
        self.config = cfg
        self.grid_size = check_count("grid_size", cfg["grid_size"])
        self.num_individuals = check_count("num_individuals", cfg["num_individuals"])
        self.initial_infected = check_count("initial_infected", cfg["initial_infected"],
                                            allow_zero=True)
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.sigma = check_non_negative("sigma", cfg["sigma"])
        self.beta = check_in_range("beta", cfg["beta"], 0.0, 1.0)
        self.sigma_rate = check_non_negative("sigma_rate", cfg["sigma_rate"])
        self.gamma = check_non_negative("gamma", cfg["gamma"])
        self.v1 = check_in_range("v1", cfg["v1"], 0.0, 1.0)
        self.v2 = check_in_range("v2", cfg["v2"], 0.0, 1.0)
        self.isolation_duration = check_positive("isolation_duration",
                                                 cfg["isolation_duration"])
        self.transmission_distance = check_positive("transmission_distance",
                                                    cfg["transmission_distance"])
        self.days = check_count("days", cfg["days"])
        requested_dt = check_dt(cfg["dt"])
        self.steps_per_day = steps_per_day(requested_dt)
        self.dt = 1.0 / self.steps_per_day

        self.individuals: List[Individual] = []
        self.history: List[Tuple[np.ndarray, np.ndarray, np.ndarray]] = []
        self.time = None
        self._create_population()

    def _create_population(self) -> None:
        """Place individuals uniformly at random and seed the initial infections."""
        positions = np.random.uniform(0.0, self.grid_size, size=(self.num_individuals, 2))
        infected = set(np.random.choice(self.num_individuals, size=self.initial_infected,
                                        replace=False).tolist())
        self.individuals = [
            Individual(positions[i, 0], positions[i, 1], "I" if i in infected else "S")
            for i in range(self.num_individuals)
        ]

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals in grid units."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_probability(self, distance: float) -> float:
        """Per-contact infection probability: beta * (1 - d / threshold) for d <= threshold."""
        threshold = self.transmission_distance
        if distance > threshold:
            return 0.0
        return min(1.0, max(0.0, self.beta * (1.0 - distance / threshold)))

    def _cell_of(self, ind: Individual) -> Tuple[int, int]:
        """Integer grid cell containing an individual."""
        gs = self.grid_size
        return (min(int(ind.x), gs - 1), min(int(ind.y), gs - 1))

    def transmission_step(self) -> None:
        """One infection step: infected susceptibles become exposed ("E").

        A susceptible can be infected by any non-isolated infectious individual
        within the transmission distance threshold. Grid cells are used to limit the
        candidate search to neighbouring cells. No movement or other state changes
        happen here.
        """
        infectious_cells = {}
        susceptibles = []
        for ind in self.individuals:
            if ind.state == "I" and not ind.is_isolated:
                infectious_cells.setdefault(self._cell_of(ind), []).append(ind)
            elif ind.state == "S":
                susceptibles.append(ind)

        if not infectious_cells:
            return

        reach = int(math.ceil(self.transmission_distance))
        newly_exposed = []
        for susceptible in susceptibles:
            cx, cy = self._cell_of(susceptible)
            escape = 1.0
            for dx in range(-reach, reach + 1):
                for dy in range(-reach, reach + 1):
                    for source in infectious_cells.get((cx + dx, cy + dy), ()):
                        p = self.transmission_probability(
                            self.calculate_distance(susceptible, source))
                        escape *= (1.0 - p)
            if escape < 1.0 and np.random.random() < 1.0 - escape:
                newly_exposed.append(susceptible)
        for ind in newly_exposed:
            ind.state = "E"

    def _append_record(self, records: dict) -> None:
        """Store compartment counts and a snapshot of positions for the current day."""
        counts = {"S": 0, "E": 0, "I": 0, "R": 0}
        isolated_infectious = 0
        n = len(self.individuals)
        positions = np.empty((n, 2), dtype=float)
        codes = np.empty(n, dtype=int)
        isolated = np.zeros(n, dtype=bool)
        for k, ind in enumerate(self.individuals):
            counts[ind.state] += 1
            positions[k] = (ind.x, ind.y)
            codes[k] = STATE_CODES[ind.state]
            isolated[k] = ind.is_isolated
            if ind.state == "I" and ind.is_isolated:
                isolated_infectious += 1
        for key, value in counts.items():
            records[key].append(value)
        records["isolated"].append(isolated_infectious)
        self.history.append((positions, codes, isolated))

    def run_simulation(self) -> dict:
        """Run the simulation; returns per-day arrays S, E, I, R, isolated, time.

        Snapshots of positions and states for every day are stored in ``self.history``
        as tuples (positions[N,2], state_codes[N], isolated[N]).
        """
        self.history = []
        records = {"S": [], "E": [], "I": [], "R": [], "isolated": []}
        self._append_record(records)
        for _ in range(self.days):
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            for _ in range(self.steps_per_day):
                self.transmission_step()
                for ind in self.individuals:
                    ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                     self.isolation_duration, self.dt)
            self._append_record(records)
        result = {key: np.asarray(value, dtype=float) for key, value in records.items()}
        result["time"] = np.arange(self.days + 1, dtype=float)
        self.time = result["time"]
        logger.info("Spatial simulation finished: %d days, final R=%d",
                    self.days, int(result["R"][-1]))
        return result
