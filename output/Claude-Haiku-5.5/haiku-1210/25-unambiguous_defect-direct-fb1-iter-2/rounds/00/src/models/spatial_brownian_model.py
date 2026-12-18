"""Spatial SEIR model with Brownian motion of individuals on a 2-D grid.

Each individual performs a Gaussian random walk on a square grid of side
``grid_size``, reflected at the boundaries. Infection can occur when a
susceptible individual is within ``transmission_distance`` of an infectious
one; the per-contact probability decreases linearly with distance.
Exposed and infectious individuals may be placed in isolation with daily
probabilities v1 and v2; isolated individuals stay still, do not transmit
and are not infected, until the isolation duration has elapsed.
"""

from __future__ import annotations

import logging
import math
import random
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from .ode_utils import check_float, validate_time_settings

logger = logging.getLogger(__name__)

VALID_STATES: Tuple[str, ...] = ("S", "E", "I", "R")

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
    "transmission_distance": 4.0,
    "isolation_enabled": True,
    "seed": 42,
}

# Module-level random generator; re-seeded by every model initialisation/run.
_RNG = random.Random(DEFAULT_CONFIG["seed"])
_CHUNK = 512


def set_random_seed(seed: int) -> None:
    """Seed the random generator used by the spatial model."""
    _RNG.seed(seed)


def _reflect(coordinate: float, grid_size: float) -> float:
    """Reflect a coordinate back into the interval [0, grid_size]."""
    period = 2.0 * grid_size
    folded = coordinate % period
    if folded > grid_size:
        folded = period - folded
    return folded


