"""Spatial SEIR model with Brownian motion on a 2D grid.

Individuals move on a continuous square domain [0, grid_size]^2 with reflecting
walls. Each day an individual takes an independent Gaussian step with standard
deviation `sigma` in x and y (Brownian motion). Infection spreads between
infectious and susceptible individuals within `distance_threshold` grid units,
with probability beta * (1 - d / threshold) per infectious contact.
Exposed and infectious individuals may be placed in isolation by the
strategy parameters v1 (exposed) and v2 (infectious).
"""

import math

import numpy as np
from scipy.spatial import cKDTree

from models.base_model import merge_config
from parameter_validator import ParameterValidator

STATES = ("S", "E", "I", "R")


def _event_happens(rate, dt):
    """Bernoulli trial for a Poisson event with the given per-day rate over dt days."""
    if rate <= 0 or dt <= 0:
        return False
    return np.random.random() < 1.0 - math.exp(-rate * dt)


def _reflect(value, upper):
    """Reflect a coordinate back into [0, upper] at the walls."""
    period = 2.0 * upper
    value = math.fmod(value, period)
    if value < 0:
        value += period
    if value > upper:
        value = period - value
    return value


class Grid:
    """Square 2D domain used for positions and boundary reflection."""

    def __init__(self, width, height):
        self.width = float(width)
        self.height = float(height)

    def reflect(self, x, y):
        """Return the position reflected back into the domain."""
        return _reflect(x, self.width), _reflect(y, self.height)

    def random_position(self):
        """Uniformly distributed position inside the domain."""
        return np.random.uniform(0.0, self.width), np.random.uniform(0.0, self.height)


class Individual:
    """A person with a position, health state and isolation status."""

    def __init__(self, x, y, state):
        if state not in STATES:
            raise ValueError(f"Invalid health state '{state}'; expected one of {STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0       # days spent in the current isolation
        self.isolation_kind = "none"    # "none" | "exposed" | "infectious"

    def move(self, sigma, grid_size):
        """One Brownian motion step (one day). Isolated individuals stay still."""
        if self.is_isolated:
            return
        self.x = _reflect(self.x + np.random.normal(0.0, sigma), grid_size)
        self.y = _reflect(self.y + np.random.normal(0.0, sigma), grid_size)

    def _begin_isolation(self, kind):
        self.is_isolated = True
        self.isolation_kind = kind
        self.isolation_time = 0.0

    def _end_isolation(self):
        self.is_isolated = False
        self.isolation_kind = "none"
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression and isolation.

        sigma_rate: E -> I rate; gamma: I -> R rate; v1: exposed isolation rate;
        v2: infectious isolation rate; isolation_duration: days in isolation.
        """
        # Isolation timer: grows by dt on every call while isolated.
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._end_isolation()

        if self.state == "E":
            if _event_happens(sigma_rate, dt):
                self.state = "I"
            elif not self.is_isolated and _event_happens(v1, dt):
                self._begin_isolation("exposed")
        elif self.state == "I":
            if _event_happens(gamma, dt):
                self.state = "R"
                self._end_isolation()
            elif not self.is_isolated and _event_happens(v2, dt):
                self._begin_isolation("infectious")
        # Susceptible and recovered individuals keep their state.


class SpatialBrownianModel:
    """Agent-based spatial SEIR model driven by Brownian motion.

    Every config value is stored as an attribute with the same name.
    """

    DEFAULTS = {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
        "sigma_rate": 0.1, "gamma": 0.1, "v1": 1.0 / 5.0, "v2": 1.0 / 3.0,
        "isolation_duration": 14, "days": 100, "dt": 1.0, "initial_infected": 5,
        "distance_threshold": 4.0, "seed": 42,
    }

    def __init__(self, config=None):
        cfg = merge_config(self.DEFAULTS, config)
        ParameterValidator().validate_spatial(cfg)
        for key, value in cfg.items():
            setattr(self, key, value)
        self.grid_size = int(self.grid_size)
        self.num_individuals = int(self.num_individuals)
        self.initial_infected = int(self.initial_infected)
        self.days = int(self.days)
        np.random.seed(int(self.seed))
        self.grid = Grid(self.grid_size, self.grid_size)
        self.individuals = self._create_population()

    def _create_population(self):
        """Place individuals uniformly and infect a random subset."""
        infected = set(np.random.choice(self.num_individuals, self.initial_infected,
                                        replace=False).tolist())
        individuals = []
        for index in range(self.num_individuals):
            x, y = self.grid.random_position()
            state = "I" if index in infected else "S"
            individuals.append(Individual(x, y, state))
        return individuals

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals (grid units)."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step: infectious (non-isolated) individuals may infect susceptibles nearby.

        Infection probability for a susceptible individual is
        1 - prod_j (1 - beta * max(0, 1 - d_j / threshold)) over infectious neighbours j.
        Newly infected individuals become "E" and do not transmit in the same step.
        """
        infectious = [ind for ind in self.individuals if ind.state == "I" and not ind.is_isolated]
        susceptible = [ind for ind in self.individuals if ind.state == "S"]
        if not infectious or not susceptible:
            return
        sources = np.array([[ind.x, ind.y] for ind in infectious], dtype=float)
        targets = np.array([[ind.x, ind.y] for ind in susceptible], dtype=float)
        tree = cKDTree(sources)
        neighbours = tree.query_ball_point(targets, r=self.distance_threshold)
        for index, neighbour_ids in enumerate(neighbours):
            if not neighbour_ids:
                continue
            ids = np.asarray(neighbour_ids, dtype=int)
            dist = np.hypot(sources[ids, 0] - targets[index, 0],
                            sources[ids, 1] - targets[index, 1])
            kernel = np.clip(1.0 - dist / self.distance_threshold, 0.0, 1.0)
            escape = float(np.prod(1.0 - self.beta * kernel))
            if np.random.random() < 1.0 - escape:
                susceptible[index].state = "E"

    def _record(self, series, snapshots):
        """Store state counts and a snapshot of positions for the current day."""
        counts = {state: 0 for state in STATES}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        for state in STATES:
            series[state].append(counts[state])
        series["isolated"].append(isolated)
        snapshots.append({
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "state": [ind.state for ind in self.individuals],
            "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
        })

    def run_simulation(self):
        """Simulate `days` days and return counts, isolated counts and position snapshots."""
        series = {key: [] for key in ("S", "E", "I", "R", "isolated")}
        snapshots = []
        self._record(series, snapshots)
        for _ in range(self.days):
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                 self.isolation_duration, self.dt)
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            self._record(series, snapshots)
        result = {"time": np.arange(self.days + 1, dtype=float)}
        for key in ("S", "E", "I", "R", "isolated"):
            result[key] = np.asarray(series[key], dtype=float)
        result["snapshots"] = snapshots
        return result
