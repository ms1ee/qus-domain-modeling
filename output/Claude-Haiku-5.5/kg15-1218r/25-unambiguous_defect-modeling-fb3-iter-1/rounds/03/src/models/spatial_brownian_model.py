"""Spatial SEIR model with Brownian motion on a 2-D grid.

Individuals perform Brownian motion inside a square grid.  Infection happens
between individuals that are closer than ``transmission_distance``; the
probability of infection grows with the number and proximity of infectious
neighbours.  Exposed and infectious individuals may be placed in isolation
with daily rates v1 (exposed) and v2 (infectious); isolated individuals
do not move and do not transmit infection.
"""

import logging
import math

import numpy as np

from models.base_model import EpidemicModel, merge_config
from validation import (
    check_non_negative,
    check_positive,
    check_time_settings,
)

logger = logging.getLogger(__name__)

VALID_STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "sigma_rate": 0.1,
    "gamma": 0.1,
    "v1": 1.0 / 5.0,
    "v2": 1.0 / 3.0,
    "isolation_duration": 14,
    "days": 100,
    "dt": 1.0,
    "initial_infected": 5,
    "transmission_distance": 4.0,
    "snapshot_interval": 0,
    "seed": None,
}


def _prob(rate, dt):
    """Probability of at least one event in an interval ``dt`` for a rate."""
    return 1.0 - math.exp(-rate * dt)


def _isolation_prob(rate, dt):
    """Daily isolation probability ``rate * dt`` capped to the interval [0, 1]."""
    return min(1.0, max(0.0, rate * dt))


def _reflect(position, upper):
    """Reflect a coordinate back into [0, upper] at the domain boundary."""
    if position < 0.0:
        position = -position
    if position > upper:
        position = 2.0 * upper - position
    return min(max(position, 0.0), upper)


