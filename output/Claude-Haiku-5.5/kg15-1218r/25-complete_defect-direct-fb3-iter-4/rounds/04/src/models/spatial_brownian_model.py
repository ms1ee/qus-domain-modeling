"""Spatial epidemic model with Brownian motion, distance-based transmission and isolation."""

import math

import numpy as np

from .utils import (
    merge_config,
    require_days,
    require_non_negative,
    require_positive,
    require_time_step,
    steps_per_day,
)

STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG = {
    "grid_size": 50.0,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "sigma_rate": 0.1,
    "gamma": 0.1,
    "v1": 1.0 / 5.0,
    "v2": 1.0 / 3.0,
    "isolation_duration": 14.0,
    "days": 100,
    "dt": 1.0,
    "initial_infected": 10,
    "seed": None,
    "chunk_size": 500,
    # Above this number of susceptible-source pairs, candidate pairs are pre-filtered
    # by a spatial cutoff to keep large simulations fast.
    "exact_pair_limit": 250000,
    # Cutoff distance in multiples of sigma for the fast path. At 8*sigma the
    # Gaussian kernel is about exp(-32), so no meaningful contact is dropped.
    "cutoff_factor": 8.0,
}


def _probability(rate, dt):
    """Convert a per-day rate into an event probability for one step of length dt."""
    return min(1.0, max(0.0, rate * dt))


def _reflect(value, limit):
    """Reflect a coordinate back into [0, limit] at the domain boundary."""
    if value < 0.0:
        value = -value
    if value > limit:
        value = 2.0 * limit - value
    return min(max(value, 0.0), limit)


