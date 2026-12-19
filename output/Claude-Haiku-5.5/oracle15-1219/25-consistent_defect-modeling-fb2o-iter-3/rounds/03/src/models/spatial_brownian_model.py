"""Spatial SEIR model with Brownian-motion movement and isolation strategies.

Interpretation notes:
* Individuals live in a continuous 2-D domain [0, grid_size]^2 (50 x 50 grid).
* Individuals perform independent Brownian motion (Gaussian steps, std sigma
  per day) and are reflected at the boundaries; isolated individuals stay put.
* Transmission is governed by spatial distance: a susceptible individual can be
  infected by every non-isolated infectious individual within the transmission
  distance threshold (4 grid units). Grid cells of the 50 x 50 grid are used
  only as a spatial index to find nearby candidates efficiently.
* Per-contact infection probability uses an exponential distance decay:
  p(d) = beta * exp(-d / threshold) for d <= threshold, and 0 beyond it.
  Multiple contacts combine as P = 1 - prod(1 - p_i).
* Only non-isolated individuals take part in transmission, which is how
  isolation inhibits spread.
"""

from __future__ import annotations

import math
import time
from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Dict, List, Optional

import numpy as np

from config import SPATIAL_DEFAULTS
from parameter_validator import validate_or_raise
from utils import get_logger, steps_per_day

logger = get_logger()

VALID_STATES = ("S", "E", "I", "R")


def _reflect(position: float, size: float) -> float:
    """Reflect a coordinate back into [0, size] at the walls."""
    if position < 0.0:
        position = -position
    if position > size:
        position = 2.0 * size - position
    return min(max(position, 0.0), float(size))


class Individual:
    """A single agent with a 2-D position, health state and isolation status."""

    def __init__(self, x: float, y: float, state: str = "S"):
        if state not in VALID_STATES:
            raise ValueError(f"invalid health state '{state}', expected one of {VALID_STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma: float, grid_size: float) -> None:
        """One Brownian motion step; isolated individuals do not move."""
        if self.is_isolated:
            return
        dx, dy = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + float(dx), grid_size)
        self.y = _reflect(self.y + float(dy), grid_size)

    def _isolate(self) -> None:
        self.is_isolated = True
        self.isolation_time = 0.0

    def _release(self) -> None:
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt) -> None:
        """One time step of disease progression and isolation management.

        Args:
            sigma_rate: E -> I transition rate (per day).
            gamma: I -> R recovery rate (per day).
            v1: isolation rate for exposed individuals (per day).
            v2: isolation rate for infectious individuals (per day).
            isolation_duration: isolation length in days.
            dt: time step in days.
        """
        if self.state == "E":
            if np.random.random() < min(1.0, sigma_rate * dt):
                self.state = "I"
        elif self.state == "I":
            if np.random.random() < min(1.0, gamma * dt):
                self.state = "R"

        if self.state == "R":
            self._release()
            return

        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release()
            return

        if self.state == "E" and np.random.random() < min(1.0, v1 * dt):
            self._isolate()
        elif self.state == "I" and np.random.random() < min(1.0, v2 * dt):
            self._isolate()


@dataclass(frozen=True)
class IsolationStrategy:
    """An isolation policy: exposed/infectious isolation rates and duration."""

    exposed_isolation_rate: float
    infectious_isolation_rate: float
    duration_days: int

    def to_config(self) -> Dict:
        """Return the matching keys of the spatial model configuration."""
        return {
            "v1": self.exposed_isolation_rate,
            "v2": self.infectious_isolation_rate,
            "isolation_duration": self.duration_days,
        }


ISOLATION_STRATEGIES: Dict[str, IsolationStrategy] = {
    "no_isolation": IsolationStrategy(0.0, 0.0, 14),
    "standard": IsolationStrategy(1.0 / 5.0, 1.0 / 3.0, 14),
    "strict": IsolationStrategy(1.0 / 2.0, 1.0 / 2.0, 21),
    "short_duration": IsolationStrategy(1.0 / 5.0, 1.0 / 3.0, 7),
}


