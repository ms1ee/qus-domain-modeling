"""Spatial agent-based SEIR model with Brownian motion and isolation.

Individuals live on a square grid (grid_size x grid_size). Each day they
perform an isotropic Brownian step (reflected at the boundary). Infection
happens with a probability that decreases with the distance to infectious
individuals and vanishes beyond transmission_distance. Exposed and infectious
individuals may be isolated (rates v1 and v2) for isolation_duration days,
during which they neither move nor transmit or receive infection.
"""

import logging
import math
from typing import Dict, List

import numpy as np

from .common import (require_days, require_nonnegative, require_positive,
                     require_time_step)

LOGGER = logging.getLogger("epidemic")
VALID_STATES = ("S", "E", "I", "R")
STATE_CODES = {"S": 0, "E": 1, "I": 2, "R": 3}
_CHUNK = 512  # block size for the vectorised distance computation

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
    "transmission_distance": 4.0,
    "seed": 42,
}


def _reflect(coord: float, upper: float) -> float:
    """Reflect a coordinate back into the interval [0, upper]."""
    period = 2.0 * upper
    value = math.fmod(coord, period)
    if value < 0:
        value += period
    if value > upper:
        value = period - value
    return value


def _event_probability(rate: float, dt: float) -> float:
    """Probability that an event with the given rate occurs within dt."""
    return 1.0 - math.exp(-max(rate, 0.0) * dt)


