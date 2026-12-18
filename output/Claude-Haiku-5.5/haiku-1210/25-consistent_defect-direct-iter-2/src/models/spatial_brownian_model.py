"""Spatial SEIR model driven by Brownian motion on a 2-D grid.

Individuals perform independent Brownian motion (reflecting walls) on a
grid_size x grid_size domain. A susceptible individual can be infected by an
infectious individual only when they are within the transmission neighbourhood
(distance <= distance_threshold grid units). The infection probability decreases
linearly with distance: p = beta * (1 - d / threshold). Isolated individuals
neither move nor take part in transmission.
"""

import math
from collections import Counter

import numpy as np

from models.validation import (
    check_non_negative,
    check_numeric,
    check_positive,
    check_range,
    check_time,
)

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
    "days": 200,
    "dt": 1.0,
    "initial_infected": 10,
    "distance_threshold": 4.0,
    "frame_interval": 20,
    "seed": 42,
}


def _reflect(coord, grid_size):
    """Reflect a coordinate back into [0, grid_size] at the domain boundaries."""
    period = 2.0 * grid_size
    value = math.fmod(coord, period)
    if value < 0:
        value += period
    if value > grid_size:
        value = period - value
    return value


class Individual:
    """A single agent with position, epidemiological state and isolation status."""

    def __init__(self, x, y, state="S"):
        if state not in VALID_STATES:
            raise ValueError(f"Invalid individual state {state!r}; expected one of {VALID_STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """One Brownian motion step (one day). Isolated individuals stay still."""
        if self.is_isolated:
            return
        dx, dy = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + float(dx), grid_size)
        self.y = _reflect(self.y + float(dy), grid_size)

    def _isolate(self):
        self.is_isolated = True
        self.isolation_time = 0.0

    def _release(self):
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression and isolation management.

        - E -> I with probability sigma_rate * dt.
        - Exposed individuals enter isolation with probability v1 * dt.
        - Infectious individuals recover with probability gamma * dt (R) and
          enter isolation with probability v2 * dt.
        - Isolation time grows by dt; after isolation_duration days the
          individual is released.
        """
        if self.state == "E":
            if np.random.random() < min(1.0, sigma_rate * dt):
                self.state = "I"
            elif not self.is_isolated and np.random.random() < min(1.0, v1 * dt):
                self._isolate()

        if self.state == "I":
            if np.random.random() < min(1.0, gamma * dt):
                self.state = "R"
                self._release()
            elif not self.is_isolated and np.random.random() < min(1.0, v2 * dt):
                self._isolate()

        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release()


class SpatialBrownianModel:
    """Agent-based spatial SEIR simulation with Brownian motion and isolation."""

    def __init__(self, config=None):
        user = dict(config) if config else {}
        cfg = {**DEFAULT_CONFIG, **user}

        self.grid_size = check_positive("Grid size", cfg["grid_size"])
        count = check_numeric("Number of individuals", cfg["num_individuals"])
        if count < 1 or count != int(count):
            raise ValueError(f"Number of individuals must be a positive integer, got {count}")
        self.num_individuals = int(count)
        self.sigma = check_non_negative("Brownian motion intensity sigma", cfg["sigma"])
        self.beta = check_range("Transmission rate beta", cfg["beta"], 0.0, 1.0)
        self.sigma_rate = check_non_negative("Incubation-to-infection rate sigma_rate", cfg["sigma_rate"])
        self.gamma = check_non_negative("Recovery rate gamma", cfg["gamma"])
        self.v1 = check_non_negative("Exposed isolation rate v1", cfg["v1"])
        self.v2 = check_non_negative("Infectious isolation rate v2", cfg["v2"])
        self.isolation_duration = check_non_negative("Isolation duration", cfg["isolation_duration"])
        self.days, self.dt = check_time(cfg["days"], cfg["dt"])
        init = check_numeric("Initial infected count", cfg["initial_infected"])
        if init < 0 or init > self.num_individuals or init != int(init):
            raise ValueError(
                f"Initial infected count must be an integer in [0, {self.num_individuals}], got {init}"
            )
        self.initial_infected = int(init)
        self.distance_threshold = check_positive("Transmission distance threshold", cfg["distance_threshold"])
        self.frame_interval = int(check_non_negative("Frame interval", cfg["frame_interval"]))
        self.seed = cfg["seed"]

        # Keep any extra configuration keys available as attributes.
        for key, value in cfg.items():
            if not hasattr(self, key):
                setattr(self, key, value)
        self.config = cfg

        if self.seed is not None:
            np.random.seed(int(self.seed))
        self.individuals = self._initialize_individuals()
        self.frames = []
        self.history = {}
        self.current_time = 0.0

    def _initialize_individuals(self):
        """Place individuals uniformly at random; the first infected are chosen at random."""
        n = self.num_individuals
        xs = np.random.uniform(0.0, self.grid_size, n)
        ys = np.random.uniform(0.0, self.grid_size, n)
        infected = set(np.random.choice(n, self.initial_infected, replace=False).tolist())
        return [
            Individual(xs[i], ys[i], "I" if i in infected else "S") for i in range(n)
        ]

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals in grid units."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step: infected susceptibles (not isolated) become exposed.

        Each susceptible individual receives an infection probability
        1 - prod(1 - beta * (1 - d/threshold)) over all infectious individuals
        within the transmission distance threshold. Returns the number of new infections.
        """
        infectious = [ind for ind in self.individuals if ind.state == "I" and not ind.is_isolated]
        susceptible = [ind for ind in self.individuals if ind.state == "S" and not ind.is_isolated]
        if not infectious or not susceptible:
            return 0

        inf_x = np.array([ind.x for ind in infectious])
        inf_y = np.array([ind.y for ind in infectious])
        sus_x = np.array([ind.x for ind in susceptible])
        sus_y = np.array([ind.y for ind in susceptible])

        dist = np.hypot(sus_x[:, None] - inf_x[None, :], sus_y[:, None] - inf_y[None, :])
        pair_prob = self.beta * np.clip(1.0 - dist / self.distance_threshold, 0.0, 1.0)
        pair_prob = np.minimum(pair_prob, 1.0 - 1e-12)
        escape = np.exp(np.sum(np.log1p(-pair_prob), axis=1))
        infection_prob = 1.0 - escape

        draws = np.random.random(len(susceptible))
        newly_infected = draws < infection_prob
        for ind, flag in zip(susceptible, newly_infected):
            if flag:
                ind.state = "E"
        return int(np.sum(newly_infected))

    def step(self):
        """Advance the system by one time step: move, transmit, then update states."""
        for ind in self.individuals:
            ind.move(self.sigma, self.grid_size)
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

    def _record(self, time_value):
        counts = Counter(ind.state for ind in self.individuals)
        isolated = sum(1 for ind in self.individuals if ind.is_isolated)
        self.history["time"].append(time_value)
        for state in VALID_STATES:
            self.history[state].append(counts.get(state, 0))
        self.history["isolated"].append(isolated)

    def _store_frame(self, time_value):
        self.frames.append(
            {
                "time": float(time_value),
                "x": np.array([ind.x for ind in self.individuals]),
                "y": np.array([ind.y for ind in self.individuals]),
                "state": np.array([ind.state for ind in self.individuals]),
                "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
            }
        )

    def run_simulation(self):
        """Run the full spatial simulation.

        Returns:
            dict of numpy arrays: "time", "S", "E", "I", "R" (counts) and
            "isolated" (number of isolated individuals) at every step.
        """
        n_steps = int(round(self.days / self.dt))
        self.frames = []
        self.history = {"time": [], "isolated": [], **{s: [] for s in VALID_STATES}}
        self.current_time = 0.0
        self._record(0.0)
        if self.frame_interval:
            self._store_frame(0.0)

        for k in range(1, n_steps + 1):
            self.step()
            self.current_time = k * self.dt
            self._record(self.current_time)
            if self.frame_interval and k % self.frame_interval == 0:
                self._store_frame(self.current_time)

        return {key: np.asarray(values) for key, values in self.history.items()}
