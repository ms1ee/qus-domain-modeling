"""Spatial SEIR-type model with Brownian motion and isolation (PRD 2.4).

* Individuals move on a grid_size x grid_size plane with independent Brownian
  motion (Gaussian steps of standard deviation sigma per day). Positions are
  reflected at the boundary.
* Transmission happens between a susceptible and an infectious (non-isolated)
  individual whose distance d is within distance_threshold. The infection
  probability from one such contact is beta * (1 - d / distance_threshold).
  Neighbour search uses a spatial hash with cell size distance_threshold, so
  only the 3x3 neighbouring hash cells are examined.
* Individuals can be isolated: exposed individuals at rate v1, infectious ones
  at rate v2. Isolated individuals neither move nor take part in contacts, and
  are released after isolation_duration days (or on recovery).

``beta`` is the per-contact infection probability per time step (one day when
dt = 1). Each day is split into round(1/dt) sub-steps.
"""
from __future__ import annotations

import logging
import math
from dataclasses import dataclass

import numpy as np

from models.integrator import steps_per_day
from validation import ParameterValidator, ValidationError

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
    "initial_infected": 10,
    "distance_threshold": 4.0,
    "seed": 42,
}


def _reflect(position: float, length: float) -> float:
    """Reflect a coordinate back into [0, length]."""
    period = 2.0 * length
    p = math.fmod(position, period)
    if p < 0:
        p += period
    if p > length:
        p = period - p
    return min(max(p, 0.0), length)


def _event_probability(rate: float, dt: float) -> float:
    """Probability that a Poisson event with the given rate occurs within dt."""
    return 1.0 - math.exp(-max(rate, 0.0) * dt)


@dataclass(frozen=True)
class IsolationStrategy:
    """A named isolation policy (PRD 2.4 isolation strategy configuration)."""

    name: str
    exposed_isolation_rate: float
    infectious_isolation_rate: float
    isolation_duration_days: int

    def apply_to(self, config: dict) -> dict:
        """Return a copy of a spatial configuration using this strategy."""
        cfg = dict(config)
        cfg["v1"] = self.exposed_isolation_rate
        cfg["v2"] = self.infectious_isolation_rate
        cfg["isolation_duration"] = self.isolation_duration_days
        return cfg


