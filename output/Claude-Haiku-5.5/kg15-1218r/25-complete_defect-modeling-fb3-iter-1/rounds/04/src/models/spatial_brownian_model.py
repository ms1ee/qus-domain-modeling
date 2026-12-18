"""Spatial SEIR model on a 2-D grid with Brownian motion of individuals.

* Individuals perform independent Brownian motion with intensity ``sigma`` on a
  square grid of side ``grid_size``; boundaries are reflecting.
* Infection pressure on a susceptible person comes from every infectious,
  non-isolated person, with probability
      p_ij = beta * exp(-d_ij^2 / (2 * L^2))
  where d_ij is the Euclidean distance and L the transmission distance scale.
* Exposed (E) and infectious (I) individuals may be put into isolation:
  exposed people with daily rate v1 and infectious people with daily rate v2.
  Isolated individuals stop moving and infectious isolated people do not
  transmit. Isolation lasts ``isolation_duration`` days.
"""

import math

import numpy as np

from models.base import merge_config
from validation import (
    require_fraction,
    require_non_negative,
    require_positive,
    require_positive_int,
    require_time_step,
)

VALID_STATES = ("S", "E", "I", "R")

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
    "days": 100,
    "dt": 1.0,
    "initial_infected": 10,
    "transmission_distance_scale": 1.0,
    "seed": 42,
}


def _probability(rate, dt):
    """Probability that a Poisson event with the given rate occurs within dt."""
    return -math.expm1(-rate * dt)


def _reflect(position, size):
    """Map a coordinate back into [0, size] using reflecting boundaries."""
    period = 2.0 * size
    p = math.fmod(position, period)
    if p < 0:
        p += period
    if p > size:
        p = period - p
    return p


