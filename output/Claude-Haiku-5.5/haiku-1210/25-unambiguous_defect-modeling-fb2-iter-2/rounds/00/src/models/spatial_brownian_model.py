"""Spatial SEIR-type model with Brownian motion on a 2-D grid.

Individuals perform independent Brownian motion on a square grid with
reflecting boundaries. Infection is possible between susceptible and
infectious individuals that are close to each other. Individuals can be
placed in isolation: exposed individuals are isolated with rate v1 and
infectious individuals with rate v2; isolated individuals do not move,
neither transmit nor get infected, and are released after
``isolation_duration`` days.
"""

import math
from dataclasses import dataclass

import numpy as np

from models.numerics import merge_config, require_days, require_number

STATES = ("S", "E", "I", "R")
STATE_CODES = {"S": 0, "E": 1, "I": 2, "R": 3}

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "sigma_rate": 0.1,
    "gamma": 0.1,
    "v1": 0.2,
    "v2": 1.0 / 3.0,
    "isolation_duration": 14,
    "days": 120,
    "dt": 1.0,
    "initial_infected": 5,
    "transmission_distance": 4.0,
    "seed": 42,
}


@dataclass(frozen=True)
class IsolationStrategy:
    """A named isolation policy."""

    name: str
    exposed_isolation_rate: float
    infectious_isolation_rate: float
    isolation_duration_days: int


ISOLATION_STRATEGIES = (
    IsolationStrategy("no_isolation", 0.0, 0.0, 14),
    IsolationStrategy("exposed_isolation", 1.0 / 5.0, 0.0, 14),
    IsolationStrategy("infectious_isolation", 0.0, 1.0 / 3.0, 14),
    IsolationStrategy("combined_isolation", 1.0 / 5.0, 1.0 / 3.0, 14),
)


def strategy_config(strategy):
    """Convert an IsolationStrategy into model configuration keys."""
    return {
        "v1": strategy.exposed_isolation_rate,
        "v2": strategy.infectious_isolation_rate,
        "isolation_duration": strategy.isolation_duration_days,
    }


def _reflect(value, limit):
    """Reflect a coordinate back into [0, limit]."""
    if value < 0.0:
        value = -value
    if value > limit:
        value = 2.0 * limit - value
    return min(max(value, 0.0), limit)


def _probability(rate, dt):
    """Probability of at least one event of a Poisson process in time dt."""
    return 1.0 - math.exp(-max(rate, 0.0) * dt)


