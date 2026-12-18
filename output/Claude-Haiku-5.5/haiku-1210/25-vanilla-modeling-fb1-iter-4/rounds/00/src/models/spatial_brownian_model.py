"""Spatial SEIR-type model on a 2-D grid with Brownian motion and isolation.

Each individual performs a Brownian random walk (Gaussian steps with standard
deviation ``sigma``) on a square grid with reflecting boundaries. Infection can
spread from infectious individuals to susceptible individuals within the
transmission distance; the per-contact probability decreases linearly with the
distance. Exposed and infectious individuals may be isolated, which stops
their movement and removes them from transmission.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Dict, List, Optional

import numpy as np

import validation as val

STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "sigma_rate": 0.2,
    "gamma": 0.1,
    "v1": 1.0 / 5.0,
    "v2": 1.0 / 3.0,
    "isolation_duration": 14,
    "days": 150,
    "dt": 1.0,
    "initial_infected": 10,
    "transmission_distance": 4.0,
    "seed": None,
}


@dataclass(frozen=True)
class IsolationStrategy:
    """An isolation policy: rates for exposed (v1) and infectious (v2) isolation and its duration."""

    name: str
    exposedIsolationRateV1: float
    infectiousIsolationRateV2: float
    isolationDurationDays: int

    def as_config(self) -> dict:
        """Return the model configuration keys implementing this strategy."""
        return {
            "v1": self.exposedIsolationRateV1,
            "v2": self.infectiousIsolationRateV2,
            "isolation_duration": self.isolationDurationDays,
        }


STANDARD_STRATEGIES = (
    IsolationStrategy("no_isolation", 0.0, 0.0, 14),
    IsolationStrategy("exposed_only", 1.0 / 5.0, 0.0, 14),
    IsolationStrategy("infectious_only", 0.0, 1.0 / 3.0, 14),
    IsolationStrategy("full_isolation", 1.0 / 5.0, 1.0 / 3.0, 14),
    IsolationStrategy("full_isolation_short", 1.0 / 5.0, 1.0 / 3.0, 7),
)


def _probability(rate: float, dt: float) -> float:
    """Probability of at least one event of a Poisson process with ``rate`` in time ``dt``."""
    if rate <= 0.0:
        return 0.0
    return 1.0 - math.exp(-rate * dt)


def _reflect(position: float, upper: float) -> float:
    """Reflect a coordinate back into [0, upper]."""
    while position < 0.0 or position > upper:
        if position < 0.0:
            position = -position
        if position > upper:
            position = 2.0 * upper - position
    return position


class Individual:
    """A person on the grid with a health state and isolation bookkeeping."""

    def __init__(self, x: float, y: float, state: str) -> None:
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0
        self.isolation_completed = False

    def move(self, sigma: float, grid_size: float) -> None:
        """One Brownian motion step; isolated individuals stay put."""
        if self.is_isolated:
            return
        self.x = _reflect(self.x + random.gauss(0.0, sigma), grid_size)
        self.y = _reflect(self.y + random.gauss(0.0, sigma), grid_size)

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt) -> None:
        """One time step of disease progression (E->I, I->R) and isolation logic.

        sigma_rate: E -> I rate; gamma: I -> R rate; v1: isolation rate of exposed
        individuals; v2: isolation rate of infectious individuals; isolation lasts
        ``isolation_duration`` days after which the individual is released.
        """
        # 1. Disease progression.
        if self.state == "E" and random.random() < _probability(sigma_rate, dt):
            self.state = "I"
        elif self.state == "I" and random.random() < _probability(gamma, dt):
            self.state = "R"

        # 2. Advance the isolation timer; release after the isolation duration or on recovery.
        if self.is_isolated:
            self.isolation_time += dt
            if self.state == "R" or self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0
                self.isolation_completed = True

        # 3. Start isolation for exposed/infectious individuals (one isolation episode each).
        if self.state in ("E", "I") and not self.is_isolated and not self.isolation_completed:
            rate = v1 if self.state == "E" else v2
            if random.random() < _probability(rate, dt):
                self.is_isolated = True
                self.isolation_time = 0.0


def validate_spatial_config(cfg: dict) -> list:
    """Validate the spatial model configuration."""
    results = [
        val.check_positive_integer("grid_size", cfg["grid_size"]),
        val.check_positive_integer("num_individuals", cfg["num_individuals"], val.ANOMALY_POPULATION),
        val.check_non_negative("sigma (Brownian intensity)", cfg["sigma"]),
        val.check_range("beta (transmission rate)", cfg["beta"], 0.0, 1.0),
        val.check_non_negative("sigma_rate (E->I rate)", cfg["sigma_rate"]),
        val.check_non_negative("gamma (I->R rate)", cfg["gamma"]),
        val.check_non_negative("v1 (exposed isolation rate)", cfg["v1"]),
        val.check_non_negative("v2 (infectious isolation rate)", cfg["v2"]),
        val.check_non_negative("isolation_duration", cfg["isolation_duration"]),
        val.check_positive("transmission_distance", cfg["transmission_distance"]),
        val.check_time_parameters(cfg["days"], cfg["dt"]),
    ]
    if float(cfg["dt"]) != 1.0:
        results.append(val.ValidationResult(
            False, f"spatial model advances one day per step, so dt must be 1.0, got {cfg['dt']}",
            val.ANOMALY_TIME,
        ))
    if results[0].isValid and results[1].isValid:
        results.append(val.check_range(
            "initial_infected", cfg["initial_infected"], 0, float(cfg["num_individuals"])
        ))
    return results


class SpatialBrownianModel:
    """Spatial epidemic model with Brownian movement and isolation strategies."""

    def __init__(self, config: Optional[dict] = None) -> None:
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        val.ensure_valid(validate_spatial_config(cfg))
        for key, value in cfg.items():
            setattr(self, key, value)
        self.grid_size = int(cfg["grid_size"])
        self.num_individuals = int(cfg["num_individuals"])
        self.days = int(cfg["days"])
        self.initial_infected = int(cfg["initial_infected"])
        if cfg["seed"] is not None:
            random.seed(int(cfg["seed"]))
        self.individuals: List[Individual] = []
        self._initialise_population()

    def _initialise_population(self) -> None:
        """Place individuals uniformly at random; mark a random subset as infectious."""
        size = float(self.grid_size)
        self.individuals = [
            Individual(random.uniform(0.0, size), random.uniform(0.0, size), "S")
            for _ in range(self.num_individuals)
        ]
        for individual in random.sample(self.individuals, self.initial_infected):
            individual.state = "I"

    def apply_strategy(self, strategy: IsolationStrategy) -> None:
        """Set the isolation parameters from a strategy (takes effect on the next step)."""
        self.v1 = float(strategy.exposedIsolationRateV1)
        self.v2 = float(strategy.infectiousIsolationRateV2)
        self.isolation_duration = int(strategy.isolationDurationDays)

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance in grid units."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self) -> int:
        """One infection step: each susceptible (not isolated) is infected by each
        infectious (not isolated) neighbour within the transmission distance with
        probability beta*(1 - d/threshold). Infected susceptibles become 'E'.
        Returns the number of new infections. Positions and other states are unchanged.
        """
        susceptible = [i for i in self.individuals if i.state == "S" and not i.is_isolated]
        infectious = [i for i in self.individuals if i.state == "I" and not i.is_isolated]
        if not susceptible or not infectious or self.beta <= 0.0:
            return 0
        sx = np.array([i.x for i in susceptible])
        sy = np.array([i.y for i in susceptible])
        ix = np.array([i.x for i in infectious])
        iy = np.array([i.y for i in infectious])
        threshold = float(self.transmission_distance)
        log_escape = np.zeros(len(susceptible))
        chunk = 500  # bounded memory for the pairwise distance matrix
        for start in range(0, len(susceptible), chunk):
            stop = min(start + chunk, len(susceptible))
            dist = np.hypot(sx[start:stop, None] - ix[None, :], sy[start:stop, None] - iy[None, :])
            prob = np.where(dist < threshold, float(self.beta) * (1.0 - dist / threshold), 0.0)
            prob = np.clip(prob, 0.0, 1.0 - 1e-12)
            log_escape[start:stop] = np.sum(np.log1p(-prob), axis=1)
        infection_prob = 1.0 - np.exp(log_escape)
        new_infections = 0
        for individual, prob in zip(susceptible, infection_prob):
            if random.random() < prob:
                individual.state = "E"
                new_infections += 1
        return new_infections

    def state_counts(self) -> Dict[str, int]:
        """Counts of S, E, I, R and currently isolated individuals."""
        counts = {state: 0 for state in STATES}
        counts["isolated"] = 0
        for individual in self.individuals:
            counts[individual.state] += 1
            if individual.is_isolated:
                counts["isolated"] += 1
        return counts

    def _snapshot(self, day: int) -> dict:
        """Positions and states of all individuals on a given day (for animation frames)."""
        return {
            "day": day,
            "x": np.array([i.x for i in self.individuals]),
            "y": np.array([i.y for i in self.individuals]),
            "state": np.array([i.state for i in self.individuals]),
            "isolated": np.array([i.is_isolated for i in self.individuals], dtype=bool),
        }

    def run_simulation(self, snapshot_interval: Optional[int] = None) -> dict:
        """Simulate ``days`` days. Each day: infection, state update, then movement.

        Returns arrays (length days+1) for S, E, I, R, isolated and new_infections,
        plus 'time' and 'snapshots' (a snapshot every ``snapshot_interval`` days).
        """
        days = self.days
        history = {state: np.zeros(days + 1) for state in STATES}
        history["isolated"] = np.zeros(days + 1)
        new_infections = np.zeros(days + 1)
        snapshots: List[dict] = []

        def record(day: int) -> None:
            counts = self.state_counts()
            for key in history:
                history[key][day] = counts[key]
            if snapshot_interval and (day % snapshot_interval == 0 or day == days):
                snapshots.append(self._snapshot(day))

        record(0)
        for day in range(1, days + 1):
            new_infections[day] = self.transmission_step()
            for individual in self.individuals:
                individual.update_state(
                    self.sigma_rate, self.gamma, self.v1, self.v2, self.isolation_duration, self.dt
                )
            for individual in self.individuals:
                individual.move(self.sigma, self.grid_size)
            record(day)

        result = {"time": np.arange(days + 1, dtype=float), "new_infections": new_infections,
                  "snapshots": snapshots}
        result.update(history)
        return result
