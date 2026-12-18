"""Spatial SEIR model on a 2-D grid with Brownian motion of individuals.

Individuals perform Brownian motion on a grid_size x grid_size domain with
reflecting boundaries. Infection can pass between a susceptible and an
infectious (non-isolated) individual within the transmission distance
threshold, with probability beta * dt * (1 - d / threshold) per contact.
Exposed individuals can be isolated at rate v1 and infectious individuals at
rate v2; isolated individuals stop moving, do not transmit and are released
after ``isolation_duration`` days.
"""

from __future__ import annotations

import math
from collections import Counter
from typing import Callable, List, Optional

import numpy as np
from scipy.spatial import cKDTree

from models.base_model import merge_config, parse_numeric, raise_if_errors, time_errors

VALID_STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "sigma_rate": 0.1,
    "gamma": 0.1,
    "v1": 1.0 / 5.0,
    "v2": 1.0 / 3.0,
    "isolation_duration": 14,
    "days": 160,
    "dt": 1.0,
    "initial_infected": 10,
    "transmission_distance_threshold": 4.0,
    "seed": 42,
}

_RNG = np.random.default_rng(42)


def set_random_seed(seed: int) -> None:
    """Reseed the module-level random generator used by all individuals."""
    global _RNG
    _RNG = np.random.default_rng(int(seed))


def _reflect(value: float, upper: float) -> float:
    """Reflect a coordinate back into [0, upper]."""
    if value < 0.0:
        value = -value
    if value > upper:
        value = 2.0 * upper - value
    return min(max(value, 0.0), upper)


def _hazard_probability(rate: float, dt: float) -> float:
    """Probability of a Poisson event of the given per-day rate within dt days."""
    return 1.0 - math.exp(-max(rate, 0.0) * dt)


