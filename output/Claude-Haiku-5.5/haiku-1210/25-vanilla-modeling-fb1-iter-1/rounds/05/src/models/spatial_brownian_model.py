"""Agent-based SEIR model on a 2D grid with Brownian motion and isolation.

Individuals perform Brownian motion on a square grid with reflecting
boundaries. An infectious neighbour within the transmission distance threshold
(4 grid units) transmits to a susceptible individual with probability beta per
step; neighbours beyond the threshold cannot transmit. Isolated individuals
neither move nor transmit or receive infection.
"""

from __future__ import annotations

import math
import time
from collections import Counter

import numpy as np
from scipy.spatial.distance import cdist

from models.common import merge_config
from validation import ParameterValidator

VALID_STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "sigma_rate": 0.1,
    "gamma": 0.1,
    "v1": 0.2,
    "v2": 1.0 / 3.0,
    "isolation_duration": 14,
    "days": 160,
    "dt": 1.0,
    "initial_infected": 10,
    "transmission_distance_threshold": 4.0,
    "snapshot_every": 10,
    "seed": 42,
}


def _reflect(value: float, length: float) -> float:
    """Reflect a coordinate back into [0, length]."""
    period = 2.0 * length
    value = abs(value) % period
    if value > length:
        value = period - value
    return value


