"""Spatial SEIR model on a 2-D grid with Brownian motion of individuals."""

from __future__ import annotations

import math
import random
from typing import Dict, List, Optional

import numpy as np

from models.base import BaseModel
from validation import ParameterValidator

VALID_STATES = ("S", "E", "I", "R")
_RNG = random.Random()
# Alternative config spelling of the transmission distance threshold (PRD domain model name).
_THRESHOLD_ALIASES = ("transmission_distance_threshold", "transmissionDistanceThreshold")


def set_random_seed(seed: Optional[int]) -> None:
    """Seed the module random generator (None leaves it unseeded)."""
    if seed is not None:
        _RNG.seed(seed)
        np.random.seed(seed)


def _reflect(value: float, limit: float) -> float:
    """Reflect a coordinate back into [0, limit] at the grid boundary."""
    if value < 0.0:
        value = -value
    if value > limit:
        value = 2.0 * limit - value
    return min(max(value, 0.0), limit)


class Individual:
    """One person on the grid.

    state: "S", "E", "I" or "R". Isolated individuals neither move nor transmit.
    """

    def __init__(self, x: float, y: float, state: str) -> None:
        if state not in VALID_STATES:
            raise ValueError(f"invalid health state '{state}'; expected one of {VALID_STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0   # days spent in the current isolation
        self.id: Optional[int] = None

    def grid_cell(self, grid_size: int):
        """(row, column) of the grid cell containing this individual."""
        col = min(max(int(math.floor(self.x)), 0), grid_size - 1)
        row = min(max(int(math.floor(self.y)), 0), grid_size - 1)
        return (row, col)

    def move(self, sigma: float, grid_size: int) -> None:
        """One Brownian motion step with standard deviation ``sigma`` per axis."""
        if self.is_isolated:
            return
        self.x = _reflect(self.x + _RNG.gauss(0.0, sigma), grid_size)
        self.y = _reflect(self.y + _RNG.gauss(0.0, sigma), grid_size)

    def _isolate(self) -> None:
        self.is_isolated = True
        self.isolation_time = 0.0

    def _release(self) -> None:
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate: float, gamma: float, v1: float, v2: float,
                     isolation_duration: float, dt: float) -> None:
        """One time step of isolation management and state progression.

        sigma_rate: E -> I rate; gamma: I -> R rate;
        v1: isolation rate of exposed individuals; v2: isolation rate of infectious ones;
        isolation_duration: days before an isolated individual is released.
        Rates are converted to probabilities with ``dt`` (in days).
        """
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release()
        if self.state == "R":
            self._release()
            return
        if self.state == "E":
            if not self.is_isolated and _RNG.random() < v1 * dt:
                self._isolate()
            if _RNG.random() < sigma_rate * dt:
                self.state = "I"
        elif self.state == "I":
            if not self.is_isolated and _RNG.random() < v2 * dt:
                self._isolate()
            if _RNG.random() < gamma * dt:
                self.state = "R"
                self._release()