class Individual:
    """A single agent with position, SEIR state and isolation status."""

    def __init__(self, x: float, y: float, state: str):
        if state not in VALID_STATES:
            raise ValueError(f"invalid state {state!r}; expected one of S, E, I, R")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma: float, grid_size: float) -> None:
        """One Brownian motion step. Isolated individuals stay still."""
        if self.is_isolated:
            return
        dx, dy = np.random.normal(0.0, sigma, 2) if sigma > 0 else (0.0, 0.0)
        self.x = _reflect(self.x + float(dx), grid_size)
        self.y = _reflect(self.y + float(dy), grid_size)

    def grid_cell(self, grid_size: int) -> tuple:
        """Return the (row, column) cell index containing this individual."""
        col = min(max(int(math.floor(self.x)), 0), grid_size - 1)
        row = min(max(int(math.floor(self.y)), 0), grid_size - 1)
        return (row, col)

    def _start_isolation(self) -> None:
        self.is_isolated = True
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt) -> None:
        """One time step of state progression and isolation.

        sigma_rate: E -> I rate; gamma: I -> R rate; v1: exposed isolation rate;
        v2: infectious isolation rate. isolation_time grows by dt per call
        while isolated.
        """
        # State progression.
        if self.state == "E":
            if np.random.random() < _event_probability(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if np.random.random() < _event_probability(gamma, dt):
                self.state = "R"

        # Isolation management.
        if self.is_isolated:
            self.isolation_time += dt
            if self.state == "R" or self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0
        elif self.state == "E" and np.random.random() < _event_probability(v1, dt):
            self._start_isolation()
        elif self.state == "I" and np.random.random() < _event_probability(v2, dt):
            self._start_isolation()


class SpatialBrownianModel:
    """Agent-based spatial epidemic model with Brownian motion."""

    def __init__(self, config=None):
        if config is not None and not isinstance(config, dict):
            raise ValidationError("CONFIG_TYPE", "config must be a dict or None")
        cfg = {**DEFAULT_CONFIG, **(config or {})}
        v = ParameterValidator("SpatialBrownianModel")
        self.config = cfg
        self.grid_size = v.check_positive_int("grid_size", cfg["grid_size"])
        self.num_individuals = v.check_positive_int("num_individuals", cfg["num_individuals"])
        self.initial_infected = v.check_positive_int(
            "initial_infected", cfg["initial_infected"], minimum=0)
        if self.initial_infected > self.num_individuals:
            raise ValidationError("INITIAL_CONDITION",
                                  "initial_infected cannot exceed num_individuals")
        self.sigma = v.check_non_negative("sigma", cfg["sigma"])
        self.beta = v.check_in_range("beta", cfg["beta"], 0.0, 1.0)
        self.sigma_rate = v.check_non_negative("sigma_rate", cfg["sigma_rate"])
        self.gamma = v.check_non_negative("gamma", cfg["gamma"])
        self.v1 = v.check_non_negative("v1", cfg["v1"])
        self.v2 = v.check_non_negative("v2", cfg["v2"])
        self.isolation_duration = v.check_non_negative("isolation_duration",
                                                       cfg["isolation_duration"])
        self.days = v.check_days(cfg["days"])
        self.dt = v.check_dt(cfg["dt"])
        self.distance_threshold = v.check_non_negative("distance_threshold",
                                                       cfg["distance_threshold"])
        if self.distance_threshold == 0:
            raise ValidationError("OUT_OF_RANGE", "distance_threshold must be greater than 0")
        self.seed = v.check_positive_int("seed", cfg["seed"], minimum=0)

        self.steps_per_day = steps_per_day(self.dt)
        self.step_dt = 1.0 / self.steps_per_day
        np.random.seed(self.seed)
        self.individuals = self._create_individuals()

    def _create_individuals(self) -> list:
        """Place individuals uniformly at random; a random subset starts infected."""
        positions = np.random.uniform(0.0, self.grid_size, size=(self.num_individuals, 2))
        infected = set(np.random.choice(self.num_individuals, self.initial_infected,
                                        replace=False).tolist())
        individuals = []
        for idx in range(self.num_individuals):
            state = "I" if idx in infected else "S"
            individuals.append(Individual(positions[idx, 0], positions[idx, 1], state))
        return individuals

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals in grid units."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def contact_probability(self, distance: float) -> float:
        """Infection probability of one contact at the given distance.

        Returns beta * (1 - d / threshold) for d <= threshold and 0 otherwise.
        """
        if distance > self.distance_threshold:
            return 0.0
        return self.beta * (1.0 - distance / self.distance_threshold)

    def transmission_step(self) -> int:
        """One infection step using self.beta.

        Each susceptible individual may become exposed from each infectious,
        non-isolated individual within the distance threshold; the per-contact
        probabilities combine as independent events. Infected susceptibles
        become "E". Returns the number of new exposures. No movement or other
        state change happens here.
        """
        threshold = self.distance_threshold
        cell_all = {}
        cell_infectious = {}
        for ind in self.individuals:
            if ind.is_isolated:
                continue
            key = (int(math.floor(ind.x / threshold)), int(math.floor(ind.y / threshold)))
            cell_all.setdefault(key, []).append(ind)
            if ind.state == "I":
                cell_infectious.setdefault(key, []).append(ind)

        newly_exposed = []
        for key, members in cell_all.items():
            kx, ky = key
            for person in members:
                if person.state != "S":
                    continue
                escape = 1.0
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        for source in cell_infectious.get((kx + dx, ky + dy), ()):
                            d = self.calculate_distance(person, source)
                            p_contact = self.contact_probability(d)
                            if p_contact > 0:
                                escape *= 1.0 - p_contact
                if escape < 1.0 and np.random.random() < 1.0 - escape:
                    newly_exposed.append(person)

        for person in newly_exposed:
            person.state = "E"
        return len(newly_exposed)

    def move_all(self) -> None:
        """Brownian motion step for every individual (sub-step scaled by sqrt(dt))."""
        sigma_step = self.sigma * math.sqrt(self.step_dt)
        for ind in self.individuals:
            ind.move(sigma_step, self.grid_size)

    def update_all(self) -> None:
        """State progression and isolation update for every individual."""
        for ind in self.individuals:
            ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                             self.isolation_duration, self.step_dt)

    def _record(self, history: dict, snapshots: list, day: int, new_exposed: int) -> None:
        """Store counts and a positional snapshot for one day."""
        counts = {state: 0 for state in VALID_STATES}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            isolated += int(ind.is_isolated)
        history["time"].append(day)
        for state in VALID_STATES:
            history[state].append(counts[state])
        history["isolated"].append(isolated)
        history["new_exposures"].append(new_exposed)
        snapshots.append({
            "day": day,
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "state": np.array([ind.state for ind in self.individuals]),
            "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
        })

    def run_simulation(self) -> dict:
        """Run the simulation for ``days`` days.

        Returns arrays "time", "S", "E", "I", "R", "isolated", "new_exposures"
        (one value per day, day 0..days) and "snapshots" (a list with one
        positional snapshot per day, used for animation frames).
        """
        history = {key: [] for key in ("time", "S", "E", "I", "R", "isolated", "new_exposures")}
        snapshots = []
        self._record(history, snapshots, 0, 0)
        for day in range(1, self.days + 1):
            new_exposed = 0
            for _ in range(self.steps_per_day):
                new_exposed += self.transmission_step()
                self.update_all()
                self.move_all()
            self._record(history, snapshots, day, new_exposed)

        result = {key: np.asarray(values, dtype=float) for key, values in history.items()}
        result["snapshots"] = snapshots
        return result
