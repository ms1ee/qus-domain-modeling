"""Spatial SEIR-type model with Brownian motion on a 2D grid.

Individuals perform Brownian motion on a grid_size x grid_size domain with
reflecting boundaries. Infection can occur between an infectious individual and a
susceptible individual that lie within the transmission distance threshold of each
other. The transmission probability decreases with spatial distance:
p(d) = beta * (1 - d / threshold) for d <= threshold, and 0 otherwise.
Isolated infectious individuals do not transmit and do not move; isolation ends after
isolation_duration days or on recovery.
"""

import math
from collections import defaultdict
from dataclasses import dataclass

import numpy as np

from .validation import ParameterValidator

VALID_STATES = ("S", "E", "I", "R")

_rng = np.random.default_rng(42)


def set_random_seed(seed):
    """Re-seed the module-level random generator used by the spatial model."""
    global _rng
    _rng = np.random.default_rng(seed)


@dataclass(frozen=True)
class IsolationStrategy:
    """A named isolation policy."""

    name: str
    exposed_isolation_rate: float
    infectious_isolation_rate: float
    isolation_duration_days: int


ISOLATION_STRATEGIES = {
    "no_isolation": IsolationStrategy("no_isolation", 0.0, 0.0, 14),
    "standard": IsolationStrategy("standard", 1.0 / 5.0, 1.0 / 3.0, 14),
    "strict": IsolationStrategy("strict", 0.5, 0.5, 14),
    "short_duration": IsolationStrategy("short_duration", 1.0 / 5.0, 1.0 / 3.0, 7),
}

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
    "days": 100,
    "dt": 1.0,
    "initial_infected": 20,
    "transmission_distance": 4.0,
    "seed": 42,
    "strategy": None,
}


def _reflect(position, low, high):
    """Reflect a coordinate back into [low, high] at the domain boundary."""
    while position < low or position > high:
        if position < low:
            position = 2.0 * low - position
        if position > high:
            position = 2.0 * high - position
    return position


def _probability(rate, dt):
    """Probability of at least one event in a time step dt for a rate."""
    return 1.0 - math.exp(-rate * dt)


