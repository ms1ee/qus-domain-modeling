"""Spatial SEIR-type model on a 2-D grid with Brownian motion and isolation.

* Individuals perform Brownian motion (Gaussian steps of intensity sigma) with
  reflecting boundaries on a grid_size x grid_size domain.
* Susceptible individuals become exposed with probability
  1 - prod(1 - beta * (1 - d / threshold)) over infectious neighbours within
  distance d < threshold.
* Exposed and infectious individuals can be isolated (rates v1 and v2); isolated
  individuals neither move nor transmit or receive infection until the
  isolation duration has elapsed.
"""

from __future__ import annotations

import logging
import math
import random
from typing import Any, Dict, List, Optional

import numpy as np
from scipy.spatial import cKDTree

import config as project_config
import validation

logger = logging.getLogger(__name__)

VALID_STATES = ("S", "E", "I", "R")


def _reflect(coordinate: float, grid_size: float) -> float:
    """Reflect a coordinate back into [0, grid_size]."""
    if coordinate < 0.0:
        coordinate = -coordinate
    if coordinate > grid_size:
        coordinate = 2.0 * grid_size - coordinate
    return min(max(coordinate, 0.0), grid_size)


def _probability(rate: float, dt: float) -> float:
    """Probability of an exponential event with the given rate within dt."""
    if rate <= 0 or dt <= 0:
        return 0.0
    return 1.0 - math.exp(-rate * dt)


