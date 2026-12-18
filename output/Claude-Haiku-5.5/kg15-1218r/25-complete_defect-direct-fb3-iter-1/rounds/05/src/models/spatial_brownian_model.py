"""Spatial SEIR-type model on a 2-D grid with Brownian motion and isolation.

Individuals move on a square grid with independent Gaussian (Brownian) steps and
reflect at the boundary. Susceptible individuals become exposed with a probability
that depends on the spatial distance to infectious individuals:
the per-contact probability is beta * exp(-d^2 / (2 sigma^2)), so it equals beta
at zero distance and decays with the Brownian intensity sigma. Exposed and
infectious individuals can be placed in isolation (rates v1 and v2) for a fixed
number of days; isolated individuals do not move, and isolation state management
is handled in update_state.
"""

import math
from collections import Counter

import numpy as np

from config import DEFAULT_SPATIAL_CONFIG
from models.common import merge_config, steps_per_day
from validation import (check_nonnegative, check_nonnegative_int,
                        check_positive, check_positive_int)

VALID_STATES = ("S", "E", "I", "R")
_DEFAULT_RNG = np.random.default_rng()


def _event_probability(rate, dt):
    """Probability that an event with per-day rate occurs during a step of length dt."""
    if rate <= 0.0:
        return 0.0
    return 1.0 - math.exp(-rate * dt)


def _reflect(position, upper):
    """Reflect a coordinate back into the interval [0, upper]."""
    if position < 0.0:
        position = -position
    if position > upper:
        position = 2.0 * upper - position
    return min(max(position, 0.0), upper)


class Individual:
    """An agent with a 2-D position, an epidemic state and an isolation status."""

    def __init__(self, x, y, state="S"):
        if state not in VALID_STATES:
            raise ValueError(f"invalid state {state!r}; expected one of {VALID_STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size, rng=None):
        """Perform one Brownian motion step; isolated individuals stay in place."""
        if self.is_isolated or sigma <= 0.0:
            return
        if rng is None:
            rng = _DEFAULT_RNG
        self.x = _reflect(self.x + rng.normal(0.0, sigma), grid_size)
        self.y = _reflect(self.y + rng.normal(0.0, sigma), grid_size)

    def _start_isolation(self):
        self.is_isolated = True
        self.isolation_time = 0.0

    def _end_isolation(self):
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt, rng=None):
        """One time step of disease progression and isolation management.

        sigma_rate: E -> I rate; gamma: I -> R rate; v1: isolation rate for exposed;
        v2: isolation rate for infectious; isolation_duration: days in isolation.
        """
        if rng is None:
            rng = _DEFAULT_RNG
        if self.state == "E":
            if rng.random() < _event_probability(sigma_rate, dt):
                self.state = "I"
            elif not self.is_isolated and rng.random() < _event_probability(v1, dt):
                self._start_isolation()
        elif self.state == "I":
            if rng.random() < _event_probability(gamma, dt):
                self.state = "R"
                self._end_isolation()
            elif not self.is_isolated and rng.random() < _event_probability(v2, dt):
                self._start_isolation()
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._end_isolation()


