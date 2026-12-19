"""Spatial SEIR model with Brownian motion and isolation strategies.

Individuals live on a square grid of side ``grid_size`` and perform independent
two-dimensional Brownian motion with reflecting boundaries (NumPy normal draws).
Transmission between a susceptible and an infectious individual is distance
based: an infectious individual at Euclidean distance d from a susceptible
transmits with probability

    p(d) = beta * max(0, 1 - d / R)

where R is ``transmission_radius``; by default R equals the Brownian intensity
sigma, so that the transmission scale matches the movement scale. Bernoulli
decisions (transmission, disease progression and isolation entry) use Python's
``random`` module. Isolated individuals neither transmit nor move.

All per-day rates are converted to daily probabilities with
``1 - exp(-rate * dt)``, so progression and isolation follow the same rule.
"""

from __future__ import annotations

import math
import random
from collections import Counter
from typing import Any, Dict, List, Optional

import numpy as np

from models.base_model import EpidemicModel

VALID_STATES = ("S", "E", "I", "R")


def reflect_coordinate(value: float, length: float) -> float:
    """Map a coordinate back into [0, length] using reflecting boundaries."""
    period = 2.0 * length
    wrapped = math.fmod(value, period)
    if wrapped < 0.0:
        wrapped += period
    if wrapped > length:
        wrapped = period - wrapped
    return wrapped


def rate_to_probability(rate: float, dt: float) -> float:
    """Convert a per-day rate into the probability of an event within dt days."""
    if rate <= 0.0:
        return 0.0
    return 1.0 - math.exp(-rate * dt)


