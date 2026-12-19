"""Spatial epidemic model with Brownian motion and isolation.

Individuals live on a ``grid_size`` x ``grid_size`` square. Each day they
perform an independent Brownian step (Gaussian increments with standard
deviation ``sigma``, reflected at the borders). Infection spreads from
non-isolated infectious individuals to susceptible individuals with a
distance-dependent probability

    p(d) = beta * exp(-d^2 / (2 * kernel_scale^2)).

Exposed and infectious individuals may be isolated (rates v1 and v2) for
``isolation_duration`` days; each individual is isolated at most once.
"""

import math
import random

import numpy as np

from models.base import merge_config
from validation import (check_days, check_int, check_nonnegative,
                        check_positive)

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
    "kernel_scale": 1.0,
    "isolation_enabled": True,
    "seed": 42,
}


def _reflect(value, upper):
    """Reflect a coordinate back into [0, upper] at the grid boundary."""
    value = abs(value)
    if value > upper:
        value = 2.0 * upper - value
    return min(max(value, 0.0), upper)


def _probability(rate, dt):
    """Probability of at least one event in time ``dt`` at ``rate``."""
    return 1.0 - math.exp(-rate * dt)


class Individual:
    """A single agent with position, epidemiological state and isolation."""

    def __init__(self, x, y, state):
        if state not in VALID_STATES:
            raise ValueError(f"state must be one of {VALID_STATES}, "
                             f"got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0
        self.has_been_isolated = False

    def move(self, sigma, grid_size):
        """Perform one Brownian motion step; isolated individuals stay."""
        if self.is_isolated:
            return
        upper = float(grid_size)
        self.x = _reflect(self.x + random.gauss(0.0, sigma), upper)
        self.y = _reflect(self.y + random.gauss(0.0, sigma), upper)

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration,
                     dt):
        """Advance the individual by one time step ``dt``.

        Applies E -> I (rate sigma_rate), I -> R (rate gamma), isolation of
        exposed (rate v1) and infectious (rate v2) individuals, and release
        after ``isolation_duration`` days of isolation.
        """
        if self.state == "E" and random.random() < _probability(sigma_rate,
                                                               dt):
            self.state = "I"
        if self.state == "I" and random.random() < _probability(gamma, dt):
            self.state = "R"
            self.is_isolated = False
            self.isolation_time = 0.0
        if self.state not in ("E", "I"):
            return
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0
            return
        if self.has_been_isolated:
            return
        rate = v1 if self.state == "E" else v2
        if rate > 0 and random.random() < _probability(rate, dt):
            self.is_isolated = True
            self.isolation_time = 0.0
            self.has_been_isolated = True


