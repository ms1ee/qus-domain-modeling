"""Spatial SEIR model on a 2D grid with Brownian motion of individuals.

Each individual performs a reflected Gaussian random walk on a square grid.
Infection of susceptibles depends on the spatial distance to infectious
individuals through a Gaussian kernel. Exposed and infectious individuals can
be placed in isolation, during which they stop moving and stop transmitting.
"""

import math
import numbers
import random

import numpy as np

from models.numerics import (
    is_finite_number,
    merge_config,
    validate_non_negative,
    validate_positive,
    validate_time,
)

STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,           # Brownian intensity and transmission kernel width
    "beta": 0.04,           # transmission rate
    "sigma_rate": 0.2,      # E -> I rate
    "gamma": 0.1,           # I -> R recovery rate
    "v1": 1.0 / 5.0,        # exposed isolation rate
    "v2": 1.0 / 3.0,        # infectious isolation rate
    "isolation_duration": 14,
    "days": 100,
    "dt": 1.0,
    "initial_infected": 10,
    "isolation_enabled": True,
    "frame_interval": 5,
    "seed": 42,
}


def _reflect(value, upper):
    """Reflect a coordinate back into [0, upper] at the domain boundaries."""
    if value < 0.0:
        value = -value
    if value > upper:
        value = 2.0 * upper - value
    return min(max(value, 0.0), upper)


def _event_occurs(rate, dt):
    """Return True if a Poisson event with the given rate happens in dt."""
    if rate <= 0.0:
        return False
    return random.random() < 1.0 - math.exp(-rate * dt)


def _as_int(name, value, minimum):
    """Validate an integer parameter and return it as int."""
    if not is_finite_number(value) or float(value) != int(value) or int(value) < minimum:
        raise ValueError(f"{name} must be an integer >= {minimum}, got {value!r}")
    return int(value)


