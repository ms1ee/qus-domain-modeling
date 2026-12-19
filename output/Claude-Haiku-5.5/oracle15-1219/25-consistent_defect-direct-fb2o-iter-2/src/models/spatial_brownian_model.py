"""Spatial SEIR-type model with Brownian motion and isolation strategies.

Individuals move on a 2D square domain of side ``grid_size`` grid units with
Brownian motion (reflecting boundaries).

Transmission: a susceptible (not isolated) individual can be infected by each
infectious (and, optionally, exposed) individual that is not isolated and lies
within the transmission distance threshold of ``distance_threshold`` grid
units. The per-pair infection probability decreases with distance:
``beta * (1 - d / distance_threshold)`` for d <= threshold, and 0 otherwise.
Contacts from several sources combine as independent events.

Isolation is governed by the exposed/infectious isolation rates ``v1``/``v2``
and lasts ``isolation_duration`` days. The spatial model advances one day per
step, so ``dt`` must equal 1.
"""

from __future__ import annotations

import math
from collections import Counter
from typing import Any, Dict, List, Optional

import numpy as np

from models.common import (merge_config, require_nonnegative, require_positive,
                           require_rate, validate_time_settings)

DEFAULT_CONFIG: Dict[str, Any] = {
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
    "distance_threshold": 4.0,
    "latent_infectiousness": 0.0,
    "isolation_enabled": True,
    "record_snapshots": True,
    "seed": None,
}

STATES = ("S", "E", "I", "R")

# Module-level random generator; reseeded by set_random_seed().
_rng = np.random.default_rng()


def set_random_seed(seed: Optional[int]) -> None:
    """Reseed the generator used by all spatial individuals."""
    global _rng
    _rng = np.random.default_rng(seed)


def _reflect(value: float, length: float) -> float:
    """Reflect a coordinate back into [0, length] (periodic reflecting walls)."""
    period = 2.0 * length
    v = value % period
    if v > length:
        v = period - v
    return float(v)


def _prob_from_rate(rate: float, dt: float) -> float:
    """Probability of an event with constant rate during time ``dt``."""
    return 1.0 - math.exp(-rate * dt)


class Individual:
    """A single agent with position, epidemiological state and isolation status."""

    def __init__(self, x: float, y: float, state: str) -> None:
        if state not in STATES:
            raise ValueError(f"Individual state must be one of {STATES}, "
                             f"got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma: float, grid_size: float) -> None:
        """One Brownian motion step; isolated individuals stay still."""
        if self.is_isolated:
            return
        dx, dy = _rng.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + dx, grid_size)
        self.y = _reflect(self.y + dy, grid_size)

    def _release(self) -> None:
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate: float, gamma: float, v1: float,
                     v2: float, isolation_duration: float, dt: float) -> None:
        """One time step of disease progression and isolation management.

        E -> I occurs at ``sigma_rate``; I -> R at ``gamma``. Exposed individuals
        are isolated at rate ``v1`` and infectious ones at rate ``v2``. Isolation
        lasts ``isolation_duration`` time units; ``isolation_time`` grows by
        ``dt`` per call while isolated.
        """
        if self.state == "E" and _rng.random() < _prob_from_rate(sigma_rate, dt):
            self.state = "I"
        elif self.state == "I" and _rng.random() < _prob_from_rate(gamma, dt):
            self.state = "R"

        if self.state == "R":
            self._release()
            return

        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release()
            return

        rate = v1 if self.state == "E" else (v2 if self.state == "I" else 0.0)
        if rate > 0 and _rng.random() < _prob_from_rate(rate, dt):
            self.is_isolated = True
            self.isolation_time = 0.0


