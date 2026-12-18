"""Spatial SEIR-type model with Brownian motion on a 2-D grid.

Individuals move with independent Gaussian (Brownian) steps of standard
deviation ``sigma`` per time step, reflected at the domain boundary.

Transmission: the domain is a grid of unit cells. Infection can only occur
between a susceptible and an infectious (or, if ``latent_infectivity`` > 0,
exposed) individual located in the same grid cell and separated by at most
``distance_threshold``. The per-contact probability is
``beta * (1 - d / distance_threshold)``.

Isolation: exposed individuals are isolated at rate v1 and infectious ones at
rate v2 (per time step). Isolated individuals do not move, do not transmit,
and are released after ``isolation_duration`` time units. The isolation clock
starts at ``dt`` in the step where isolation begins and grows by ``dt`` per
call while isolated.
"""

import math
import random
from collections import defaultdict

import numpy as np

from .validation import (
    as_config_dict,
    require_in_range,
    require_non_negative,
    require_number,
    require_positive,
    require_time,
)

VALID_STATES = ("S", "E", "I", "R")

# Side length of a grid cell (the grid is 50x50 unit cells).
GRID_CELL_SIZE = 1.0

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
    "days": 160,
    "dt": 1.0,
    "initial_infected": 10,
    "distance_threshold": 4.0,
    "latent_infectivity": 0.0,
    "frame_interval": 10,
    "seed": 42,
}


def _reflect(coord, upper):
    """Reflect a coordinate back into the interval [0, upper]."""
    if coord < 0.0:
        coord = -coord
    elif coord > upper:
        coord = 2.0 * upper - coord
    return min(max(coord, 0.0), upper)