class Individual:
    """A single agent with a position, an epidemiological state and isolation status."""

    def __init__(self, x: float, y: float, state: str = "S") -> None:
        if state not in VALID_STATES:
            raise ValueError(f"invalid state {state!r}; expected one of {VALID_STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma: float, grid_size: float) -> None:
        """One Brownian motion step; isolated individuals do not move."""
        if self.is_isolated:
            return
        self.x = _reflect(self.x + _RNG.gauss(0.0, sigma), grid_size)
        self.y = _reflect(self.y + _RNG.gauss(0.0, sigma), grid_size)

    def _isolate(self) -> None:
        self.is_isolated = True
        self.isolation_time = 0.0

    def _release(self) -> None:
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
        """One time step of disease progression and isolation management.

        Args:
            sigma_rate: E -> I rate (per day).
            gamma: I -> R rate (per day).
            v1: daily isolation probability rate for exposed individuals.
            v2: daily isolation probability rate for infectious individuals.
            isolation_duration: days an individual stays isolated.
            dt: time step in days.
        """
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release()

        if self.state == "E":
            if not self.is_isolated and _RNG.random() < v1 * dt:
                self._isolate()
            if _RNG.random() < sigma_rate * dt:
                self.state = "I"
        elif self.state == "I":
            if not self.is_isolated and _RNG.random() < v2 * dt:
                self._isolate()
            if _RNG.random() < gamma * dt:
                self.state = "R"
                self._release()


class SpatialBrownianModel:
    """Spatial stochastic SEIR model driven by Brownian motion of individuals."""

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.grid_size = check_float("grid_size", cfg["grid_size"], minimum=0.0, strict_min=True)
        self.num_individuals = int(
            round(check_float("num_individuals", cfg["num_individuals"], minimum=1.0))
        )
        self.sigma = check_float("sigma", cfg["sigma"], minimum=0.0)
        self.beta = check_float("beta", cfg["beta"], minimum=0.0)
        if self.beta > 1.0:
            raise ValueError("beta is a per-contact probability and must be <= 1")
        self.sigma_rate = check_float("sigma_rate", cfg["sigma_rate"], minimum=0.0)
        self.gamma = check_float("gamma", cfg["gamma"], minimum=0.0)
        self.v1 = check_float("v1", cfg["v1"], minimum=0.0)
        self.v2 = check_float("v2", cfg["v2"], minimum=0.0)
        self.isolation_duration = check_float(
            "isolation_duration", cfg["isolation_duration"], minimum=0.0
        )
        self.days, self.dt = validate_time_settings(cfg["days"], cfg["dt"])
        self.initial_infected = int(
            round(check_float("initial_infected", cfg["initial_infected"], minimum=0.0))
        )
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.transmission_distance = check_float(
            "transmission_distance", cfg["transmission_distance"], minimum=0.0, strict_min=True
        )
        self.isolation_enabled = bool(cfg["isolation_enabled"])
        self.seed = int(cfg["seed"])

        self.individuals: List[Individual] = []
        self.snapshots: List[Dict[str, Any]] = []
        self.history: Dict[str, List[float]] = {}
        self._initialize_population()

    # ------------------------------------------------------------------ setup
    def _initialize_population(self) -> None:
        """Create the population with uniform random positions and seed infections."""
        set_random_seed(self.seed)
        self.individuals = [
            Individual(_RNG.uniform(0.0, self.grid_size), _RNG.uniform(0.0, self.grid_size), "S")
            for _ in range(self.num_individuals)
        ]
        for index in _RNG.sample(range(self.num_individuals), self.initial_infected):
            self.individuals[index].state = "I"
        self.snapshots = []
        self.history = {key: [] for key in ("time", "S", "E", "I", "R", "isolated")}

    def _effective_isolation_rates(self) -> Tuple[float, float]:
        """Isolation probabilities actually applied (zero when isolation is disabled)."""
        if self.isolation_enabled:
            return self.v1, self.v2
        return 0.0, 0.0

    # --------------------------------------------------------------- queries
    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals on the grid."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    # ------------------------------------------------------------- dynamics
    def transmission_step(self) -> int:
        """One infection step: infected susceptibles become exposed.

        Each susceptible (not isolated) is infected with probability
        1 - prod_k(1 - p_k), where p_k = beta * max(0, 1 - d_k / L) over the
        infectious (not isolated) individuals k at distance d_k and
        L = transmission_distance.

        Returns:
            number of new exposures in this step.
        """
        infectious = [ind for ind in self.individuals if ind.state == "I" and not ind.is_isolated]
        susceptible = [ind for ind in self.individuals if ind.state == "S" and not ind.is_isolated]
        if not infectious or not susceptible:
            return 0

        inf_xy = np.array([(ind.x, ind.y) for ind in infectious], dtype=float)
        sus_xy = np.array([(ind.x, ind.y) for ind in susceptible], dtype=float)
        newly_exposed: List[Individual] = []
        for start in range(0, len(susceptible), _CHUNK):
            block = sus_xy[start:start + _CHUNK]
            diff = block[:, None, :] - inf_xy[None, :, :]
            dist = np.sqrt(np.sum(diff * diff, axis=2))
            contact = np.clip(1.0 - dist / self.transmission_distance, 0.0, None)
            prob_each = np.clip(self.beta * contact, 0.0, 0.999999)
            log_escape = np.sum(np.log1p(-prob_each), axis=1)
            prob_infected = 1.0 - np.exp(log_escape)
            for offset, prob in enumerate(prob_infected):
                if _RNG.random() < prob:
                    newly_exposed.append(susceptible[start + offset])
        for ind in newly_exposed:
            ind.state = "E"
        return len(newly_exposed)

    def _record(self, day: float) -> None:
        """Store compartment counts and a snapshot of positions for the given day."""
        counts = {state: 0 for state in VALID_STATES}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        self.history["time"].append(float(day))
        for state in VALID_STATES:
            self.history[state].append(float(counts[state]))
        self.history["isolated"].append(float(isolated))
        self.snapshots.append(
            {
                "time": float(day),
                "x": np.array([ind.x for ind in self.individuals], dtype=float),
                "y": np.array([ind.y for ind in self.individuals], dtype=float),
                "state": np.array([ind.state for ind in self.individuals]),
                "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
            }
        )

    def run_simulation(self) -> Dict[str, Any]:
        """Run the spatial simulation.

        Returns:
            dict with numpy arrays "time", "S", "E", "I", "R", "isolated" (one value per
            day, day 0..days), "N" (population size), "grid_size" and "snapshots"
            (list of per-day position/state snapshots).
        """
        self._initialize_population()
        v1, v2 = self._effective_isolation_rates()
        steps_per_day = max(1, int(round(1.0 / self.dt)))
        total_steps = int(round(self.days / self.dt))
        step_sigma = self.sigma * math.sqrt(self.dt)

        self._record(0.0)
        for step in range(1, total_steps + 1):
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(
                    self.sigma_rate, self.gamma, v1, v2, self.isolation_duration, self.dt
                )
            for ind in self.individuals:
                ind.move(step_sigma, self.grid_size)
            if step % steps_per_day == 0:
                self._record(step / steps_per_day)

        logger.info(
            "Spatial simulation finished: %d individuals, %d days, isolation=%s",
            self.num_individuals,
            self.days,
            self.isolation_enabled,
        )
        return self._build_result()

    def _build_result(self) -> Dict[str, Any]:
        """Convert the recorded history into numpy arrays."""
        return {
            "time": np.array(self.history["time"], dtype=float),
            "S": np.array(self.history["S"], dtype=float),
            "E": np.array(self.history["E"], dtype=float),
            "I": np.array(self.history["I"], dtype=float),
            "R": np.array(self.history["R"], dtype=float),
            "isolated": np.array(self.history["isolated"], dtype=float),
            "N": float(self.num_individuals),
            "grid_size": float(self.grid_size),
            "snapshots": list(self.snapshots),
        }
