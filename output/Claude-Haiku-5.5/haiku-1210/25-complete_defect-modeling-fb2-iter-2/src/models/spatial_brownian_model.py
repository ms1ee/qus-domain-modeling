"""Spatial SEIR model with Brownian motion and isolation (PRD 2.4).

Individuals move on a square grid whose edges are joined (periodic boundary,
i.e. a torus). Each day they take an independent Gaussian (Brownian) step.
Distances use the minimum-image convention, and susceptible people are infected
by infectious neighbours with probability beta * exp(-d^2 / (2 sigma^2)).
Exposed people become infectious after a random time, and exposed or infectious
people can be placed in isolation for a fixed number of days.

All random draws use the standard ``random`` module so that the generator can
be seeded through the configuration (``seed``) and controlled in tests.
"""

from __future__ import annotations

import logging
import math
import random
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional

import numpy as np

from models._common import check_int, check_number, merge_config

logger = logging.getLogger(__name__)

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
    "days": 100,
    "dt": 1.0,
    "initial_infected": 10,
    "seed": 2024,
}


@dataclass
class Grid:
    """Square domain in which individuals move (periodic boundaries)."""

    width: float
    height: float


def _probability(rate: float, dt: float) -> float:
    """Probability of an exponential event with the given rate within dt."""
    return 1.0 - math.exp(-rate * dt)


def _wrap(value: float, size: float) -> float:
    """Map a coordinate onto [0, size) with periodic boundaries."""
    return value % size


def _min_image(delta: float, size: float) -> float:
    """Shortest signed difference between two coordinates on a periodic axis."""
    return delta - size * round(delta / size)


