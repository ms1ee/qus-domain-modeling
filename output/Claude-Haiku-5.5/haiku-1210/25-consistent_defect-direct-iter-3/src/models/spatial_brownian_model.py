"""Spatial SEIR model with Brownian motion of individuals on a 2D grid.

* Individuals move by independent Brownian increments (std = sigma * sqrt(dt)) and
  are reflected at the grid boundary.
* Transmission only occurs between a susceptible and an infectious individual that
  share a transmission cell (cells of side length transmission_threshold) and whose
  Euclidean distance is within transmission_threshold. Per step the infection
  probability is beta * dt * (1 - d / transmission_threshold).
* Exposed (E) and infectious (I) individuals can be placed in isolation with rates
  v1 (exposed) and v2 (infectious). Isolated individuals stop moving and do not
  transmit; they are released after isolation_duration days.
"""

import math
from collections import defaultdict

import numpy as np

from models.integrator import steps_per_day
from utils import (
    check_days,
    check_dt,
    check_non_negative,
    check_positive,
    check_range,
    merge_config,
)

VALID_STATES = ("S", "E", "I", "R")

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
    "initial_infected": 10,
    "transmission_threshold": 4.0,
    "snapshot_interval": 10,
    "seed": None,
}


def _prob(rate, dt):
    """Probability of an event with the given per-day rate during a step of length dt."""
    return 1.0 - math.exp(-rate * dt)


def _reflect(value, lower, upper):
    """Reflect a coordinate back into [lower, upper] (elastic boundary)."""
    span = upper - lower
    shifted = (value - lower) % (2.0 * span)
    if shifted > span:
        shifted = 2.0 * span - shifted
    return lower + shifted


