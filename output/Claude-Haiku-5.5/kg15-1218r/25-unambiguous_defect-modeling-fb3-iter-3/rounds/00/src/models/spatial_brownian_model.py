"""Spatial SEIR-type model with Brownian motion on a 2-D grid.

Individuals live on a continuous grid of size grid_size x grid_size and move with
independent Gaussian (Brownian) increments every day. Infection happens between
susceptible and infectious individuals closer than ``transmission_distance``;
the per-contact probability is beta * (1 - d / transmission_distance). Exposed
individuals become infectious at ``sigma_rate``; infectious individuals recover
at ``gamma``. Isolation: exposed individuals are isolated at rate v1, infectious
individuals at rate v2; isolated individuals neither move nor transmit, and are
released after ``isolation_duration`` days.
"""

import math

import numpy as np

from models.numerics import (
    merge_config,
    require_days,
    require_non_negative,
    require_positive,
    require_time_step,
)

STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "transmission_distance": 4.0,
    "sigma_rate": 0.2,
    "gamma": 0.1,
    "v1": 0.2,
    "v2": 1.0 / 3.0,
    "isolation_duration": 14,
    "days": 120,
    "dt": 1.0,
    "initial_infected": 5,
}


def _reflect(value, upper):
    """Reflect a coordinate back into [0, upper] at the grid boundaries."""
    period = 2.0 * upper
    wrapped = math.fmod(value, period)
    if wrapped < 0:
        wrapped += period
    if wrapped > upper:
        wrapped = period - wrapped
    return wrapped


def _event(rate, dt):
    """Bernoulli trial for an event with per-day ``rate`` over a step of ``dt``."""
    if rate <= 0:
        return False
    return np.random.random() < min(rate * dt, 1.0)


class Individual:
    """A single person on the grid."""

    def __init__(self, x, y, state="S"):
        if state not in STATES:
            raise ValueError(f"state must be one of {STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """One Brownian motion step (one day). Isolated individuals stay still."""
        if self.is_isolated or sigma == 0:
            return
        dx, dy = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + dx, grid_size)
        self.y = _reflect(self.y + dy, grid_size)

    def start_isolation(self):
        """Put the individual into isolation."""
        self.is_isolated = True
        self.isolation_time = 0.0

    def end_isolation(self):
        """Release the individual from isolation."""
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of state progression and isolation management.

        sigma_rate: E -> I rate; gamma: I -> R rate; v1: exposed isolation rate;
        v2: infectious isolation rate. isolation_time grows by dt while isolated.
        """
        if self.state == "E":
            if _event(sigma_rate, dt):
                self.state = "I"
            if self.state == "E" and not self.is_isolated and _event(v1, dt):
                self.start_isolation()
        elif self.state == "I":
            if _event(gamma, dt):
                self.state = "R"
                self.end_isolation()
            elif not self.is_isolated and _event(v2, dt):
                self.start_isolation()

        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.end_isolation()


class SpatialBrownianModel:
    """Agent-based SEIR model on a 2-D grid driven by Brownian motion."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.grid_size = require_positive("grid_size", cfg["grid_size"])
        n = require_positive("num_individuals", cfg["num_individuals"])
        if n != int(n):
            raise ValueError("num_individuals must be an integer")
        self.num_individuals = int(n)
        self.sigma = require_non_negative("sigma", cfg["sigma"])
        self.beta = require_non_negative("beta", cfg["beta"])
        if self.beta > 1:
            raise ValueError("beta is a per-contact probability and must be <= 1")
        self.transmission_distance = require_positive(
            "transmission_distance", cfg["transmission_distance"])
        self.sigma_rate = require_non_negative("sigma_rate", cfg["sigma_rate"])
        self.gamma = require_non_negative("gamma", cfg["gamma"])
        self.v1 = require_non_negative("v1", cfg["v1"])
        self.v2 = require_non_negative("v2", cfg["v2"])
        self.isolation_duration = require_non_negative(
            "isolation_duration", cfg["isolation_duration"])
        self.days = require_days(cfg["days"])
        self.dt = require_time_step(cfg["dt"])
        init = require_non_negative("initial_infected", cfg["initial_infected"])
        if init != int(init) or init > self.num_individuals:
            raise ValueError("initial_infected must be an integer not exceeding "
                             "num_individuals")
        self.initial_infected = int(init)
        self.individuals = []
        self.history = None
        self._initialize_population()

    def _initialize_population(self):
        """Place individuals uniformly at random; seed infections at random."""
        positions = np.random.uniform(0.0, self.grid_size,
                                      size=(self.num_individuals, 2))
        self.individuals = [Individual(x, y, "S") for x, y in positions]
        seeds = np.random.choice(self.num_individuals,
                                 size=self.initial_infected, replace=False)
        for idx in seeds:
            self.individuals[int(idx)].state = "I"

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step using self.beta.

        Each susceptible, non-isolated individual is exposed to every infectious,
        non-isolated individual within transmission_distance. Infected susceptibles
        become "E". Positions and other states are not changed.
        """
        if not self.individuals:
            return
        states = np.array([ind.state for ind in self.individuals])
        isolated = np.array([ind.is_isolated for ind in self.individuals], dtype=bool)
        xs = np.array([ind.x for ind in self.individuals])
        ys = np.array([ind.y for ind in self.individuals])

        sus = np.flatnonzero((states == "S") & ~isolated)
        inf = np.flatnonzero((states == "I") & ~isolated)
        if sus.size == 0 or inf.size == 0:
            return

        dx = xs[sus][:, None] - xs[inf][None, :]
        dy = ys[sus][:, None] - ys[inf][None, :]
        dist = np.hypot(dx, dy)
        per_contact = self.beta * np.clip(
            1.0 - dist / self.transmission_distance, 0.0, 1.0)
        per_contact = np.minimum(per_contact, 1.0 - 1e-12)
        log_escape = np.sum(np.log1p(-per_contact), axis=1)
        p_infect = -np.expm1(log_escape)

        draws = np.random.random(sus.size) < p_infect
        for idx in sus[draws]:
            self.individuals[int(idx)].state = "E"

    def state_counts(self):
        """Return counts of S, E, I, R and of isolated individuals."""
        counts = {state: 0 for state in STATES}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        counts["isolated"] = isolated
        return counts

    def step(self):
        """Advance the population by one day (dt sets the state-update step)."""
        for ind in self.individuals:
            ind.move(self.sigma, self.grid_size)
        self.transmission_step()
        for ind in self.individuals:
            ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                             self.isolation_duration, self.dt)

    def run_simulation(self, frame_callback=None):
        """Run the simulation from a fresh population.

        frame_callback(day, model) is called on day 0 and after every day so that
        callers can render animation frames.

        Returns a dict of numpy arrays: "time", "S", "E", "I", "R", "isolated".
        """
        self._initialize_population()
        records = {key: [] for key in ("time", "S", "E", "I", "R", "isolated")}

        def record(day):
            counts = self.state_counts()
            records["time"].append(day)
            for state in STATES:
                records[state].append(counts[state])
            records["isolated"].append(counts["isolated"])

        record(0)
        if frame_callback is not None:
            frame_callback(0, self)
        for day in range(1, self.days + 1):
            self.step()
            record(day)
            if frame_callback is not None:
                frame_callback(day, self)

        self.history = {key: np.asarray(values) for key, values in records.items()}
        return dict(self.history)