class SpatialBrownianModel:
    """Agent-based spatial SEIR model driven by Brownian motion.

    Config keys (defaults in config.SPATIAL_DEFAULTS): grid_size,
    num_individuals, sigma, beta, sigma_rate, gamma, v1, v2,
    isolation_duration, days, dt, initial_infected,
    transmission_distance_threshold, seed.
    """

    def __init__(self, config=None):
        given = dict(config or {})
        cfg = {**SPATIAL_DEFAULTS, **given}
        validate_or_raise("SPATIAL", cfg)
        for key, value in cfg.items():
            setattr(self, key, value)
        self.grid_size = int(cfg["grid_size"])
        self.num_individuals = int(cfg["num_individuals"])
        self.days = int(cfg["days"])
        self.initial_infected = int(cfg["initial_infected"])
        self.sigma = float(cfg["sigma"])
        self.beta = float(cfg["beta"])
        self.sigma_rate = float(cfg["sigma_rate"])
        self.gamma = float(cfg["gamma"])
        self.v1 = float(cfg["v1"])
        self.v2 = float(cfg["v2"])
        self.isolation_duration = float(cfg["isolation_duration"])
        self.dt = float(cfg["dt"])
        self.transmission_distance_threshold = float(cfg["transmission_distance_threshold"])
        steps_per_day(self.dt)

        self.execution_time = 0.0
        self.history: Optional[Dict] = None
        if cfg.get("seed") is not None:
            np.random.seed(int(cfg["seed"]))
        self.individuals: List[Individual] = self._create_individuals()

    def _create_individuals(self) -> List[Individual]:
        """Place individuals uniformly at random; seed the initial infections."""
        n = self.num_individuals
        xs = np.random.uniform(0.0, self.grid_size, size=n)
        ys = np.random.uniform(0.0, self.grid_size, size=n)
        infected = set(
            np.random.choice(n, size=self.initial_infected, replace=False).tolist()
        )
        return [
            Individual(xs[i], ys[i], "I" if i in infected else "S") for i in range(n)
        ]

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals in grid units."""
        return float(math.hypot(ind1.x - ind2.x, ind1.y - ind2.y))

    def transmission_probability(self, distance: float) -> float:
        """Per-contact infection probability at a given distance.

        p(d) = beta * exp(-d / threshold) for d <= threshold, otherwise 0.
        """
        threshold = self.transmission_distance_threshold
        if distance > threshold:
            return 0.0
        return float(self.beta * math.exp(-distance / threshold))

    def _index_cell(self, ind: Individual):
        """Spatial-index bucket (side = distance threshold) containing an individual."""
        size = self.transmission_distance_threshold
        return (int(math.floor(ind.x / size)), int(math.floor(ind.y / size)))

    def transmission_step(self) -> int:
        """Infect susceptible individuals within the transmission distance of infectious ones.

        Only non-isolated individuals take part. For each susceptible, the
        infection probability combines the per-contact probabilities of all
        non-isolated infectious individuals within the threshold distance:
        P = 1 - prod(1 - p(d_ij)). Newly infected individuals become "E" after
        all infection decisions of this step are made.

        Returns:
            Number of individuals newly exposed in this step.
        """
        susceptibles = []
        infectious_index = defaultdict(list)
        for ind in self.individuals:
            if ind.is_isolated:
                continue
            if ind.state == "S":
                susceptibles.append(ind)
            elif ind.state == "I":
                infectious_index[self._index_cell(ind)].append(ind)

        if not susceptibles or not infectious_index:
            return 0

        newly_exposed = []
        for sus in susceptibles:
            cx, cy = self._index_cell(sus)
            p_escape = 1.0
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for inf in infectious_index.get((cx + dx, cy + dy), ()):
                        p_contact = self.transmission_probability(
                            self.calculate_distance(sus, inf)
                        )
                        p_escape *= 1.0 - p_contact
            if p_escape < 1.0 and np.random.random() < 1.0 - p_escape:
                newly_exposed.append(sus)

        for ind in newly_exposed:
            ind.state = "E"
        return len(newly_exposed)

    def state_counts(self) -> Dict[str, int]:
        """Return the number of individuals in each health state."""
        counts = Counter(ind.state for ind in self.individuals)
        return {state: counts.get(state, 0) for state in VALID_STATES}

    def snapshot(self, time_value: float) -> Dict:
        """Return positions, states and isolation flags at one instant."""
        positions = np.array([[ind.x, ind.y] for ind in self.individuals], dtype=float)
        states = np.array([ind.state for ind in self.individuals])
        isolated = np.array([ind.is_isolated for ind in self.individuals], dtype=bool)
        return {
            "time": float(time_value),
            "positions": positions,
            "states": states,
            "isolated": isolated,
        }

    def _record(self, history: Dict, time_value: float) -> None:
        counts = self.state_counts()
        history["time"].append(float(time_value))
        for state in VALID_STATES:
            history[state].append(counts[state])
        history["isolated"].append(sum(1 for ind in self.individuals if ind.is_isolated))

    def run_simulation(self, record_snapshots: bool = False) -> Dict:
        """Run the agent-based simulation.

        Args:
            record_snapshots: store per-step positions for animation frames.

        Returns:
            dict with numpy arrays "time", "S", "E", "I", "R", "isolated",
            plus "execution_time_seconds" and "snapshots" (list, possibly empty).
        """
        steps = int(round(self.days / self.dt))
        if steps < 1:
            raise ValueError("simulation must contain at least one step")
        move_sigma = self.sigma * math.sqrt(self.dt)
        history = {key: [] for key in ("time", "S", "E", "I", "R", "isolated")}
        snapshots = []

        start = time.perf_counter()
        self._record(history, 0.0)
        if record_snapshots:
            snapshots.append(self.snapshot(0.0))
        for step in range(1, steps + 1):
            for ind in self.individuals:
                ind.move(move_sigma, self.grid_size)
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(
                    self.sigma_rate,
                    self.gamma,
                    self.v1,
                    self.v2,
                    self.isolation_duration,
                    self.dt,
                )
            current_time = step * self.dt
            self._record(history, current_time)
            if record_snapshots:
                snapshots.append(self.snapshot(current_time))
        self.execution_time = time.perf_counter() - start

        result = {key: np.asarray(values, dtype=float) for key, values in history.items()}
        result["execution_time_seconds"] = self.execution_time
        result["snapshots"] = snapshots
        self.history = result
        logger.info(
            "spatial simulation finished in %.2f s (final I=%d, R=%d)",
            self.execution_time,
            int(result["I"][-1]),
            int(result["R"][-1]),
        )
        return result


def compare_isolation_strategies(base_config=None, strategies=None) -> Dict[str, Dict]:
    """Run the spatial model once per isolation strategy with identical seeds.

    Returns:
        dict mapping strategy name to the simulation result dictionary.
    """
    strategies = strategies or ISOLATION_STRATEGIES
    base = dict(base_config or {})
    results = {}
    for name, strategy in strategies.items():
        cfg = {**base, **strategy.to_config()}
        model = SpatialBrownianModel(cfg)
        results[name] = model.run_simulation()
        logger.info("isolation strategy '%s' simulated", name)
    return results