class Individual:
    """A single agent with a position, a health state and an isolation status."""

    def __init__(self, x, y, state):
        if state not in VALID_STATES:
            raise ValueError(f"state must be one of {VALID_STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """Perform one Brownian motion step; isolated individuals stay still."""
        if self.is_isolated or sigma <= 0:
            return
        self.x = _reflect(self.x + np.random.normal(0.0, sigma), grid_size)
        self.y = _reflect(self.y + np.random.normal(0.0, sigma), grid_size)

    def _start_isolation(self):
        """Put the individual into isolation; the timer starts at zero."""
        self.is_isolated = True
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of isolation management and disease progression.

        The isolation decision uses the health state at the start of the call:
        exposed individuals are isolated with daily rate v1, infectious ones with
        daily rate v2 (probability ``rate * dt``, capped at 1).  While isolated,
        ``isolation_time`` grows by ``dt`` on each call (including the call that
        starts isolation).  Isolation ends when the individual recovers or when
        ``isolation_time`` reaches ``isolation_duration``.

        Parameters
        ----------
        sigma_rate : float
            E -> I rate (per day).
        gamma : float
            I -> R rate (per day).
        v1, v2 : float
            Daily isolation rates for exposed and infectious individuals.
        isolation_duration : float
            Days an individual stays in isolation.
        dt : float
            Length of the time step in days.
        """
        # 1) Isolation decision based on the state at the start of the step.
        if not self.is_isolated:
            if self.state == "E" and np.random.random() < _isolation_prob(v1, dt):
                self._start_isolation()
            elif self.state == "I" and np.random.random() < _isolation_prob(v2, dt):
                self._start_isolation()

        # 2) Disease progression.
        if self.state == "E":
            if np.random.random() < _prob(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if np.random.random() < _prob(gamma, dt):
                self.state = "R"

        # 3) Isolation timer and release.
        if self.is_isolated:
            self.isolation_time += dt
            if self.state == "R" or self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0


class SpatialBrownianModel(EpidemicModel):
    """Agent-based spatial SEIR model driven by Brownian motion."""

    def __init__(self, config):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.grid_size = check_positive("grid_size", cfg["grid_size"])
        self.num_individuals = int(check_positive("num_individuals", cfg["num_individuals"]))
        self.sigma = check_non_negative("sigma", cfg["sigma"])
        self.beta = check_non_negative("beta", cfg["beta"])
        self.sigma_rate = check_non_negative("sigma_rate", cfg["sigma_rate"])
        self.gamma = check_non_negative("gamma", cfg["gamma"])
        self.v1 = check_non_negative("v1", cfg["v1"])
        self.v2 = check_non_negative("v2", cfg["v2"])
        self.isolation_duration = check_non_negative("isolation_duration", cfg["isolation_duration"])
        self.transmission_distance = check_positive("transmission_distance", cfg["transmission_distance"])
        self.initial_infected = int(check_non_negative("initial_infected", cfg["initial_infected"]))
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.snapshot_interval = int(check_non_negative("snapshot_interval", cfg["snapshot_interval"]))
        days, dt = check_time_settings(cfg["days"], cfg["dt"])
        super().__init__("SpatialBrownianSEIR", days, dt)
        # Config values are also exposed under their configuration names.
        self.days = days
        self.dt = dt
        self.steps_per_day = max(1, int(round(1.0 / dt)))
        self.step_dt = 1.0 / self.steps_per_day
        self.seed = None if cfg.get("seed") is None else int(cfg["seed"])
        if self.seed is not None:
            np.random.seed(self.seed)
        self.individuals = self._initialise_individuals()
        self.snapshots = []

    def _initialise_individuals(self):
        """Place individuals uniformly at random; the first ones are infectious."""
        xs = np.random.uniform(0.0, self.grid_size, self.num_individuals)
        ys = np.random.uniform(0.0, self.grid_size, self.num_individuals)
        individuals = []
        for index in range(self.num_individuals):
            state = "I" if index < self.initial_infected else "S"
            individuals.append(Individual(xs[index], ys[index], state))
        return individuals

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals on the grid."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step using ``self.beta``.

        Non-isolated exposed and infectious individuals act as sources.  Each
        susceptible individual becomes exposed with probability
        ``1 - exp(-beta * dt * sum_j (1 - d_ij / D))`` over sources j closer than
        the transmission distance D.

        Returns
        -------
        int
            Number of new infections in this step.
        """
        sources = [ind for ind in self.individuals
                   if ind.state in ("E", "I") and not ind.is_isolated]
        targets = [ind for ind in self.individuals if ind.state == "S"]
        if not sources or not targets:
            return 0
        src_x = np.array([ind.x for ind in sources])
        src_y = np.array([ind.y for ind in sources])
        tgt_x = np.array([ind.x for ind in targets])
        tgt_y = np.array([ind.y for ind in targets])
        distance = np.hypot(tgt_x[:, None] - src_x[None, :], tgt_y[:, None] - src_y[None, :])
        weights = np.clip(1.0 - distance / self.transmission_distance, 0.0, None)
        rate = self.beta * self.step_dt * weights.sum(axis=1)
        probability = 1.0 - np.exp(-rate)
        draws = np.random.random(len(targets)) < probability
        new_infections = 0
        for individual, infected in zip(targets, draws):
            if infected:
                individual.state = "E"
                new_infections += 1
        return new_infections

    def _record(self, day, history):
        """Store counts (and optionally a snapshot of positions) for one day."""
        counts = {state: 0 for state in VALID_STATES}
        isolated = 0
        for individual in self.individuals:
            counts[individual.state] += 1
            if individual.is_isolated:
                isolated += 1
        history["time"].append(day)
        for state in VALID_STATES:
            history[state].append(counts[state])
        history["isolated"].append(isolated)
        if self.snapshot_interval > 0 and day % self.snapshot_interval == 0:
            self.snapshots.append({
                "day": day,
                "x": np.array([ind.x for ind in self.individuals]),
                "y": np.array([ind.y for ind in self.individuals]),
                "state": np.array([ind.state for ind in self.individuals]),
            })

    def run_simulation(self):
        """Run the agent-based simulation.

        Returns
        -------
        dict
            ``"time"``, ``"S"``, ``"E"``, ``"I"``, ``"R"`` and ``"isolated"``
            arrays with one value per day (day 0 .. days).
        """
        if self.seed is not None:
            np.random.seed(self.seed)
        self.individuals = self._initialise_individuals()
        self.snapshots = []
        history = {key: [] for key in ("time", *VALID_STATES, "isolated")}
        self._record(0, history)
        total_steps = self.simulation_days * self.steps_per_day
        sigma_step = self.sigma * math.sqrt(self.step_dt)
        for step in range(1, total_steps + 1):
            self.transmission_step()
            for individual in self.individuals:
                individual.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                        self.isolation_duration, self.step_dt)
            for individual in self.individuals:
                individual.move(sigma_step, self.grid_size)
            if step % self.steps_per_day == 0:
                self._record(step // self.steps_per_day, history)
        return {key: np.asarray(values) for key, values in history.items()}
