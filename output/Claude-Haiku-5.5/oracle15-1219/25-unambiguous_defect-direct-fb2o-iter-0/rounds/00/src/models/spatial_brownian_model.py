"""Spatial SEIR model on a 2-D grid with Brownian motion of individuals.

Each day every individual performs a Gaussian random-walk step with reflecting
boundaries (isolated individuals stay put). Infection happens between a
susceptible and an infectious neighbour with probability
``beta * (1 - d / transmission_distance)`` for distance ``d`` below the
transmission distance. Isolation is started for exposed individuals at rate
``v1`` and for infectious individuals at rate ``v2``, and lasts
``isolation_duration`` days.
"""

import math
import random

import numpy as np

from models.ode_utils import (
    merge_config,
    require_days,
    require_dt,
    require_non_negative,
    require_positive,
)

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "transmission_distance": 4.0,
    "sigma_rate": 0.1,
    "gamma": 0.1,
    "v1": 1.0 / 5.0,
    "v2": 1.0 / 3.0,
    "isolation_duration": 14.0,
    "days": 100,
    "dt": 1.0,
    "initial_infected": 10,
    "seed": None,
}

VALID_STATES = ("S", "E", "I", "R")

_RNG = random.Random()


def set_seed(seed):
    """Seed the random generator used by all individuals and models."""
    _RNG.seed(seed)


def _prob(rate, dt):
    """Probability of at least one event in a time step of length ``dt``."""
    return 1.0 - math.exp(-max(rate, 0.0) * dt)


def _reflect(position, size):
    """Fold a coordinate back into [0, size] using reflecting boundaries."""
    period = 2.0 * size
    p = math.fmod(position, period)
    if p < 0:
        p += period
    if p > size:
        p = period - p
    return p