class Individual:
    """A single agent with position, disease state and isolation status."""

    def __init__(self, x: float, y: float, state: str = "S"):
        if state not in VALID_STATES:
            raise ValueError(f"invalid state {state!r}; expected one of {VALID_STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma: float, grid_size: float) -> None:
        """One Brownian motion step; isolated individuals stay still."""
        if self.is_isolated or sigma <= 0:
            return
        self.x = _reflect(self.x + random.gauss(0.0, sigma), grid_size)
        self.y = _reflect(self.y + random.gauss(0.0, sigma), grid_size)

    def _isolate(self) -> None:
        self.is_isolated = True
        self.isolation_time = 0.0

    def _release(self) -> None:
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate: float, gamma: float, v1: float, v2: float,
                     isolation_duration: float, dt: float) -> None:
        """One time step of disease progression and isolation management.

        sigma_rate: E -> I rate; gamma: I -> R rate; v1: isolation rate of
        exposed individuals; v2: isolation rate of infectious individuals;
        isolation_time grows by dt per call while isolated.
        """
        # 1. Disease progression
        if self.state == "E":
            if random.random() < _probability(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if random.random() < _probability(gamma, dt):
                self.state = "R"
                self._release()

        # 2. Isolation management
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release()
            return
        if self.state == "E" and random.random() < _probability(v1, dt):
            self._isolate()
        elif self.state == "I" and random.random() < _probability(v2, dt):
            self._isolate()


class SpatialBrownianModel:
    """Agent-based spatial epidemic model driven by Brownian motion."""

    def __init__(self, config=None):
        params = project_config.resolve_config("spatial", config)
        validation.validate_spatial_config(params)
        for key, value in params.items():
            setattr(self, key, value)
        self.num_individuals = int(self.num_individuals)
        self.initial_infected = int(self.initial_infected)
        self.days = int(self.days)
        self.dt = float(self.dt)
        self.config = params
        self.steps_per_day = max(1, int(round(1.0 / self.dt)))
        self.time_step = 1.0 / self.steps_per_day
        self.individuals: List[Individual] = []
        self.time = 0
        self.reset()

    # ------------------------------------------------------------------
    # Set-up
    # ------------------------------------------------------------------
    def reset(self) -> None:
        """(Re)create the population; reseeds the RNG when a seed is configured."""
        if self.seed is not None:
            random.seed(self.seed)
        self.individuals = []
        for _ in range(self.num_individuals):
            x = random.uniform(0.0, self.grid_size)
            y = random.uniform(0.0, self.grid_size)
            self.individuals.append(Individual(x, y, "S"))
        for idx in random.sample(range(self.num_individuals), self.initial_infected):
            self.individuals[idx].state = "I"
        self.time = 0

    @staticmethod
    def calculate_distance(ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    # ------------------------------------------------------------------
    # Dynamics
    # ------------------------------------------------------------------
    def transmission_step(self) -> int:
        """One infection step: non-isolated susceptibles near non-isolated infectious become E.

        Returns the number of new exposures.
        """
        susceptible = [i for i in self.individuals if i.state == "S" and not i.is_isolated]
        infectious = [i for i in self.individuals if i.state == "I" and not i.is_isolated]
        if not susceptible or not infectious:
            return 0
        inf_xy = np.array([[i.x, i.y] for i in infectious], dtype=float)
        sus_xy = np.array([[i.x, i.y] for i in susceptible], dtype=float)
        tree = cKDTree(inf_xy)
        neighbours = tree.query_ball_point(sus_xy, r=self.transmission_distance)
        new_exposures = 0
        for k, individual in enumerate(susceptible):
            idx = neighbours[k]
            if not idx:
                continue
            idx = np.asarray(idx, dtype=int)
            d = np.hypot(inf_xy[idx, 0] - sus_xy[k, 0], inf_xy[idx, 1] - sus_xy[k, 1])
            p = np.clip(self.beta * (1.0 - d / self.transmission_distance), 0.0, 1.0)
            infection_prob = 1.0 - float(np.prod(1.0 - p))
            if random.random() < infection_prob:
                individual.state = "E"
                new_exposures += 1
        return new_exposures

    def _movement_and_progression(self) -> None:
        """Brownian motion followed by state progression for one sub-step."""
        sigma_step = self.sigma * math.sqrt(self.time_step)
        for individual in self.individuals:
            individual.move(sigma_step, self.grid_size)
        for individual in self.individuals:
            individual.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                    self.isolation_duration, self.time_step)

    def _counts(self) -> Dict[str, int]:
        counts = {"S": 0, "E": 0, "I": 0, "R": 0, "isolated": 0}
        for individual in self.individuals:
            counts[individual.state] += 1
            if individual.is_isolated:
                counts["isolated"] += 1
        return counts

    def _snapshot(self, day: int) -> Dict[str, Any]:
        return {
            "day": day,
            "x": np.array([i.x for i in self.individuals]),
            "y": np.array([i.y for i in self.individuals]),
            "state": [i.state for i in self.individuals],
            "isolated": np.array([i.is_isolated for i in self.individuals], dtype=bool),
        }

    def run_simulation(self, frame_interval: Optional[int] = None) -> Dict[str, Any]:
        """Run the model from a fresh population.

        Returns "time", "S", "E", "I", "R", "isolated" arrays (length days + 1)
        and "frames": snapshots every ``frame_interval`` days (if given).
        """
        self.reset()
        days = self.days
        history = {k: np.zeros(days + 1, dtype=float) for k in ("S", "E", "I", "R", "isolated")}
        frames: List[Dict[str, Any]] = []

        def record(day: int) -> None:
            counts = self._counts()
            for key in history:
                history[key][day] = counts[key]

        record(0)
        if frame_interval:
            frames.append(self._snapshot(0))
        for day in range(1, days + 1):
            self.transmission_step()
            for _ in range(self.steps_per_day):
                self._movement_and_progression()
            record(day)
            if frame_interval and day % int(frame_interval) == 0:
                frames.append(self._snapshot(day))
        self.time = days

        result: Dict[str, Any] = {"time": np.arange(days + 1)}
        result.update(history)
        result["frames"] = frames
        issues = validation.check_result_consistency(
            {k: history[k] for k in ("S", "E", "I", "R")}, self.num_individuals)
        for issue in issues:
            logger.warning("spatial result consistency: %s", issue)
        return result
