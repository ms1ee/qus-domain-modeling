"""Agent-based spatial SEIR model with Brownian motion and isolation.

Individuals live on a square grid of side ``grid_size``.  Each step they
perform an independent Gaussian (Brownian) displacement, susceptible people
may be infected by nearby infectious people with a distance-dependent
probability, exposed people become infectious after an exponential waiting
time and everybody may be placed in isolation (which stops movement and
transmission) according to the isolation strategy parameters.
"""

import math
import random

import numpy as np
from scipy.spatial.distance import cdist

from config import SPATIAL_DEFAULTS
from validation import (merge_config, require_days, require_dt, require_int,
                        require_nonnegative, require_positive,
                        require_probability)

VALID_STATES = ("S", "E", "I", "R")

# Module-level random generator; reseeded by SpatialBrownianModel.
_rng = random.Random()


def set_seed(seed):
    """Seed the random generator used by the spatial model."""
    _rng.seed(seed)


def _reflect(coordinate, upper):
    """Reflect a coordinate back into [0, upper] at the boundary."""
    if coordinate < 0:
        coordinate = -coordinate
    if coordinate > upper:
        coordinate = 2.0 * upper - coordinate
    return min(max(coordinate, 0.0), upper)


def _event_probability(rate, dt):
    """Probability that a Poisson event with ``rate`` happens within ``dt``."""
    if rate <= 0:
        return 0.0
    return 1.0 - math.exp(-rate * dt)


class Individual:
    """A single person on the spatial grid."""

    def __init__(self, x, y, state="S"):
        if state not in VALID_STATES:
            raise ValueError(f"invalid state {state!r}, expected one of "
                             f"{VALID_STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0  # days spent in the current isolation

    def move(self, sigma, grid_size):
        """One Brownian motion step; isolated individuals stay still."""
        if self.is_isolated or sigma <= 0:
            return
        self.x = _reflect(self.x + _rng.gauss(0.0, sigma), grid_size)
        self.y = _reflect(self.y + _rng.gauss(0.0, sigma), grid_size)

    def _release(self):
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression and isolation management.

        * E -> I with rate ``sigma_rate``; I -> R with rate ``gamma``.
        * Exposed individuals are isolated with rate ``v1``, infectious ones
          with rate ``v2``.  A rate of zero disables isolation for that class.
        * Isolated individuals are released after ``isolation_duration`` days
          or when they recover; ``isolation_time`` grows by ``dt`` per call.
        """
        if self.state == "E":
            if _rng.random() < _event_probability(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if _rng.random() < _event_probability(gamma, dt):
                self.state = "R"
                self._release()

        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release()
        elif self.state in ("E", "I"):
            rate = v1 if self.state == "E" else v2
            if _rng.random() < _event_probability(rate, dt):
                self.is_isolated = True
                self.isolation_time = 0.0


class SpatialBrownianModel:
    """Spatial stochastic SEIR simulation driven by Brownian motion."""

    def __init__(self, config=None):
        cfg = merge_config(SPATIAL_DEFAULTS, config)
        self.grid_size = require_positive("grid_size", cfg["grid_size"])
        self.num_individuals = require_int("num_individuals",
                                           cfg["num_individuals"], 1)
        self.sigma = require_nonnegative("sigma", cfg["sigma"])
        self.beta = require_probability("beta", cfg["beta"])
        self.transmission_distance = require_positive(
            "transmission_distance", cfg["transmission_distance"])
        self.sigma_rate = require_nonnegative("sigma_rate", cfg["sigma_rate"])
        self.gamma = require_nonnegative("gamma", cfg["gamma"])
        self.v1 = require_nonnegative("v1", cfg["v1"])
        self.v2 = require_nonnegative("v2", cfg["v2"])
        self.isolation_duration = require_nonnegative(
            "isolation_duration", cfg["isolation_duration"])
        self.days = require_days(cfg["days"])
        self.dt = require_dt(cfg["dt"])
        self.initial_infected = require_int("initial_infected",
                                            cfg["initial_infected"], 0)
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.random_seed = int(cfg["random_seed"])
        set_seed(self.random_seed)
        self.individuals = self._create_population()

    def _create_population(self):
        """Place individuals uniformly at random; the first ones are infected."""
        people = []
        for index in range(self.num_individuals):
            x = _rng.uniform(0.0, self.grid_size)
            y = _rng.uniform(0.0, self.grid_size)
            state = "I" if index < self.initial_infected else "S"
            people.append(Individual(x, y, state))
        return people

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step.

        Each susceptible, non-isolated individual is infected by the set of
        infectious, non-isolated individuals with probability
        ``1 - prod(1 - beta * (1 - d / D))`` over sources with distance
        ``d < D`` (``D`` = transmission_distance).  Newly infected individuals
        become "E".  Returns the number of new infections.
        """
        sources = [p for p in self.individuals
                   if p.state == "I" and not p.is_isolated]
        targets = [p for p in self.individuals
                   if p.state == "S" and not p.is_isolated]
        if not sources or not targets or self.beta == 0:
            return 0

        source_xy = np.array([[p.x, p.y] for p in sources], dtype=float)
        target_xy = np.array([[p.x, p.y] for p in targets], dtype=float)
        distances = cdist(target_xy, source_xy)
        proximity = np.clip(1.0 - distances / self.transmission_distance,
                            0.0, None)
        escape = np.prod(1.0 - self.beta * proximity, axis=1)
        infection_probability = 1.0 - escape

        draws = np.array([_rng.random() for _ in targets])
        newly_infected = 0
        for person, hit in zip(targets, draws < infection_probability):
            if hit:
                person.state = "E"
                newly_infected += 1
        return newly_infected

    def _snapshot(self, time_value):
        """Return positions, states and isolation flags as numpy arrays."""
        return {
            "time": float(time_value),
            "x": np.array([p.x for p in self.individuals], dtype=float),
            "y": np.array([p.y for p in self.individuals], dtype=float),
            "states": np.array([p.state for p in self.individuals]),
            "isolated": np.array([p.is_isolated for p in self.individuals],
                                 dtype=bool),
        }

    def _record(self, history, snapshots, time_value):
        """Store counts and a snapshot for the current time."""
        snap = self._snapshot(time_value)
        snapshots.append(snap)
        history["time"].append(snap["time"])
        for state in VALID_STATES:
            history[state].append(int(np.sum(snap["states"] == state)))
        history["isolated"].append(int(np.sum(snap["isolated"])))

    def run_simulation(self):
        """Run the simulation for ``days`` days in steps of ``dt``.

        Returns a dict with numpy arrays ``"time"``, ``"S"``, ``"E"``, ``"I"``,
        ``"R"`` and ``"isolated"`` (counts per recorded step), the list
        ``"snapshots"`` (per-step positions and states for animation frames)
        and the integer ``"population"``.
        """
        steps = max(1, int(round(self.days / self.dt)))
        history = {key: [] for key in ("time", "S", "E", "I", "R", "isolated")}
        snapshots = []
        self._record(history, snapshots, 0.0)
        for step in range(1, steps + 1):
            for person in self.individuals:
                person.move(self.sigma, self.grid_size)
            self.transmission_step()
            for person in self.individuals:
                person.update_state(self.sigma_rate, self.gamma, self.v1,
                                    self.v2, self.isolation_duration, self.dt)
            self._record(history, snapshots, step * self.dt)

        result = {key: np.array(values, dtype=float)
                  for key, values in history.items()}
        result["snapshots"] = snapshots
        result["population"] = len(self.individuals)
        return result
