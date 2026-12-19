"""Spatial SEIR-type model on a 2D grid with Brownian motion of individuals.

Individuals move by independent Gaussian steps (Brownian motion) on a
grid_size x grid_size domain with reflecting boundaries. A susceptible,
non-isolated individual can be infected by an infectious, non-isolated
individual within the transmission distance threshold. The grid cell index is
used to find neighbours efficiently. Setting ``same_cell_only=True`` restricts
transmission to individuals located in the same grid cell. Isolated
individuals neither move nor take part in transmission.
"""

import logging
import math
import random

import numpy as np

from models.common import check_number, check_positive, check_time, raise_if_errors

logger = logging.getLogger(__name__)

STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "sigma_rate": 0.1,
    "gamma": 0.1,
    "v1": 1 / 5,
    "v2": 1 / 3,
    "isolation_duration": 14,
    "days": 100,
    "dt": 1.0,
    "initial_infected": 10,
    "transmission_distance": 4.0,
    "same_cell_only": False,
    "seed": None,
}


def _prob(rate, dt):
    """Probability of at least one event within dt days for a rate per day."""
    return 1.0 - math.exp(-rate * dt)


def _reflect(position, limit):
    """Reflect a coordinate back into [0, limit] at the boundaries."""
    if position < 0.0:
        position = -position
    if position > limit:
        position = 2.0 * limit - position
    return min(max(position, 0.0), limit)