class Individual:
    """A person on the grid with a health state and isolation status."""

    def __init__(self, x, y, state):
        if state not in VALID_STATES:
            raise ValueError(f"state must be one of {VALID_STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0
        self.isolation_type = None  # "exposed" or "infectious" while isolated

    def move(self, sigma, grid_size):
        """Perform one Brownian motion step (one day). Isolated people stay put."""
        if self.is_isolated:
            return
        if sigma < 0:
            raise ValueError("sigma must be non-negative")
        dx, dy = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + dx, grid_size)
        self.y = _reflect(self.y + dy, grid_size)

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """Advance the health state and isolation status by one time step.

        Order of operations within a step:
        1. the isolation clock advances by ``dt`` and expires if needed;
        2. E -> I progression (rate ``sigma_rate``) and I -> R recovery (``gamma``);
        3. new isolation: exposed people with rate ``v1``, infectious with ``v2``.
        """
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release()

        if self.state == "E":
            if np.random.random() < _probability(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if np.random.random() < _probability(gamma, dt):
                self.state = "R"
                self._release()

        if not self.is_isolated:
            if self.state == "E" and np.random.random() < _probability(v1, dt):
                self._isolate("exposed")
            elif self.state == "I" and np.random.random() < _probability(v2, dt):
                self._isolate("infectious")

    def _isolate(self, kind):
        self.is_isolated = True
        self.isolation_type = kind
        self.isolation_time = 0.0

    def _release(self):
        self.is_isolated = False
        self.isolation_type = None
        self.isolation_time = 0.0


class SpatialBrownianModel:
    """Agent-based spatial epidemic model with Brownian motion."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.grid_size = require_positive("grid_size", cfg["grid_size"])
        self.num_individuals = require_positive_int("num_individuals", cfg["num_individuals"])
        self.sigma = require_non_negative("sigma", cfg["sigma"])
        self.beta = require_fraction("beta", cfg["beta"])
        self.sigma_rate = require_non_negative("sigma_rate", cfg["sigma_rate"])
        self.gamma = require_non_negative("gamma", cfg["gamma"])
        self.v1 = require_non_negative("v1", cfg["v1"])
        self.v2 = require_non_negative("v2", cfg["v2"])
        self.isolation_duration = require_non_negative(
            "isolation_duration", cfg["isolation_duration"]
        )
        self.days = require_positive_int("days", cfg["days"])
        self.dt = require_time_step("dt", cfg["dt"])
        self.initial_infected = require_non_negative("initial_infected", cfg["initial_infected"])
        if int(self.initial_infected) > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.initial_infected = int(self.initial_infected)
        self.transmission_distance_scale = require_positive(
            "transmission_distance_scale", cfg["transmission_distance_scale"]
        )
        # Keep every other configuration value accessible under the same name.
        for key, value in cfg.items():
            if not hasattr(self, key):
                setattr(self, key, value)

        self.snapshots = []
        self.series = None
        if cfg["seed"] is not None:
            np.random.seed(int(cfg["seed"]))
        self.individuals = self._create_population()

    def _create_population(self):
        """Place individuals uniformly at random and seed the initial infections."""
        positions = np.random.uniform(0.0, self.grid_size, size=(self.num_individuals, 2))
        individuals = [Individual(x, y, "S") for x, y in positions.tolist()]
        infected = np.random.choice(self.num_individuals, size=self.initial_infected,
                                    replace=False)
        for index in infected:
            individuals[int(index)].state = "I"
        return individuals

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals on the grid."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def _arrays(self):
        """Return coordinates, states and isolation flags as numpy arrays."""
        xs = np.array([ind.x for ind in self.individuals], dtype=float)
        ys = np.array([ind.y for ind in self.individuals], dtype=float)
        states = np.array([ind.state for ind in self.individuals])
        isolated = np.array([ind.is_isolated for ind in self.individuals], dtype=bool)
        return xs, ys, states, isolated

    def transmission_step(self):
        """Infect susceptible individuals according to distance-based probabilities.

        Only non-isolated infectious individuals transmit. Newly infected
        susceptibles become "E". No movement or other state changes occur.
        Returns the number of new infections.
        """
        xs, ys, states, isolated = self._arrays()
        infectious_idx = np.where((states == "I") & ~isolated)[0]
        susceptible_idx = np.where(states == "S")[0]
        if infectious_idx.size == 0 or susceptible_idx.size == 0:
            return 0

        inf_x = xs[infectious_idx]
        inf_y = ys[infectious_idx]
        scale2 = 2.0 * self.transmission_distance_scale ** 2
        new_infected = []
        chunk = 512  # bounds the size of the pairwise distance matrices
        for start in range(0, susceptible_idx.size, chunk):
            idx = susceptible_idx[start:start + chunk]
            dx = xs[idx][:, None] - inf_x[None, :]
            dy = ys[idx][:, None] - inf_y[None, :]
            d2 = dx * dx + dy * dy
            p = self.beta * np.exp(-d2 / scale2)
            p = np.clip(p, 0.0, 1.0 - 1e-12)
            # Probability of escaping infection from every infectious neighbour.
            log_escape = np.log1p(-p).sum(axis=1)
            p_infect = -np.expm1(log_escape)
            hits = np.random.random(idx.size) < p_infect
            new_infected.extend(idx[hits].tolist())

        for index in new_infected:
            self.individuals[index].state = "E"
        return len(new_infected)

    def step(self):
        """Advance the system by one day: move, transmit, then update states."""
        for individual in self.individuals:
            individual.move(self.sigma, self.grid_size)
        new = self.transmission_step()
        for individual in self.individuals:
            individual.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                    self.isolation_duration, self.dt)
        return new

    def _store(self, day, series):
        """Record counts and a spatial snapshot for ``day``."""
        xs, ys, states, isolated = self._arrays()
        for state in VALID_STATES:
            series[state][day] = float(np.sum(states == state))
        series["isolated"][day] = float(np.sum(isolated))
        self.snapshots.append({
            "day": day, "x": xs, "y": ys, "state": states, "isolated": isolated,
        })

    def run_simulation(self):
        """Run ``days`` daily steps and return the time series.

        Returns a dict with numpy arrays "time", "S", "E", "I", "R" and
        "isolated" (number of isolated individuals per day). Spatial snapshots
        for every day are stored in ``self.snapshots``.
        """
        n_days = self.days + 1
        series = {key: np.zeros(n_days) for key in ("S", "E", "I", "R", "isolated")}
        self.snapshots = []
        self._store(0, series)
        for day in range(1, n_days):
            self.step()
            self._store(day, series)
        series["time"] = np.arange(n_days)
        self.series = series
        return series
