"""Spatial SEIR model with Brownian motion, distance-based transmission and isolation."""

import logging
import math
from collections import defaultdict

import numpy as np

from .common import (
    collect_number,
    collect_rate,
    collect_time,
    raise_on_errors,
    steps_per_day,
)

logger = logging.getLogger(__name__)

STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,            # Brownian motion intensity (per-day std. dev. of a step)
    "beta": 0.04,            # transmission rate (per day, scaled by distance factor)
    "sigma_rate": 0.1,       # E -> I rate
    "gamma": 0.1,            # I -> R rate
    "v1": 1.0 / 5.0,         # exposed isolation rate
    "v2": 1.0 / 3.0,         # infectious isolation rate
    "isolation_duration": 14,
    "days": 160,
    "dt": 1.0,
    "initial_infected": 10,
    "distance_threshold": 4.0,   # transmission distance threshold (grid units)
    "seed": 42,              # random seed (None for non-reproducible runs)
}


def _reflect(position, upper):
    """Reflect a coordinate back into [0, upper] (reflecting boundaries)."""
    for _ in range(50):
        if position < 0.0:
            position = -position
        elif position > upper:
            position = 2.0 * upper - position
        else:
            break
    return min(max(position, 0.0), upper)


class Individual:
    """A single person on the grid.

    Attributes:
        x, y: float coordinates.
        state: "S", "E", "I" or "R".
        is_isolated: True while the individual is isolated.
        isolation_time: days spent in the current isolation.
    """

    VALID_STATES = STATES

    def __init__(self, x, y, state):
        if state not in STATES:
            raise ValueError(f"Invalid individual state {state!r}; expected one of {STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """One Brownian motion step; isolated individuals stay in place."""
        if self.is_isolated:
            return
        dx, dy = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + dx, grid_size)
        self.y = _reflect(self.y + dy, grid_size)

    def _release(self):
        """End the current isolation."""
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression and isolation management.

        Args:
            sigma_rate: E -> I rate (per day).
            gamma: I -> R rate (per day).
            v1: isolation rate for exposed individuals (per day).
            v2: isolation rate for infectious individuals (per day).
            isolation_duration: isolation length in days.
            dt: time step in days.
        """
        released = False
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release()
                released = True

        if self.state == "E":
            if np.random.random() < 1.0 - math.exp(-sigma_rate * dt):
                self.state = "I"
        elif self.state == "I":
            if np.random.random() < 1.0 - math.exp(-gamma * dt):
                self.state = "R"
                self._release()
                released = True

        # Isolation decisions for exposed/infectious people who are not isolated.
        if not self.is_isolated and not released and self.state in ("E", "I"):
            rate = v1 if self.state == "E" else v2
            if rate > 0 and np.random.random() < 1.0 - math.exp(-rate * dt):
                self.is_isolated = True
                self.isolation_time = 0.0


class SpatialBrownianModel:
    """Spatial SEIR-type simulation on a square grid with Brownian motion.

    Transmission is distance-based: an infectious individual can infect a
    susceptible individual located within ``distance_threshold`` grid units.
    The infection probability is ``beta * dt * (1 - d / distance_threshold)``.

    Isolated individuals neither move nor take part in transmission.

    Args:
        config: optional dict overriding DEFAULT_CONFIG. Extra keys are kept as
            attributes.
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)

        errors = []
        grid = collect_number("grid_size", cfg["grid_size"], errors)
        if grid is not None and grid < 2:
            errors.append(f"grid_size must be at least 2, got {grid:g}")
        n = collect_number("num_individuals", cfg["num_individuals"], errors)
        if n is not None and (n != int(n) or n < 1):
            errors.append(f"num_individuals must be a positive integer, got {n:g}")
        sigma = collect_rate("Brownian motion intensity sigma", cfg["sigma"], errors)
        beta = collect_rate("transmission rate beta", cfg["beta"], errors)
        if beta is not None and beta > 1.0:
            errors.append(f"out-of-range transmission rate beta must be <= 1, got {beta:g}")
        sigma_rate = collect_rate("sigma_rate", cfg["sigma_rate"], errors)
        gamma = collect_rate("gamma", cfg["gamma"], errors)
        v1 = collect_rate("isolation rate v1", cfg["v1"], errors)
        v2 = collect_rate("isolation rate v2", cfg["v2"], errors)
        iso_dur = collect_number("isolation_duration", cfg["isolation_duration"], errors)
        if iso_dur is not None and iso_dur <= 0:
            errors.append(f"isolation_duration must be positive, got {iso_dur:g}")
        days, dt = collect_time(cfg["days"], cfg["dt"], errors)
        init = collect_number("initial_infected", cfg["initial_infected"], errors)
        if init is not None and n is not None and (init != int(init) or not 0 <= init <= n):
            errors.append(f"initial_infected must be an integer in [0, {int(n)}], got {init:g}")
        thr = collect_number("distance_threshold", cfg["distance_threshold"], errors)
        if thr is not None and thr <= 0:
            errors.append(f"distance_threshold must be positive, got {thr:g}")
        seed = cfg["seed"]
        if seed is not None and (isinstance(seed, bool) or not isinstance(seed, int)):
            errors.append(f"seed must be an integer or None, got {seed!r}")
        raise_on_errors("spatial Brownian", errors)

        # Keep every configuration value as an attribute under the same name.
        for key, value in cfg.items():
            setattr(self, key, value)
        self.grid_size = grid
        self.num_individuals = int(n)
        self.sigma = sigma
        self.beta = beta
        self.sigma_rate = sigma_rate
        self.gamma = gamma
        self.v1 = v1
        self.v2 = v2
        self.isolation_duration = iso_dur
        self.days = days
        self.dt = dt
        self.initial_infected = int(init)
        self.distance_threshold = thr
        self.seed = seed

        self._step_dt = dt
        self.snapshots = []
        if self.seed is not None:
            np.random.seed(int(self.seed))
        self.individuals = self._initialise_individuals()

    def _initialise_individuals(self):
        """Place individuals uniformly at random; some start as infected."""
        n = self.num_individuals
        positions = np.random.uniform(0.0, self.grid_size, size=(n, 2))
        infected = set(
            np.random.choice(n, size=self.initial_infected, replace=False).tolist()
        )
        return [
            Individual(positions[i, 0], positions[i, 1], "I" if i in infected else "S")
            for i in range(n)
        ]

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def _bucket(self, ind):
        """Spatial bucket of an individual; bucket size equals the distance threshold."""
        size = self.distance_threshold
        return (int(math.floor(ind.x / size)), int(math.floor(ind.y / size)))

    def transmission_step(self):
        """One infection step: susceptibles within the distance threshold of an
        infectious individual become 'E' with probability
        ``beta * dt * (1 - d / distance_threshold)``.

        Isolated individuals do not take part. No movement or other state
        changes happen here.
        """
        thr = self.distance_threshold
        infectious_buckets = defaultdict(list)
        for ind in self.individuals:
            if ind.state == "I" and not ind.is_isolated:
                infectious_buckets[self._bucket(ind)].append(ind)
        if not infectious_buckets:
            return

        for sus in self.individuals:
            if sus.state != "S" or sus.is_isolated:
                continue
            bx, by = self._bucket(sus)
            infected_now = False
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for inf in infectious_buckets.get((bx + dx, by + dy), ()):
                        d = self.calculate_distance(sus, inf)
                        if d >= thr:
                            continue
                        p = self.beta * self._step_dt * (1.0 - d / thr)
                        if np.random.random() < min(1.0, p):
                            infected_now = True
                            break
                    if infected_now:
                        break
                if infected_now:
                    break
            if infected_now:
                sus.state = "E"

    def counts(self):
        """Return a dict with the number of individuals per state and isolated."""
        result = {state: 0 for state in STATES}
        isolated = 0
        for ind in self.individuals:
            result[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        result["isolated"] = isolated
        return result

    def _record(self, hist, index):
        """Store state counts for one day."""
        c = self.counts()
        for key in ("S", "E", "I", "R", "isolated"):
            hist[key][index] = c[key]

    def _take_snapshot(self, day):
        """Store positions and states for later frame rendering."""
        self.snapshots.append({
            "day": day,
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "state": [ind.state for ind in self.individuals],
            "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
        })

    def run_simulation(self):
        """Run the spatial simulation for ``days`` days.

        Each day consists of ``round(1/dt)`` sub-steps: Brownian movement,
        transmission, then state/isolation updates. Snapshots of every day are
        stored in ``self.snapshots``.

        Returns:
            dict with numpy arrays "S", "E", "I", "R", "isolated", "time".
        """
        n_sub = steps_per_day(self.dt)
        h = 1.0 / n_sub
        self._step_dt = h
        brownian_sigma = self.sigma * math.sqrt(h)

        hist = {k: np.zeros(self.days + 1) for k in ("S", "E", "I", "R", "isolated")}
        self.snapshots = []
        self._record(hist, 0)
        self._take_snapshot(0)

        for day in range(1, self.days + 1):
            for _ in range(n_sub):
                for ind in self.individuals:
                    ind.move(brownian_sigma, self.grid_size)
                self.transmission_step()
                for ind in self.individuals:
                    ind.update_state(
                        self.sigma_rate, self.gamma, self.v1, self.v2,
                        self.isolation_duration, h,
                    )
            self._record(hist, day)
            self._take_snapshot(day)

        hist["time"] = np.arange(self.days + 1, dtype=float)
        return hist
