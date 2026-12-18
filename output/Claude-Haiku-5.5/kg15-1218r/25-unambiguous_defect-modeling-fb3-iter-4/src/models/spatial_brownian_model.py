"""Spatial SEIR agent model with Brownian motion and isolation strategies.

Individuals live on a square grid, move by independent Brownian steps and
transmit infection to susceptible individuals within a transmission distance.
Exposed and infectious individuals can be isolated (no movement, no
transmission), and isolation ends after a fixed duration.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from typing import Optional

import numpy as np

from models.base import InfectiousDiseaseModel, merge_config
from validation import (
    require_nonnegative,
    require_nonnegative_int,
    require_positive,
    require_positive_int,
    steps_per_day,
)

logger = logging.getLogger(__name__)

HEALTH_STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,                  # Brownian step standard deviation (grid units per day)
    "beta": 0.04,                  # transmission rate per contact per day
    "transmission_distance": 4.0,  # relevant transmission distance (grid units)
    "sigma_rate": 0.2,             # E -> I rate (incubation about 5 days)
    "gamma": 0.1,                  # I -> R recovery rate
    "v1": 0.2,                     # exposed isolation rate (1/5 per day)
    "v2": 1.0 / 3.0,               # infectious isolation rate (1/3 per day)
    "isolation_duration": 14,      # days
    "isolation_enabled": True,
    "days": 100,
    "dt": 1.0,
    "initial_infected": 10,
    "latent_infectiousness": 0.0,  # relative infectiousness of exposed individuals
    "frame_interval": 5,           # days between saved animation frames
    "seed": 42,                    # None disables seeding
}


def _reflect(value: float, upper: float) -> float:
    """Reflect a coordinate back into [0, upper] at the domain boundary."""
    if value < 0.0:
        value = -value
    if value > upper:
        value = 2.0 * upper - value
    return float(min(max(value, 0.0), upper))


def _event_happens(rate: float, dt: float) -> bool:
    """Bernoulli draw for a Poisson event of the given rate over dt."""
    if rate <= 0.0:
        return False
    probability = -math.expm1(-rate * dt)
    return bool(np.random.random() < probability)


class Individual:
    """One agent with a 2D position, health state and isolation status."""

    def __init__(self, x: float, y: float, state: str) -> None:
        if state not in HEALTH_STATES:
            raise ValueError(f"state must be one of {HEALTH_STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma: float, grid_size: float) -> None:
        """One Brownian motion step; isolated individuals stay in place."""
        if self.is_isolated or sigma <= 0.0:
            return
        self.x = _reflect(self.x + np.random.normal(0.0, sigma), grid_size)
        self.y = _reflect(self.y + np.random.normal(0.0, sigma), grid_size)

    def _start_isolation(self) -> None:
        self.is_isolated = True
        self.isolation_time = 0.0

    def update_state(self, sigma_rate: float, gamma: float, v1: float, v2: float,
                     isolation_duration: float, dt: float) -> None:
        """One time step of disease progression and isolation management.

        * isolated individuals accumulate ``isolation_time`` by ``dt`` and are
          released once it reaches ``isolation_duration``;
        * E -> I with rate ``sigma_rate``; exposed individuals are isolated with rate v1;
        * I -> R with rate ``gamma``; infectious individuals are isolated with rate v2.
        """
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.is_isolated = False

        if self.state == "E":
            if _event_happens(sigma_rate, dt):
                self.state = "I"
            elif not self.is_isolated and _event_happens(v1, dt):
                self._start_isolation()
        elif self.state == "I":
            if _event_happens(gamma, dt):
                self.state = "R"
                self.is_isolated = False
            elif not self.is_isolated and _event_happens(v2, dt):
                self._start_isolation()


@dataclass
class Grid:
    """Rectangular domain of ``width`` x ``height`` cells of size ``cell_size``."""

    width: int
    height: int
    cell_size: float = 1.0

    def __post_init__(self) -> None:
        self.width = require_positive_int(self.width, "width")
        self.height = require_positive_int(self.height, "height")
        self.cell_size = require_positive(self.cell_size, "cell_size")

    def random_position(self) -> tuple:
        """Uniformly random position inside the grid."""
        return (float(np.random.uniform(0.0, self.width * self.cell_size)),
                float(np.random.uniform(0.0, self.height * self.cell_size)))

    def contains(self, x: float, y: float) -> bool:
        """True if the point lies inside the grid."""
        return (0.0 <= x <= self.width * self.cell_size
                and 0.0 <= y <= self.height * self.cell_size)


@dataclass(frozen=True)
class IsolationStrategy:
    """A named isolation policy."""

    name: str
    exposed_isolation_rate: float
    infectious_isolation_rate: float
    isolation_duration_days: int

    def __post_init__(self) -> None:
        require_nonnegative(self.exposed_isolation_rate, "exposed_isolation_rate")
        require_nonnegative(self.infectious_isolation_rate, "infectious_isolation_rate")
        require_positive_int(self.isolation_duration_days, "isolation_duration_days")

    def apply_to(self, config: dict) -> dict:
        """Return a copy of a spatial configuration using this strategy."""
        updated = dict(config)
        updated["v1"] = self.exposed_isolation_rate
        updated["v2"] = self.infectious_isolation_rate
        updated["isolation_duration"] = self.isolation_duration_days
        updated["isolation_enabled"] = (self.exposed_isolation_rate > 0
                                        or self.infectious_isolation_rate > 0)
        return updated


DEFAULT_STRATEGIES = (
    IsolationStrategy("no_isolation", 0.0, 0.0, 14),
    IsolationStrategy("weak_isolation", 0.05, 0.1, 14),
    IsolationStrategy("standard_isolation", 1.0 / 5.0, 1.0 / 3.0, 14),
    IsolationStrategy("strict_isolation", 0.5, 0.5, 14),
)


class SpatialBrownianModel(InfectiousDiseaseModel):
    """Agent-based spatial SEIR model with Brownian movement."""

    def __init__(self, config: Optional[dict] = None) -> None:
        cfg = merge_config(DEFAULT_CONFIG, config)
        days = require_positive_int(cfg["days"], "days")
        super().__init__("SpatialBrownianSEIR", days)

        self.grid_size = require_positive_int(cfg["grid_size"], "grid_size")
        self.num_individuals = require_positive_int(cfg["num_individuals"], "num_individuals")
        self.initial_infected = require_nonnegative_int(cfg["initial_infected"], "initial_infected")
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.sigma = require_nonnegative(cfg["sigma"], "sigma")
        self.beta = require_nonnegative(cfg["beta"], "beta")
        self.transmission_distance = require_positive(
            cfg["transmission_distance"], "transmission_distance")
        self.sigma_rate = require_nonnegative(cfg["sigma_rate"], "sigma_rate")
        self.gamma = require_nonnegative(cfg["gamma"], "gamma")
        self.v1 = require_nonnegative(cfg["v1"], "v1")
        self.v2 = require_nonnegative(cfg["v2"], "v2")
        self.isolation_duration = require_positive(cfg["isolation_duration"], "isolation_duration")
        self.isolation_enabled = bool(cfg["isolation_enabled"])
        self.latent_infectiousness = require_nonnegative(
            cfg["latent_infectiousness"], "latent_infectiousness")
        self.frame_interval = require_positive_int(cfg["frame_interval"], "frame_interval")
        self.dt = require_positive(cfg["dt"], "dt")
        self.steps_per_day = steps_per_day(cfg["dt"])
        self.step_dt = 1.0 / self.steps_per_day

        self.grid = Grid(self.grid_size, self.grid_size, 1.0)
        if cfg.get("seed") is not None:
            np.random.seed(int(cfg["seed"]))
        self.individuals = self._initialise_population()

    # ------------------------------------------------------------------ setup
    def _initialise_population(self) -> list:
        """Place individuals uniformly at random; the first ones are infected."""
        individuals = []
        states = ["I"] * self.initial_infected + ["S"] * (
            self.num_individuals - self.initial_infected)
        order = np.random.permutation(self.num_individuals)
        for index in range(self.num_individuals):
            x, y = self.grid.random_position()
            individuals.append(Individual(x, y, states[order[index]]))
        return individuals

    def _effective_isolation_rates(self) -> tuple:
        """Isolation rates in force (zero when isolation is disabled)."""
        if not self.isolation_enabled:
            return 0.0, 0.0
        return self.v1, self.v2

    # ---------------------------------------------------------------- dynamics
    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self) -> int:
        """One infection step.

        Each susceptible individual is infected with probability
        1 - prod_j(1 - beta*dt*K(d_j)*w_j), where the product runs over
        non-isolated infectious (weight 1) and exposed (weight
        ``latent_infectiousness``) individuals, K(d) = max(0, 1 - d/L) is the
        distance kernel and L the transmission distance. Newly infected
        susceptibles become "E". Returns the number of new infections.
        """
        susceptible = [ind for ind in self.individuals if ind.state == "S"]
        sources, weights = [], []
        for ind in self.individuals:
            if ind.is_isolated:
                continue
            if ind.state == "I":
                weight = 1.0
            elif ind.state == "E":
                weight = self.latent_infectiousness
            else:
                continue
            if weight > 0.0:
                sources.append(ind)
                weights.append(weight)
        if not susceptible or not sources:
            return 0

        tx = np.array([ind.x for ind in susceptible])
        ty = np.array([ind.y for ind in susceptible])
        sx = np.array([ind.x for ind in sources])
        sy = np.array([ind.y for ind in sources])
        distance = np.hypot(tx[:, None] - sx[None, :], ty[:, None] - sy[None, :])
        kernel = np.clip(1.0 - distance / self.transmission_distance, 0.0, None)
        hazard = self.beta * self.step_dt * kernel * np.asarray(weights)[None, :]
        hazard = np.clip(hazard, 0.0, 1.0 - 1e-12)
        escape = np.log1p(-hazard).sum(axis=1)
        infection_probability = -np.expm1(escape)
        infected = np.random.random(len(susceptible)) < infection_probability
        for ind, flag in zip(susceptible, infected):
            if flag:
                ind.state = "E"
        return int(infected.sum())

    def _move_all(self, sigma_step: float) -> None:
        for ind in self.individuals:
            ind.move(sigma_step, self.grid_size)

    def _update_all(self, v1: float, v2: float) -> None:
        for ind in self.individuals:
            ind.update_state(self.sigma_rate, self.gamma, v1, v2,
                             self.isolation_duration, self.step_dt)

    def count_states(self) -> dict:
        """Counts of S, E, I, R and isolated individuals."""
        counts = {state: 0 for state in HEALTH_STATES}
        counts["isolated"] = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                counts["isolated"] += 1
        return counts

    def _frame(self, day: int) -> dict:
        """Snapshot of positions and states for animation."""
        return {
            "day": int(day),
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "state": np.array([ind.state for ind in self.individuals]),
            "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
        }

    # -------------------------------------------------------------- simulation
    def run_simulation(self) -> dict:
        """Run the agent-based simulation.

        Returns
        -------
        dict with numpy arrays of length days+1: "time", "S", "E", "I", "R",
        "isolated", "new_infections" (new infections on each day, day 0 is 0),
        and "frames" (list of snapshot dicts every ``frame_interval`` days).
        """
        days = self.duration_days
        per_day = self.steps_per_day
        sigma_step = self.sigma * math.sqrt(self.step_dt)
        v1, v2 = self._effective_isolation_rates()

        history = {key: np.zeros(days + 1)
                   for key in ("S", "E", "I", "R", "isolated", "new_infections")}
        frames = []

        def record(day: int, new_infections: int) -> None:
            counts = self.count_states()
            for key in ("S", "E", "I", "R"):
                history[key][day] = counts[key]
            history["isolated"][day] = counts["isolated"]
            history["new_infections"][day] = new_infections

        record(0, 0)
        frames.append(self._frame(0))
        for day in range(1, days + 1):
            new_infections = 0
            for _ in range(per_day):
                new_infections += self.transmission_step()
                self._update_all(v1, v2)
                self._move_all(sigma_step)
            record(day, new_infections)
            if day % self.frame_interval == 0 or day == days:
                frames.append(self._frame(day))

        history["time"] = np.arange(days + 1, dtype=float)
        history["frames"] = frames
        logger.debug("Spatial run finished: final R=%d", history["R"][-1])
        return history