class Individual:
    """A single individual with a 2D position, epidemic state and isolation status."""

    def __init__(self, x, y, state):
        if state not in VALID_STATES:
            raise ValueError(f"invalid state {state!r}; expected one of {VALID_STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """One Brownian motion step with standard deviation sigma per axis."""
        if self.is_isolated:
            return
        if sigma < 0:
            raise ValueError(f"sigma must be non-negative, got {sigma}")
        if sigma > 0:
            dx, dy = np.random.normal(0.0, sigma, size=2)
        else:
            dx, dy = 0.0, 0.0
        self.x = _reflect(self.x + dx, 0.0, grid_size)
        self.y = _reflect(self.y + dy, 0.0, grid_size)

    def _isolate(self):
        self.is_isolated = True
        self.isolation_time = 0.0

    def _release(self):
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression (E->I, I->R) and isolation management."""
        previous = self.state
        if previous == "E" and np.random.random() < _prob(sigma_rate, dt):
            self.state = "I"
        elif previous == "I" and np.random.random() < _prob(gamma, dt):
            self.state = "R"

        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration or self.state == "R":
                self._release()
        else:
            if self.state == "E" and np.random.random() < _prob(v1, dt):
                self._isolate()
            elif self.state == "I" and np.random.random() < _prob(v2, dt):
                self._isolate()


class SpatialBrownianModel:
    """Agent-based spatial SEIR model driven by Brownian motion."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.grid_size = check_positive("grid_size", cfg["grid_size"])
        self.num_individuals = int(check_positive("num_individuals", cfg["num_individuals"]))
        self.sigma = check_non_negative("sigma", cfg["sigma"])
        self.beta = check_range("beta", cfg["beta"], 0.0, 1.0)
        self.sigma_rate = check_non_negative("sigma_rate", cfg["sigma_rate"])
        self.gamma = check_non_negative("gamma", cfg["gamma"])
        self.v1 = check_non_negative("v1", cfg["v1"])
        self.v2 = check_non_negative("v2", cfg["v2"])
        self.isolation_duration = check_non_negative("isolation_duration", cfg["isolation_duration"])
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])
        self.initial_infected = int(
            check_range("initial_infected", cfg["initial_infected"], 0, self.num_individuals)
        )
        self.transmission_threshold = check_positive(
            "transmission_threshold", cfg["transmission_threshold"]
        )
        self.snapshot_interval = max(1, int(check_positive("snapshot_interval", cfg["snapshot_interval"])))
        self.seed = cfg["seed"]
        for key, value in cfg.items():
            if not hasattr(self, key):
                setattr(self, key, value)
        if self.seed is not None:
            np.random.seed(int(self.seed))
        self.individuals = self._initialize_individuals()

    def _initialize_individuals(self):
        """Place individuals uniformly at random; the first initial_infected are infectious."""
        xs = np.random.uniform(0.0, self.grid_size, self.num_individuals)
        ys = np.random.uniform(0.0, self.grid_size, self.num_individuals)
        individuals = []
        for idx in range(self.num_individuals):
            state = "I" if idx < self.initial_infected else "S"
            individuals.append(Individual(xs[idx], ys[idx], state))
        return individuals

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals on the grid."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def _cell_index(self, ind):
        """Index of the transmission cell containing an individual."""
        threshold = self.transmission_threshold
        return (int(ind.x // threshold), int(ind.y // threshold))

    def transmission_step(self):
        """One infection step: infected susceptibles become exposed ('E').

        Only non-isolated individuals in the same transmission cell and within the
        distance threshold can infect each other. No movement or other state changes.
        """
        cells = defaultdict(list)
        for ind in self.individuals:
            if not ind.is_isolated:
                cells[self._cell_index(ind)].append(ind)

        newly_exposed = []
        for ind in self.individuals:
            if ind.state != "S" or ind.is_isolated:
                continue
            escape = 1.0
            for other in cells.get(self._cell_index(ind), ()):
                if other is ind or other.state != "I":
                    continue
                distance = self.calculate_distance(ind, other)
                if distance > self.transmission_threshold:
                    continue
                p = self.beta * self.dt * (1.0 - distance / self.transmission_threshold)
                escape *= 1.0 - min(max(p, 0.0), 1.0)
            if escape < 1.0 and np.random.random() < 1.0 - escape:
                newly_exposed.append(ind)
        for ind in newly_exposed:
            ind.state = "E"

    def step(self):
        """Advance the system by one time step of length dt (days)."""
        sigma_step = self.sigma * math.sqrt(self.dt)
        for ind in self.individuals:
            ind.move(sigma_step, self.grid_size)
        self.transmission_step()
        for ind in self.individuals:
            ind.update_state(
                self.sigma_rate, self.gamma, self.v1, self.v2, self.isolation_duration, self.dt
            )

    def counts(self):
        """Return the current counts of each state and of isolated individuals."""
        counts = {state: 0 for state in VALID_STATES}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        counts["isolated"] = isolated
        return counts

    def _snapshot(self, day):
        """Capture positions and states for animation frames."""
        return {
            "day": day,
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "state": np.array([ind.state for ind in self.individuals]),
            "isolated": np.array([ind.is_isolated for ind in self.individuals]),
        }

    def run_simulation(self):
        """Run for `days` days; returns daily count arrays, snapshots and attack rate."""
        series = {key: [] for key in ("S", "E", "I", "R", "isolated")}
        snapshots = []

        def record(day):
            counts = self.counts()
            for key in series:
                series[key].append(counts[key])
            if day % self.snapshot_interval == 0 or day == self.days or day == 0:
                snapshots.append(self._snapshot(day))

        record(0)
        n_sub = steps_per_day(self.dt)
        for day in range(1, self.days + 1):
            for _ in range(n_sub):
                self.step()
            record(day)

        result = {"time": np.arange(self.days + 1, dtype=float)}
        for key in series:
            result[key] = np.array(series[key], dtype=float)
        result["snapshots"] = snapshots
        result["attack_rate"] = float((self.num_individuals - result["S"][-1]) / self.num_individuals)
        return result
