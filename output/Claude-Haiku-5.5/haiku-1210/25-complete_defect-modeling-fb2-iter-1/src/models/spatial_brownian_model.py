"""Spatial SEIR-type model with Brownian motion and isolation (PRD 2.4).

Individuals live on a square grid and perform Brownian motion (reflecting
boundaries). Transmission depends on the distance between susceptible and
infectious individuals through a Gaussian kernel with width sigma:
    p = beta * exp(-d^2 / (2 * sigma^2)).
Exposed and infectious individuals may be placed in isolation, where they stop
moving and stop transmitting, for a fixed duration.
"""

from __future__ import annotations

import logging
import math
import random

import numpy as np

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
    "days": 160,
    "dt": 1.0,
    "initial_infected": 10,
    "seed": 42,
    "frame_interval": 5,
}

# Module-level generator shared by individuals and the transmission step.
_rng = random.Random(DEFAULT_CONFIG["seed"])


def set_random_seed(seed: int) -> None:
    """Seed the generator used by the spatial model for reproducible runs."""
    _rng.seed(seed)


def _number(name: str, value, minimum: float = 0.0) -> float:
    """Coerce a configuration value to a finite float, clamped to ``minimum``."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        logger.warning("%s=%r is not numeric; using %s", name, value, DEFAULT_CONFIG.get(name))
        number = float(DEFAULT_CONFIG.get(name, minimum))
    if not math.isfinite(number):
        number = float(DEFAULT_CONFIG.get(name, minimum))
    if number < minimum:
        logger.warning("%s=%s is below %s; clamped", name, value, minimum)
        number = minimum
    return number


def _integer(name: str, value, minimum: int) -> int:
    """Coerce a configuration value to an int no smaller than ``minimum``."""
    return int(round(_number(name, value, float(minimum))))


def _probability(rate: float, dt: float) -> float:
    """Probability of an event with the given per-day rate in a step of length dt."""
    return 1.0 - math.exp(-rate * dt)


def _reflect(position: float, size: float) -> float:
    """Reflect a coordinate back into the interval [0, size]."""
    if size <= 0:
        return position
    period = 2.0 * size
    wrapped = position % period
    return wrapped if wrapped <= size else period - wrapped


class Individual:
    """A person on the grid with position, health state and isolation status."""

    def __init__(self, x: float, y: float, state: str = "S") -> None:
        if state not in VALID_STATES:
            raise ValueError(f"state must be one of {VALID_STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma: float, grid_size: float) -> None:
        """Perform one Brownian motion step (one day); isolated individuals stay still."""
        if self.is_isolated:
            return
        self.x = _reflect(self.x + _rng.gauss(0.0, sigma), grid_size)
        self.y = _reflect(self.y + _rng.gauss(0.0, sigma), grid_size)

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt) -> None:
        """Advance health state and isolation status by one time step of length dt.

        Args:
            sigma_rate: E -> I rate (per day).
            gamma: I -> R recovery rate (per day).
            v1: isolation rate for exposed individuals (per day).
            v2: isolation rate for infectious individuals (per day).
            isolation_duration: isolation length in days.
            dt: time step in days; isolation_time grows by dt per call while isolated.
        """
        if self.state == "E":
            if _rng.random() < _probability(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if _rng.random() < _probability(gamma, dt):
                self.state = "R"
                self._end_isolation()
                return

        if self.state in ("E", "I") and not self.is_isolated:
            rate = v1 if self.state == "E" else v2
            if rate > 0.0 and _rng.random() < _probability(rate, dt):
                self.is_isolated = True
                self.isolation_time = 0.0

        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._end_isolation()

    def _end_isolation(self) -> None:
        """Release the individual from isolation."""
        self.is_isolated = False
        self.isolation_time = 0.0


class SpatialBrownianModel:
    """Agent-based spatial epidemic model driven by Brownian motion.

    Each simulated day: transmission -> state progression and isolation ->
    Brownian movement. Records S, E, I, R and isolated counts per day.
    Out-of-range numeric configuration values are clamped with a warning.
    """

    def __init__(self, config=None) -> None:
        user_config = dict(config or {})
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(user_config)

        self.grid_size = _integer("grid_size", cfg["grid_size"], 1)
        self.num_individuals = _integer("num_individuals", cfg["num_individuals"], 1)
        self.sigma = _number("sigma", cfg["sigma"])
        self.beta = _number("beta", cfg["beta"])
        if self.beta > 1.0:
            logger.warning("beta=%s exceeds 1; transmission probabilities are clipped", self.beta)
        self.sigma_rate = _number("sigma_rate", cfg["sigma_rate"])
        self.gamma = _number("gamma", cfg["gamma"])
        self.v1 = _number("v1", cfg["v1"])
        self.v2 = _number("v2", cfg["v2"])
        self.isolation_duration = _number("isolation_duration", cfg["isolation_duration"])
        self.days = _integer("days", cfg["days"], 0)
        self.dt = _number("dt", cfg["dt"], 1e-6)
        if self.dt > 1.0:
            logger.warning("dt=%s exceeds one day; using a single step per day", self.dt)
            self.dt = 1.0
        self.substeps = max(1, int(round(1.0 / self.dt)))
        self.step_dt = 1.0 / self.substeps
        self.initial_infected = min(
            _integer("initial_infected", cfg["initial_infected"], 0), self.num_individuals
        )
        self.frame_interval = _integer("frame_interval", cfg["frame_interval"], 1)
        self.seed = int(cfg["seed"])

        # Keep any extra configuration keys as attributes under the same name.
        for key, value in cfg.items():
            if not hasattr(self, key):
                setattr(self, key, value)

        self.snapshots = []
        set_random_seed(self.seed)
        self.individuals = self._create_population()
        logger.info(
            "Spatial model: %d individuals on %dx%d grid",
            self.num_individuals, self.grid_size, self.grid_size,
        )

    def _create_population(self) -> list:
        """Place individuals uniformly at random and seed the initial infections."""
        individuals = [
            Individual(
                _rng.uniform(0.0, self.grid_size),
                _rng.uniform(0.0, self.grid_size),
                "S",
            )
            for _ in range(self.num_individuals)
        ]
        for individual in _rng.sample(individuals, self.initial_infected):
            individual.state = "I"
        return individuals

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def _contact_probability(self, distance: np.ndarray) -> np.ndarray:
        """Distance-dependent infection probability beta * exp(-d^2 / (2 sigma^2))."""
        if self.sigma > 0:
            kernel = np.exp(-(distance ** 2) / (2.0 * self.sigma ** 2))
        else:
            kernel = (distance == 0).astype(float)
        return np.clip(self.beta * kernel, 0.0, 1.0)

    def transmission_step(self) -> int:
        """Infect susceptibles near infectious individuals.

        Each susceptible is infected with probability 1 - prod_j(1 - p_j) where
        p_j = beta * exp(-d_j^2 / (2 sigma^2)) over non-isolated infectious
        individuals j. Newly infected individuals become "E". No other state
        changes occur.

        Returns:
            Number of new infections in this step.
        """
        susceptible = [ind for ind in self.individuals if ind.state == "S"]
        infectious = [
            ind for ind in self.individuals if ind.state == "I" and not ind.is_isolated
        ]
        if not susceptible or not infectious:
            return 0

        sx = np.array([ind.x for ind in susceptible])
        sy = np.array([ind.y for ind in susceptible])
        ix = np.array([ind.x for ind in infectious])
        iy = np.array([ind.y for ind in infectious])
        distance = np.hypot(sx[:, None] - ix[None, :], sy[:, None] - iy[None, :])
        probability = self._contact_probability(distance)
        infection_probability = 1.0 - np.prod(1.0 - probability, axis=1)

        draws = np.array([_rng.random() for _ in susceptible])
        newly_infected = draws < infection_probability
        for individual, flag in zip(susceptible, newly_infected):
            if flag:
                individual.state = "E"
        return int(newly_infected.sum())

    def state_counts(self) -> dict:
        """Return counts of S, E, I, R and isolated individuals."""
        counts = {"S": 0, "E": 0, "I": 0, "R": 0, "isolated": 0}
        for individual in self.individuals:
            counts[individual.state] += 1
            if individual.is_isolated:
                counts["isolated"] += 1
        return counts

    def _record(self, records: dict, day: int, new_infections: int) -> None:
        """Append the current counts to the time-series records."""
        counts = self.state_counts()
        records["day"].append(day)
        records["S"].append(counts["S"])
        records["E"].append(counts["E"])
        records["I"].append(counts["I"])
        records["R"].append(counts["R"])
        records["isolated"].append(counts["isolated"])
        records["new_infections"].append(new_infections)

    def _snapshot(self, day: int) -> None:
        """Store positions, states and isolation flags for animation frames."""
        self.snapshots.append(
            {
                "day": day,
                "x": np.array([ind.x for ind in self.individuals]),
                "y": np.array([ind.y for ind in self.individuals]),
                "state": np.array([ind.state for ind in self.individuals]),
                "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
            }
        )

    def run_simulation(self, record_snapshots: bool = False) -> dict:
        """Run the simulation for ``days`` days.

        Args:
            record_snapshots: if True, store per-individual snapshots every
                ``frame_interval`` days (including day 0) in ``self.snapshots``.

        Returns:
            dict of numpy arrays with keys day, S, E, I, R, isolated, new_infections.
        """
        self.snapshots = []
        records = {
            key: [] for key in ("day", "S", "E", "I", "R", "isolated", "new_infections")
        }
        self._record(records, 0, 0)
        if record_snapshots:
            self._snapshot(0)
        for day in range(1, self.days + 1):
            new_infections = self.transmission_step()
            for _ in range(self.substeps):
                for individual in self.individuals:
                    individual.update_state(
                        self.sigma_rate,
                        self.gamma,
                        self.v1,
                        self.v2,
                        self.isolation_duration,
                        self.step_dt,
                    )
            for individual in self.individuals:
                individual.move(self.sigma, self.grid_size)
            self._record(records, day, new_infections)
            if record_snapshots and day % self.frame_interval == 0:
                self._snapshot(day)
        return {key: np.asarray(values) for key, values in records.items()}
