"""Spatial epidemic model: individuals perform Brownian motion on a grid and infect
neighbours within a distance threshold; exposed and infectious people can be isolated."""

from __future__ import annotations

import math
from collections import Counter
from typing import Any

import numpy as np

from .validation import (CATEGORY_INITIAL, CATEGORY_OUT_OF_RANGE,
                         ParameterValidator, is_number)

HEALTH_STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG: dict[str, Any] = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "distance_threshold": 4.0,
    "sigma_rate": 0.1,
    "gamma": 0.1,
    "v1": 1.0 / 5.0,
    "v2": 1.0 / 3.0,
    "isolation_duration": 14,
    "days": 160,
    "dt": 1.0,
    "initial_infected": 10,
    "isolation_enabled": True,
    "seed": 2024,
    "store_frames": False,
}


def _reflect(position: float, size: float) -> float:
    """Fold a coordinate back into [0, size] using reflecting boundaries."""
    period = 2.0 * size
    folded = math.fmod(position, period)
    if folded < 0.0:
        folded += period
    return period - folded if folded > size else folded


def _bernoulli(rate: float, dt: float) -> bool:
    """Return True with probability rate*dt (clipped to [0, 1])."""
    probability = min(1.0, max(0.0, rate * dt))
    return np.random.random() < probability


