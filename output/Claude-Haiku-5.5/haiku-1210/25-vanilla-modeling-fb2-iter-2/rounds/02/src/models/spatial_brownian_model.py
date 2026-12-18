"""Spatial SEIR-type model on a 2D grid with Brownian motion and isolation.

Each individual performs a Brownian motion on a grid_size x grid_size domain
(reflecting boundaries). Susceptible individuals become exposed with a
probability that decreases linearly with the distance to infectious
individuals, vanishing beyond ``distance_threshold``:

    p_contact = beta * (1 - d / distance_threshold)     for d < threshold

Exposed (E) individuals may be isolated at rate v1 and infectious (I)
individuals at rate v2; isolated individuals stop moving, do not transmit
and are released after ``isolation_duration`` days.
"""

import math
import random

import numpy as np

from models.base import ValidationCollector, is_number, raise_for_issues

STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,                  # Brownian motion intensity (grid units per step)
    "beta": 0.04,                  # transmission rate at zero distance
    "distance_threshold": 4.0,     # grid units
    "sigma_rate": 0.1,             # E -> I rate per day
    "gamma": 0.1,                  # I -> R rate per day
    "v1": 1.0 / 5.0,               # exposed isolation rate per day
    "v2": 1.0 / 3.0,               # infectious isolation rate per day
    "isolation_duration": 14,      # days
    "days": 100,
    "dt": 1.0,
    "initial_infected": 10,
    "latent_transmission": 0.0,    # relative infectiousness of exposed individuals
    "seed": 2024,
}


def _reflect(position, limit):
    """Reflect a coordinate back into [0, limit]."""
    if position < 0.0:
        position = -position
    if position > limit:
        position = 2.0 * limit - position
    return min(max(position, 0.0), limit)