class SpatialBrownianModel:
    """Agent-based spatial epidemic model with Brownian motion and isolation."""

    def __init__(self, config=None):
        user_config = {} if config is None else config
        cfg = merge_config(DEFAULT_SPATIAL_CONFIG, user_config)
        self.config = cfg
        for key, value in cfg.items():
            setattr(self, key, value)
        self.grid_size = check_positive("grid_size", self.grid_size)
        self.num_individuals = check_positive_int("num_individuals", self.num_individuals)
        self.initial_infected = check_nonnegative_int("initial_infected",
                                                      self.initial_infected)
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.sigma = check_nonnegative("sigma", self.sigma)
        self.beta = check_nonnegative("beta", self.beta)
        self.sigma_rate = check_nonnegative("sigma_rate", self.sigma_rate)
        self.gamma = check_nonnegative("gamma", self.gamma)
        self.v1 = check_nonnegative("v1", self.v1)
        self.v2 = check_nonnegative("v2", self.v2)
        self.isolation_duration = check_nonnegative("isolation_duration",
                                                    self.isolation_duration)
        self.days = check_positive_int("days", self.days)
        self.dt = check_positive("dt", self.dt)
        self.steps_per_day = steps_per_day(self.dt)
        self.step_dt = 1.0 / self.steps_per_day
        self.interaction_range = check_positive("interaction_range", self.interaction_range)
        self.frame_interval = check_positive_int("frame_interval", self.frame_interval)
        self.rng = np.random.default_rng(self.seed)
        self.individuals = self._create_individuals()
        self.snapshots = []
        self.history = None

    def _create_individuals(self):
        """Place individuals uniformly at random; the first ones are infectious."""
        individuals = []
        for index in range(self.num_individuals):
            x = self.rng.uniform(0.0, self.grid_size)
            y = self.rng.uniform(0.0, self.grid_size)
            state = "I" if index < self.initial_infected else "S"
            individuals.append(Individual(x, y, state))
        return individuals

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals on the grid."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def _contact_kernel(self, distance):
        """Distance-dependent factor in [0, 1]: exp(-d^2 / (2 sigma^2)).

        With sigma == 0 the kernel is 1 only for coincident individuals.
        """
        distance = np.asarray(distance, dtype=float)
        if self.sigma > 0.0:
            return np.exp(-(distance ** 2) / (2.0 * self.sigma ** 2))
        return (distance == 0.0).astype(float)

    def transmission_step(self):
        """One infection step: infected susceptibles become exposed ("E").

        For each susceptible and each infectious individual (state "I") at distance d,
        the contact probability is beta * step_dt * exp(-d^2 / (2 sigma^2)). A susceptible
        is exposed with probability 1 - prod(1 - p_ij). No movement or other state
        changes occur. Returns the number of new exposures.
        """
        susceptible = [ind for ind in self.individuals if ind.state == "S"]
        sources = [ind for ind in self.individuals if ind.state == "I"]
        if not susceptible or not sources:
            return 0
        sx = np.array([ind.x for ind in susceptible])
        sy = np.array([ind.y for ind in susceptible])
        ix = np.array([ind.x for ind in sources])
        iy = np.array([ind.y for ind in sources])
        distance = np.hypot(sx[:, None] - ix[None, :], sy[:, None] - iy[None, :])
        pair_probability = np.clip(
            self.beta * self.step_dt * self._contact_kernel(distance), 0.0, 1.0
        )
        infection_probability = 1.0 - np.prod(1.0 - pair_probability, axis=1)
        hits = self.rng.random(len(susceptible)) < infection_probability
        count = 0
        for ind, hit in zip(susceptible, hits):
            if hit:
                ind.state = "E"
                count += 1
        return count

    def _advance_one_step(self):
        """Transmission, Brownian movement and state/isolation update for one step."""
        self.transmission_step()
        move_sigma = self.sigma * math.sqrt(self.step_dt)
        for ind in self.individuals:
            ind.move(move_sigma, self.grid_size, rng=self.rng)
        for ind in self.individuals:
            ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                             self.isolation_duration, self.step_dt, rng=self.rng)

    def _record(self, records):
        """Append the current state counts to the history lists."""
        counts = Counter(ind.state for ind in self.individuals)
        for state in VALID_STATES:
            records[state].append(counts[state])
        records["isolated"].append(sum(1 for ind in self.individuals if ind.is_isolated))

    def _take_snapshot(self, day):
        """Store positions, states and isolation flags for animation frames."""
        self.snapshots.append({
            "day": day,
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "state": np.array([ind.state for ind in self.individuals]),
            "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
        })

    def run_simulation(self):
        """Run the simulation day by day.

        Returns a dict with arrays "time", "S", "E", "I", "R" and "isolated"
        (number of isolated individuals), each of length days + 1.
        """
        records = {key: [] for key in ("S", "E", "I", "R", "isolated")}
        self.snapshots = []
        self._record(records)
        self._take_snapshot(0)
        for day in range(1, self.days + 1):
            for _ in range(self.steps_per_day):
                self._advance_one_step()
            self._record(records)
            if day % self.frame_interval == 0:
                self._take_snapshot(day)
        self.history = {key: np.asarray(vals, dtype=float) for key, vals in records.items()}
        self.history["time"] = np.arange(self.days + 1, dtype=float)
        return {key: value.copy() for key, value in self.history.items()}