class Individual:
    """One agent with a position, an SEIR state and an isolation status."""

    def __init__(self, x: float, y: float, state: str):
        if state not in VALID_STATES:
            raise ValueError(f"invalid health state '{state}'; expected one of {VALID_STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma: float, grid_size: float) -> None:
        """One Brownian motion step; isolated individuals stay put."""
        if self.is_isolated:
            return
        self.x = _reflect(self.x + np.random.normal(0.0, sigma), grid_size)
        self.y = _reflect(self.y + np.random.normal(0.0, sigma), grid_size)

    def update_state(self, sigma_rate: float, gamma: float, v1: float, v2: float,
                     isolation_duration: float, dt: float) -> None:
        """One time step of disease progression and isolation.

        E -> I occurs with probability 1 - exp(-sigma_rate*dt), I -> R with
        1 - exp(-gamma*dt). Exposed individuals enter isolation at rate v1 and
        infectious ones at rate v2. Isolation lasts ``isolation_duration`` days
        and ends early on recovery.
        """
        if self.state == "E" and np.random.random() < 1.0 - math.exp(-sigma_rate * dt):
            self.state = "I"
        elif self.state == "I" and np.random.random() < 1.0 - math.exp(-gamma * dt):
            self.state = "R"

        just_released = False
        if self.is_isolated:
            self.isolation_time += dt
            if self.state == "R" or self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0
                just_released = True

        if not self.is_isolated and not just_released and self.state in ("E", "I"):
            rate = v1 if self.state == "E" else v2
            if rate > 0 and np.random.random() < 1.0 - math.exp(-rate * dt):
                self.is_isolated = True
                self.isolation_time = 0.0


class SpatialBrownianModel:
    """Spatial SEIR simulation driven by Brownian motion of 2,500 individuals."""

    OUTPUT_IMAGE = "spatial_brownian_timeseries.png"

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        for key, value in cfg.items():
            setattr(self, key, value)
        self.output_image = self.OUTPUT_IMAGE
        self.validate()
        if self.seed is not None:
            np.random.seed(int(self.seed))
        self.individuals = self._create_population()
        self.snapshots = []

    def validate(self) -> None:
        """Raise ValueError listing every anomaly in the spatial configuration."""
        v = ParameterValidator("spatial_brownian_rules", "parameter_anomaly")
        v.check_range("grid_size", self.grid_size, 1, 10000)
        v.check_range("num_individuals", self.num_individuals, 1, 1000000)
        v.check_range("sigma", self.sigma, 0.0, 1000.0)
        v.check_range("beta", self.beta, 0.0, 1.0)
        v.check_range("sigma_rate", self.sigma_rate, 0.0, 100.0)
        v.check_range("gamma", self.gamma, 0.0, 100.0)
        v.check_range("v1", self.v1, 0.0, 1.0)
        v.check_range("v2", self.v2, 0.0, 1.0)
        v.check_range("isolation_duration", self.isolation_duration, 0.0, 10000.0)
        v.check_range("initial_infected", self.initial_infected, 0, self.num_individuals)
        v.check_range("transmission_distance_threshold", self.transmission_distance_threshold,
                      1e-9, 1000.0)
        v.check_range("snapshot_every", self.snapshot_every, 1, 1000000)
        v.check_time(self.days, self.dt)
        v.raise_if_invalid("spatial Brownian SEIR")

    def _create_population(self) -> list:
        """Place individuals uniformly; the first random ``initial_infected`` are infectious."""
        n = int(self.num_individuals)
        length = float(self.grid_size)
        xs = np.random.uniform(0.0, length, n)
        ys = np.random.uniform(0.0, length, n)
        infected = set(np.random.choice(n, int(self.initial_infected), replace=False).tolist())
        return [Individual(xs[i], ys[i], "I" if i in infected else "S") for i in range(n)]

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals on the grid."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self) -> int:
        """Infect susceptibles near infectious individuals; return the number of new infections.

        Only susceptible, non-isolated individuals can be infected by infectious,
        non-isolated individuals. An infectious individual within the distance
        threshold transmits to a given susceptible with probability beta; the
        susceptible is infected if at least one such transmission succeeds.
        Only the states S -> E change.
        """
        susceptible = [i for i in self.individuals if i.state == "S" and not i.is_isolated]
        infectious = [i for i in self.individuals if i.state == "I" and not i.is_isolated]
        if not susceptible or not infectious:
            return 0
        s_pos = np.array([[i.x, i.y] for i in susceptible])
        i_pos = np.array([[i.x, i.y] for i in infectious])
        distances = cdist(s_pos, i_pos)
        threshold = float(self.transmission_distance_threshold)
        pair_prob = np.where(distances <= threshold, float(self.beta), 0.0)
        pair_prob = np.clip(pair_prob, 0.0, 1.0 - 1e-12)
        log_survival = np.log1p(-pair_prob).sum(axis=1)
        infection_prob = -np.expm1(log_survival)
        newly_infected = np.random.random(len(susceptible)) < infection_prob
        for individual, flag in zip(susceptible, newly_infected):
            if flag:
                individual.state = "E"
        return int(newly_infected.sum())

    def _update_states(self) -> None:
        for ind in self.individuals:
            ind.update_state(float(self.sigma_rate), float(self.gamma), float(self.v1),
                             float(self.v2), float(self.isolation_duration), float(self.dt))

    def _record(self, step: int, series: dict) -> None:
        counts = Counter(ind.state for ind in self.individuals)
        for state in VALID_STATES:
            series[state].append(counts.get(state, 0))
        series["isolated"].append(sum(1 for ind in self.individuals if ind.is_isolated))
        if step % int(self.snapshot_every) == 0:
            self.snapshots.append({
                "day": step * float(self.dt),
                "x": np.array([ind.x for ind in self.individuals]),
                "y": np.array([ind.y for ind in self.individuals]),
                "states": np.array([ind.state for ind in self.individuals]),
                "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
            })

    def run_simulation(self) -> dict:
        """Run the agent-based simulation.

        Returns a dict with arrays "time", "S", "E", "I", "R", "isolated" (one
        value per step, including step 0), "snapshots" (position frames) and "run_time".
        """
        self.validate()
        start = time.perf_counter()
        self.individuals = self._create_population()
        self.snapshots = []
        steps = int(round(float(self.days) / float(self.dt)))
        series = {"S": [], "E": [], "I": [], "R": [], "isolated": []}
        self._record(0, series)
        step_sigma = float(self.sigma) * math.sqrt(float(self.dt))
        for step in range(1, steps + 1):
            for ind in self.individuals:
                ind.move(step_sigma, float(self.grid_size))
            self.transmission_step()
            self._update_states()
            self._record(step, series)
        result = {"time": np.arange(steps + 1) * float(self.dt)}
        for key, values in series.items():
            result[key] = np.asarray(values, dtype=float)
        result["snapshots"] = self.snapshots
        result["run_time"] = time.perf_counter() - start
        return result
