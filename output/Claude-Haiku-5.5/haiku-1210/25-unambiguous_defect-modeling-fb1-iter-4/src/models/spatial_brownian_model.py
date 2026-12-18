"""Spatial SEIR-type model with Brownian motion on a 2-D grid.

Individuals move with independent Brownian increments (scaled by sigma*sqrt(dt))
inside a square grid with reflecting boundaries. An susceptible individual
becomes exposed when it is within `transmission_distance` of infectious
individuals; each infectious contact transmits with probability `beta`.
Exposed individuals may be isolated (rate v1) and infectious ones may be
isolated (rate v2); isolated individuals stop moving and stop transmitting.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional

import numpy as np

from models.common import (check_days, check_dt, check_non_negative,
                           check_positive, steps_per_day)

STATES = ("S", "E", "I", "R")
_DEFAULT_RNG = np.random.default_rng()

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
    "transmission_distance": 4.0,
    "seed": 42,
}


def _probability(rate: float, dt: float) -> float:
    """Probability of an exponential event with the given rate within dt."""
    return 1.0 - math.exp(-rate * dt)


def _reflect(position: float, upper: float) -> float:
    """Reflect a coordinate back into [0, upper]."""
    if position < 0.0:
        position = -position
    if position > upper:
        position = 2.0 * upper - position
    return min(max(position, 0.0), upper)


@dataclass(frozen=True)
class IsolationStrategy:
    """Isolation policy: rates for isolating exposed/infectious people and duration."""

    name: str
    exposed_isolation_rate: float
    infectious_isolation_rate: float
    isolation_duration_days: int = 14

    def __post_init__(self) -> None:
        check_non_negative("exposed_isolation_rate", self.exposed_isolation_rate)
        check_non_negative("infectious_isolation_rate", self.infectious_isolation_rate)
        check_non_negative("isolation_duration_days", self.isolation_duration_days)

    def apply(self, config: Dict[str, Any]) -> Dict[str, Any]:
        """Return a copy of a spatial configuration using this strategy."""
        updated = dict(config)
        updated["v1"] = self.exposed_isolation_rate
        updated["v2"] = self.infectious_isolation_rate
        updated["isolation_duration"] = self.isolation_duration_days
        updated["strategy"] = self.name
        return updated


def default_isolation_strategies() -> List[IsolationStrategy]:
    """Strategies used to analyse the inhibition effect of isolation."""
    return [
        IsolationStrategy("no_isolation", 0.0, 0.0, 14),
        IsolationStrategy("exposed_isolation", 1.0 / 5.0, 0.0, 14),
        IsolationStrategy("infectious_isolation", 0.0, 1.0 / 3.0, 14),
        IsolationStrategy("combined_isolation", 1.0 / 5.0, 1.0 / 3.0, 14),
    ]


class Individual:
    """A single person located on the grid with a health state and isolation status."""

    def __init__(self, x, y, state: str = "S") -> None:
        if state not in STATES:
            raise ValueError(f"invalid health state {state!r}; expected one of {STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0
        self.infection_day = -1

    def move(self, sigma: float, grid_size: float, rng=None) -> None:
        """Perform one Brownian motion step; isolated individuals stay still."""
        if self.is_isolated:
            return
        generator = _DEFAULT_RNG if rng is None else rng
        dx, dy = generator.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + float(dx), grid_size)
        self.y = _reflect(self.y + float(dy), grid_size)

    def update_state(self, sigma_rate: float, gamma: float, v1: float, v2: float,
                     isolation_duration: float, dt: float, rng=None) -> None:
        """One time step of disease progression and isolation management.

        sigma_rate: E -> I rate; gamma: I -> R rate; v1: isolation rate of exposed;
        v2: isolation rate of infectious; isolation_time grows by dt while isolated.
        """
        generator = _DEFAULT_RNG if rng is None else rng

        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release()

        if self.state == "E":
            if generator.random() < _probability(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if generator.random() < _probability(gamma, dt):
                self.state = "R"
                self._release()

        if not self.is_isolated:
            if self.state == "E" and generator.random() < _probability(v1, dt):
                self._isolate()
            elif self.state == "I" and generator.random() < _probability(v2, dt):
                self._isolate()

    def _isolate(self) -> None:
        self.is_isolated = True
        self.isolation_time = 0.0

    def _release(self) -> None:
        self.is_isolated = False
        self.isolation_time = 0.0


class SpatialBrownianModel:
    """Agent-based spatial epidemic model driven by Brownian motion."""

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.grid_size = check_positive("grid_size", cfg["grid_size"])
        self.num_individuals = int(check_positive("num_individuals", cfg["num_individuals"]))
        self.sigma = check_non_negative("sigma", cfg["sigma"])
        self.beta = check_non_negative("beta", cfg["beta"])
        if self.beta > 1.0:
            raise ValueError("beta is a per-contact probability and must lie in [0, 1]")
        self.sigma_rate = check_non_negative("sigma_rate", cfg["sigma_rate"])
        self.gamma = check_non_negative("gamma", cfg["gamma"])
        self.v1 = check_non_negative("v1", cfg["v1"])
        self.v2 = check_non_negative("v2", cfg["v2"])
        self.isolation_duration = check_non_negative("isolation_duration",
                                                     cfg["isolation_duration"])
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])
        self.initial_infected = int(check_non_negative("initial_infected",
                                                       cfg["initial_infected"]))
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.transmission_distance = check_positive("transmission_distance",
                                                    cfg["transmission_distance"])
        self.seed = cfg.get("seed")

        # Keep any additional configuration values as attributes.
        for key, value in cfg.items():
            if not hasattr(self, key):
                setattr(self, key, value)

        self.current_day = 0
        self.rng = np.random.default_rng(self.seed)
        self.individuals: List[Individual] = self._create_population()

    def _create_population(self) -> List[Individual]:
        """Place individuals uniformly at random; the first infected are chosen at random."""
        n = self.num_individuals
        positions = self.rng.uniform(0.0, self.grid_size, size=(n, 2))
        infected = set(self.rng.choice(n, size=self.initial_infected,
                                       replace=False).tolist())
        individuals = []
        for idx in range(n):
            state = "I" if idx in infected else "S"
            individual = Individual(positions[idx, 0], positions[idx, 1], state)
            if state == "I":
                individual.infection_day = 0
            individuals.append(individual)
        return individuals

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals (grid units)."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self) -> int:
        """One infection step: susceptibles near infectious individuals may become E.

        A susceptible with k infectious neighbours within transmission_distance is
        infected with probability 1 - (1 - beta)^k. Isolated individuals neither
        transmit nor get infected. Returns the number of new exposures.
        """
        susceptible = [ind for ind in self.individuals
                       if ind.state == "S" and not ind.is_isolated]
        infectious = [ind for ind in self.individuals
                      if ind.state == "I" and not ind.is_isolated]
        if not susceptible or not infectious:
            return 0

        sx = np.array([ind.x for ind in susceptible])
        sy = np.array([ind.y for ind in susceptible])
        ix = np.array([ind.x for ind in infectious])
        iy = np.array([ind.y for ind in infectious])
        dx = sx[:, None] - ix[None, :]
        dy = sy[:, None] - iy[None, :]
        near = (dx * dx + dy * dy) <= self.transmission_distance ** 2
        contacts = near.sum(axis=1)
        probability = 1.0 - (1.0 - self.beta) ** contacts
        draws = self.rng.random(len(susceptible)) < probability

        new_exposures = 0
        for individual, infected in zip(susceptible, draws):
            if infected:
                individual.state = "E"
                individual.infection_day = self.current_day
                new_exposures += 1
        return new_exposures

    def step(self) -> None:
        """Advance the system by one time step dt (movement, transmission, progression)."""
        step_sigma = self.sigma * math.sqrt(self.dt)
        for individual in self.individuals:
            individual.move(step_sigma, self.grid_size, self.rng)
        self.transmission_step()
        for individual in self.individuals:
            individual.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                    self.isolation_duration, self.dt, self.rng)

    def state_counts(self) -> Dict[str, int]:
        """Number of individuals in each health state."""
        counts = {state: 0 for state in STATES}
        for individual in self.individuals:
            counts[individual.state] += 1
        return counts

    def snapshot(self) -> Dict[str, np.ndarray]:
        """Positions, states and isolation flags of all individuals."""
        return {
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "state": np.array([ind.state for ind in self.individuals]),
            "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
        }

    def _record(self, day: int, counts: Dict[str, np.ndarray],
                isolated: np.ndarray) -> None:
        current = self.state_counts()
        for state in STATES:
            counts[state][day] = current[state]
        isolated[day] = sum(1 for ind in self.individuals if ind.is_isolated)

    def run_simulation(self, snapshot_days: Optional[Iterable[int]] = None) -> Dict[str, Any]:
        """Run the simulation from a fresh population.

        Returns arrays "S", "E", "I", "R", "isolated" and "time" (one value per day),
        plus "snapshots": a dict mapping requested days to snapshot dictionaries.
        """
        snap_days = {int(day) for day in (snapshot_days or [])}
        self.rng = np.random.default_rng(self.seed)
        self.current_day = 0
        self.individuals = self._create_population()

        counts = {state: np.zeros(self.days + 1) for state in STATES}
        isolated = np.zeros(self.days + 1)
        snapshots: Dict[int, Dict[str, np.ndarray]] = {}
        self._record(0, counts, isolated)
        if 0 in snap_days:
            snapshots[0] = self.snapshot()

        steps = steps_per_day(self.dt)
        for day in range(1, self.days + 1):
            self.current_day = day
            for _ in range(steps):
                self.step()
            self._record(day, counts, isolated)
            if day in snap_days:
                snapshots[day] = self.snapshot()

        return {
            "time": np.arange(self.days + 1),
            "S": counts["S"],
            "E": counts["E"],
            "I": counts["I"],
            "R": counts["R"],
            "isolated": isolated,
            "snapshots": snapshots,
        }


def compare_isolation_strategies(base_config: Dict[str, Any],
                                 strategies: Iterable[IsolationStrategy]) -> Dict[str, Dict[str, float]]:
    """Run the spatial model under each isolation strategy with identical seeds.

    Returns, per strategy name: peak infectious count, peak day, final size
    (number ever infected) and the maximum number of isolated individuals.
    """
    outcomes: Dict[str, Dict[str, float]] = {}
    for strategy in strategies:
        model = SpatialBrownianModel(strategy.apply(base_config))
        result = model.run_simulation()
        peak_day = int(np.argmax(result["I"]))
        outcomes[strategy.name] = {
            "peak_infected": float(result["I"][peak_day]),
            "peak_day": float(peak_day),
            "final_size": float(model.num_individuals - result["S"][-1]),
            "max_isolated": float(np.max(result["isolated"])),
        }
    return outcomes