class Individual:
    """A single person with a position, an epidemiological state and isolation status."""

    def __init__(self, x: float, y: float, state: str = "S") -> None:
        if state not in VALID_STATES:
            raise ValueError(f"invalid individual state {state!r}; expected one of {VALID_STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma: float, grid_size: float) -> None:
        """Perform one Brownian motion step (one day) unless isolated."""
        if sigma < 0.0:
            raise ValueError("Brownian motion intensity sigma must be non-negative")
        if grid_size <= 0.0:
            raise ValueError("grid_size must be positive")
        if self.is_isolated:
            return
        step_x, step_y = np.random.normal(0.0, sigma, size=2)
        self.x = reflect_coordinate(self.x + float(step_x), grid_size)
        self.y = reflect_coordinate(self.y + float(step_y), grid_size)

    def isolate(self) -> None:
        """Place the individual into isolation (isolation clock starts at zero)."""
        self.is_isolated = True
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
        """One time step of state progression and isolation management.

        Order within a step:
          1. disease progression (E -> I with rate sigma_rate, I -> R with rate gamma);
          2. if the individual was already isolated at the start of the step, the
             isolation clock grows by dt and the individual is released when the
             isolation has lasted ``isolation_duration`` days or the person recovered;
          3. otherwise, exposed individuals are isolated with probability
             1 - exp(-v1*dt) and infectious individuals with 1 - exp(-v2*dt).

        Args:
            sigma_rate: E -> I rate (per day).
            gamma: I -> R rate (per day).
            v1: Isolation rate of exposed individuals (per day).
            v2: Isolation rate of infectious individuals (per day).
            isolation_duration: Days an individual stays isolated.
            dt: Time step length in days.
        """
        if dt <= 0.0:
            raise ValueError("dt must be positive")

        was_isolated = self.is_isolated

        # 1. Disease progression.
        if self.state == "E" and random.random() < rate_to_probability(sigma_rate, dt):
            self.state = "I"
        elif self.state == "I" and random.random() < rate_to_probability(gamma, dt):
            self.state = "R"

        # 2. Isolation clock for individuals already isolated.
        if was_isolated:
            self.isolation_time += dt
            if self.state == "R" or self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0
            return

        # 3. Isolation entry.
        if self.state == "E" and v1 > 0.0 and random.random() < rate_to_probability(v1, dt):
            self.isolate()
        elif self.state == "I" and v2 > 0.0 and random.random() < rate_to_probability(v2, dt):
            self.isolate()


class SpatialBrownianModel(EpidemicModel):
    """Agent-based spatial SEIR model driven by Brownian motion."""

    DEFAULTS: Dict[str, Any] = {
        "grid_size": 50,
        "num_individuals": 2500,
        "sigma": 2.0,
        "beta": 0.04,
        "sigma_rate": 0.2,
        "gamma": 0.1,
        "v1": 0.2,
        "v2": 1.0 / 3.0,
        "isolation_duration": 14,
        "days": 100,
        "dt": 1.0,
        "initial_infected": 10,
        "transmission_radius": None,
        "seed": 42,
    }

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        cfg = dict(self.DEFAULTS)
        cfg.update(config or {})
        self.grid_size = self.to_float("grid_size", cfg["grid_size"])
        self.num_individuals = self.to_int("num_individuals", cfg["num_individuals"])
        super().__init__("SpatialBrownianSEIR", self.num_individuals, cfg["days"], cfg["dt"])
        self.days = self.simulation_days
        self.sigma = self.check_rate("sigma", cfg["sigma"], allow_zero=True)
        self.beta = self.check_rate("beta", cfg["beta"], allow_zero=True)
        self.sigma_rate = self.check_rate("sigma_rate", cfg["sigma_rate"], allow_zero=True)
        self.gamma = self.check_rate("gamma", cfg["gamma"], allow_zero=True)
        self.v1 = self.check_rate("v1", cfg["v1"], allow_zero=True)
        self.v2 = self.check_rate("v2", cfg["v2"], allow_zero=True)
        self.isolation_duration = self.check_rate("isolation_duration", cfg["isolation_duration"])
        self.initial_infected = self.to_int("initial_infected", cfg["initial_infected"])
        radius_cfg = cfg.get("transmission_radius")
        if radius_cfg is None:
            radius_cfg = self.sigma if self.sigma > 0.0 else 1.0
        self.transmission_radius = self.check_rate("transmission_radius", radius_cfg)
        self.seed = None if cfg.get("seed") is None else self.to_int("seed", cfg["seed"])

        if self.grid_size <= 0.0:
            raise ValueError("grid_size must be positive")
        if self.num_individuals <= 0:
            raise ValueError("num_individuals must be positive")
        if not 0 <= self.initial_infected <= self.num_individuals:
            raise ValueError("initial_infected must lie between 0 and num_individuals")

        self.individuals: List[Individual] = self._initialise_population()
        self.snapshots: List[Dict[str, Any]] = []

    # ------------------------------------------------------------------
    def _initialise_population(self) -> List[Individual]:
        """Place individuals uniformly at random; the first ones are infected."""
        if self.seed is not None:
            np.random.seed(self.seed)
            random.seed(self.seed)
        positions = np.random.uniform(0.0, self.grid_size, size=(self.num_individuals, 2))
        return [
            Individual(px, py, "I" if k < self.initial_infected else "S")
            for k, (px, py) in enumerate(positions)
        ]

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_probability(self, distance: float) -> float:
        """Probability that an infectious individual at ``distance`` infects a susceptible.

        p(d) = beta * max(0, 1 - d / R), capped below 1 to keep the log-form stable.
        """
        factor = max(0.0, 1.0 - float(distance) / self.transmission_radius)
        return min(1.0 - 1e-12, self.beta * factor)

    def transmission_step(self) -> int:
        """Infect susceptibles according to distance-dependent probabilities.

        Only non-isolated susceptibles can be infected and only non-isolated
        infectious individuals transmit. Newly infected individuals become "E".
        Positions and other states are unchanged.

        Returns:
            Number of newly exposed individuals.
        """
        susceptible = [i for i in self.individuals if i.state == "S" and not i.is_isolated]
        infectious = [i for i in self.individuals if i.state == "I" and not i.is_isolated]
        if not susceptible or not infectious:
            return 0

        sx = np.array([i.x for i in susceptible])
        sy = np.array([i.y for i in susceptible])
        ix = np.array([i.x for i in infectious])
        iy = np.array([i.y for i in infectious])
        distance = np.sqrt((sx[:, None] - ix[None, :]) ** 2 + (sy[:, None] - iy[None, :]) ** 2)
        factor = np.clip(1.0 - distance / self.transmission_radius, 0.0, None)
        probability = np.clip(self.beta * factor, 0.0, 1.0 - 1e-12)
        escape = np.exp(np.sum(np.log1p(-probability), axis=1))
        infection_probability = 1.0 - escape

        newly_exposed = 0
        for individual, prob in zip(susceptible, infection_probability):
            if random.random() < prob:
                individual.state = "E"
                newly_exposed += 1
        return newly_exposed

    def _record(self, day: int, history: Dict[str, List[Any]]) -> None:
        """Store population counts and a snapshot of positions for a given day."""
        states = [ind.state for ind in self.individuals]
        counts = Counter(states)
        history["S"].append(counts.get("S", 0))
        history["E"].append(counts.get("E", 0))
        history["I"].append(counts.get("I", 0))
        history["R"].append(counts.get("R", 0))
        history["isolated"].append(sum(1 for ind in self.individuals if ind.is_isolated))
        self.snapshots.append(
            {
                "day": day,
                "x": np.array([ind.x for ind in self.individuals]),
                "y": np.array([ind.y for ind in self.individuals]),
                "state": np.array(states),
                "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
            }
        )

    def run_simulation(self) -> Dict[str, np.ndarray]:
        """Run the agent-based simulation for ``days`` days.

        Each day: transmission, then Brownian movement and state update for every
        individual. Snapshots of every day are stored in ``self.snapshots``.

        Returns:
            Dictionary with arrays ``time``, ``S``, ``E``, ``I``, ``R`` and
            ``isolated`` (one value per day, day 0 included).
        """
        history: Dict[str, List[Any]] = {k: [] for k in ("S", "E", "I", "R", "isolated")}
        self.snapshots = []
        self._record(0, history)
        for day in range(1, self.days + 1):
            self.transmission_step()
            for individual in self.individuals:
                individual.move(self.sigma, self.grid_size)
                individual.update_state(
                    self.sigma_rate,
                    self.gamma,
                    self.v1,
                    self.v2,
                    self.isolation_duration,
                    self.time_step,
                )
            self._record(day, history)
        result: Dict[str, np.ndarray] = {"time": np.arange(self.days + 1, dtype=float)}
        for key, values in history.items():
            result[key] = np.array(values, dtype=float)
        return result