class Individual:
    """A single agent with position, epidemiological state and isolation status."""

    def __init__(self, x: float, y: float, state: str = "S"):
        if state not in VALID_STATES:
            raise ValueError(f"state must be one of {VALID_STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma: float, grid_size: float) -> None:
        """One Brownian motion step; isolated individuals stay in place."""
        if self.is_isolated:
            return
        step = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + float(step[0]), grid_size)
        self.y = _reflect(self.y + float(step[1]), grid_size)

    def _release(self) -> None:
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate: float, gamma: float, v1: float, v2: float,
                     isolation_duration: float, dt: float) -> None:
        """One time step of disease progression and isolation management.

        sigma_rate: E -> I rate; gamma: I -> R rate; v1: isolation rate of
        exposed individuals; v2: isolation rate of infectious individuals.
        isolation_time grows by dt per call while isolated.
        """
        released_now = False
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release()
                released_now = True

        if self.state == "E":
            if np.random.random() < _event_probability(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if np.random.random() < _event_probability(gamma, dt):
                self.state = "R"
                if self.is_isolated:
                    self._release()
                released_now = True

        if self.state in ("E", "I") and not self.is_isolated and not released_now:
            rate = v1 if self.state == "E" else v2
            if np.random.random() < _event_probability(rate, dt):
                self.is_isolated = True
                self.isolation_time = 0.0


class SpatialBrownianModel:
    """Agent-based spatial epidemic simulation on a 2D grid with Brownian motion."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
        grid = require_positive("grid_size", cfg["grid_size"])
        n_ind = require_positive("num_individuals", cfg["num_individuals"])
        if n_ind != int(n_ind):
            raise ValueError("num_individuals must be an integer")
        n_ind = int(n_ind)
        initial = require_nonnegative("initial_infected", cfg["initial_infected"])
        if initial != int(initial) or initial > n_ind:
            raise ValueError("initial_infected must be an integer not exceeding num_individuals")
        beta = require_nonnegative("beta", cfg["beta"])
        if beta > 1.0:
            raise ValueError("beta must lie in [0, 1] (it is used as a probability scale)")
        validated = {
            "grid_size": grid,
            "num_individuals": n_ind,
            "initial_infected": int(initial),
            "sigma": require_nonnegative("sigma", cfg["sigma"]),
            "beta": beta,
            "sigma_rate": require_nonnegative("sigma_rate", cfg["sigma_rate"]),
            "gamma": require_nonnegative("gamma", cfg["gamma"]),
            "v1": require_nonnegative("v1", cfg["v1"]),
            "v2": require_nonnegative("v2", cfg["v2"]),
            "isolation_duration": require_nonnegative("isolation_duration",
                                                      cfg["isolation_duration"]),
            "transmission_distance": require_positive("transmission_distance",
                                                      cfg["transmission_distance"]),
            "days": require_days(cfg["days"]),
            "dt": require_time_step(cfg["dt"]),
        }
        cfg.update(validated)
        for key, value in cfg.items():
            setattr(self, key, value)
        self.config = cfg
        if cfg.get("seed") is not None:
            np.random.seed(int(cfg["seed"]))
        self.individuals: List[Individual] = self._create_individuals()

    def _create_individuals(self) -> List[Individual]:
        """Place individuals uniformly at random; choose initial infected at random."""
        n = self.num_individuals
        xs = np.random.uniform(0.0, self.grid_size, n)
        ys = np.random.uniform(0.0, self.grid_size, n)
        infected = set(np.random.choice(n, size=self.initial_infected, replace=False).tolist())
        return [Individual(xs[i], ys[i], "I" if i in infected else "S") for i in range(n)]

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals on the grid."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self) -> int:
        """One infection step: infected susceptibles become exposed.

        Each susceptible individual escapes infection from every non-isolated
        infectious individual within transmission_distance with probability
        1 - beta * (1 - d / d_max). Returns the number of new exposures.
        """
        susceptible = [i for i in self.individuals if i.state == "S" and not i.is_isolated]
        infectious = [i for i in self.individuals if i.state == "I" and not i.is_isolated]
        if not susceptible or not infectious or self.beta == 0.0:
            return 0
        s_xy = np.array([[i.x, i.y] for i in susceptible])
        i_xy = np.array([[i.x, i.y] for i in infectious])
        flags = np.zeros(len(susceptible), dtype=bool)
        for start in range(0, len(susceptible), _CHUNK):
            block = s_xy[start:start + _CHUNK]
            diff = block[:, None, :] - i_xy[None, :, :]
            dist = np.sqrt(np.sum(diff ** 2, axis=2))
            weight = np.clip(1.0 - dist / self.transmission_distance, 0.0, None)
            escape = np.prod(1.0 - self.beta * weight, axis=1)
            draws = np.random.random(len(block))
            flags[start:start + len(block)] = draws < (1.0 - escape)
        for individual, flag in zip(susceptible, flags):
            if flag:
                individual.state = "E"
        return int(flags.sum())

    def _snapshot(self, time_value: float):
        """Return (counts, snapshot) for the current population."""
        codes = np.array([STATE_CODES[i.state] for i in self.individuals], dtype=int)
        counts = np.bincount(codes, minlength=4)
        isolated = np.array([i.is_isolated for i in self.individuals], dtype=bool)
        snapshot = {
            "time": float(time_value),
            "x": np.array([i.x for i in self.individuals]),
            "y": np.array([i.y for i in self.individuals]),
            "state": codes,
            "isolated": isolated,
        }
        return counts, snapshot

    def run_simulation(self) -> dict:
        """Run the simulation.

        Returns a dictionary with arrays time, S, E, I, R (counts), isolated
        (number of isolated individuals) and snapshots (list of per-step dicts).
        """
        n_steps = int(round(self.days / self.dt))
        records = {"time": [], "S": [], "E": [], "I": [], "R": [], "isolated": []}
        snapshots: List[Dict] = []

        def record(t_value: float) -> None:
            counts, snap = self._snapshot(t_value)
            records["time"].append(t_value)
            records["S"].append(counts[0])
            records["E"].append(counts[1])
            records["I"].append(counts[2])
            records["R"].append(counts[3])
            records["isolated"].append(int(snap["isolated"].sum()))
            snapshots.append(snap)

        record(0.0)
        for step in range(1, n_steps + 1):
            self.transmission_step()
            for individual in self.individuals:
                individual.move(self.sigma, self.grid_size)
            for individual in self.individuals:
                individual.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                        self.isolation_duration, self.dt)
            record(step * self.dt)

        result = {key: np.asarray(values) for key, values in records.items()}
        result["snapshots"] = snapshots
        return result
