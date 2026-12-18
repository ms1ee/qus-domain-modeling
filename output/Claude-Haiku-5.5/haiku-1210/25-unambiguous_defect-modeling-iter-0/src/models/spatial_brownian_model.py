"""Spatial SEIR-type model: Brownian motion on a 2D grid, proximity-based transmission
and isolation strategies."""

import logging
import math
from collections import Counter
from dataclasses import dataclass

import numpy as np

from models.common import require_integer, require_non_negative, require_positive

logger = logging.getLogger(__name__)

VALID_STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,                 # Brownian motion intensity (std per day per axis)
    "beta": 0.04,                 # transmission probability at zero distance
    "transmission_distance": 4.0,  # grid units
    "sigma_rate": 0.1,            # E -> I rate
    "gamma": 0.1,                 # I -> R rate
    "v1": 1.0 / 5.0,              # daily isolation rate of exposed individuals
    "v2": 1.0 / 3.0,              # daily isolation rate of infectious individuals
    "isolation_duration": 14,     # days
    "days": 120,
    "dt": 1.0,
    "initial_infected": 10,
    "frame_interval": 5,
    "seed": 2024,
}


@dataclass
class IsolationStrategy:
    """An isolation policy for the spatial model."""

    name: str
    exposed_isolation_rate: float
    infectious_isolation_rate: float
    isolation_duration_days: int

    def to_config(self):
        """Return the configuration keys that implement this strategy."""
        return {
            "v1": self.exposed_isolation_rate,
            "v2": self.infectious_isolation_rate,
            "isolation_duration": self.isolation_duration_days,
        }


def default_isolation_strategies():
    """Return the isolation strategies compared in the spatial experiment."""
    return [
        IsolationStrategy("no_isolation", 0.0, 0.0, 14),
        IsolationStrategy("exposed_isolation", 1.0 / 5.0, 0.0, 14),
        IsolationStrategy("infectious_isolation", 0.0, 1.0 / 3.0, 14),
        IsolationStrategy("combined", 1.0 / 5.0, 1.0 / 3.0, 14),
    ]


class SpatialGrid:
    """Rectangular domain in which individuals move."""

    def __init__(self, width, height):
        self.width = require_integer("width", width, minimum=1)
        self.height = require_integer("height", height, minimum=1)

    def random_position(self):
        """Return a uniformly random (x, y) position inside the grid."""
        return (float(np.random.uniform(0.0, self.width)),
                float(np.random.uniform(0.0, self.height)))

    def contains(self, x, y):
        """Return True if (x, y) lies inside the grid."""
        return 0.0 <= x <= self.width and 0.0 <= y <= self.height


def _reflect(position, upper):
    """Reflect a coordinate back into [0, upper] at the grid boundary."""
    position = abs(position)
    if position > upper:
        position = 2.0 * upper - position
    return min(max(position, 0.0), upper)


def _probability(rate, dt):
    """Probability of at least one event of a Poisson process with rate over dt."""
    return 1.0 - math.exp(-rate * dt)