class SpatialBrownianModel:
    """Agent-based spatial epidemic model driven by Brownian motion."""

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        cfg = merge_config(DEFAULT_CONFIG, config)
        # Every configuration value is available under the same attribute name.
        for key, value in cfg.items():
            setattr(self, key, value)
        self._validate()
        if self.seed is not None:
            set_random_seed(self.seed)
        self.individuals: List[Individual] = []
        self.snapshots: List[Dict[str, Any]] = []
        self.history: Optional[Dict[str, np.ndarray]] = None
        self._initialise_population()

    # ------------------------------------------------------------------ setup
    def _validate(self) -> None:
        """Validate every configuration value and normalise its type."""
        self.grid_size = require_positive("grid_size", self.grid_size)
        n = self.num_individuals
        if int(n) != n or n < 1:
            raise ValueError(f"Parameter 'num_individuals' must be a positive "
                             f"integer, got {n}")
        self.num_individuals = int(n)
        self.sigma = require_nonnegative("sigma", self.sigma)
        self.beta = require_rate("beta", self.beta, upper=1.0)
        self.sigma_rate = require_nonnegative("sigma_rate", self.sigma_rate)
        self.gamma = require_nonnegative("gamma", self.gamma)
        self.v1 = require_nonnegative("v1", self.v1)
        self.v2 = require_nonnegative("v2", self.v2)
        self.isolation_duration = require_nonnegative("isolation_duration",
                                                      self.isolation_duration)
        self.days, dt, _ = validate_time_settings(self.days, self.dt)
        if abs(dt - 1.0) > 1e-9:
            raise ValueError("Time parameter 'dt' must be 1.0 day for the "
                             f"spatial model (one step per day), got {self.dt}")
        self.dt = 1.0
        k = self.initial_infected
        if int(k) != k or k < 0 or k > self.num_individuals:
            raise ValueError("Parameter 'initial_infected' must be an integer "
                             f"between 0 and num_individuals, got {k}")
        self.initial_infected = int(k)
        self.distance_threshold = require_positive("distance_threshold",
                                                   self.distance_threshold)
        self.latent_infectiousness = require_rate(
            "latent_infectiousness", self.latent_infectiousness, upper=1.0)
        self.isolation_enabled = bool(self.isolation_enabled)
        self.record_snapshots = bool(self.record_snapshots)

    def _initialise_population(self) -> None:
        """Place individuals uniformly at random and infect a random subset."""
        n = self.num_individuals
        xs = _rng.uniform(0.0, self.grid_size, n)
        ys = _rng.uniform(0.0, self.grid_size, n)
        infected = set(_rng.choice(n, size=self.initial_infected,
                                   replace=False).tolist())
        self.individuals = [
            Individual(xs[i], ys[i], "I" if i in infected else "S")
            for i in range(n)
        ]

    # --------------------------------------------------------------- dynamics
    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals in grid units."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_probability(self, distance: float) -> float:
        """Per-pair infection probability for a source at ``distance``.

        Equal to ``beta`` at distance 0, decreasing linearly to 0 at the
        distance threshold, and 0 beyond it.
        """
        if distance < 0:
            raise ValueError("distance must be non-negative")
        if distance > self.distance_threshold:
            return 0.0
        return self.beta * (1.0 - distance / self.distance_threshold)

    def transmission_step(self) -> int:
        """Apply one infection step; returns the number of new infections.

        Susceptible, non-isolated individuals are infected by infectious (and,
        if ``latent_infectiousness`` > 0, exposed) non-isolated individuals
        within the distance threshold. Newly infected individuals become "E"
        after the whole step, so infections do not chain within one step.
        """
        susceptibles = [ind for ind in self.individuals
                        if ind.state == "S" and not ind.is_isolated]
        sources, factors = [], []
        for ind in self.individuals:
            if ind.is_isolated:
                continue
            if ind.state == "I":
                sources.append(ind)
                factors.append(1.0)
            elif ind.state == "E" and self.latent_infectiousness > 0:
                sources.append(ind)
                factors.append(self.latent_infectiousness)
        if not susceptibles or not sources:
            return 0

        sus_x = np.array([ind.x for ind in susceptibles])
        sus_y = np.array([ind.y for ind in susceptibles])
        src_x = np.array([ind.x for ind in sources])
        src_y = np.array([ind.y for ind in sources])
        factor = np.array(factors)

        dist = np.hypot(sus_x[:, None] - src_x[None, :],
                        sus_y[:, None] - src_y[None, :])
        threshold = float(self.distance_threshold)
        pair_p = np.where(dist <= threshold,
                          self.beta * factor[None, :]
                          * (1.0 - dist / threshold), 0.0)
        pair_p = np.clip(pair_p, 0.0, 1.0)
        escape = np.prod(1.0 - pair_p, axis=1)
        draws = _rng.random(len(susceptibles))
        infected_mask = draws < (1.0 - escape)

        newly = [ind for ind, hit in zip(susceptibles, infected_mask) if hit]
        for ind in newly:
            ind.state = "E"
        return len(newly)

    def _counts(self) -> Dict[str, int]:
        counter = Counter(ind.state for ind in self.individuals)
        return {state: counter.get(state, 0) for state in STATES}

    def _snapshot(self, day: int) -> None:
        if not self.record_snapshots:
            return
        self.snapshots.append({
            "day": day,
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "state": np.array([ind.state for ind in self.individuals]),
            "isolated": np.array([ind.is_isolated for ind in self.individuals]),
        })

    def run_simulation(self) -> Dict[str, np.ndarray]:
        """Run the agent-based simulation day by day.

        Returns a dict with daily arrays ``time``, ``S``, ``E``, ``I``, ``R`` and
        ``new_infections`` (length days + 1). Snapshots of positions and states
        are stored in ``self.snapshots`` when ``record_snapshots`` is True.
        """
        self._initialise_population()
        self.snapshots = []
        days = self.days
        history = {name: np.zeros(days + 1, dtype=float)
                   for name in ("S", "E", "I", "R", "new_infections")}
        history["time"] = np.arange(days + 1, dtype=float)

        v1 = self.v1 if self.isolation_enabled else 0.0
        v2 = self.v2 if self.isolation_enabled else 0.0

        def record(day: int) -> None:
            counts = self._counts()
            for state in STATES:
                history[state][day] = counts[state]

        record(0)
        self._snapshot(0)
        for day in range(1, days + 1):
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            history["new_infections"][day] = self.transmission_step()
            for ind in self.individuals:
                ind.update_state(self.sigma_rate, self.gamma, v1, v2,
                                 self.isolation_duration, self.dt)
            record(day)
            self._snapshot(day)

        self.history = history
        return history
