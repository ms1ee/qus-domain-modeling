"""Spatial SEIR-type model with Brownian motion on a two-dimensional grid."""

from __future__ import annotations

import math
import random
from collections import Counter

import numpy as np

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "transmission_distance": 4.0,
    "beta": 0.04,
    "sigma_rate": 0.1,
    "gamma": 0.1,
    "v1": 1.0 / 5.0,
    "v2": 1.0 / 3.0,
    "isolation_duration": 14,
    "days": 160,
    "dt": 1.0,
    "initial_infected": 5,
    "seed": 2024,
    "frame_interval": 10,
}

VALID_STATES = ("S", "E", "I", "R")
_RATE_KEYS = ("sigma", "beta", "sigma_rate", "gamma", "v1", "v2")


def _reflect(value: float, upper: float) -> float:
    """Reflect a coordinate back into [0, upper]."""
    if value < 0.0:
        value = -value
    if value > upper:
        value = 2.0 * upper - value
    return min(max(value, 0.0), upper)


def _positive_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value > 0


def _non_negative_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value >= 0


def _validate_config(cfg: dict) -> None:
    """Raise ValueError listing every invalid spatial-model parameter."""
    problems = []

    def bad(kind, message):
        problems.append(f"[{kind}] {message}")

    if not _positive_number(cfg["grid_size"]):
        bad("out_of_range", f"grid_size must be positive, got {cfg['grid_size']!r}")
    if not (isinstance(cfg["num_individuals"], int) and cfg["num_individuals"] > 0):
        bad("abnormal_population", f"num_individuals must be a positive integer, got {cfg['num_individuals']!r}")
    elif not (isinstance(cfg["initial_infected"], int) and 0 <= cfg["initial_infected"] <= cfg["num_individuals"]):
        bad(
            "abnormal_initial_condition",
            f"initial_infected must be an integer in [0, {cfg['num_individuals']}], got {cfg['initial_infected']!r}",
        )
    for key in _RATE_KEYS:
        if not _non_negative_number(cfg[key]):
            bad("negative_value", f"parameter '{key}' must be a non-negative finite number, got {cfg[key]!r}")
    if not _positive_number(cfg["transmission_distance"]):
        bad(
            "division_by_zero",
            f"transmission_distance must be > 0 (used as a denominator), got {cfg['transmission_distance']!r}",
        )
    if not (isinstance(cfg["days"], int) and cfg["days"] > 0):
        bad("incorrect_time_parameter", f"days must be a positive integer, got {cfg['days']!r}")
    if not (_positive_number(cfg["dt"]) and abs(float(cfg["dt"]) - 1.0) < 1e-12):
        bad("incorrect_time_parameter", "the spatial model advances one day per step; dt must be 1.0")
    if not _positive_number(cfg["isolation_duration"]):
        bad("incorrect_time_parameter", f"isolation_duration must be positive, got {cfg['isolation_duration']!r}")
    if not (isinstance(cfg["frame_interval"], int) and cfg["frame_interval"] >= 1):
        bad("incorrect_time_parameter", f"frame_interval must be an integer >= 1, got {cfg['frame_interval']!r}")

    if problems:
        raise ValueError("Invalid spatial model parameters: " + "; ".join(problems))


class Individual:
    """A person moving on the grid with a health state and isolation status.

    Attributes
    ----------
    x, y : float
        Position on the grid.
    state : str
        One of "S", "E", "I", "R".
    is_isolated : bool
        Whether the individual is currently isolated.
    isolation_time : float
        Days spent in the current (or most recent) isolation.
    isolation_completed : bool
        True once an isolation period has finished (no re-isolation).
    """

    def __init__(self, x: float, y: float, state: str):
        if state not in VALID_STATES:
            raise ValueError(f"[invalid_state] state must be one of {VALID_STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0
        self.isolation_completed = False

    def move(self, sigma: float, grid_size: float) -> None:
        """Perform one Brownian motion step (one day). Isolated individuals stay still."""
        if self.is_isolated:
            return
        self.x = _reflect(self.x + random.gauss(0.0, sigma), grid_size)
        self.y = _reflect(self.y + random.gauss(0.0, sigma), grid_size)

    def _can_isolate(self) -> bool:
        return not self.is_isolated and not self.isolation_completed

    def _start_isolation(self) -> None:
        self.is_isolated = True
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt) -> None:
        """Advance health state and isolation status by one time step.

        Parameters
        ----------
        sigma_rate : float
            Rate of progression E -> I (per day).
        gamma : float
            Recovery rate I -> R (per day).
        v1 : float
            Isolation rate of exposed individuals (per day).
        v2 : float
            Isolation rate of infectious individuals (per day).
        isolation_duration : float
            Length of isolation in days.
        dt : float
            Time step in days.
        """
        if self.state == "E":
            if random.random() < min(1.0, sigma_rate * dt):
                self.state = "I"
            elif self._can_isolate() and random.random() < min(1.0, v1 * dt):
                self._start_isolation()
        elif self.state == "I":
            if random.random() < min(1.0, gamma * dt):
                self.state = "R"
                self.is_isolated = False
                self.isolation_time = 0.0
                return
            if self._can_isolate() and random.random() < min(1.0, v2 * dt):
                self._start_isolation()

        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_completed = True