class Individual:
    """A person located on the grid with a health state and isolation status."""

    def __init__(self, x: float, y: float, state: str) -> None:
        if state not in VALID_STATES:
            raise ValueError(f"state must be one of {VALID_STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0
        self.ever_isolated = False

    def move(self, sigma: float, grid_size: float, rng=None) -> None:
        """Take one Brownian motion step; isolated individuals stay put.

        Args:
            sigma: standard deviation of the displacement per coordinate.
            grid_size: side length of the square domain (periodic).
            rng: optional random source with a ``gauss`` method; defaults to
                the ``random`` module.
        """
        if sigma < 0:
            raise ValueError(f"sigma must be >= 0, got {sigma}")
        if self.is_isolated:
            return
        generator = rng if rng is not None else random
        self.x = _wrap(self.x + generator.gauss(0.0, sigma), grid_size)
        self.y = _wrap(self.y + generator.gauss(0.0, sigma), grid_size)

    def update_state(
        self,
        sigma_rate: float,
        gamma: float,
        v1: float,
        v2: float,
        isolation_duration: float,
        dt: float,
        rng=None,
    ) -> None:
        """Advance the health state and isolation status by one time step.

        Args:
            sigma_rate: E -> I rate (per day).
            gamma: I -> R recovery rate (per day).
            v1: isolation rate for exposed individuals (per day).
            v2: isolation rate for infectious individuals (per day).
            isolation_duration: days an individual stays isolated.
            dt: length of the time step in days.
            rng: optional random source with a ``random`` method; defaults to
                the ``random`` module.
        """
        generator = rng if rng is not None else random
        if self.state == "E":
            if generator.random() < _probability(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if generator.random() < _probability(gamma, dt):
                self.state = "R"

        if self.is_isolated:
            self.isolation_time += dt
            if self.state == "R" or self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0
        elif not self.ever_isolated and self.state in ("E", "I"):
            rate = v1 if self.state == "E" else v2
            if generator.random() < _probability(rate, dt):
                self.is_isolated = True
                self.ever_isolated = True
                self.isolation_time = 0.0


class SpatialBrownianModel:
    """Agent-based spatial SEIR model with Brownian movement on a torus.

    The Brownian intensity ``sigma`` also sets the spatial scale of the
    transmission kernel.
    """

    def __init__(self, config: Optional[dict] = None) -> None:
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.grid_size = check_number("grid_size", cfg["grid_size"], positive=True)
        self.num_individuals = check_int("num_individuals", cfg["num_individuals"], 1)
        self.sigma = check_number("sigma", cfg["sigma"], non_negative=True)
        self.beta = check_number("beta", cfg["beta"], non_negative=True)
        self.sigma_rate = check_number("sigma_rate", cfg["sigma_rate"], non_negative=True)
        self.gamma = check_number("gamma", cfg["gamma"], non_negative=True)
        self.v1 = check_number("v1", cfg["v1"], non_negative=True)
        self.v2 = check_number("v2", cfg["v2"], non_negative=True)
        self.isolation_duration = check_number(
            "isolation_duration", cfg["isolation_duration"], non_negative=True
        )
        self.days = check_int("days", cfg["days"], 1)
        self.dt = check_number("dt", cfg["dt"], positive=True)
        if config is not None and "initial_infected" in config:
            self.initial_infected = check_int(
                "initial_infected", cfg["initial_infected"], 0
            )
            if self.initial_infected > self.num_individuals:
                raise ValueError(
                    "initial_infected cannot exceed num_individuals "
                    f"({self.initial_infected} > {self.num_individuals})"
                )
        else:
            # Default number of seeds, capped at the population size.
            self.initial_infected = min(
                check_int("initial_infected", cfg["initial_infected"], 0),
                self.num_individuals,
            )
        self.seed = cfg.get("seed")
        if self.seed is not None:
            random.seed(self.seed)
        self.grid = Grid(self.grid_size, self.grid_size)
        self.individuals: List[Individual] = self._create_population()

    def _create_population(self) -> List[Individual]:
        """Place individuals uniformly at random; the first ones are infectious."""
        population = []
        for index in range(self.num_individuals):
            x = random.uniform(0.0, self.grid.width)
            y = random.uniform(0.0, self.grid.height)
            state = "I" if index < self.initial_infected else "S"
            population.append(Individual(x, y, state))
        return population

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Shortest distance between two individuals on the periodic grid."""
        dx = _min_image(ind1.x - ind2.x, self.grid.width)
        dy = _min_image(ind1.y - ind2.y, self.grid.height)
        return math.hypot(dx, dy)

    def _kernel(self, squared_distance: np.ndarray) -> np.ndarray:
        """Gaussian transmission kernel exp(-d^2 / (2 sigma^2)) on squared distances."""
        if self.sigma > 0:
            return np.exp(-squared_distance / (2.0 * self.sigma ** 2))
        return (squared_distance == 0).astype(float)

    def transmission_step(self) -> None:
        """Infect susceptible people near infectious (non-isolated) people.

        Each susceptible person is infected with probability
        1 - prod(1 - beta * K(d_ij)) over all contagious neighbours j, where
        K(d) = exp(-d^2 / (2 sigma^2)) and d uses the periodic distance. Isolated
        people neither infect nor get infected. Newly infected people become
        exposed ("E"). This step does not move anyone or change other states.
        """
        infectious = [
            ind for ind in self.individuals if ind.state == "I" and not ind.is_isolated
        ]
        susceptible = [
            ind for ind in self.individuals if ind.state == "S" and not ind.is_isolated
        ]
        if not infectious or not susceptible:
            return
        sources = np.array([[ind.x, ind.y] for ind in infectious], dtype=float)
        targets = np.array([[ind.x, ind.y] for ind in susceptible], dtype=float)
        diff = targets[:, None, :] - sources[None, :, :]
        size = np.array([self.grid.width, self.grid.height], dtype=float)
        diff = diff - size * np.round(diff / size)
        squared = np.sum(diff * diff, axis=2)
        pair_prob = np.clip(self.beta * self._kernel(squared), 0.0, 1.0)
        infection_prob = 1.0 - np.prod(1.0 - pair_prob, axis=1)
        for ind, prob in zip(susceptible, infection_prob):
            if random.random() < prob:
                ind.state = "E"

    def count_states(self) -> Dict[str, int]:
        """Count individuals in each health state and the isolated population."""
        counts = {state: 0 for state in VALID_STATES}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        counts["isolated"] = isolated
        return counts

    def run_simulation(
        self,
        frame_callback: Optional[Callable[[int, List[Individual]], None]] = None,
    ) -> Dict[str, np.ndarray]:
        """Run the agent-based simulation.

        Args:
            frame_callback: optional function called as callback(day, individuals)
                at day 0 and at the end of every simulated day (used for frames).

        Returns:
            dict with arrays "time", "S", "E", "I", "R", "isolated" (one value per
            day, day 0..days).
        """
        records: Dict[str, List[float]] = {
            key: [] for key in ("time", "S", "E", "I", "R", "isolated")
        }
        self._record(records, 0.0)
        if frame_callback is not None:
            frame_callback(0, self.individuals)

        n_steps = max(1, int(round(self.days / self.dt)))
        step_scale = math.sqrt(self.dt)
        for step in range(1, n_steps + 1):
            for ind in self.individuals:
                ind.move(self.sigma * step_scale, self.grid_size)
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
            elapsed = step * self.dt
            day = round(elapsed)
            if abs(elapsed - day) < 1e-9:
                self._record(records, float(day))
                if frame_callback is not None:
                    frame_callback(int(day), self.individuals)

        result = {"time": np.asarray(records["time"], dtype=float)}
        for key in ("S", "E", "I", "R", "isolated"):
            result[key] = np.asarray(records[key], dtype=int)
        return result

    def _record(self, records: Dict[str, List[float]], time_value: float) -> None:
        """Append the current counts to the time series."""
        counts = self.count_states()
        records["time"].append(time_value)
        for key in ("S", "E", "I", "R", "isolated"):
            records[key].append(counts[key])