class Individual:
    """A single person with a position, an epidemiological state and isolation status."""

    def __init__(self, x, y, state):
        if state not in VALID_STATES:
            raise ValueError(
                f"Invalid individual state {state!r}; expected one of {VALID_STATES}."
            )
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """One Brownian motion step. Isolated individuals stay in place."""
        if self.is_isolated:
            return
        self.x = _reflect(self.x + random.gauss(0.0, sigma), grid_size)
        self.y = _reflect(self.y + random.gauss(0.0, sigma), grid_size)

    def _isolate(self, dt):
        """Start isolation; the isolation clock counts this step's dt."""
        self.is_isolated = True
        self.isolation_time = dt

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression and isolation management.

        ``sigma_rate`` is the E -> I rate, ``gamma`` the I -> R rate, ``v1`` and
        ``v2`` the isolation rates for exposed and infectious individuals.
        """
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0

        if self.state == "E":
            if random.random() < 1.0 - math.exp(-sigma_rate * dt):
                self.state = "I"
        elif self.state == "I":
            if random.random() < 1.0 - math.exp(-gamma * dt):
                self.state = "R"

        if not self.is_isolated:
            if self.state == "E" and random.random() < 1.0 - math.exp(-v1 * dt):
                self._isolate(dt)
            elif self.state == "I" and random.random() < 1.0 - math.exp(-v2 * dt):
                self._isolate(dt)


class SpatialBrownianModel:
    """Agent-based spatial epidemic model driven by Brownian motion."""

    def __init__(self, config=None):
        user_cfg = as_config_dict(config)
        cfg = {**DEFAULT_CONFIG, **user_cfg}
        self.grid_size = require_positive("grid_size", cfg["grid_size"])
        count = require_number("num_individuals", cfg["num_individuals"])
        if count != int(count) or count < 1:
            raise ValueError(
                f"Invalid parameter 'num_individuals': {count} must be a positive integer."
            )
        self.num_individuals = int(count)
        self.sigma = require_non_negative("sigma", cfg["sigma"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.sigma_rate = require_non_negative("sigma_rate", cfg["sigma_rate"])
        self.gamma = require_non_negative("gamma", cfg["gamma"])
        self.v1 = require_non_negative("v1", cfg["v1"])
        self.v2 = require_non_negative("v2", cfg["v2"])
        self.isolation_duration = require_positive("isolation_duration", cfg["isolation_duration"])
        self.days, self.dt = require_time(cfg["days"], cfg["dt"])
        initial = require_number("initial_infected", cfg["initial_infected"])
        if initial != int(initial) or not 0 <= initial <= self.num_individuals:
            raise ValueError(
                f"Abnormal initial condition: initial_infected={initial} must be an "
                f"integer in [0, {self.num_individuals}]."
            )
        self.initial_infected = int(initial)
        self.distance_threshold = require_positive("distance_threshold", cfg["distance_threshold"])
        self.latent_infectivity = require_in_range("latent_infectivity", cfg["latent_infectivity"], 0.0, 1.0)
        self.frame_interval = require_positive("frame_interval", cfg["frame_interval"])
        self.seed = int(require_number("seed", cfg["seed"]))
        self.config = cfg

        random.seed(self.seed)
        self.individuals = self._initialise()
        self.frames = []
        self.history = None

    def _initialise(self):
        """Place individuals uniformly at random; the first ones are infectious."""
        individuals = []
        for index in range(self.num_individuals):
            x = random.uniform(0.0, self.grid_size)
            y = random.uniform(0.0, self.grid_size)
            state = "I" if index < self.initial_infected else "S"
            individuals.append(Individual(x, y, state))
        return individuals

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals."""
        return float(math.hypot(ind1.x - ind2.x, ind1.y - ind2.y))

    def transmission_step(self):
        """One infection step: infected susceptibles become exposed ('E').

        Only the transmission is applied; no movement or other state changes occur.
        Infection requires the same grid cell (unit cells) and a distance no larger
        than ``distance_threshold``.
        """
        threshold = self.distance_threshold
        targets = defaultdict(list)
        sources = defaultdict(list)
        for ind in self.individuals:
            key = (int(math.floor(ind.x / GRID_CELL_SIZE)), int(math.floor(ind.y / GRID_CELL_SIZE)))
            if ind.state == "S":
                targets[key].append(ind)
            elif not ind.is_isolated:
                if ind.state == "I":
                    weight = 1.0
                elif ind.state == "E":
                    weight = self.latent_infectivity
                else:
                    weight = 0.0
                if weight > 0.0:
                    sources[key].append((ind.x, ind.y, weight))

        newly_infected = []
        for key, group in targets.items():
            cell_sources = sources.get(key)
            if not cell_sources:
                continue
            src = np.array(cell_sources, dtype=float)
            tx = np.array([ind.x for ind in group], dtype=float)
            ty = np.array([ind.y for ind in group], dtype=float)
            dist = np.hypot(tx[:, None] - src[None, :, 0], ty[:, None] - src[None, :, 1])
            kernel = np.where(dist <= threshold, 1.0 - dist / threshold, 0.0)
            prob = np.clip(self.beta * kernel * src[None, :, 2], 0.0, 1.0)
            escape = np.prod(1.0 - prob, axis=1)
            for ind, p_escape in zip(group, escape):
                if random.random() < 1.0 - p_escape:
                    newly_infected.append(ind)

        for ind in newly_infected:
            ind.state = "E"

    def _counts(self):
        counts = {state: 0 for state in VALID_STATES}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        counts["isolated"] = isolated
        return counts

    def _snapshot(self, time_value):
        self.frames.append({
            "time": time_value,
            "x": np.array([ind.x for ind in self.individuals], dtype=float),
            "y": np.array([ind.y for ind in self.individuals], dtype=float),
            "states": np.array([ind.state for ind in self.individuals]),
            "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
        })

    def run_simulation(self):
        """Run the spatial simulation.

        Returns
        -------
        dict
            Arrays ``time``, ``S``, ``E``, ``I``, ``R`` and ``isolated`` (counts per step).
            Snapshots for animation are stored in ``self.frames``.
        """
        n_steps = int(round(self.days / self.dt))
        frame_steps = max(1, int(round(self.frame_interval / self.dt)))
        series = {key: [] for key in ("time", "S", "E", "I", "R", "isolated")}
        self.frames = []

        def record(time_value):
            counts = self._counts()
            series["time"].append(time_value)
            for key in ("S", "E", "I", "R", "isolated"):
                series[key].append(counts[key])

        record(0.0)
        self._snapshot(0.0)
        for step in range(1, n_steps + 1):
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(
                    self.sigma_rate, self.gamma, self.v1, self.v2,
                    self.isolation_duration, self.dt,
                )
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            time_value = step * self.dt
            record(time_value)
            if step % frame_steps == 0:
                self._snapshot(time_value)

        self.history = {key: np.array(values, dtype=float) for key, values in series.items()}
        return self.history
