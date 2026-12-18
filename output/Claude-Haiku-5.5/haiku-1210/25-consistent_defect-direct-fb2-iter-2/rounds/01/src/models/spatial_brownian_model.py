"""Spatial SEIR-type model with Brownian motion, local transmission and isolation."""

import logging
import math
import random

import numpy as np

from models.numerics import validate_time_grid
from models.validation import is_real_number

logger = logging.getLogger(__name__)

STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG = {
    "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
    "sigma_rate": 0.2, "gamma": 0.1, "v1": 1.0 / 5.0, "v2": 1.0 / 3.0,
    "isolation_duration": 14, "days": 100, "dt": 1.0, "initial_infected": 10,
    "transmission_threshold": 4.0, "seed": 42,
}

_py_rng = random.Random(42)
_np_rng = np.random.default_rng(42)


def set_random_seed(seed):
    """Seed both random generators used by the spatial model."""
    global _np_rng
    _py_rng.seed(seed)
    _np_rng = np.random.default_rng(seed)


def _reflect(position, size):
    """Reflect a coordinate back into [0, size) at the grid boundary."""
    if position < 0:
        position = -position
    if position >= size:
        position = 2.0 * size - position
    return min(max(position, 0.0), size - 1e-9)


def _event_probability(rate, dt):
    """Probability that an event with the given per-day rate occurs in dt days."""
    if rate <= 0:
        return 0.0
    return 1.0 - math.exp(-rate * dt)


class Individual:
    """A person moving on the grid with an epidemiological state and isolation status."""

    def __init__(self, x, y, state="S"):
        if state not in STATES:
            raise ValueError(f"Invalid state {state!r}; expected one of {STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """One Brownian motion step; isolated individuals stay in place."""
        if self.is_isolated:
            return
        self.x = _reflect(self.x + _py_rng.gauss(0.0, sigma), grid_size)
        self.y = _reflect(self.y + _py_rng.gauss(0.0, sigma), grid_size)

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """
        One time step of isolation management and disease progression.

        - Isolated individuals accumulate isolation_time and are released after
          isolation_duration days.
        - Exposed individuals are isolated at rate v1, infectious ones at rate v2.
        - E -> I at rate sigma_rate, I -> R at rate gamma (recovery releases isolation).
        """
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0

        if not self.is_isolated:
            if self.state == "E" and _py_rng.random() < _event_probability(v1, dt):
                self.is_isolated = True
                self.isolation_time = 0.0
            elif self.state == "I" and _py_rng.random() < _event_probability(v2, dt):
                self.is_isolated = True
                self.isolation_time = 0.0

        if self.state == "E":
            if _py_rng.random() < _event_probability(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if _py_rng.random() < _event_probability(gamma, dt):
                self.state = "R"
                self.is_isolated = False
                self.isolation_time = 0.0


class SpatialBrownianModel:
    """
    Agent-based spatial epidemic model on a grid_size x grid_size domain.

    Each step: transmission among co-located neighbours, then Brownian movement and
    state/isolation updates. Transmission happens only between non-isolated individuals
    within transmission_threshold grid units; the infection probability decreases
    linearly with distance: beta * dt * (1 - d / threshold).
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self._validate(cfg)
        for key, value in cfg.items():
            setattr(self, key, value)
        set_random_seed(int(self.seed))
        self.individuals = self._create_individuals()
        self.history = None

    @staticmethod
    def _validate(cfg):
        errors = []
        if not is_real_number(cfg["grid_size"]) or cfg["grid_size"] <= 0:
            errors.append("grid_size must be a positive number")
        if not isinstance(cfg["num_individuals"], int) or cfg["num_individuals"] < 1:
            errors.append("num_individuals must be a positive integer")
        infected = cfg["initial_infected"]
        if not isinstance(infected, int) or infected < 0 or (
                isinstance(cfg["num_individuals"], int) and infected > cfg["num_individuals"]):
            errors.append("initial_infected must be an integer between 0 and num_individuals")
        for key in ("sigma", "beta", "sigma_rate", "gamma", "v1", "v2"):
            if not is_real_number(cfg[key]) or cfg[key] < 0:
                errors.append(f"{key} must be a non-negative finite number, got {cfg[key]!r}")
        if cfg["beta"] > 1 if is_real_number(cfg["beta"]) else False:
            errors.append("beta is a probability-like rate and must not exceed 1")
        if not is_real_number(cfg["isolation_duration"]) or cfg["isolation_duration"] <= 0:
            errors.append("isolation_duration must be positive")
        if not is_real_number(cfg["transmission_threshold"]) or cfg["transmission_threshold"] <= 0:
            errors.append("transmission_threshold must be positive")
        if errors:
            raise ValueError("Invalid spatial model parameters: " + "; ".join(errors))
        validate_time_grid(cfg["days"], cfg["dt"])

    def _create_individuals(self):
        """Place individuals uniformly at random; the first initial_infected are infectious."""
        n = int(self.num_individuals)
        size = float(self.grid_size)
        infected_ids = set(_py_rng.sample(range(n), int(self.initial_infected)))
        people = []
        for idx in range(n):
            x = _py_rng.uniform(0.0, size)
            y = _py_rng.uniform(0.0, size)
            people.append(Individual(x, y, "I" if idx in infected_ids else "S"))
        return people

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals in grid units."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """
        One infection step: non-isolated susceptibles near non-isolated infectious
        individuals become exposed ("E"). Returns the number of new infections.
        No movement or other state changes occur here.
        """
        infectious = [p for p in self.individuals
                      if p.state == "I" and not p.is_isolated]
        susceptible = [p for p in self.individuals
                       if p.state == "S" and not p.is_isolated]
        if not infectious or not susceptible or self.beta == 0:
            return 0
        ix = np.array([p.x for p in infectious])
        iy = np.array([p.y for p in infectious])
        sx = np.array([p.x for p in susceptible])
        sy = np.array([p.y for p in susceptible])
        dist = np.hypot(sx[None, :] - ix[:, None], sy[None, :] - iy[:, None])
        threshold = float(self.transmission_threshold)
        prob = self.beta * self.dt * np.clip(1.0 - dist / threshold, 0.0, None)
        hits = _np_rng.random(prob.shape) < prob
        newly_exposed = np.any(hits, axis=0)
        for idx in np.nonzero(newly_exposed)[0]:
            susceptible[idx].state = "E"
        return int(newly_exposed.sum())

    def _record(self, history, time_value):
        counts = {s: 0 for s in STATES}
        isolated = 0
        for person in self.individuals:
            counts[person.state] += 1
            if person.is_isolated:
                isolated += 1
        history["time"].append(time_value)
        for state in STATES:
            history[state].append(counts[state])
        history["isolated"].append(isolated)

    def run_simulation(self, frame_callback=None):
        """
        Run the spatial simulation.

        frame_callback(step, individuals) is called at step 0 and after every step
        (used to render animation frames). Returns a dict of numpy arrays with keys
        time, S, E, I, R, isolated.
        """
        steps = int(round(self.days / self.dt))
        history = {"time": [], "S": [], "E": [], "I": [], "R": [], "isolated": []}
        self._record(history, 0.0)
        if frame_callback is not None:
            frame_callback(0, self.individuals)
        for step in range(1, steps + 1):
            self.transmission_step()
            for person in self.individuals:
                person.move(self.sigma, self.grid_size)
                person.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                    self.isolation_duration, self.dt)
            self._record(history, step * self.dt)
            if frame_callback is not None:
                frame_callback(step, self.individuals)
        self.history = {key: np.asarray(values, dtype=float)
                        for key, values in history.items()}
        return self.history
