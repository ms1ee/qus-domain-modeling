"""Spatial SEIR-type model with Brownian motion and isolation strategies.

Individuals live on a square grid of side `grid_size`, perform Brownian
motion each day, and can transmit the infection to susceptibles within
`transmission_distance` grid units. The transmission probability decays
linearly with distance:
    p = beta * (1 - d / transmission_distance)
Isolated individuals neither move nor take part in transmission.
"""

import math
import numbers
from collections import Counter

import numpy as np

from validation import check_rate, check_time, is_finite_number, raise_on_errors

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,                 # Brownian motion intensity (grid units per day)
    "beta": 0.04,                 # transmission rate
    "sigma_rate": 0.2,            # E -> I rate
    "gamma": 0.1,                 # I -> R rate
    "v1": 1.0 / 5.0,              # exposed isolation rate
    "v2": 1.0 / 3.0,              # infectious isolation rate
    "isolation_duration": 14,     # days
    "days": 100,
    "dt": 1.0,
    "initial_infected": 10,
    "transmission_distance": 4.0,  # grid units
    "seed": None,
}

VALID_STATES = ("S", "E", "I", "R")


def _event_probability(rate, dt):
    """Per-step probability of an event with the given per-day rate.

    Discrete-time Bernoulli convention: p = rate * dt, capped at 1, so that a
    rate of 1 per day with dt = 1 is a certain event in one step.
    """
    return min(max(rate, 0.0) * dt, 1.0)


def _reflect(coord, length):
    """Reflect a coordinate back into [0, length] at the boundaries."""
    if coord < 0:
        coord = -coord
    if coord > length:
        coord = 2 * length - coord
    return min(max(coord, 0.0), length)