class Individual:
    """A person with a position, an epidemiological state and isolation status."""

    def __init__(self, x, y, state="S"):
        if state not in VALID_STATES:
            raise ValueError(f"state must be one of {VALID_STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0
        self.days_in_state = 0

    def move(self, sigma, grid_size):
        """Perform one Brownian motion step; isolated individuals stay still."""
        if self.is_isolated or sigma <= 0:
            return
        self.x = _reflect(self.x + np.random.normal(0.0, sigma), grid_size)
        self.y = _reflect(self.y + np.random.normal(0.0, sigma), grid_size)

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """Advance isolation status and disease progression by one time step of length dt.

        Exposed people are isolated with probability v1 per day and infectious people
        with probability v2 per day. Isolation lasts isolation_duration days; the
        isolation_time counter grows by dt per call while isolated.
        """
        # Isolation management.
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release()
        elif self.state in ("E", "I"):
            rate = v1 if self.state == "E" else v2
            if rate > 0 and np.random.random() < _probability(rate, dt):
                self.is_isolated = True
                self.isolation_time = 0.0

        # Disease progression.
        if self.state == "E" and np.random.random() < _probability(sigma_rate, dt):
            self.state = "I"
            self.days_in_state = 0
        elif self.state == "I" and np.random.random() < _probability(gamma, dt):
            self.state = "R"
            self.days_in_state = 0
            self._release()
        else:
            self.days_in_state += 1

    def _release(self):
        """End isolation."""
        self.is_isolated = False
        self.isolation_time = 0.0


class SpatialBrownianModel:
    """Agent-based SEIR-type model on a 2D grid with Brownian movement.

    Each day: infection step, state/isolation update and Brownian movement.
    Infectious, non-isolated individuals infect susceptible individuals with probability
    beta * (1 - d / transmission_distance) for each distance d within the transmission
    distance. Isolated individuals neither move nor transmit.
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.grid_size = require_integer("grid_size", cfg["grid_size"], minimum=1)
        self.num_individuals = require_integer("num_individuals", cfg["num_individuals"], 1)
        self.sigma = require_non_negative("sigma", cfg["sigma"])
        self.beta = require_non_negative("beta", cfg["beta"])
        if self.beta > 1.0:
            raise ValueError("beta is a probability and must not exceed 1")
        self.transmission_distance = require_positive(
            "transmission_distance", cfg["transmission_distance"])
        self.sigma_rate = require_non_negative("sigma_rate", cfg["sigma_rate"])
        self.gamma = require_non_negative("gamma", cfg["gamma"])
        self.v1 = require_non_negative("v1", cfg["v1"])
        self.v2 = require_non_negative("v2", cfg["v2"])
        self.isolation_duration = require_non_negative(
            "isolation_duration", cfg["isolation_duration"])
        self.days = require_integer("days", cfg["days"], minimum=1)
        self.dt = require_positive("dt", cfg["dt"])
        if self.dt > 1.0:
            raise ValueError("dt must not exceed 1 day")
        self.initial_infected = require_integer("initial_infected", cfg["initial_infected"], 0)
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected must not exceed num_individuals")
        self.frame_interval = require_integer("frame_interval", cfg["frame_interval"], 1)
        self.seed = None if cfg["seed"] is None else require_integer("seed", cfg["seed"], 0)
        self.grid = SpatialGrid(self.grid_size, self.grid_size)
        self.individuals = []
        self.snapshots = []

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """Infect susceptibles near infectious individuals; returns the number of new infections.

        Infected susceptibles change state to "E"; no movement or other changes occur.
        """
        infectious = [ind for ind in self.individuals
                      if ind.state == "I" and not ind.is_isolated]
        susceptible = [ind for ind in self.individuals if ind.state == "S"]
        if not infectious or not susceptible or self.beta == 0.0:
            return 0
        sources = np.array([[ind.x, ind.y] for ind in infectious])
        targets = np.array([[ind.x, ind.y] for ind in susceptible])
        diff = targets[:, None, :] - sources[None, :, :]
        distances = np.sqrt(np.sum(diff ** 2, axis=2))
        radius = self.transmission_distance
        prob = np.where(distances <= radius, self.beta * (1.0 - distances / radius), 0.0)
        infection_prob = 1.0 - np.prod(1.0 - prob, axis=1)
        draws = np.random.random(len(susceptible)) < infection_prob
        new_cases = 0
        for individual, hit in zip(susceptible, draws):
            if hit:
                individual.state = "E"
                individual.days_in_state = 0
                new_cases += 1
        return new_cases

    def _initialise_population(self):
        """Create individuals at random positions; the first initial_infected are infectious."""
        population = []
        for index in range(self.num_individuals):
            x, y = self.grid.random_position()
            state = "I" if index < self.initial_infected else "S"
            population.append(Individual(x, y, state))
        return population

    def _record(self, history):
        """Append current state counts to the history dictionary."""
        counts = Counter(ind.state for ind in self.individuals)
        for state in VALID_STATES:
            history[state].append(counts.get(state, 0))
        history["isolated"].append(sum(1 for ind in self.individuals if ind.is_isolated))

    def _maybe_snapshot(self, day):
        """Store positions and states for animation frames at the configured interval."""
        if day % self.frame_interval != 0:
            return
        self.snapshots.append({
            "day": day,
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "states": np.array([ind.state for ind in self.individuals]),
            "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
        })

    def run_simulation(self):
        """Run the stochastic simulation and return daily counts.

        Returns:
            dict with numpy arrays "time", "S", "E", "I", "R", "isolated", plus
            "peak_infected", "peak_day", "total_infected" (ever infected) and
            "new_infections" (total new infections over the run).
        """
        if self.seed is not None:
            np.random.seed(self.seed)
        self.individuals = self._initialise_population()
        self.snapshots = []
        history = {state: [] for state in VALID_STATES}
        history["isolated"] = []
        self._record(history)
        self._maybe_snapshot(0)

        steps_per_day = int(round(1.0 / self.dt))
        step = 1.0 / steps_per_day
        total_new = 0
        for day in range(1, self.days + 1):
            for _ in range(steps_per_day):
                total_new += self.transmission_step()
                for ind in self.individuals:
                    ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                     self.isolation_duration, step)
                for ind in self.individuals:
                    ind.move(self.sigma * math.sqrt(step), self.grid_size)
            self._record(history)
            self._maybe_snapshot(day)

        arrays = {key: np.array(values, dtype=float) for key, values in history.items()}
        infected = arrays["I"]
        peak_index = int(np.argmax(infected))
        result = {
            "time": np.arange(self.days + 1),
            "S": arrays["S"],
            "E": arrays["E"],
            "I": arrays["I"],
            "R": arrays["R"],
            "isolated": arrays["isolated"],
            "peak_infected": float(infected[peak_index]),
            "peak_day": peak_index,
            "total_infected": float(self.num_individuals - arrays["S"][-1]),
            "new_infections": int(total_new),
        }
        logger.info("Spatial run finished: peak I=%.0f on day %d, total infected=%.0f",
                    result["peak_infected"], peak_index, result["total_infected"])
        return result