class Individual:
    """One agent with a position, health state and isolation status."""

    def __init__(self, x: float, y: float, state: str) -> None:
        if state not in HEALTH_STATES:
            raise ValueError(f"Invalid health state '{state}'; expected one of {HEALTH_STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma: float, grid_size: float) -> None:
        """One Brownian motion step (one day) with reflecting walls; isolated people stay put."""
        if self.is_isolated:
            return
        self.x = _reflect(self.x + sigma * np.random.standard_normal(), grid_size)
        self.y = _reflect(self.y + sigma * np.random.standard_normal(), grid_size)

    def _start_isolation(self) -> None:
        self.is_isolated = True
        self.isolation_time = 0.0

    def update_state(self, sigma_rate: float, gamma: float, v1: float, v2: float,
                     isolation_duration: float, dt: float) -> None:
        """One time step of disease progression and isolation.

        sigma_rate: E -> I rate; gamma: I -> R rate; v1: isolation rate of exposed people;
        v2: isolation rate of infectious people; isolation ends after isolation_duration days.
        """
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0
        if self.state == "E":
            if not self.is_isolated and _bernoulli(v1, dt):
                self._start_isolation()
            if _bernoulli(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if not self.is_isolated and _bernoulli(v2, dt):
                self._start_isolation()
            if _bernoulli(gamma, dt):
                self.state = "R"
                self.is_isolated = False
                self.isolation_time = 0.0


def _validate_spatial(cfg: dict, validator: ParameterValidator) -> None:
    """Spatial-specific range checks (added to the generic validator results)."""
    grid = cfg["grid_size"]
    if is_number(grid) and grid <= 0:
        validator.add_error(CATEGORY_OUT_OF_RANGE, f"grid_size must be positive (got {grid})")
    threshold = cfg["distance_threshold"]
    if is_number(threshold) and threshold <= 0:
        validator.add_error(CATEGORY_OUT_OF_RANGE,
                            "distance_threshold must be > 0 (it divides distances in the kernel)")
    beta = cfg["beta"]
    if is_number(beta) and not 0 <= beta < 1:
        validator.add_error(CATEGORY_OUT_OF_RANGE,
                            f"beta must be in [0, 1) so transmission probabilities are valid (got {beta})")
    for key in ("v1", "v2", "gamma", "sigma_rate"):
        value = cfg[key]
        if is_number(value) and value > 1:
            validator.add_error(CATEGORY_OUT_OF_RANGE,
                                f"per-day probability '{key}' must be <= 1 (got {value})")
    initial = cfg["initial_infected"]
    population = cfg["num_individuals"]
    if is_number(initial) and is_number(population) and not 0 <= initial <= population:
        validator.add_error(CATEGORY_INITIAL,
                            "initial_infected must be between 0 and num_individuals")


class SpatialBrownianModel:
    """Agent-based SEIR model on a 2D grid with Brownian movement."""

    def __init__(self, config=None):
        user = dict(config or {})
        cfg = {**DEFAULT_CONFIG, **user}
        validator = ParameterValidator()
        validator.validate(cfg, divisor_keys=())
        _validate_spatial(cfg, validator)
        validator.raise_if_invalid()
        for key, value in cfg.items():
            setattr(self, key, value)
        self.grid_size = int(cfg["grid_size"])
        self.num_individuals = int(cfg["num_individuals"])
        self.initial_infected = int(cfg["initial_infected"])
        self.days = int(cfg["days"])
        self.seed = int(cfg["seed"])
        self.distance_threshold = float(cfg["distance_threshold"])
        self.config = cfg
        np.random.seed(self.seed)
        self.individuals: list[Individual] = self._initialize_individuals()

    def _initialize_individuals(self) -> list[Individual]:
        n = self.num_individuals
        xs = np.random.uniform(0.0, self.grid_size, n)
        ys = np.random.uniform(0.0, self.grid_size, n)
        infected = set(np.random.choice(n, self.initial_infected, replace=False).tolist())
        return [Individual(xs[i], ys[i], "I" if i in infected else "S") for i in range(n)]

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals in grid units."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self) -> int:
        """One infection step: susceptibles near non-isolated infectious people may become E.

        Infection probability per source: beta*(1 - d/threshold) for d < threshold, combined
        over all sources as 1 - prod(1 - p). Returns the number of new exposures.
        """
        sources = [ind for ind in self.individuals if ind.state == "I" and not ind.is_isolated]
        targets = [ind for ind in self.individuals if ind.state == "S"]
        if not sources or not targets:
            return 0
        src = np.array([[ind.x, ind.y] for ind in sources], dtype=float)
        tgt = np.array([[ind.x, ind.y] for ind in targets], dtype=float)
        diff = tgt[None, :, :] - src[:, None, :]
        dist = np.hypot(diff[..., 0], diff[..., 1])
        prob = np.where(dist < self.distance_threshold,
                        self.beta * (1.0 - dist / self.distance_threshold), 0.0)
        log_escape = np.log1p(-prob).sum(axis=0)
        p_infect = -np.expm1(log_escape)
        hits = np.random.random(len(targets)) < p_infect
        for ind, hit in zip(targets, hits):
            if hit:
                ind.state = "E"
        return int(hits.sum())

    def snapshot(self) -> dict:
        """Positions, states and isolation flags of all individuals."""
        return {
            "x": np.array([ind.x for ind in self.individuals], dtype=float),
            "y": np.array([ind.y for ind in self.individuals], dtype=float),
            "state": np.array([ind.state for ind in self.individuals]),
            "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
        }

    def _record(self, history: dict, day: int) -> None:
        counts = Counter(ind.state for ind in self.individuals)
        for state in HEALTH_STATES:
            history[state][day] = counts.get(state, 0)
        history["isolated"][day] = sum(ind.is_isolated for ind in self.individuals)

    def run_simulation(self, store_frames: bool | None = None) -> dict:
        """Simulate ``days`` days. Returns arrays S, E, I, R, isolated, time and list "frames"."""
        save_frames = bool(self.store_frames) if store_frames is None else bool(store_frames)
        v1_eff = self.v1 if self.isolation_enabled else 0.0
        v2_eff = self.v2 if self.isolation_enabled else 0.0
        history = {key: np.zeros(self.days + 1) for key in HEALTH_STATES + ("isolated",)}
        frames: list[dict] = []
        self._record(history, 0)
        if save_frames:
            frames.append(self.snapshot())
        for day in range(1, self.days + 1):
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(self.sigma_rate, self.gamma, v1_eff, v2_eff,
                                 self.isolation_duration, self.dt)
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            self._record(history, day)
            if save_frames:
                frames.append(self.snapshot())
        history["time"] = np.arange(self.days + 1, dtype=float)
        history["frames"] = frames
        return history