class Individual:
    """A single agent with position, disease state and isolation status."""

    def __init__(self, x, y, state="S"):
        if state not in VALID_STATES:
            raise ValueError(f"invalid individual state {state!r}; expected one of {VALID_STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """One Brownian motion step; isolated individuals stay in place."""
        if self.is_isolated:
            return
        self.x = _reflect(self.x + np.random.normal(0.0, sigma), grid_size)
        self.y = _reflect(self.y + np.random.normal(0.0, sigma), grid_size)

    def _start_isolation(self):
        self.is_isolated = True
        self.isolation_time = 0.0

    def _end_isolation(self):
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression, isolation and recovery."""
        # 1. Incubation ends: E -> I
        if self.state == "E" and np.random.random() < _event_probability(sigma_rate, dt):
            self.state = "I"

        # 2. Isolation decisions and isolation timer
        if not self.is_isolated:
            if self.state == "E" and np.random.random() < _event_probability(v1, dt):
                self._start_isolation()
            elif self.state == "I" and np.random.random() < _event_probability(v2, dt):
                self._start_isolation()
        else:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._end_isolation()

        # 3. Recovery: I -> R (recovered individuals leave isolation)
        if self.state == "I" and np.random.random() < _event_probability(gamma, dt):
            self.state = "R"
            self._end_isolation()


class SpatialBrownianModel:
    """Agent-based spatial epidemic model driven by Brownian motion."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        for key, value in cfg.items():
            setattr(self, key, value)
        self.config = cfg
        self._validate()
        if self.seed is not None:
            np.random.seed(int(self.seed))
        self.individuals = self._initialize_individuals()

    def _validate(self):
        """Raise ValueError listing every invalid parameter."""
        errors = []
        errors += check_time(self.days, self.dt)
        if not is_finite_number(self.grid_size) or self.grid_size <= 0:
            errors.append(f"grid_size must be a positive number (got {self.grid_size})")
        if (not isinstance(self.num_individuals, numbers.Integral)
                or isinstance(self.num_individuals, bool)
                or self.num_individuals <= 0):
            errors.append(f"num_individuals must be a positive integer (got {self.num_individuals!r})")
        elif (not isinstance(self.initial_infected, numbers.Integral)
              or not 0 <= self.initial_infected <= self.num_individuals):
            errors.append(
                f"initial_infected must be an integer in [0, {self.num_individuals}] "
                f"(got {self.initial_infected!r})"
            )
        errors += check_rate("Brownian motion intensity sigma", self.sigma)
        errors += check_rate("transmission rate beta", self.beta, upper=1.0)
        errors += check_rate("E->I rate sigma_rate", self.sigma_rate)
        errors += check_rate("recovery rate gamma", self.gamma)
        errors += check_rate("exposed isolation rate v1", self.v1)
        errors += check_rate("infectious isolation rate v2", self.v2)
        errors += check_rate("isolation duration", self.isolation_duration)
        errors += check_rate("transmission distance", self.transmission_distance,
                             allow_zero=False)
        raise_on_errors("spatial Brownian", errors)

    def _initialize_individuals(self):
        """Place individuals uniformly at random; the first infected are chosen randomly."""
        n = int(self.num_individuals)
        positions = np.random.uniform(0.0, float(self.grid_size), size=(n, 2))
        infected = set(np.random.choice(n, int(self.initial_infected), replace=False).tolist())
        return [
            Individual(positions[i, 0], positions[i, 1], "I" if i in infected else "S")
            for i in range(n)
        ]

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals in grid units."""
        return float(math.hypot(ind1.x - ind2.x, ind1.y - ind2.y))

    def transmission_step(self):
        """One infection step: infected susceptibles in contact become 'E'.

        Any infectious individual within `transmission_distance` of a
        susceptible can infect it. Blocks of side `transmission_distance` are
        used only as a spatial index so that candidate pairs are found quickly.
        Isolated individuals take no part. No movement or other state changes
        happen here; newly exposed individuals are applied after all contacts
        have been evaluated.
        """
        block = float(self.transmission_distance)
        infectious_blocks = {}
        susceptibles = []
        for ind in self.individuals:
            if ind.is_isolated:
                continue
            key = (int(math.floor(ind.x / block)), int(math.floor(ind.y / block)))
            if ind.state == "I":
                infectious_blocks.setdefault(key, []).append(ind)
            elif ind.state == "S":
                susceptibles.append((key, ind))
        if not infectious_blocks:
            return

        newly_exposed = []
        for (bx, by), susceptible in susceptibles:
            escape = 1.0
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for source in infectious_blocks.get((bx + dx, by + dy), ()):
                        dist = self.calculate_distance(susceptible, source)
                        if dist <= block:
                            prob = self.beta * (1.0 - dist / block)
                            escape *= (1.0 - prob)
            if escape < 1.0 and np.random.random() < 1.0 - escape:
                newly_exposed.append(susceptible)
        for ind in newly_exposed:
            ind.state = "E"

    def step(self):
        """Advance the model by one day: movement, infection, state update."""
        for ind in self.individuals:
            ind.move(self.sigma, self.grid_size)
        self.transmission_step()
        for ind in self.individuals:
            ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                             self.isolation_duration, self.dt)

    def run_simulation(self, snapshot_interval=10):
        """Run for `days` days and return time series and position snapshots.

        Returns a dict with arrays "time", "S", "E", "I", "R", "isolated"
        (length days + 1) and "snapshots": list of dicts with keys
        "day", "x", "y", "state", "isolated" recorded every snapshot_interval days.
        """
        self.individuals = self._initialize_individuals()
        days = int(self.days)
        hist = {k: np.zeros(days + 1, dtype=int) for k in ("S", "E", "I", "R", "isolated")}
        snapshots = []

        def record(day):
            counts = Counter(ind.state for ind in self.individuals)
            for state in VALID_STATES:
                hist[state][day] = counts.get(state, 0)
            hist["isolated"][day] = sum(1 for ind in self.individuals if ind.is_isolated)
            if snapshot_interval and day % snapshot_interval == 0:
                snapshots.append({
                    "day": day,
                    "x": np.array([ind.x for ind in self.individuals]),
                    "y": np.array([ind.y for ind in self.individuals]),
                    "state": np.array([ind.state for ind in self.individuals]),
                    "isolated": np.array([ind.is_isolated for ind in self.individuals]),
                })

        record(0)
        for day in range(1, days + 1):
            self.step()
            record(day)
        result = {"time": np.arange(days + 1)}
        result.update(hist)
        result["snapshots"] = snapshots
        return result