class Individual:
    """A single agent moving on the 2D grid."""

    def __init__(self, x, y, state):
        if state not in STATES:
            raise ValueError(f"state must be one of {STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0
        self.has_been_isolated = False

    def move(self, sigma, grid_size):
        """One Brownian motion step (one day). Isolated individuals stay still."""
        if self.is_isolated or sigma <= 0:
            return
        dx, dy = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + dx, grid_size)
        self.y = _reflect(self.y + dy, grid_size)

    def _release(self):
        """End the current isolation episode."""
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression and isolation management.

        Args:
            sigma_rate: E -> I rate per day.
            gamma: I -> R rate per day.
            v1: isolation rate per day for exposed individuals.
            v2: isolation rate per day for infectious individuals.
            isolation_duration: length of an isolation episode in days.
            dt: time step in days.
        """
        # 1. Isolation clock: grows by dt per call while isolated.
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration or self.state == "R":
                self._release()

        # 2. Disease progression.
        if self.state == "E":
            if np.random.random() < _probability(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if np.random.random() < _probability(gamma, dt):
                self.state = "R"

        # 3. Isolation entry (each individual is isolated at most once).
        if not self.is_isolated and not self.has_been_isolated:
            if self.state == "E":
                rate = v1
            elif self.state == "I":
                rate = v2
            else:
                rate = 0.0
            if rate > 0 and np.random.random() < _probability(rate, dt):
                self.is_isolated = True
                self.has_been_isolated = True
                self.isolation_time = 0.0


class SpatialBrownianModel:
    """Agent-based SEIR-type model on a 2D grid with Brownian movement."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        for key, value in cfg.items():
            setattr(self, key, value)
        self.grid_size = require_positive("grid_size", self.grid_size)
        count = require_positive("num_individuals", self.num_individuals)
        if count != int(count):
            raise ValueError("num_individuals must be an integer")
        self.num_individuals = int(count)
        self.sigma = require_non_negative("sigma", self.sigma)
        self.beta = require_non_negative("beta", self.beta)
        self.sigma_rate = require_non_negative("sigma_rate", self.sigma_rate)
        self.gamma = require_non_negative("gamma", self.gamma)
        self.v1 = require_non_negative("v1", self.v1)
        self.v2 = require_non_negative("v2", self.v2)
        self.isolation_duration = require_non_negative(
            "isolation_duration", self.isolation_duration)
        self.days = require_days(self.days)
        self.dt = require_time_step(self.dt)
        # Effective sub-step length (in days) used for all probabilities.
        self.step_dt = 1.0 / steps_per_day(self.dt)
        initial = require_non_negative("initial_infected", self.initial_infected)
        if initial != int(initial) or initial > self.num_individuals:
            raise ValueError("initial_infected must be an integer not exceeding num_individuals")
        self.initial_infected = int(initial)
        self.chunk_size = max(1, int(self.chunk_size))
        self.exact_pair_limit = max(0, int(self.exact_pair_limit))
        self.cutoff_factor = require_positive("cutoff_factor", self.cutoff_factor)
        if self.seed is not None:
            np.random.seed(int(self.seed))
        self.individuals = self._create_individuals()
        self.history = None

    def _create_individuals(self):
        """Place individuals uniformly at random; infect a random subset."""
        n = self.num_individuals
        xs = np.random.uniform(0.0, self.grid_size, n)
        ys = np.random.uniform(0.0, self.grid_size, n)
        states = ["S"] * n
        for idx in np.random.choice(n, self.initial_infected, replace=False):
            states[int(idx)] = "I"
        return [Individual(xs[i], ys[i], states[i]) for i in range(n)]

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_probability(self, distance):
        """Per-contact infection probability at a given distance.

        p(d) = beta * dt * exp(-d^2 / (2 sigma^2)), the Brownian-diffusion kernel,
        clipped to [0, 1). With sigma == 0 only coincident individuals transmit.
        """
        d = float(distance)
        if self.sigma > 0:
            kernel = math.exp(-(d * d) / (2.0 * self.sigma * self.sigma))
        else:
            kernel = 1.0 if d == 0.0 else 0.0
        return min(max(self.beta * self.step_dt * kernel, 0.0), 1.0 - 1e-12)

    def _candidate_sources(self, sources, src_xy, ind, use_cutoff):
        """Return the sources that should be checked against ``ind``."""
        if not use_cutoff:
            return sources
        cutoff = self.cutoff_factor * max(self.sigma, 1e-12)
        mask = (np.abs(src_xy[:, 0] - ind.x) <= cutoff) & (np.abs(src_xy[:, 1] - ind.y) <= cutoff)
        return [sources[k] for k in np.nonzero(mask)[0]]

    def transmission_step(self):
        """One infection step.

        Each susceptible individual i becomes exposed with probability
        1 - prod_j (1 - p(d_ij)) over non-isolated infectious individuals j, where
        d_ij = calculate_distance(i, j) and p = transmission_probability(d).
        Newly infected individuals become "E". No other state changes.

        Returns:
            int: number of new exposures.
        """
        susceptible = [ind for ind in self.individuals if ind.state == "S"]
        sources = [ind for ind in self.individuals
                   if ind.state == "I" and not ind.is_isolated]
        if not susceptible or not sources:
            return 0
        use_cutoff = len(susceptible) * len(sources) > self.exact_pair_limit
        src_xy = np.array([[ind.x, ind.y] for ind in sources], dtype=float) if use_cutoff else None
        newly_infected = []
        for ind in susceptible:
            log_escape = 0.0
            for src in self._candidate_sources(sources, src_xy, ind, use_cutoff):
                p = self.transmission_probability(self.calculate_distance(ind, src))
                if p > 0.0:
                    log_escape += math.log1p(-p)
            p_infection = -math.expm1(log_escape)
            if np.random.random() < p_infection:
                newly_infected.append(ind)
        for ind in newly_infected:
            ind.state = "E"
        return len(newly_infected)

    def _update_states(self):
        """Apply one sub-step of state progression and isolation to everyone."""
        for ind in self.individuals:
            ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                             self.isolation_duration, self.step_dt)

    def state_counts(self):
        """Return (counts per state dict, number of isolated individuals)."""
        counts = {state: 0 for state in STATES}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        return counts, isolated

    def run_simulation(self, frame_callback=None):
        """Run the spatial simulation day by day.

        Args:
            frame_callback: optional callable(day, model) invoked after each day
                (including day 0), e.g. to save animation frames.

        Returns:
            dict of numpy arrays: "time", "S", "E", "I", "R", "isolated".
        """
        steps = steps_per_day(self.dt)
        records = {"time": [], "S": [], "E": [], "I": [], "R": [], "isolated": []}

        def record(day):
            counts, isolated = self.state_counts()
            records["time"].append(day)
            for state in STATES:
                records[state].append(counts[state])
            records["isolated"].append(isolated)

        record(0)
        if frame_callback is not None:
            frame_callback(0, self)
        for day in range(1, self.days + 1):
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            for _ in range(steps):
                self.transmission_step()
                self._update_states()
            record(day)
            if frame_callback is not None:
                frame_callback(day, self)
        self.history = {key: np.asarray(values, dtype=float) for key, values in records.items()}
        return self.history
