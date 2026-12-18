"""Spatial epidemic model with Brownian motion, exposure and isolation.

Individuals live on a continuous square domain [0, grid_size]^2 (grid units)
and perform independent Brownian motions with intensity sigma (reflecting
boundaries). Transmission only occurs between a susceptible and an infectious,
non-isolated individual located in the same grid cell; the infection
probability decays linearly with their distance and vanishes beyond
``transmission_distance``.
"""

import logging
import math
import random
from collections import defaultdict

import numpy as np

from models.validation import (
    check_non_negative,
    check_non_negative_int,
    check_positive,
    check_positive_int,
    check_range,
    check_time_parameters,
)

logger = logging.getLogger(__name__)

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
    "initial_infected": 5,
    "transmission_distance": 4.0,
    "frame_interval": 5,
    "seed": None,
}


def _occurs(rate, dt):
    """Return True if a Poisson event with the given rate occurs within dt."""
    if rate <= 0.0:
        return False
    return random.random() < 1.0 - math.exp(-rate * dt)


def _reflect(value, upper):
    """Reflect a coordinate back into [0, upper]."""
    period = 2.0 * upper
    value = value % period
    return period - value if value > upper else value


class Individual:
    """A single person with a position, an epidemiological state and isolation status."""

    def __init__(self, x, y, state):
        if state not in VALID_STATES:
            raise ValueError(f"Invalid individual state {state!r}; expected one of S, E, I, R")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """One Brownian motion step; isolated individuals stay in place."""
        if self.is_isolated or sigma == 0.0:
            return
        self.x = _reflect(self.x + random.gauss(0.0, sigma), grid_size)
        self.y = _reflect(self.y + random.gauss(0.0, sigma), grid_size)

    def _isolate(self):
        self.is_isolated = True
        self.isolation_time = 0.0

    def _release(self):
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of state progression and isolation management.

        E -> I at rate sigma_rate; I -> R at rate gamma. Exposed individuals are
        isolated at rate v1 and infectious ones at rate v2. isolation_time grows
        by dt per call while isolated; isolation ends after isolation_duration.
        """
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release()
        if self.state == "E":
            if _occurs(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if _occurs(gamma, dt):
                self.state = "R"
                self._release()
                return
        if self.is_isolated:
            return
        if self.state == "E" and _occurs(v1, dt):
            self._isolate()
        elif self.state == "I" and _occurs(v2, dt):
            self._isolate()


class SpatialBrownianModel:
    """Agent-based spatial SEIR-type model driven by Brownian motion."""

    def __init__(self, config=None):
        cfg = {**DEFAULT_CONFIG, **(config or {})}
        self.grid_size = check_positive_int("grid_size", cfg["grid_size"])
        self.num_individuals = check_positive_int("num_individuals", cfg["num_individuals"])
        self.sigma = check_non_negative("sigma", cfg["sigma"])
        self.beta = check_range("beta", cfg["beta"], 0.0, 1.0)
        self.sigma_rate = check_non_negative("sigma_rate", cfg["sigma_rate"])
        self.gamma = check_non_negative("gamma", cfg["gamma"])
        self.v1 = check_non_negative("v1", cfg["v1"])
        self.v2 = check_non_negative("v2", cfg["v2"])
        self.isolation_duration = check_non_negative("isolation_duration", cfg["isolation_duration"])
        self.days, self.dt = check_time_parameters(cfg["days"], cfg["dt"])
        self.initial_infected = check_non_negative_int("initial_infected", cfg["initial_infected"])
        if self.initial_infected > self.num_individuals:
            raise ValueError(
                f"Abnormal initial condition: initial_infected={self.initial_infected} "
                f"exceeds num_individuals={self.num_individuals}"
            )
        self.transmission_distance = check_positive("transmission_distance",
                                                    cfg["transmission_distance"])
        self.frame_interval = check_positive_int("frame_interval", cfg["frame_interval"])
        self.seed = cfg["seed"]
        self.individuals = []
        self._initialize_population()

    def _initialize_population(self):
        """Place individuals uniformly at random; the first random sample is infected."""
        if self.seed is not None:
            random.seed(self.seed)
        infected = set(random.sample(range(self.num_individuals), self.initial_infected))
        self.individuals = [
            Individual(
                random.uniform(0.0, self.grid_size),
                random.uniform(0.0, self.grid_size),
                "I" if idx in infected else "S",
            )
            for idx in range(self.num_individuals)
        ]

    def cell_of(self, ind):
        """Return the integer grid cell (ix, iy) containing an individual."""
        ix = min(max(int(ind.x), 0), self.grid_size - 1)
        iy = min(max(int(ind.y), 0), self.grid_size - 1)
        return ix, iy

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals in grid units."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self, time_scale=1.0):
        """One infection step: infected susceptibles become exposed.

        Parameters
        ----------
        time_scale : float
            Fraction of a day covered by this step (scales the infection probability).

        Returns
        -------
        int
            Number of new exposures in this step.
        """
        groups = defaultdict(lambda: ([], []))
        for ind in self.individuals:
            if ind.state == "S":
                groups[self.cell_of(ind)][0].append(ind)
            elif ind.state == "I" and not ind.is_isolated:
                groups[self.cell_of(ind)][1].append(ind)
        newly_exposed = []
        for susceptibles, infectious in groups.values():
            if not susceptibles or not infectious:
                continue
            for sus in susceptibles:
                escape = 1.0
                for inf in infectious:
                    dist = self.calculate_distance(sus, inf)
                    if dist > self.transmission_distance:
                        continue
                    prob = self.beta * time_scale * (1.0 - dist / self.transmission_distance)
                    escape *= 1.0 - min(max(prob, 0.0), 1.0)
                if escape < 1.0 and random.random() < 1.0 - escape:
                    newly_exposed.append(sus)
        for sus in newly_exposed:
            sus.state = "E"
        return len(newly_exposed)

    def _counts(self):
        counts = {"S": 0, "E": 0, "I": 0, "R": 0, "isolated": 0}
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                counts["isolated"] += 1
        return counts

    def _snapshot(self, day):
        return {
            "day": day,
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "states": np.array([ind.state for ind in self.individuals]),
            "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
        }

    def run_simulation(self):
        """Run the spatial simulation for ``days`` days.

        Returns
        -------
        dict
            "time", "S", "E", "I", "R", "isolated": daily numpy arrays, plus
            "snapshots": list of position/state snapshots every frame_interval days.
        """
        steps_per_day = int(round(1.0 / self.dt))
        sub_sigma = self.sigma * math.sqrt(self.dt)
        history = {key: [] for key in ("S", "E", "I", "R", "isolated")}
        snapshots = []

        def record(day):
            counts = self._counts()
            for key in history:
                history[key].append(counts[key])
            if day % self.frame_interval == 0 or day == self.days:
                snapshots.append(self._snapshot(day))

        record(0)
        for day in range(1, self.days + 1):
            for _ in range(steps_per_day):
                for ind in self.individuals:
                    ind.move(sub_sigma, self.grid_size)
                self.transmission_step(time_scale=self.dt)
                for ind in self.individuals:
                    ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                     self.isolation_duration, self.dt)
            record(day)
        result = {"time": np.arange(self.days + 1), "snapshots": snapshots}
        for key, values in history.items():
            result[key] = np.array(values, dtype=float)
        logger.info("Spatial simulation finished: %d days, %d individuals",
                    self.days, self.num_individuals)
        return result