class Individual:
    """A single person located on the grid."""

    def __init__(self, x, y, state="S"):
        if state not in VALID_STATES:
            raise ValueError(f"invalid individual state '{state}', expected one of {VALID_STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """One Brownian motion step; isolated individuals do not move."""
        if self.is_isolated:
            return
        dx, dy = _rng.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + float(dx), 0.0, float(grid_size))
        self.y = _reflect(self.y + float(dy), 0.0, float(grid_size))

    def _isolate(self):
        self.is_isolated = True
        self.isolation_time = 0.0

    def _release(self):
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression and isolation management.

        Args:
            sigma_rate: E -> I rate per day.
            gamma: I -> R rate per day.
            v1: Isolation rate of exposed individuals per day.
            v2: Isolation rate of infectious individuals per day.
            isolation_duration: Days an individual stays isolated.
            dt: Length of the time step in days.
        """
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release()

        if self.state == "E":
            if _rng.random() < _probability(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if _rng.random() < _probability(gamma, dt):
                self.state = "R"
                self._release()

        if self.is_isolated or self.state == "S" or self.state == "R":
            return
        if self.state == "E" and _rng.random() < _probability(v1, dt):
            self._isolate()
        elif self.state == "I" and _rng.random() < _probability(v2, dt):
            self._isolate()


class SpatialBrownianModel:
    """Spatial epidemic model with Brownian motion and isolation management."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
        for key, value in cfg.items():
            setattr(self, key, value)
        if self.strategy is not None:
            if self.strategy not in ISOLATION_STRATEGIES:
                raise ValueError(f"unknown isolation strategy '{self.strategy}'; "
                                 f"choose from {sorted(ISOLATION_STRATEGIES)}")
            policy = ISOLATION_STRATEGIES[self.strategy]
            self.v1 = policy.exposed_isolation_rate
            self.v2 = policy.infectious_isolation_rate
            self.isolation_duration = policy.isolation_duration_days
        self.individual_count = self.num_individuals
        self.transmission_distance_threshold = self.transmission_distance
        self.simulation_days = self.days
        self.individuals = []
        self.snapshots = []
        self.last_new_infections = 0
        self._validate()
        self.reset()

    def _validate(self):
        """Raise ValueError if any parameter is invalid."""
        v = ParameterValidator("SpatialBrownian")
        v.check_positive_integer("grid_size", self.grid_size)
        v.check_positive_integer("num_individuals", self.num_individuals)
        v.check_non_negative("sigma", self.sigma)
        v.check_range("beta", self.beta, 0.0, 1.0)
        v.check_non_negative("sigma_rate", self.sigma_rate)
        v.check_non_negative("gamma", self.gamma)
        v.check_non_negative("v1", self.v1)
        v.check_non_negative("v2", self.v2)
        v.check_non_negative("isolation_duration", self.isolation_duration)
        v.check_positive("transmission_distance", self.transmission_distance)
        v.check_time(self.days, self.dt)
        v.raise_if_invalid()
        if not (v.check_range("initial_infected", self.initial_infected,
                              0, self.num_individuals)):
            v.raise_if_invalid()

    def reset(self):
        """Re-seed the generator and create the population at random positions."""
        self._validate()
        set_random_seed(self.seed)
        n = int(self.num_individuals)
        positions = _rng.uniform(0.0, float(self.grid_size), size=(n, 2))
        infected = set(_rng.choice(n, size=int(self.initial_infected), replace=False).tolist())
        self.individuals = [
            Individual(positions[i, 0], positions[i, 1], "I" if i in infected else "S")
            for i in range(n)
        ]
        self.snapshots = []
        self.last_new_infections = 0

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals in grid units."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_probability(self, distance):
        """Infection probability of one contact at the given distance.

        p = beta * (1 - d / threshold) for d <= threshold, otherwise 0.
        """
        threshold = float(self.transmission_distance_threshold)
        if distance > threshold:
            return 0.0
        return float(self.beta) * (1.0 - float(distance) / threshold)

    def _bucket_of(self, ind):
        """Index of the square bucket (side = threshold) containing ind."""
        size = float(self.transmission_distance_threshold)
        return int(math.floor(ind.x / size)), int(math.floor(ind.y / size))

    def transmission_step(self):
        """One infection step using the distance-based transmission probability.

        Each susceptible individual is compared with every non-isolated infectious
        individual within the transmission distance threshold (found through a
        neighbourhood search of threshold-sized buckets). Infected susceptibles
        become exposed ("E"). No movement or other state changes occur.

        Returns:
            Number of newly exposed individuals.
        """
        threshold = float(self.transmission_distance_threshold)
        sources = defaultdict(list)
        for ind in self.individuals:
            if ind.state == "I" and not ind.is_isolated:
                sources[self._bucket_of(ind)].append(ind)

        newly_exposed = []
        for ind in self.individuals:
            if ind.state != "S" or ind.is_isolated:
                continue
            bx, by = self._bucket_of(ind)
            infected_now = False
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for src in sources.get((bx + dx, by + dy), ()):
                        distance = self.calculate_distance(ind, src)
                        if distance > threshold:
                            continue
                        if _rng.random() < self.transmission_probability(distance):
                            infected_now = True
                            break
                    if infected_now:
                        break
                if infected_now:
                    break
            if infected_now:
                newly_exposed.append(ind)

        for ind in newly_exposed:
            ind.state = "E"
        self.last_new_infections = len(newly_exposed)
        return len(newly_exposed)

    def _append_counts(self, history, new_infections):
        counts = {state: 0 for state in VALID_STATES}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            isolated += int(ind.is_isolated)
        for state in VALID_STATES:
            history[state].append(counts[state])
        history["isolated"].append(isolated)
        history["new_infections"].append(new_infections)

    def _record_snapshot(self, step):
        self.snapshots.append({
            "day": step,
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "states": np.array([ind.state for ind in self.individuals]),
            "isolated": np.array([ind.is_isolated for ind in self.individuals]),
        })

    def run_simulation(self, frame_interval=0):
        """Run the spatial simulation.

        Each step moves individuals, applies transmission and then updates states
        and isolation. One step represents dt days.

        Args:
            frame_interval: If > 0, store a snapshot every this many steps (for frames).

        Returns:
            dict with numpy arrays "S", "E", "I", "R", "isolated", "new_infections"
            and "time" (days), one value per step including the initial state.
        """
        self.reset()
        steps = int(round(float(self.days) / float(self.dt)))
        history = {"S": [], "E": [], "I": [], "R": [], "isolated": [], "new_infections": []}
        self._append_counts(history, 0)
        if frame_interval > 0:
            self._record_snapshot(0)
        for step in range(1, steps + 1):
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            new = self.transmission_step()
            for ind in self.individuals:
                ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                 self.isolation_duration, self.dt)
            self._append_counts(history, new)
            if frame_interval > 0 and step % frame_interval == 0:
                self._record_snapshot(step)
        result = {key: np.asarray(values, dtype=float) for key, values in history.items()}
        result["time"] = np.arange(steps + 1, dtype=float) * float(self.dt)
        return result