class SpatialBrownianModel:
    """Agent-based spatial SEIR-type model driven by Brownian motion."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.grid_size = check_int("grid_size", cfg["grid_size"], 1)
        self.num_individuals = check_int("num_individuals",
                                         cfg["num_individuals"], 1)
        self.sigma = check_nonnegative("sigma", cfg["sigma"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.sigma_rate = check_nonnegative("sigma_rate", cfg["sigma_rate"])
        self.gamma = check_nonnegative("gamma", cfg["gamma"])
        self.v1 = check_nonnegative("v1", cfg["v1"])
        self.v2 = check_nonnegative("v2", cfg["v2"])
        self.isolation_duration = check_positive(
            "isolation_duration", cfg["isolation_duration"])
        self.days = check_days(cfg["days"])
        self.dt = check_positive("dt", cfg["dt"])
        self.initial_infected = check_int("initial_infected",
                                          cfg["initial_infected"], 0)
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed "
                             "num_individuals")
        self.kernel_scale = check_positive("kernel_scale",
                                           cfg["kernel_scale"])
        self.isolation_enabled = bool(cfg["isolation_enabled"])
        self.seed = cfg["seed"]
        for key, value in cfg.items():
            if not hasattr(self, key):
                setattr(self, key, value)
        self.time = 0.0
        if self.seed is not None:
            random.seed(int(self.seed))
        self.individuals = self._initialize_individuals()

    def _initialize_individuals(self):
        """Place individuals uniformly at random; first ones infected."""
        people = []
        for index in range(self.num_individuals):
            x_pos = random.uniform(0.0, self.grid_size)
            y_pos = random.uniform(0.0, self.grid_size)
            state = "I" if index < self.initial_infected else "S"
            people.append(Individual(x_pos, y_pos, state))
        return people

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals on the grid."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step: infected susceptibles become exposed.

        Only non-isolated infectious individuals transmit, and only
        susceptible individuals can be infected. Returns the number of new
        exposures.
        """
        susceptible = [p for p in self.individuals if p.state == "S"]
        sources = [p for p in self.individuals
                   if p.state == "I" and not p.is_isolated]
        if not susceptible or not sources:
            return 0
        tgt = np.array([[p.x, p.y] for p in susceptible])
        src = np.array([[p.x, p.y] for p in sources])
        d_sq = ((tgt[:, None, 0] - src[None, :, 0]) ** 2
                + (tgt[:, None, 1] - src[None, :, 1]) ** 2)
        prob = np.clip(self.beta * np.exp(
            -d_sq / (2.0 * self.kernel_scale ** 2)), 0.0, 1.0)
        infection_prob = 1.0 - np.prod(1.0 - prob, axis=1)
        new_cases = 0
        for person, prob_infect in zip(susceptible, infection_prob):
            if random.random() < prob_infect:
                person.state = "E"
                new_cases += 1
        return new_cases

    def _counts(self):
        """Return state counts and the number of isolated individuals."""
        counts = {state: 0 for state in VALID_STATES}
        isolated = 0
        for person in self.individuals:
            counts[person.state] += 1
            if person.is_isolated:
                isolated += 1
        return counts, isolated

    def snapshot(self):
        """Return positions and states of all individuals at ``self.time``."""
        return {
            "time": float(self.time),
            "x": np.array([p.x for p in self.individuals]),
            "y": np.array([p.y for p in self.individuals]),
            "state": np.array([p.state for p in self.individuals]),
            "isolated": np.array([p.is_isolated for p in self.individuals],
                                 dtype=bool),
        }

    def run_simulation(self, record_frames=False):
        """Run the simulation for ``days`` days in steps of ``dt``.

        Returns a dict with "time", "S", "E", "I", "R" and "isolated"
        arrays (one value per recorded step, including the initial state)
        and "frames" (list of snapshots if ``record_frames`` is True).
        """
        steps = max(1, int(round(self.days / self.dt)))
        v1_eff = self.v1 if self.isolation_enabled else 0.0
        v2_eff = self.v2 if self.isolation_enabled else 0.0
        self.time = 0.0
        times = []
        history = {state: [] for state in VALID_STATES}
        isolated_hist = []
        frames = []

        def _record():
            counts, isolated = self._counts()
            times.append(self.time)
            for state in VALID_STATES:
                history[state].append(counts[state])
            isolated_hist.append(isolated)
            if record_frames:
                frames.append(self.snapshot())

        _record()
        for _ in range(steps):
            for person in self.individuals:
                person.move(self.sigma, self.grid_size)
            self.transmission_step()
            for person in self.individuals:
                person.update_state(self.sigma_rate, self.gamma, v1_eff,
                                    v2_eff, self.isolation_duration,
                                    self.dt)
            self.time += self.dt
            _record()
        return {
            "time": np.array(times, dtype=float),
            "S": np.array(history["S"], dtype=float),
            "E": np.array(history["E"], dtype=float),
            "I": np.array(history["I"], dtype=float),
            "R": np.array(history["R"], dtype=float),
            "isolated": np.array(isolated_hist, dtype=float),
            "frames": frames,
        }