class SpatialBrownianModel(BaseModel):
    """Spatial SEIR model on a grid_size x grid_size lattice.

    Transmission happens only between individuals in the same grid cell.
    Only infectious (state "I") individuals that are not isolated transmit.
    For a pair in the same cell at distance d < distance_threshold the pair
    probability is beta * (1 - d / distance_threshold). A susceptible becomes
    exposed with probability 1 - prod(1 - p_i) over all transmitters i in its cell.
    ``beta`` is applied per integration step (dt).
    """

    name = "SpatialBrownianSEIR"
    DEFAULTS = {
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
        "dt": 0.1,
        "initial_infected": 5,
        "distance_threshold": 4.0,
        "isolation_enabled": True,
        "seed": 42,
    }

    def __init__(self, config=None) -> None:
        super().__init__(config)
        # Accept the alternative spelling of the distance threshold.
        for alias in _THRESHOLD_ALIASES:
            if alias in self.config:
                self.config["distance_threshold"] = self.config[alias]
                break
        errors = ParameterValidator().validate("SPATIAL", self.config)
        ParameterValidator.raise_for_errors(errors)
        self.validation_warnings = [str(e) for e in errors]
        cfg = self.config
        self.grid_size = int(cfg["grid_size"])
        self.num_individuals = int(cfg["num_individuals"])
        self.sigma = float(cfg["sigma"])
        self.beta = float(cfg["beta"])
        self.sigma_rate = float(cfg["sigma_rate"])
        self.gamma = float(cfg["gamma"])
        self.v1 = float(cfg["v1"])
        self.v2 = float(cfg["v2"])
        self.isolation_duration = float(cfg["isolation_duration"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.initial_infected = int(cfg["initial_infected"])
        self.distance_threshold = float(cfg["distance_threshold"])
        self.isolation_enabled = bool(cfg["isolation_enabled"])
        self.seed = cfg.get("seed")
        self.population_size = self.num_individuals
        self.time_steps = self.days
        set_random_seed(self.seed)
        self.individuals: List[Individual] = self._create_population()
        self.snapshots: List[Dict] = []

    def _create_population(self) -> List[Individual]:
        people: List[Individual] = []
        for i in range(self.num_individuals):
            x = _RNG.uniform(0.0, self.grid_size)
            y = _RNG.uniform(0.0, self.grid_size)
            state = "I" if i < self.initial_infected else "S"
            ind = Individual(x, y, state)
            ind.id = i
            people.append(ind)
        return people

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals (grid units)."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_probability(self, susceptible: Individual,
                                 transmitter: Individual) -> float:
        """Probability that ``transmitter`` infects ``susceptible`` in one step.

        Zero unless both are in the same grid cell and their distance is below
        the threshold; otherwise beta * (1 - d / threshold).
        """
        if susceptible.grid_cell(self.grid_size) != transmitter.grid_cell(self.grid_size):
            return 0.0
        d = self.calculate_distance(susceptible, transmitter)
        if d >= self.distance_threshold:
            return 0.0
        return self.beta * (1.0 - d / self.distance_threshold)

    def transmission_step(self) -> int:
        """One infection step: susceptibles infected by infectious neighbours become "E".

        Returns the number of new infections. Positions and other states are unchanged.
        """
        cells: Dict[tuple, List[Individual]] = {}
        for ind in self.individuals:
            cells.setdefault(ind.grid_cell(self.grid_size), []).append(ind)
        newly_exposed: List[Individual] = []
        for members in cells.values():
            if len(members) < 2:
                continue
            transmitters = [m for m in members if m.state == "I" and not m.is_isolated]
            if not transmitters:
                continue
            for susceptible in members:
                if susceptible.state != "S" or susceptible.is_isolated:
                    continue
                escape = 1.0
                for transmitter in transmitters:
                    escape *= 1.0 - self.transmission_probability(susceptible, transmitter)
                if _RNG.random() < 1.0 - escape:
                    newly_exposed.append(susceptible)
        for ind in newly_exposed:
            ind.state = "E"
        return len(newly_exposed)

    def _snapshot(self, day: int) -> Dict:
        return {
            "day": day,
            "x": np.array([p.x for p in self.individuals]),
            "y": np.array([p.y for p in self.individuals]),
            "state": [p.state for p in self.individuals],
            "isolated": np.array([p.is_isolated for p in self.individuals], dtype=bool),
        }

    def run_simulation(self, snapshot_interval: Optional[int] = None) -> dict:
        """Run the simulation.

        Returns arrays "time", "S", "E", "I", "R", "isolated" (counts per day),
        and "snapshots" (list of position/state dicts every ``snapshot_interval`` days).
        """
        steps = self.steps_per_day(self.dt)
        h = 1.0 / steps
        sigma_step = self.sigma * math.sqrt(h)   # Brownian scaling of the step size
        v1 = self.v1 if self.isolation_enabled else 0.0
        v2 = self.v2 if self.isolation_enabled else 0.0
        series = {"time": [], "S": [], "E": [], "I": [], "R": [], "isolated": []}
        snapshots: List[Dict] = []

        def record(day: int) -> None:
            counts = {s: 0 for s in VALID_STATES}
            isolated = 0
            for ind in self.individuals:
                counts[ind.state] += 1
                if ind.is_isolated:
                    isolated += 1
            series["time"].append(day)
            for s in VALID_STATES:
                series[s].append(counts[s])
            series["isolated"].append(isolated)
            if snapshot_interval and day % snapshot_interval == 0:
                snapshots.append(self._snapshot(day))

        record(0)
        for day in range(1, self.days + 1):
            for _ in range(steps):
                for ind in self.individuals:
                    ind.move(sigma_step, self.grid_size)
                self.transmission_step()
                for ind in self.individuals:
                    ind.update_state(self.sigma_rate, self.gamma, v1, v2,
                                     self.isolation_duration, h)
            record(day)

        self.snapshots = snapshots
        result = {key: np.asarray(values, dtype=float) for key, values in series.items()}
        result["snapshots"] = snapshots
        return result