class SpatialBrownianModel:
    """Epidemic model with individuals performing Brownian motion on a grid.

    Infection between susceptible and infectious individuals depends on
    their spatial distance: contact probability is beta * (1 - d / D) for
    d < D (transmission distance D), and zero otherwise.
    """

    def __init__(self, config=None):
        user_cfg = dict(config) if config else {}
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(user_cfg)
        _validate_config(cfg)

        for key, value in cfg.items():
            setattr(self, key, value)
        self.config = cfg
        self.days = int(cfg["days"])
        self.num_individuals = int(cfg["num_individuals"])
        self.initial_infected = int(cfg["initial_infected"])
        self.frame_interval = int(cfg["frame_interval"])

        random.seed(cfg["seed"])
        self.rng = np.random.default_rng(cfg["seed"])
        self.individuals = self._create_individuals()
        self.frames = []

    def _create_individuals(self):
        """Place individuals uniformly at random; infect a random subset."""
        infected_indices = set(random.sample(range(self.num_individuals), self.initial_infected))
        individuals = []
        for index in range(self.num_individuals):
            x = random.uniform(0.0, float(self.grid_size))
            y = random.uniform(0.0, float(self.grid_size))
            state = "I" if index in infected_indices else "S"
            individuals.append(Individual(x, y, state))
        return individuals

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals on the grid."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self) -> None:
        """One infection step: susceptibles near infectious individuals become exposed.

        Only non-isolated infectious individuals transmit. Infection events
        are computed from the distance-based contact probabilities and applied
        synchronously (no movement or other state changes happen here).
        """
        susceptible = [ind for ind in self.individuals if ind.state == "S"]
        infectious = [ind for ind in self.individuals if ind.state == "I" and not ind.is_isolated]
        if not susceptible or not infectious:
            return

        sx = np.array([ind.x for ind in susceptible])
        sy = np.array([ind.y for ind in susceptible])
        ix = np.array([ind.x for ind in infectious])
        iy = np.array([ind.y for ind in infectious])
        distance_threshold = float(self.transmission_distance)

        escape_log = np.zeros(len(susceptible))
        chunk = 512  # bounds the size of the pairwise distance matrices
        for start in range(0, len(susceptible), chunk):
            stop = min(start + chunk, len(susceptible))
            dx = sx[start:stop, None] - ix[None, :]
            dy = sy[start:stop, None] - iy[None, :]
            dist = np.hypot(dx, dy)
            prob = np.where(dist < distance_threshold, float(self.beta) * (1.0 - dist / distance_threshold), 0.0)
            prob = np.clip(prob, 0.0, 1.0 - 1e-12)
            escape_log[start:stop] = np.log1p(-prob).sum(axis=1)

        infection_prob = -np.expm1(escape_log)
        hits = self.rng.random(len(susceptible)) < infection_prob
        for ind, hit in zip(susceptible, hits):
            if hit:
                ind.state = "E"

    def _snapshot(self, day: int) -> dict:
        """Capture positions and states for animation frames."""
        return {
            "day": day,
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "state": np.array([ind.state for ind in self.individuals]),
            "isolated": np.array([ind.is_isolated for ind in self.individuals]),
        }

    def run_simulation(self) -> dict:
        """Run the spatial simulation for ``days`` days.

        Returns
        -------
        dict
            ``"time"``, ``"S"``, ``"E"``, ``"I"``, ``"R"``, ``"isolated"``: arrays
            with one value per day; ``"frames"``: list of snapshot dicts.
        """
        days = self.days
        counts = {state: np.zeros(days + 1, dtype=int) for state in VALID_STATES}
        isolated = np.zeros(days + 1, dtype=int)
        self.frames = []

        for day in range(days + 1):
            tally = Counter(ind.state for ind in self.individuals)
            for state in VALID_STATES:
                counts[state][day] = tally.get(state, 0)
            isolated[day] = sum(1 for ind in self.individuals if ind.is_isolated)
            if day % self.frame_interval == 0 or day == days:
                self.frames.append(self._snapshot(day))
            if day == days:
                break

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

        return {
            "time": np.arange(days + 1),
            "S": counts["S"],
            "E": counts["E"],
            "I": counts["I"],
            "R": counts["R"],
            "isolated": isolated,
            "frames": self.frames,
        }