class Individual:
    """A single person with a 2D position, disease state and isolation status."""

    def __init__(self, x, y, state):
        if state not in STATES:
            raise ValueError(f"state must be one of {STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """One Brownian motion step; isolated individuals stay in place."""
        if self.is_isolated:
            return
        self.x = _reflect(self.x + random.gauss(0.0, sigma), float(grid_size))
        self.y = _reflect(self.y + random.gauss(0.0, sigma), float(grid_size))

    def _start_isolation(self):
        self.is_isolated = True
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression and isolation management.

        sigma_rate: E -> I rate; gamma: I -> R rate; v1: isolation rate of
        exposed individuals; v2: isolation rate of infectious individuals.
        Isolated individuals are released after isolation_duration days or
        upon recovery.
        """
        # 1. Disease progression
        if self.state == "E" and random.random() < _prob(sigma_rate, dt):
            self.state = "I"
        elif self.state == "I" and random.random() < _prob(gamma, dt):
            self.state = "R"

        # 2. Isolation management
        if self.is_isolated:
            self.isolation_time += dt
            if self.state == "R" or self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0
        elif self.state == "E" and random.random() < _prob(v1, dt):
            self._start_isolation()
        elif self.state == "I" and random.random() < _prob(v2, dt):
            self._start_isolation()


def _collect_spatial_errors(cfg):
    """Return a list of parameter errors for the spatial model."""
    errors = []
    check_number(errors, "grid_size", cfg["grid_size"], minimum=2)
    check_number(errors, "num_individuals", cfg["num_individuals"], minimum=1)
    check_number(errors, "initial_infected", cfg["initial_infected"], minimum=0)
    if (not errors and cfg["initial_infected"] > cfg["num_individuals"]):
        errors.append("initial_infected cannot exceed num_individuals")
    check_number(errors, "sigma", cfg["sigma"], minimum=0.0)
    check_number(errors, "beta", cfg["beta"], minimum=0.0, maximum=1.0)
    check_number(errors, "sigma_rate", cfg["sigma_rate"], minimum=0.0)
    check_number(errors, "gamma", cfg["gamma"], minimum=0.0)
    check_number(errors, "v1", cfg["v1"], minimum=0.0)
    check_number(errors, "v2", cfg["v2"], minimum=0.0)
    check_positive(errors, "isolation_duration", cfg["isolation_duration"])
    check_positive(errors, "transmission_distance", cfg["transmission_distance"])
    check_time(errors, cfg["days"], cfg["dt"])
    if not errors and cfg["dt"] != 1.0:
        errors.append("the spatial model advances one day per step; dt must be 1.0")
    return errors


class SpatialBrownianModel:
    """Agent-based spatial epidemic model driven by Brownian motion."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        raise_if_errors(_collect_spatial_errors(cfg))
        for key, value in cfg.items():
            setattr(self, key, value)
        self.grid_size = int(cfg["grid_size"])
        self.num_individuals = int(cfg["num_individuals"])
        self.initial_infected = int(cfg["initial_infected"])
        self.days = int(cfg["days"])
        self.transmission_distance = float(cfg["transmission_distance"])
        if self.seed is not None:
            random.seed(self.seed)
        self.individuals = self._create_population()
        self.snapshots = []
        self.history = {}

    def _create_population(self):
        """Create individuals at uniformly random positions; the first ones are infected."""
        people = []
        for i in range(self.num_individuals):
            state = "I" if i < self.initial_infected else "S"
            x = random.uniform(0.0, self.grid_size)
            y = random.uniform(0.0, self.grid_size)
            people.append(Individual(x, y, state))
        return people

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals (grid units)."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_probability(self, distance):
        """Infection probability per contact: beta * (1 - d / threshold), zero beyond threshold."""
        if distance > self.transmission_distance:
            return 0.0
        return self.beta * (1.0 - distance / self.transmission_distance)

    def _cell(self, ind):
        """Integer grid cell (column, row) containing an individual."""
        cx = min(max(int(ind.x), 0), self.grid_size - 1)
        cy = min(max(int(ind.y), 0), self.grid_size - 1)
        return cx, cy

    def _exposed_by_contact(self, ind, infectious_by_cell, radius):
        """True if ind is infected by at least one infectious contact in neighbouring cells."""
        cx, cy = self._cell(ind)
        for dx in range(-radius, radius + 1):
            for dy in range(-radius, radius + 1):
                for src in infectious_by_cell.get((cx + dx, cy + dy), ()):
                    d = self.calculate_distance(ind, src)
                    p = self.transmission_probability(d)
                    if p > 0.0 and random.random() < p:
                        return True
        return False

    def transmission_step(self):
        """One infection step using self.beta.

        Each susceptible, non-isolated individual is checked against each
        infectious, non-isolated individual within the transmission distance;
        it becomes exposed with probability beta * (1 - d / threshold) per
        contact. With same_cell_only=True only individuals in the same grid
        cell are considered.
        """
        infectious_by_cell = {}
        for ind in self.individuals:
            if ind.state == "I" and not ind.is_isolated:
                infectious_by_cell.setdefault(self._cell(ind), []).append(ind)
        if not infectious_by_cell:
            return
        radius = 0 if self.same_cell_only else int(math.ceil(self.transmission_distance))
        newly_exposed = []
        for ind in self.individuals:
            if ind.state != "S" or ind.is_isolated:
                continue
            if self._exposed_by_contact(ind, infectious_by_cell, radius):
                newly_exposed.append(ind)
        for ind in newly_exposed:
            ind.state = "E"

    def _record(self, records, day):
        """Append counts for the given day and store a snapshot for animation."""
        counts = {s: 0 for s in STATES}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            isolated += int(ind.is_isolated)
        records["time"].append(day)
        for s in STATES:
            records[s].append(counts[s])
        records["isolated"].append(isolated)
        self.snapshots.append({
            "day": day,
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "state": np.array([ind.state for ind in self.individuals]),
            "isolated": np.array([ind.is_isolated for ind in self.individuals]),
        })

    def run_simulation(self):
        """Simulate for `days` days; returns arrays time, S, E, I, R, isolated."""
        self.snapshots = []
        records = {"time": [], "S": [], "E": [], "I": [], "R": [], "isolated": []}
        self._record(records, 0)
        for day in range(1, self.days + 1):
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                 self.isolation_duration, self.dt)
            self._record(records, day)
        self.history = {k: np.asarray(v) for k, v in records.items()}
        return dict(self.history)