class Individual:
    """A single person located on the grid."""

    def __init__(self, x, y, state="S"):
        if state not in STATES:
            raise ValueError(f"invalid infection state {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """Apply one Brownian motion step; isolated individuals stay put."""
        if self.is_isolated:
            return
        if sigma < 0:
            raise ValueError("sigma must be >= 0")
        dx, dy = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + float(dx), grid_size)
        self.y = _reflect(self.y + float(dy), grid_size)

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression and isolation management.

        Args:
            sigma_rate: E -> I rate (per unit time).
            gamma: I -> R rate.
            v1: isolation rate of exposed individuals.
            v2: isolation rate of infectious individuals.
            isolation_duration: length of an isolation episode.
            dt: length of the time step; isolation_time grows by dt.
        """
        if dt <= 0:
            raise ValueError("dt must be positive")
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0

        # Disease progression.
        if self.state == "E":
            if np.random.random() < _probability(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if np.random.random() < _probability(gamma, dt):
                self.state = "R"

        # Recovered individuals are no longer isolated.
        if self.state == "R":
            self.is_isolated = False
            self.isolation_time = 0.0
            return

        # Isolation decision for infected-but-not-isolated individuals.
        if not self.is_isolated and self.state in ("E", "I"):
            rate = v1 if self.state == "E" else v2
            if np.random.random() < _probability(rate, dt):
                self.is_isolated = True
                self.isolation_time = 0.0


class SpatialBrownianModel:
    """Agent-based spatial epidemic model with Brownian movement."""

    def __init__(self, config=None):
        self.config = merge_config(DEFAULT_CONFIG, config)
        for key, value in self.config.items():
            setattr(self, key, value)
        self.individuals = []
        self.snapshots = []
        self.result = None
        self.validate()
        self._initialize_population()

    def validate(self):
        """Check parameter validity.

        Raises:
            ValueError: for invalid grid, population, rates or durations.
        """
        self.grid_size = require_number("grid_size", self.grid_size, 0, strict_min=True)
        count = require_number("num_individuals", self.num_individuals, 1)
        if count != int(count):
            raise ValueError("num_individuals must be an integer")
        self.num_individuals = int(count)
        self.sigma = require_number("sigma", self.sigma, 0)
        self.beta = require_number("beta", self.beta, 0)
        self.sigma_rate = require_number("sigma_rate", self.sigma_rate, 0)
        self.gamma = require_number("gamma", self.gamma, 0)
        self.v1 = require_number("v1", self.v1, 0)
        self.v2 = require_number("v2", self.v2, 0)
        self.isolation_duration = require_number("isolation_duration", self.isolation_duration, 0)
        self.days = require_days(self.days)
        self.dt = require_number("dt", self.dt, 0, strict_min=True)
        infected = require_number("initial_infected", self.initial_infected, 0)
        if infected != int(infected) or infected > self.num_individuals:
            raise ValueError("initial_infected must be an integer not exceeding num_individuals")
        self.initial_infected = int(infected)
        self.transmission_distance = require_number(
            "transmission_distance", self.transmission_distance, 0, strict_min=True
        )

    def _initialize_population(self):
        """Place individuals uniformly at random; the first few are infected."""
        n = self.num_individuals
        positions = np.random.uniform(0.0, self.grid_size, size=(n, 2))
        infected_ids = set(np.random.choice(n, self.initial_infected, replace=False).tolist())
        self.individuals = [
            Individual(x, y, "I" if idx in infected_ids else "S")
            for idx, (x, y) in enumerate(positions.tolist())
        ]

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals (grid units)."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step using self.beta.

        Each non-isolated susceptible individual is exposed with probability
        1 - prod(1 - p_ij) over all non-isolated infectious individuals j,
        where p_ij = beta * max(0, 1 - d_ij / transmission_distance).
        Only the state of susceptible individuals changes (S -> E).

        Returns:
            int: number of new exposures.
        """
        infectious = [ind for ind in self.individuals
                      if ind.state == "I" and not ind.is_isolated]
        susceptible = [ind for ind in self.individuals
                       if ind.state == "S" and not ind.is_isolated]
        if not infectious or not susceptible:
            return 0
        inf_x = np.array([ind.x for ind in infectious])
        inf_y = np.array([ind.y for ind in infectious])
        sus_x = np.array([ind.x for ind in susceptible])
        sus_y = np.array([ind.y for ind in susceptible])
        dx = sus_x[:, None] - inf_x[None, :]
        dy = sus_y[:, None] - inf_y[None, :]
        distance = np.hypot(dx, dy)
        kernel = np.clip(1.0 - distance / self.transmission_distance, 0.0, None)
        p = np.clip(self.beta * kernel, 0.0, 1.0 - 1e-12)
        log_escape = np.log1p(-p).sum(axis=1)
        infection_prob = -np.expm1(log_escape)
        draws = np.random.random(len(susceptible)) < infection_prob
        for individual, infected in zip(susceptible, draws):
            if infected:
                individual.state = "E"
        return int(draws.sum())

    def _record(self, history):
        """Append current state counts to the history dictionary."""
        counts = {state: 0 for state in STATES}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        for state in STATES:
            history[state].append(counts[state])
        history["isolated"].append(isolated)

    def _snapshot(self):
        """Return an array (n, 4): x, y, state code, isolated flag."""
        return np.array([
            [ind.x, ind.y, STATE_CODES[ind.state], 1.0 if ind.is_isolated else 0.0]
            for ind in self.individuals
        ], dtype=float)

    def run_simulation(self):
        """Run the agent-based simulation from a fresh random population.

        Returns:
            dict with numpy arrays "time", "S", "E", "I", "R", "isolated"
            (one value per step, including the initial state).
        """
        self.validate()
        self._initialize_population()
        history = {"S": [], "E": [], "I": [], "R": [], "isolated": []}
        self.snapshots = []
        self._record(history)
        self.snapshots.append(self._snapshot())
        for _ in range(self.days):
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                 self.isolation_duration, self.dt)
            self._record(history)
            self.snapshots.append(self._snapshot())
        result = {key: np.asarray(values, dtype=float) for key, values in history.items()}
        result["time"] = np.arange(self.days + 1, dtype=float) * self.dt
        self.result = result
        return result