class Individual:
    """One person on the spatial grid."""

    def __init__(self, x, y, state):
        if state not in STATES:
            raise ValueError(f"invalid health state {state!r}; expected one of {STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """One Brownian motion step; isolated individuals do not move."""
        if self.is_isolated:
            return
        self.x = _reflect(self.x + random.gauss(0.0, sigma), grid_size)
        self.y = _reflect(self.y + random.gauss(0.0, sigma), grid_size)

    def _start_isolation(self):
        self.is_isolated = True
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of isolation ageing, disease progression and new isolation."""
        # 1. Age the current isolation and release when the duration is over.
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0

        # 2. Disease progression.
        if self.state == "E" and random.random() < min(1.0, sigma_rate * dt):
            self.state = "I"
        elif self.state == "I" and random.random() < min(1.0, gamma * dt):
            self.state = "R"
            self.is_isolated = False
            self.isolation_time = 0.0

        # 3. New isolation decisions for exposed / infectious individuals.
        if not self.is_isolated and self.state != "R":
            if self.state == "E":
                rate = v1
            elif self.state == "I":
                rate = v2
            else:
                rate = 0.0
            if rate > 0.0 and random.random() < min(1.0, rate * dt):
                self._start_isolation()


def validate_spatial_config(cfg):
    """Return the list of parameter anomalies in ``cfg``."""
    v = ValidationCollector()
    for name in ("grid_size", "num_individuals"):
        if not is_number(cfg[name]) or cfg[name] <= 0:
            v.add(name, ValidationCollector.OUT_OF_RANGE,
                  f"parameter '{name}' must be a positive number, got {cfg[name]!r}")
    v.check_population(cfg["num_individuals"])
    if is_number(cfg["num_individuals"]):
        v.check_in_range("initial_infected", cfg["initial_infected"], 0,
                         cfg["num_individuals"])
    for name in ("sigma", "sigma_rate", "gamma", "isolation_duration",
                 "latent_transmission"):
        v.check_non_negative(name, cfg[name])
    v.check_in_range("beta", cfg["beta"], 0.0, 1.0)
    v.check_in_range("v1", cfg["v1"], 0.0, 1.0)
    v.check_in_range("v2", cfg["v2"], 0.0, 1.0)
    v.check_in_range("latent_transmission", cfg["latent_transmission"], 0.0, 1.0)
    if not is_number(cfg["distance_threshold"]) or cfg["distance_threshold"] <= 0:
        v.add("distance_threshold", ValidationCollector.OUT_OF_RANGE,
              "distance_threshold must be a positive number")
    v.check_time(cfg["days"], cfg["dt"])
    return v.issues


class SpatialBrownianModel:
    """Agent-based spatial epidemic model with Brownian motion and isolation."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        raise_for_issues(validate_spatial_config(cfg), "Spatial Brownian")
        for key, value in cfg.items():
            setattr(self, key, value)
        self.grid_size = float(self.grid_size)
        self.num_individuals = int(self.num_individuals)
        self.initial_infected = int(self.initial_infected)
        self.days = int(self.days)
        self.isolation_duration = float(self.isolation_duration)
        self.individuals = []
        self.snapshots = []
        self.history = None
        if self.seed is not None:
            random.seed(self.seed)
            np.random.seed(self.seed)
        self._initialize_population()

    def _initialize_population(self):
        """Place individuals uniformly at random; seed initial infectious cases."""
        size = self.grid_size
        self.individuals = [
            Individual(random.uniform(0.0, size), random.uniform(0.0, size), "S")
            for _ in range(self.num_individuals)
        ]
        for index in random.sample(range(self.num_individuals), self.initial_infected):
            self.individuals[index].state = "I"

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step: susceptibles near infectious individuals become E.

        Returns:
            int: number of newly exposed individuals.
        """
        susceptibles = [ind for ind in self.individuals if ind.state == "S"]
        if not susceptibles:
            return 0
        sources, weights = [], []
        for ind in self.individuals:
            if ind.is_isolated:
                continue
            if ind.state == "I":
                sources.append(ind)
                weights.append(1.0)
            elif ind.state == "E" and self.latent_transmission > 0:
                sources.append(ind)
                weights.append(float(self.latent_transmission))
        if not sources:
            return 0

        sx = np.array([ind.x for ind in sources])
        sy = np.array([ind.y for ind in sources])
        w = np.array(weights)
        tx_all = np.array([ind.x for ind in susceptibles])
        ty_all = np.array([ind.y for ind in susceptibles])
        newly_exposed = 0
        chunk = 500  # chunking keeps the distance matrix memory small
        for start in range(0, len(susceptibles), chunk):
            tx = tx_all[start:start + chunk]
            ty = ty_all[start:start + chunk]
            dist = np.hypot(tx[:, None] - sx[None, :], ty[:, None] - sy[None, :])
            closeness = np.clip(1.0 - dist / self.distance_threshold, 0.0, None)
            prob = np.clip(self.beta * w[None, :] * closeness, 0.0, 1.0)
            infection_prob = 1.0 - np.prod(1.0 - prob, axis=1)
            draws = np.random.random(tx.size) < infection_prob
            for ind, infected in zip(susceptibles[start:start + chunk], draws):
                if infected:
                    ind.state = "E"
                    newly_exposed += 1
        return newly_exposed

    def _record(self, day, history):
        """Store daily counts and a positional snapshot for animation frames."""
        states = np.array([ind.state for ind in self.individuals])
        isolated = np.array([ind.is_isolated for ind in self.individuals], dtype=bool)
        xs = np.array([ind.x for ind in self.individuals])
        ys = np.array([ind.y for ind in self.individuals])
        history["time"].append(day)
        for state in STATES:
            history[state].append(int(np.sum(states == state)))
        history["isolated"].append(int(isolated.sum()))
        self.snapshots.append((day, xs, ys, states, isolated))

    def run_simulation(self):
        """Simulate ``days`` steps of movement, transmission and state updates.

        Returns:
            dict with numpy arrays "time", "S", "E", "I", "R", "isolated".
        """
        history = {"time": [], "S": [], "E": [], "I": [], "R": [], "isolated": []}
        self.snapshots = []
        self._record(0, history)
        for day in range(1, self.days + 1):
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                 self.isolation_duration, self.dt)
            self._record(day, history)
        self.history = {key: np.array(values) for key, values in history.items()}
        return dict(self.history)
