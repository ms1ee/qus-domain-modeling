"""Spatial SEIR model with Brownian motion on a 2-D grid.

Individuals perform Brownian motion on a continuous grid of size
grid_size x grid_size (reflecting boundaries). Infection can only pass
between individuals that are co-located within the transmission distance
threshold (in grid units). The per-contact infection probability decreases
linearly with distance: beta * (1 - d / threshold).

Isolation: exposed individuals are isolated at rate v1, infectious ones at
rate v2. Isolated individuals stop moving and cannot transmit; they are
released after isolation_duration days.
"""

import logging
import math

import numpy as np

from models.utils import (is_number, merge_config, raise_on_errors,
                          validate_rates, validate_time_parameters)

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "sigma_rate": 0.2,
    "gamma": 0.1,
    "v1": 1 / 5,
    "v2": 1 / 3,
    "isolation_duration": 14,
    "days": 120,
    "dt": 1.0,
    "initial_infected": 10,
    "transmission_distance": 4.0,
    "seed": 42,
}
UPPER_BOUNDS = {"beta": 1.0}

_RNG = np.random.default_rng(42)


def set_random_seed(seed):
    """Reset the module-level random generator (None gives fresh entropy)."""
    global _RNG
    _RNG = np.random.default_rng(seed)


def _rate_to_probability(rate, dt):
    """Probability of at least one event in a step of length dt at the given rate."""
    return 1.0 - math.exp(-max(float(rate), 0.0) * float(dt))


def _reflect(coord, upper):
    """Reflect a coordinate back into [0, upper]."""
    if coord < 0.0:
        coord = -coord
    if coord > upper:
        coord = 2.0 * upper - coord
    return min(max(coord, 0.0), upper)


class Individual:
    """One individual with continuous coordinates and an epidemiological state."""

    def __init__(self, x, y, state):
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """Perform one Brownian motion step (isolated individuals stay put)."""
        if self.is_isolated:
            return
        self.x = _reflect(self.x + _RNG.normal(0.0, sigma), float(grid_size))
        self.y = _reflect(self.y + _RNG.normal(0.0, sigma), float(grid_size))

    def _start_isolation(self):
        self.is_isolated = True
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of state progression (E->I, I->R) and isolation.

        sigma_rate is the E->I rate, gamma the I->R rate, v1 and v2 the
        isolation rates of exposed and infectious individuals. While isolated,
        isolation_time grows by dt per call; isolation ends after
        isolation_duration.
        """
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0

        if self.state == "E":
            if _RNG.random() < _rate_to_probability(sigma_rate, dt):
                self.state = "I"
            elif not self.is_isolated and _RNG.random() < _rate_to_probability(v1, dt):
                self._start_isolation()
        elif self.state == "I":
            if _RNG.random() < _rate_to_probability(gamma, dt):
                self.state = "R"
                self.is_isolated = False
                self.isolation_time = 0.0
            elif not self.is_isolated and _RNG.random() < _rate_to_probability(v2, dt):
                self._start_isolation()


class SpatialBrownianModel:
    """Agent-based spatial SEIR simulation driven by Brownian motion."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        for key, value in cfg.items():
            setattr(self, key, value)
        self._validate()
        set_random_seed(self.seed)
        self.individuals = self._create_population()
        self.snapshots = []
        self.records = None

    def _validate(self):
        """Raise ValueError for invalid spatial, population or rate parameters."""
        errors = []
        if not is_number(self.grid_size) or self.grid_size <= 0:
            errors.append(f"Invalid grid size: grid_size must be positive, got {self.grid_size!r}")
        n = self.num_individuals
        if not is_number(n) or n <= 0 or float(n) != math.floor(n):
            errors.append(f"Invalid population size: num_individuals must be a positive integer, got {n!r}")
        elif not is_number(self.initial_infected) or not (0 <= self.initial_infected <= n):
            errors.append(
                f"Invalid initial condition: initial_infected must be between 0 and {n}, "
                f"got {self.initial_infected!r}"
            )
        if not is_number(self.transmission_distance) or self.transmission_distance <= 0:
            errors.append("Invalid transmission distance: transmission_distance must be positive")
        errors += validate_rates({
            "sigma": self.sigma, "beta": self.beta, "sigma_rate": self.sigma_rate,
            "gamma": self.gamma, "v1": self.v1, "v2": self.v2,
            "isolation_duration": self.isolation_duration,
        }, UPPER_BOUNDS)
        errors += validate_time_parameters(self.days, self.dt)
        raise_on_errors(errors)

    def _create_population(self):
        """Place individuals uniformly; the first initial_infected are infectious."""
        size = float(self.grid_size)
        individuals = []
        for index in range(int(self.num_individuals)):
            x = _RNG.uniform(0.0, size)
            y = _RNG.uniform(0.0, size)
            state = "I" if index < int(self.initial_infected) else "S"
            individuals.append(Individual(x, y, state))
        return individuals

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals in grid units."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """Infect susceptibles near infectious individuals; returns the number of new exposures.

        Only non-isolated individuals take part. No movement or other state
        change happens in this step.
        """
        infectious = [ind for ind in self.individuals if ind.state == "I" and not ind.is_isolated]
        susceptible = [ind for ind in self.individuals if ind.state == "S" and not ind.is_isolated]
        if not infectious or not susceptible:
            return 0
        ix = np.array([ind.x for ind in infectious])
        iy = np.array([ind.y for ind in infectious])
        sx = np.array([ind.x for ind in susceptible])
        sy = np.array([ind.y for ind in susceptible])
        distance = np.hypot(sx[:, None] - ix[None, :], sy[:, None] - iy[None, :])
        threshold = float(self.transmission_distance)
        contact_prob = np.where(distance <= threshold,
                                float(self.beta) * (1.0 - distance / threshold), 0.0)
        p_infect = 1.0 - np.prod(1.0 - contact_prob, axis=1)
        hits = _RNG.random(len(susceptible)) < p_infect
        newly_exposed = 0
        for ind, hit in zip(susceptible, hits):
            if hit:
                ind.state = "E"
                newly_exposed += 1
        return newly_exposed

    def _record(self, index, records):
        counts = {"S": 0, "E": 0, "I": 0, "R": 0}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            isolated += int(ind.is_isolated)
        for key, value in counts.items():
            records[key][index] = value
        records["isolated"][index] = isolated

    def _take_snapshot(self, time):
        self.snapshots.append({
            "time": float(time),
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "state": np.array([ind.state for ind in self.individuals]),
            "isolated": np.array([ind.is_isolated for ind in self.individuals]),
        })

    def run_simulation(self, snapshot_interval=None):
        """Run the simulation.

        Returns a dict with arrays "time", "S", "E", "I", "R" and "isolated"
        (counts at each step). If snapshot_interval (in steps) is given, the
        individual positions are stored in self.snapshots for frame rendering.
        """
        self._validate()
        steps = max(int(round(float(self.days) / float(self.dt))), 1)
        keys = ("S", "E", "I", "R", "isolated")
        records = {key: np.zeros(steps + 1) for key in keys}
        self.snapshots = []
        self._record(0, records)
        if snapshot_interval:
            self._take_snapshot(0.0)
        for step in range(1, steps + 1):
            self.transmission_step()
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
                ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                 self.isolation_duration, self.dt)
            self._record(step, records)
            if snapshot_interval and step % int(snapshot_interval) == 0:
                self._take_snapshot(step * float(self.dt))
        records["time"] = np.arange(steps + 1) * float(self.dt)
        self.records = records
        return records