class Individual:
    """A single person with a position, a disease state and isolation status."""

    def __init__(self, x, y, state):
        if state not in STATES:
            raise ValueError(f"state must be one of {STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """One Brownian motion step; isolated individuals stay still."""
        if sigma < 0:
            raise ValueError("sigma must be non-negative")
        if self.is_isolated:
            return
        self.x = _reflect(self.x + random.gauss(0.0, sigma), grid_size)
        self.y = _reflect(self.y + random.gauss(0.0, sigma), grid_size)

    def _start_isolation(self):
        """Put the individual into isolation and reset its timer."""
        self.is_isolated = True
        self.isolation_time = 0.0

    def _end_isolation(self):
        """Release the individual from isolation."""
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression and isolation management.

        - Exposed individuals enter isolation at rate v1 and become infectious
          at rate sigma_rate.
        - Infectious individuals enter isolation at rate v2 and recover at rate
          gamma (recovered individuals are released from isolation).
        - Isolated individuals accumulate isolation_time by dt in this step
          (including the step in which isolation started) and are released once
          isolation_time reaches isolation_duration.
        """
        if self.state == "E":
            if not self.is_isolated and _event_occurs(v1, dt):
                self._start_isolation()
            if _event_occurs(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if not self.is_isolated and _event_occurs(v2, dt):
                self._start_isolation()
            if _event_occurs(gamma, dt):
                self.state = "R"
                self._end_isolation()

        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._end_isolation()


class SpatialBrownianModel:
    """Spatial SEIR simulation with Brownian motion and isolation."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.config = dict(cfg)
        # Every configuration value is exposed under the same attribute name.
        for key, value in cfg.items():
            setattr(self, key, value)

        self.grid_size = validate_positive("grid_size", cfg["grid_size"])
        self.num_individuals = _as_int("num_individuals", cfg["num_individuals"], 1)
        self.sigma = validate_positive("sigma", cfg["sigma"])
        self.beta = validate_non_negative("beta", cfg["beta"])
        self.sigma_rate = validate_non_negative("sigma_rate", cfg["sigma_rate"])
        self.gamma = validate_non_negative("gamma", cfg["gamma"])
        self.v1 = validate_non_negative("v1", cfg["v1"])
        self.v2 = validate_non_negative("v2", cfg["v2"])
        self.isolation_duration = validate_non_negative(
            "isolation_duration", cfg["isolation_duration"])
        self.days, self.dt = validate_time(cfg["days"], cfg["dt"])
        self.initial_infected = _as_int("initial_infected", cfg["initial_infected"], 0)
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.frame_interval = _as_int("frame_interval", cfg["frame_interval"], 1)
        self.isolation_enabled = bool(cfg["isolation_enabled"])
        if cfg["seed"] is not None and not isinstance(cfg["seed"], numbers.Integral):
            raise ValueError("seed must be an integer or None")
        self.seed = None if cfg["seed"] is None else int(cfg["seed"])

        if self.seed is not None:
            random.seed(self.seed)
        self.individuals = self._create_individuals()
        self.history = None
        self.snapshots = []

    def _create_individuals(self):
        """Place individuals uniformly at random; mark initial infections."""
        infected_ids = set(random.sample(range(self.num_individuals),
                                         self.initial_infected))
        individuals = []
        for idx in range(self.num_individuals):
            x = random.uniform(0.0, self.grid_size)
            y = random.uniform(0.0, self.grid_size)
            state = "I" if idx in infected_ids else "S"
            individuals.append(Individual(x, y, state))
        return individuals

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step.

        Each susceptible individual is infected with probability
        1 - exp(-beta * sum_k K(d_k)), where the sum runs over non-isolated
        infectious individuals and K(d) = exp(-d^2 / (2 sigma^2)).
        Infected susceptibles become exposed ("E"); no other changes are made.
        """
        susceptible = [ind for ind in self.individuals if ind.state == "S"]
        infectious = [ind for ind in self.individuals
                      if ind.state == "I" and not ind.is_isolated]
        if not susceptible or not infectious or self.beta == 0.0:
            return

        sx = np.array([ind.x for ind in susceptible], dtype=float)
        sy = np.array([ind.y for ind in susceptible], dtype=float)
        ix = np.array([ind.x for ind in infectious], dtype=float)
        iy = np.array([ind.y for ind in infectious], dtype=float)

        inv_two_sigma2 = 1.0 / (2.0 * self.sigma ** 2)
        kernel_sum = np.zeros(len(susceptible))
        chunk = 500  # limit the size of the pairwise distance matrices
        for start in range(0, len(susceptible), chunk):
            stop = min(start + chunk, len(susceptible))
            dx = sx[start:stop, None] - ix[None, :]
            dy = sy[start:stop, None] - iy[None, :]
            kernel_sum[start:stop] = np.exp(-(dx * dx + dy * dy) * inv_two_sigma2).sum(axis=1)

        probabilities = 1.0 - np.exp(-self.beta * kernel_sum)
        for ind, prob in zip(susceptible, probabilities):
            if random.random() < prob:
                ind.state = "E"

    def _record(self, t, records):
        """Append state counts at time t to the records dictionary."""
        counts = {state: 0 for state in STATES}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        records["time"].append(float(t))
        for state in STATES:
            records[state].append(counts[state])
        records["isolated"].append(isolated)

    def _maybe_snapshot(self, t):
        """Store positions and states at integer days that are multiples of frame_interval."""
        day = int(round(t))
        if abs(t - day) > 1e-9 or day % self.frame_interval != 0:
            return
        self.snapshots.append({
            "day": day,
            "x": np.array([ind.x for ind in self.individuals], dtype=float),
            "y": np.array([ind.y for ind in self.individuals], dtype=float),
            "states": np.array([ind.state for ind in self.individuals]),
            "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
        })

    def run_simulation(self):
        """Run the spatial simulation.

        Each step: Brownian motion, transmission, then state/isolation update.
        Returns a dict with numpy arrays "time", "S", "E", "I", "R" and
        "isolated" (number of isolated individuals), one entry per step.
        Frame snapshots are stored in ``self.snapshots``.
        """
        n_steps = int(round(self.days / self.dt))
        v1 = self.v1 if self.isolation_enabled else 0.0
        v2 = self.v2 if self.isolation_enabled else 0.0

        records = {"time": [], "S": [], "E": [], "I": [], "R": [], "isolated": []}
        self.snapshots = []
        self._record(0.0, records)
        self._maybe_snapshot(0.0)

        for step in range(1, n_steps + 1):
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(self.sigma_rate, self.gamma, v1, v2,
                                 self.isolation_duration, self.dt)
            t = step * self.dt
            self._record(t, records)
            self._maybe_snapshot(t)

        self.history = {key: np.array(values, dtype=float) for key, values in records.items()}
        return {key: value.copy() for key, value in self.history.items()}
