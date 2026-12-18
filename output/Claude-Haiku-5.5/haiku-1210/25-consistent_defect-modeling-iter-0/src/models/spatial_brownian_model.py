"""Spatial SEIR model with Brownian motion, grid-cell transmission and isolation."""

from __future__ import annotations

import math
import numbers
import time
from collections import defaultdict

import numpy as np

from config import SPATIAL_PARAMS
from models.common import merge_config, steps_per_day
from validation import ParameterValidator, ValidationError, raise_on_errors

VALID_STATES = ("S", "E", "I", "R")


def _reflect(position: float, grid_size: float) -> float:
    """Reflect a coordinate back into [0, grid_size] at the domain boundaries."""
    period = 2.0 * grid_size
    p = position % period
    if p > grid_size:
        p = period - p
    return p


def _prob(rate: float, dt: float) -> float:
    """Probability of an exponential event with the given rate within dt."""
    return 1.0 - math.exp(-rate * dt)


def _is_real(value) -> bool:
    return (
        isinstance(value, numbers.Real)
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


class Individual:
    """One person moving on the 2D grid."""

    def __init__(self, x: float, y: float, state: str = "S") -> None:
        if state not in VALID_STATES:
            raise ValueError(f"invalid infection state {state!r}; expected one of {VALID_STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma: float, grid_size: float) -> None:
        """One Brownian motion step; isolated individuals stay still."""
        if self.is_isolated:
            return
        dx, dy = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + float(dx), grid_size)
        self.y = _reflect(self.y + float(dy), grid_size)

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

        sigma_rate: E -> I rate; gamma: I -> R rate; v1/v2: isolation rates for
        exposed/infectious individuals; isolation lasts isolation_duration days.
        """
        if self.state == "E":
            if np.random.random() < _prob(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if np.random.random() < _prob(gamma, dt):
                self.state = "R"

        if self.state == "R":
            self.is_isolated = False
            self.isolation_time = 0.0
            return

        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0
        elif self.state in ("E", "I"):
            rate = v1 if self.state == "E" else v2
            if rate > 0 and np.random.random() < _prob(rate, dt):
                self.is_isolated = True
                self.isolation_time = 0.0


class SpatialBrownianModel:
    """SEIR-type model on a 2D grid with Brownian movement.

    Transmission occurs only between susceptible and infectious (non-isolated)
    individuals located in the same grid cell; the per-pair probability decays
    linearly with distance and is zero beyond transmission_distance_threshold.
    """

    name = "SpatialBrownianSEIR"
    _VALIDATED_RATES = ("sigma", "beta", "sigma_rate", "gamma", "v1", "v2")

    def __init__(self, config=None):
        self.config = merge_config(SPATIAL_PARAMS, config)
        for key, value in self.config.items():
            setattr(self, key, value)
        self.validate()
        self.reset()

    # ----------------------------------------------------------- validation
    def validate(self) -> None:
        """Raise ValueError if the configuration is invalid."""
        cfg = {key: getattr(self, key) for key in self.config}
        errors = ParameterValidator().validate(
            cfg,
            rates=self._VALIDATED_RATES,
            initial=(),
            population_key=None,
            time_keys=("days", "dt"),
        )
        if not (_is_real(self.grid_size) and self.grid_size > 0):
            errors.append(ValidationError("grid_size", "OUT_OF_RANGE", "grid size must be positive"))
        n = self.num_individuals
        if not isinstance(n, numbers.Integral) or isinstance(n, bool) or n <= 0:
            errors.append(
                ValidationError("num_individuals", "INVALID_POPULATION", "individual count must be a positive integer")
            )
        k = self.initial_infected
        if not isinstance(k, numbers.Integral) or isinstance(k, bool) or k < 0:
            errors.append(
                ValidationError("initial_infected", "INVALID_INITIAL_CONDITION", "initial infected count must be a non-negative integer")
            )
        elif isinstance(n, numbers.Integral) and k > n:
            errors.append(
                ValidationError("initial_infected", "INVALID_INITIAL_CONDITION", f"initial infected {k} exceeds population {n}")
            )
        if not (_is_real(self.transmission_distance_threshold) and self.transmission_distance_threshold > 0):
            errors.append(
                ValidationError("transmission_distance_threshold", "OUT_OF_RANGE", "distance threshold must be positive")
            )
        if not (_is_real(self.isolation_duration) and self.isolation_duration > 0):
            errors.append(
                ValidationError("isolation_duration", "OUT_OF_RANGE", "isolation duration must be positive")
            )
        raise_on_errors(errors)

    # ------------------------------------------------------------- setup
    def reset(self) -> None:
        """Re-seed the random generators and recreate the population."""
        if self.seed is not None:
            np.random.seed(int(self.seed))
        self.rng = np.random.default_rng(self.seed)
        self.individuals = self._create_individuals()

    def _create_individuals(self) -> list[Individual]:
        n = int(self.num_individuals)
        positions = self.rng.uniform(0.0, float(self.grid_size), size=(n, 2))
        infected = set(self.rng.choice(n, size=int(self.initial_infected), replace=False).tolist())
        individuals = []
        for idx in range(n):
            state = "I" if idx in infected else "S"
            individuals.append(Individual(positions[idx, 0], positions[idx, 1], state))
        return individuals

    # ------------------------------------------------------------ dynamics
    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def _cell_of(self, ind: Individual) -> tuple[int, int]:
        size = int(self.grid_size)
        cx = min(max(int(math.floor(ind.x)), 0), size - 1)
        cy = min(max(int(math.floor(ind.y)), 0), size - 1)
        return cx, cy

    def transmission_step(self, dt: float = 1.0) -> int:
        """One infection step: infected susceptibles become E. Returns the number of new exposures."""
        cells: dict = defaultdict(lambda: ([], []))  # (susceptible, infectious)
        for ind in self.individuals:
            if ind.is_isolated:
                continue
            if ind.state == "S":
                cells[self._cell_of(ind)][0].append(ind)
            elif ind.state == "I":
                cells[self._cell_of(ind)][1].append(ind)

        threshold = float(self.transmission_distance_threshold)
        new_exposures = []
        for susceptible, infectious in cells.values():
            if not susceptible or not infectious:
                continue
            for s in susceptible:
                escape = 1.0
                for inf in infectious:
                    d = self.calculate_distance(s, inf)
                    if d > threshold:
                        continue
                    p = min(1.0, float(self.beta) * dt * (1.0 - d / threshold))
                    escape *= 1.0 - p
                if escape < 1.0 and self.rng.random() < 1.0 - escape:
                    new_exposures.append(s)
        for ind in new_exposures:
            ind.state = "E"
        return len(new_exposures)

    def _sub_step(self, dt: float) -> None:
        move_sigma = float(self.sigma) * math.sqrt(dt)
        for ind in self.individuals:
            ind.move(move_sigma, float(self.grid_size))
        self.transmission_step(dt)
        for ind in self.individuals:
            ind.update_state(
                float(self.sigma_rate),
                float(self.gamma),
                float(self.v1),
                float(self.v2),
                float(self.isolation_duration),
                dt,
            )

    def _counts(self) -> tuple[dict, int]:
        counts = {"S": 0, "E": 0, "I": 0, "R": 0}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        return counts, isolated

    def _snapshot(self, day: int) -> dict:
        return {
            "day": day,
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "state": np.array([ind.state for ind in self.individuals]),
            "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
        }

    def run_simulation(self, store_snapshots: bool = True) -> dict:
        """Run the simulation.

        Returns arrays "time", "S", "E", "I", "R", "isolated" (one value per day)
        and "snapshots" (per-day positions/states when store_snapshots is True).
        """
        start = time.perf_counter()
        self.validate()
        self.reset()
        days = int(self.days)
        steps = steps_per_day(self.dt)
        dt = 1.0 / steps

        series = {"S": [], "E": [], "I": [], "R": [], "isolated": []}
        snapshots = []

        def record(day: int) -> None:
            counts, isolated = self._counts()
            for key in ("S", "E", "I", "R"):
                series[key].append(counts[key])
            series["isolated"].append(isolated)
            if store_snapshots:
                snapshots.append(self._snapshot(day))

        record(0)
        for day in range(1, days + 1):
            for _ in range(steps):
                self._sub_step(dt)
            record(day)

        return {
            "time": np.arange(days + 1),
            "S": np.array(series["S"], dtype=float),
            "E": np.array(series["E"], dtype=float),
            "I": np.array(series["I"], dtype=float),
            "R": np.array(series["R"], dtype=float),
            "isolated": np.array(series["isolated"], dtype=float),
            "snapshots": snapshots,
            "runtime_seconds": time.perf_counter() - start,
        }
