"""Spatial SEIR model with Brownian motion and isolation strategies.

Individuals live on a square domain of ``grid_size x grid_size`` cells and
perform independent Brownian motions (Gaussian steps with standard deviation
``sigma * sqrt(h)`` per sub-step of length h days, reflected at the borders).

Transmission only occurs between a susceptible and an infectious individual
that are located in the same grid cell (integer cell index floor(x), floor(y))
and whose Euclidean distance does not exceed ``transmission_distance``
(4 grid units). The per-contact probability is ``beta * h * (1 - d / threshold)``.

Isolation: exposed individuals are isolated with rate v1 and infectious ones
with rate v2. Isolated individuals neither move nor transmit, and are released
after ``isolation_duration`` days.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional

import numpy as np

from .numerics import steps_per_day
from .validation import (ANOMALY_OUT_OF_RANGE, ValidationResult, check_rate,
                         check_time, is_number, merge_config, raise_on_errors)

STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG: Dict[str, Any] = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "transmission_distance": 4.0,
    "sigma_rate": 0.1,
    "gamma": 0.1,
    "v1": 1.0 / 5.0,
    "v2": 1.0 / 3.0,
    "isolation_duration": 14,
    "days": 100,
    "dt": 1.0,
    "initial_infected": 10,
    "isolation_enabled": True,
    "seed": 42,
    "snapshot_interval": 5,
}


def _reflect(value: float, upper: float) -> float:
    """Reflect a coordinate back into [0, upper]."""
    if value < 0.0:
        value = -value
    if value > upper:
        value = 2.0 * upper - value
    return float(min(max(value, 0.0), upper))


def _prob(rate: float, dt: float) -> float:
    """Probability of at least one event of a Poisson process in time dt."""
    return 1.0 - math.exp(-rate * dt)


class Individual:
    """One agent with a position, an epidemiological state and isolation status."""

    def __init__(self, x: float, y: float, state: str = "S") -> None:
        """Create an individual.

        Args:
            x: X coordinate.
            y: Y coordinate.
            state: One of "S", "E", "I", "R".

        Raises:
            ValueError: If the state is unknown.
        """
        if state not in STATES:
            raise ValueError(f"unknown state {state!r}; expected one of {STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma: float, grid_size: float) -> None:
        """Apply one Brownian motion step (isolated individuals stay put)."""
        if self.is_isolated:
            return
        dx, dy = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + float(dx), float(grid_size))
        self.y = _reflect(self.y + float(dy), float(grid_size))

    def update_state(self, sigma_rate: float, gamma: float, v1: float,
                     v2: float, isolation_duration: float, dt: float) -> None:
        """Advance disease progression and isolation by one time step ``dt``.

        Args:
            sigma_rate: Rate of E -> I progression (per day).
            gamma: Recovery rate of I -> R (per day).
            v1: Isolation rate of exposed individuals (per day).
            v2: Isolation rate of infectious individuals (per day).
            isolation_duration: Days an individual stays isolated.
            dt: Time step in days.
        """
        if self.state == "E" and np.random.random() < _prob(sigma_rate, dt):
            self.state = "I"
        elif self.state == "I" and np.random.random() < _prob(gamma, dt):
            self.state = "R"

        if self.state == "R":
            self.is_isolated = False
            self.isolation_time = 0.0
            return

        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0
            return

        rate = v1 if self.state == "E" else (v2 if self.state == "I" else 0.0)
        if rate > 0 and np.random.random() < _prob(rate, dt):
            self.is_isolated = True
            self.isolation_time = 0.0


class SpatialBrownianModel:
    """Agent-based spatial SEIR model driven by Brownian motion."""

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        """Create the model and its population.

        Args:
            config: Optional overrides of DEFAULT_CONFIG. Every key becomes an
                attribute of the same name.

        Raises:
            ValueError: If a parameter is invalid.
        """
        cfg = merge_config(DEFAULT_CONFIG, config)
        raise_on_errors(self._validate(cfg))
        for key, value in cfg.items():
            setattr(self, key, value)
        self.grid_size = int(cfg["grid_size"])
        self.num_individuals = int(cfg["num_individuals"])
        self.sigma = float(cfg["sigma"])
        self.beta = float(cfg["beta"])
        self.transmission_distance = float(cfg["transmission_distance"])
        self.sigma_rate = float(cfg["sigma_rate"])
        self.gamma = float(cfg["gamma"])
        self.v1 = float(cfg["v1"])
        self.v2 = float(cfg["v2"])
        self.isolation_duration = float(cfg["isolation_duration"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.initial_infected = int(cfg["initial_infected"])
        self.snapshot_interval = max(1, int(cfg["snapshot_interval"]))
        self.isolation_enabled = bool(cfg["isolation_enabled"])
        self.step_dt = self.dt
        self.individuals: List[Individual] = []
        self.reset()

    @staticmethod
    def _validate(cfg: Dict[str, Any]) -> List[ValidationResult]:
        """Collect validation failures for the spatial configuration."""
        errors: List[ValidationResult] = []
        errors += check_rate("sigma", cfg["sigma"])
        errors += check_rate("beta", cfg["beta"])
        errors += check_rate("sigma_rate", cfg["sigma_rate"])
        errors += check_rate("gamma", cfg["gamma"])
        errors += check_rate("v1", cfg["v1"], upper=1.0)
        errors += check_rate("v2", cfg["v2"], upper=1.0)
        errors += check_rate("isolation_duration", cfg["isolation_duration"])
        errors += check_time(cfg["days"], cfg["dt"])
        for key in ("grid_size", "num_individuals"):
            value = cfg[key]
            if not is_number(value) or value <= 0 or float(value) != int(float(value)):
                errors.append(ValidationResult(
                    ANOMALY_OUT_OF_RANGE,
                    f"{key} must be a positive integer, got {value!r}", False))
        td = cfg["transmission_distance"]
        if not is_number(td) or td <= 0:
            errors.append(ValidationResult(
                ANOMALY_OUT_OF_RANGE,
                f"transmission_distance must be positive, got {td!r}", False))
        ii = cfg["initial_infected"]
        n = cfg["num_individuals"]
        if not is_number(ii) or not is_number(n) or ii < 0 or ii > n:
            errors.append(ValidationResult(
                ANOMALY_OUT_OF_RANGE,
                f"initial_infected must lie in [0, num_individuals], got {ii!r}", False))
        return errors

    def reset(self) -> None:
        """Recreate the population: uniform random positions, initial infections."""
        if self.seed is not None:
            np.random.seed(int(self.seed))
        n = int(self.num_individuals)
        positions = np.random.uniform(0.0, float(self.grid_size), size=(n, 2))
        self.individuals = [Individual(float(x), float(y), "S") for x, y in positions]
        chosen = np.random.choice(n, size=int(self.initial_infected), replace=False)
        for idx in chosen:
            self.individuals[int(idx)].state = "I"
        self.step_dt = float(self.dt)

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self) -> None:
        """One infection step: infectious contacts turn susceptibles into exposed.

        A contact is possible only when the susceptible and infectious individuals
        share the same grid cell (floor of their coordinates) and lie within
        ``transmission_distance``. Uses ``self.beta`` and the current sub-step
        length ``self.step_dt``. Only S -> E changes occur; no movement or other
        state changes.
        """
        infectious = [i for i in self.individuals if i.state == "I" and not i.is_isolated]
        susceptible = [i for i in self.individuals if i.state == "S" and not i.is_isolated]
        if not infectious or not susceptible:
            return
        sx = np.array([i.x for i in susceptible])
        sy = np.array([i.y for i in susceptible])
        ix = np.array([i.x for i in infectious])
        iy = np.array([i.y for i in infectious])
        same_cell = ((np.floor(sx)[:, None] == np.floor(ix)[None, :])
                     & (np.floor(sy)[:, None] == np.floor(iy)[None, :]))
        dist = np.hypot(sx[:, None] - ix[None, :], sy[:, None] - iy[None, :])
        threshold = self.transmission_distance
        in_contact = same_cell & (dist <= threshold)
        contact_prob = np.where(in_contact,
                                self.beta * self.step_dt * (1.0 - dist / threshold),
                                0.0)
        contact_prob = np.clip(contact_prob, 0.0, 1.0)
        infect_prob = 1.0 - np.prod(1.0 - contact_prob, axis=1)
        draws = np.random.random(len(susceptible)) < infect_prob
        for individual, hit in zip(susceptible, draws):
            if hit:
                individual.state = "E"

    def _counts(self) -> Dict[str, int]:
        """Count individuals per state and the number currently isolated."""
        counts = {s: 0 for s in STATES}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        counts["isolated"] = isolated
        return counts

    def _snapshot(self, day: int) -> Dict[str, Any]:
        """Capture positions and states for animation frames."""
        return {
            "day": day,
            "x": np.array([i.x for i in self.individuals]),
            "y": np.array([i.y for i in self.individuals]),
            "state": np.array([i.state for i in self.individuals]),
            "isolated": np.array([i.is_isolated for i in self.individuals]),
        }

    def run_simulation(self, record_snapshots: bool = False) -> Dict[str, Any]:
        """Run the agent-based simulation from day 0 to ``days``.

        Args:
            record_snapshots: If True, store population snapshots every
                ``snapshot_interval`` days for animation.

        Returns:
            Dict with arrays "time", "S", "E", "I", "R", "isolated" (one value
            per day) and list "snapshots".
        """
        self.reset()
        n_sub = steps_per_day(self.dt)
        h = 1.0 / n_sub
        self.step_dt = h
        v1 = self.v1 if self.isolation_enabled else 0.0
        v2 = self.v2 if self.isolation_enabled else 0.0
        move_sigma = self.sigma * math.sqrt(h)

        history: Dict[str, List[float]] = {k: [] for k in ("time", "S", "E", "I", "R", "isolated")}
        snapshots: List[Dict[str, Any]] = []

        def record(day: float) -> None:
            counts = self._counts()
            history["time"].append(day)
            for key in ("S", "E", "I", "R", "isolated"):
                history[key].append(counts[key])

        record(0.0)
        if record_snapshots:
            snapshots.append(self._snapshot(0))

        for day in range(1, self.days + 1):
            for _ in range(n_sub):
                for ind in self.individuals:
                    ind.move(move_sigma, self.grid_size)
                self.transmission_step()
                for ind in self.individuals:
                    ind.update_state(self.sigma_rate, self.gamma, v1, v2,
                                     self.isolation_duration, h)
            record(float(day))
            if record_snapshots and day % self.snapshot_interval == 0:
                snapshots.append(self._snapshot(day))

        result: Dict[str, Any] = {k: np.asarray(v, dtype=float) for k, v in history.items()}
        result["snapshots"] = snapshots
        return result