class Individual:
    """One person on the grid with a health state and isolation status."""

    def __init__(self, x: float, y: float, state: str = "S") -> None:
        if state not in VALID_STATES:
            raise ValueError(f"invalid health state {state!r}; expected one of {VALID_STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma: float, grid_size: float) -> None:
        """One Brownian motion step with standard deviation ``sigma`` per axis."""
        if self.is_isolated:
            return
        dx, dy = _RNG.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + float(dx), float(grid_size))
        self.y = _reflect(self.y + float(dy), float(grid_size))

    def isolate(self) -> None:
        """Place the individual into isolation."""
        self.is_isolated = True
        self.isolation_time = 0.0

    def release(self) -> None:
        """End isolation."""
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(
        self,
        sigma_rate: float,
        gamma: float,
        v1: float,
        v2: float,
        isolation_duration: float,
        dt: float,
    ) -> None:
        """One time step of disease progression, recovery and isolation.

        sigma_rate: E -> I rate; gamma: I -> R rate; v1: isolation rate for
        exposed individuals; v2: isolation rate for infectious individuals.
        """
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.release()

        if self.state == "E":
            if not self.is_isolated and _RNG.random() < _hazard_probability(v1, dt):
                self.isolate()
            if _RNG.random() < _hazard_probability(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if _RNG.random() < _hazard_probability(gamma, dt):
                self.state = "R"
                self.release()
            elif not self.is_isolated and _RNG.random() < _hazard_probability(v2, dt):
                self.isolate()

    def __repr__(self) -> str:
        return (
            f"Individual(x={self.x:.2f}, y={self.y:.2f}, state={self.state}, "
            f"isolated={self.is_isolated})"
        )


def validate_spatial_config(cfg: dict) -> List[str]:
    """Return a list of parameter error messages (empty when valid)."""
    keys = [
        "grid_size", "num_individuals", "sigma", "beta", "sigma_rate", "gamma",
        "v1", "v2", "isolation_duration", "initial_infected",
        "transmission_distance_threshold",
    ]
    values, errors = parse_numeric(cfg, keys)
    errors.extend(time_errors(cfg.get("days"), cfg.get("dt")))
    if errors:
        return errors
    grid = values["grid_size"]
    if grid <= 0 or grid != int(grid):
        errors.append(f"grid_size must be a positive integer, got {grid:g}")
    count = values["num_individuals"]
    if count < 1 or count != int(count):
        errors.append(f"num_individuals must be a positive integer, got {count:g}")
    initial = values["initial_infected"]
    if initial < 0 or (count >= 1 and initial > count):
        errors.append(f"abnormal initial condition: initial_infected={initial:g} outside [0, {count:g}]")
    for key in ("sigma", "sigma_rate", "gamma", "v1", "v2", "isolation_duration"):
        if values[key] < 0:
            errors.append(f"negative value: {key} must be >= 0, got {values[key]:g}")
    if not 0.0 <= values["beta"] <= 1.0:
        errors.append(f"out-of-range transmission rate: beta must lie in [0, 1], got {values['beta']:g}")
    if values["transmission_distance_threshold"] <= 0:
        errors.append("transmission_distance_threshold must be > 0")
    return errors


class SpatialBrownianModel:
    """Spatial SEIR simulation with Brownian movement and isolation strategies."""

    def __init__(self, config=None) -> None:
        self.config = merge_config(DEFAULT_CONFIG, config)
        raise_if_errors(validate_spatial_config(self.config))
        cfg = self.config
        for key, value in cfg.items():
            setattr(self, key, value)
        self.grid_size = int(cfg["grid_size"])
        self.num_individuals = int(cfg["num_individuals"])
        self.initial_infected = int(cfg["initial_infected"])
        self.isolation_duration = float(cfg["isolation_duration"])
        self.transmission_distance_threshold = float(cfg["transmission_distance_threshold"])
        self.sigma = float(cfg["sigma"])
        self.beta = float(cfg["beta"])
        self.sigma_rate = float(cfg["sigma_rate"])
        self.gamma = float(cfg["gamma"])
        self.v1 = float(cfg["v1"])
        self.v2 = float(cfg["v2"])
        self.days = int(round(float(cfg["days"])))
        self.dt = float(cfg["dt"])
        set_random_seed(int(cfg.get("seed", 42)))
        self.individuals: List[Individual] = self._create_population()

    def _create_population(self) -> List[Individual]:
        """Place individuals uniformly at random and seed the initial infections."""
        positions = _RNG.uniform(0.0, float(self.grid_size), size=(self.num_individuals, 2))
        individuals = [
            Individual(positions[k, 0], positions[k, 1], "S") for k in range(self.num_individuals)
        ]
        if self.initial_infected > 0:
            chosen = _RNG.choice(self.num_individuals, size=self.initial_infected, replace=False)
            for index in chosen:
                individuals[int(index)].state = "I"
        return individuals

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals in grid units."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self) -> int:
        """One infection step: susceptibles near infectious individuals become exposed.

        Returns the number of newly exposed individuals. Only infection is
        applied; movement and other state changes are not performed here.
        """
        if not self.individuals:
            return 0
        n = len(self.individuals)
        positions = np.array([[ind.x, ind.y] for ind in self.individuals], dtype=float)
        states = np.array([ind.state for ind in self.individuals])
        isolated = np.array([ind.is_isolated for ind in self.individuals], dtype=bool)
        infectious = (states == "I") & ~isolated
        susceptible = (states == "S") & ~isolated
        if not infectious.any() or not susceptible.any():
            return 0

        threshold = float(self.transmission_distance_threshold)
        tree = cKDTree(positions)
        pairs = tree.query_pairs(r=threshold, output_type="ndarray")
        if pairs.size == 0:
            return 0
        a = pairs[:, 0]
        b = pairs[:, 1]
        distances = np.linalg.norm(positions[a] - positions[b], axis=1)
        # Distance-dependent per-contact probability
        probability = np.clip(self.beta * self.dt * (1.0 - distances / threshold), 0.0, 0.999999)

        log_escape = np.zeros(n)
        forward = infectious[a] & susceptible[b]
        np.add.at(log_escape, b[forward], np.log1p(-probability[forward]))
        backward = infectious[b] & susceptible[a]
        np.add.at(log_escape, a[backward], np.log1p(-probability[backward]))
        infection_probability = 1.0 - np.exp(log_escape)

        newly_exposed = susceptible & (_RNG.random(n) < infection_probability)
        for index in np.flatnonzero(newly_exposed):
            self.individuals[int(index)].state = "E"
        return int(newly_exposed.sum())

    def _record(self, history: dict, time_value: float) -> None:
        counts = Counter(ind.state for ind in self.individuals)
        history["time"].append(time_value)
        history["S"].append(counts.get("S", 0))
        history["E"].append(counts.get("E", 0))
        history["I"].append(counts.get("I", 0))
        history["R"].append(counts.get("R", 0))
        history["isolated"].append(sum(1 for ind in self.individuals if ind.is_isolated))

    def run_simulation(self, frame_callback: Optional[Callable[[float, "SpatialBrownianModel"], None]] = None) -> dict:
        """Run the spatial simulation.

        frame_callback(time, model) is called after every step (including t=0),
        allowing callers to render animation frames.
        Returns arrays: time, S, E, I, R, isolated (counts per time step).
        """
        history = {"time": [], "S": [], "E": [], "I": [], "R": [], "isolated": []}
        self._record(history, 0.0)
        if frame_callback is not None:
            frame_callback(0.0, self)
        n_steps = int(round(self.days / self.dt))
        diffusion = self.sigma * math.sqrt(self.dt)
        for step in range(1, n_steps + 1):
            self.transmission_step()
            for ind in self.individuals:
                ind.move(diffusion, self.grid_size)
            for ind in self.individuals:
                ind.update_state(
                    self.sigma_rate, self.gamma, self.v1, self.v2,
                    self.isolation_duration, self.dt,
                )
            time_value = step * self.dt
            self._record(history, time_value)
            if frame_callback is not None:
                frame_callback(time_value, self)
        return {key: np.asarray(values, dtype=float) for key, values in history.items()}