class Individual:
    """A single person on the grid with a disease state and isolation status."""

    def __init__(self, x, y, state):
        if state not in VALID_STATES:
            raise ValueError(f"state must be one of {VALID_STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """Take one Brownian motion step (one day) with reflecting walls."""
        if self.is_isolated or sigma <= 0:
            return
        self.x = _reflect(self.x + _RNG.gauss(0.0, sigma), grid_size)
        self.y = _reflect(self.y + _RNG.gauss(0.0, sigma), grid_size)

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """Advance disease progression and isolation by one time step.

        Parameters
        ----------
        sigma_rate : float
            Rate of E -> I progression (per day).
        gamma : float
            Recovery rate of I -> R (per day).
        v1 : float
            Isolation start rate for exposed individuals (per day).
        v2 : float
            Isolation start rate for infectious individuals (per day).
        isolation_duration : float
            Length of isolation in days.
        dt : float
            Length of the time step in days.
        """
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0

        if self.state == "E":
            if _RNG.random() < _prob(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if _RNG.random() < _prob(gamma, dt):
                self.state = "R"
                self.is_isolated = False
                self.isolation_time = 0.0

        if self.state in ("S", "R") or self.is_isolated:
            return
        rate = v1 if self.state == "E" else v2
        if rate > 0 and _RNG.random() < _prob(rate, dt):
            self.is_isolated = True
            self.isolation_time = 0.0


class SpatialBrownianModel:
    """Agent-based spatial SEIR model driven by Brownian motion."""

    def __init__(self, config=None):
        user = dict(config) if config else {}
        cfg = merge_config(DEFAULT_CONFIG, user)
        self.config = cfg
        self.grid_size = require_positive("grid_size", cfg["grid_size"])
        self.num_individuals = int(require_positive("num_individuals", cfg["num_individuals"]))
        self.sigma = require_non_negative("sigma", cfg["sigma"])
        self.beta = require_non_negative("beta", cfg["beta"])
        if self.beta > 1:
            raise ValueError("beta is a per-contact probability and must lie in [0, 1]")
        self.transmission_distance = require_positive(
            "transmission_distance", cfg["transmission_distance"]
        )
        self.sigma_rate = require_non_negative("sigma_rate", cfg["sigma_rate"])
        self.gamma = require_non_negative("gamma", cfg["gamma"])
        self.v1 = require_non_negative("v1", cfg["v1"])
        self.v2 = require_non_negative("v2", cfg["v2"])
        self.isolation_duration = require_positive("isolation_duration", cfg["isolation_duration"])
        self.days = require_days(cfg["days"])
        self.dt = require_dt(cfg["dt"])
        self.initial_infected = int(require_non_negative("initial_infected", cfg["initial_infected"]))
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        if cfg.get("seed") is not None:
            set_seed(int(cfg["seed"]))
        self.seed = cfg.get("seed")
        self.individuals = []
        self.time = 0.0
        self.history = None
        self._build_population()

    def _build_population(self):
        """Place individuals uniformly at random; the first random ones are infected."""
        n = self.num_individuals
        infected = set(_RNG.sample(range(n), self.initial_infected))
        self.individuals = []
        for i in range(n):
            x = _RNG.uniform(0.0, self.grid_size)
            y = _RNG.uniform(0.0, self.grid_size)
            state = "I" if i in infected else "S"
            self.individuals.append(Individual(x, y, state))

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals on the grid."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step: infected susceptibles become exposed ("E").

        Only non-isolated susceptibles and non-isolated infectious individuals
        take part. The computation is vectorised over pairs.
        """
        if self.beta <= 0:
            return
        susceptible = [ind for ind in self.individuals if ind.state == "S" and not ind.is_isolated]
        infectious = [ind for ind in self.individuals if ind.state == "I" and not ind.is_isolated]
        if not susceptible or not infectious:
            return
        sx = np.array([ind.x for ind in susceptible])
        sy = np.array([ind.y for ind in susceptible])
        ix = np.array([ind.x for ind in infectious])
        iy = np.array([ind.y for ind in infectious])
        dist = np.hypot(sx[:, None] - ix[None, :], sy[:, None] - iy[None, :])
        p_pair = self.beta * np.clip(1.0 - dist / self.transmission_distance, 0.0, None)
        p_pair = np.minimum(p_pair, 1.0 - 1e-12)
        log_escape = np.log1p(-p_pair).sum(axis=1)
        p_infect = -np.expm1(log_escape)
        for ind, prob in zip(susceptible, p_infect):
            if _RNG.random() < prob:
                ind.state = "E"

    def get_state_counts(self):
        """Return counts of S, E, I, R and of isolated individuals."""
        counts = {state: 0 for state in VALID_STATES}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        counts["isolated"] = isolated
        return counts

    def _record(self):
        counts = self.get_state_counts()
        self.history["time"].append(self.time)
        for state in VALID_STATES:
            self.history[state].append(counts[state])
        self.history["isolated"].append(counts["isolated"])

    def run_simulation(self, frame_callback=None):
        """Run the simulation day by day.

        Parameters
        ----------
        frame_callback : callable, optional
            Called as ``frame_callback(step, model)`` at day 0 and after each step.

        Returns
        -------
        dict
            Arrays "time", "S", "E", "I", "R" and "isolated" (counts per day).
        """
        steps = int(round(self.days / self.dt))
        self.time = 0.0
        self.history = {"time": [], "S": [], "E": [], "I": [], "R": [], "isolated": []}
        self._record()
        if frame_callback is not None:
            frame_callback(0, self)
        move_sigma = self.sigma * math.sqrt(self.dt)
        for step in range(1, steps + 1):
            for ind in self.individuals:
                ind.move(move_sigma, self.grid_size)
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(
                    self.sigma_rate,
                    self.gamma,
                    self.v1,
                    self.v2,
                    self.isolation_duration,
                    self.dt,
                )
            self.time = step * self.dt
            self._record()
            if frame_callback is not None:
                frame_callback(step, self)
        return {key: np.asarray(values, dtype=float) for key, values in self.history.items()}
