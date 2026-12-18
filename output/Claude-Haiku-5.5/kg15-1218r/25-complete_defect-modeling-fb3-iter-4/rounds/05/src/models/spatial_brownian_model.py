"""Spatial SEIR model with Brownian motion of individuals on a 2D grid."""
from __future__ import annotations

import logging
import math

import numpy as np

from .common import check_days, check_dt, check_number, merge_config

logger = logging.getLogger(__name__)

VALID_STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG = {
    "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
    "sigma_rate": 0.2, "gamma": 0.1, "v1": 1.0 / 5.0, "v2": 1.0 / 3.0,
    "isolation_duration": 14, "days": 100, "dt": 1.0, "initial_infected": 10,
    "frame_interval": 5, "seed": 42,
}

DEFAULT_ISOLATION_STRATEGIES = {
    "no_isolation": {"v1": 0.0, "v2": 0.0},
    "exposed_isolation_only": {"v1": 1.0 / 5.0, "v2": 0.0},
    "infectious_isolation_only": {"v1": 0.0, "v2": 1.0 / 3.0},
    "full_isolation": {"v1": 1.0 / 5.0, "v2": 1.0 / 3.0},
}

# Pairs farther apart than CUTOFF_SIGMAS * sigma have negligible probability
# under the exponential kernel exp(-d / sigma).
CUTOFF_SIGMAS = 6.0


def _prob(rate: float, dt: float) -> float:
    """Probability of an event with constant rate within time dt."""
    return 1.0 - math.exp(-rate * dt)


def _reflect(pos: float, size: float) -> float:
    """Reflect a coordinate back into [0, size] (reflecting boundaries)."""
    period = 2.0 * size
    pos = math.fmod(pos, period)
    if pos < 0:
        pos += period
    if pos > size:
        pos = period - pos
    return pos


class Individual:
    """A single agent moving on the grid with an epidemiological state."""

    def __init__(self, x: float, y: float, state: str):
        if state not in VALID_STATES:
            raise ValueError(f"state must be one of {VALID_STATES}, got {state!r}")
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

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt) -> None:
        """One time step of disease progression and isolation management.

        Args:
            sigma_rate: E -> I rate (per day).
            gamma: I -> R rate (per day).
            v1: isolation rate for exposed individuals (per day).
            v2: isolation rate for infectious individuals (per day).
            isolation_duration: isolation length in days.
            dt: time step in days.
        """
        if self.state == "E" and np.random.random() < _prob(sigma_rate, dt):
            self.state = "I"
        elif self.state == "I" and np.random.random() < _prob(gamma, dt):
            self.state = "R"

        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration or self.state == "R":
                self.is_isolated = False
                self.isolation_time = 0.0
            return

        if self.state == "E":
            rate = v1
        elif self.state == "I":
            rate = v2
        else:
            rate = 0.0
        if rate > 0 and np.random.random() < _prob(rate, dt):
            self.is_isolated = True
            self.isolation_time = 0.0


class SpatialBrownianModel:
    """Agent-based spatial SEIR model with Brownian movement and isolation.

    Transmission: a susceptible individual is infected by each non-isolated
    infectious individual j with probability beta * exp(-d_ij / sigma), where
    d_ij is their Euclidean distance and sigma the Brownian intensity. The
    infection probability of a susceptible is 1 - prod(1 - p_ij).
    With sigma = 0 (no movement) only co-located pairs can transmit.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.grid_size = check_number("grid_size", cfg["grid_size"], strict=True)
        self.num_individuals = int(check_number("num_individuals", cfg["num_individuals"],
                                                strict=True))
        self.sigma = check_number("sigma", cfg["sigma"], minimum=0.0)
        self.beta = check_number("beta", cfg["beta"])
        if self.beta > 1.0:
            raise ValueError("beta is a probability scale and must not exceed 1")
        self.sigma_rate = check_number("sigma_rate", cfg["sigma_rate"])
        self.gamma = check_number("gamma", cfg["gamma"])
        self.v1 = check_number("v1", cfg["v1"])
        self.v2 = check_number("v2", cfg["v2"])
        self.isolation_duration = check_number("isolation_duration", cfg["isolation_duration"])
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])
        requested_infected = int(check_number("initial_infected", cfg["initial_infected"]))
        # never seed more infections than there are individuals
        self.initial_infected = min(requested_infected, self.num_individuals)
        self.frame_interval = max(1, int(check_number("frame_interval", cfg["frame_interval"])))
        self.seed = cfg.get("seed")
        for key, value in cfg.items():  # keep every config value as an attribute
            if not hasattr(self, key):
                setattr(self, key, value)

        if self.seed is not None:
            np.random.seed(int(self.seed))
        self.individuals = self._create_population()
        self.snapshots = []

    def _create_population(self) -> list:
        """Place individuals uniformly at random; the first ones are infected."""
        positions = np.random.uniform(0.0, self.grid_size, size=(self.num_individuals, 2))
        individuals = []
        for idx in range(self.num_individuals):
            state = "I" if idx < self.initial_infected else "S"
            individuals.append(Individual(positions[idx, 0], positions[idx, 1], state))
        return individuals

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_probability(self, distance: float) -> float:
        """Per-pair infection probability beta * exp(-d / sigma).

        For sigma = 0 the kernel degenerates: beta at distance 0, otherwise 0.
        """
        if self.sigma == 0.0:
            return self.beta if distance == 0.0 else 0.0
        return self.beta * math.exp(-distance / self.sigma)

    def transmission_step(self) -> int:
        """Infect susceptibles near non-isolated infectious individuals.

        Returns:
            Number of new exposures in this step.
        """
        infectious = [ind for ind in self.individuals
                      if ind.state == "I" and not ind.is_isolated]
        if not infectious:
            return 0
        i_x = np.array([ind.x for ind in infectious])
        i_y = np.array([ind.y for ind in infectious])
        cutoff = CUTOFF_SIGMAS * self.sigma
        new_exposures = 0
        for susceptible in self.individuals:
            if susceptible.state != "S":
                continue
            # cheap bounding-box prefilter, then exact distance-based probability
            near = np.nonzero((np.abs(i_x - susceptible.x) <= cutoff)
                              & (np.abs(i_y - susceptible.y) <= cutoff))[0]
            escape = 1.0
            for idx in near:
                distance = self.calculate_distance(susceptible, infectious[idx])
                if distance > cutoff:
                    continue
                escape *= 1.0 - self.transmission_probability(distance)
            if np.random.random() < 1.0 - escape:
                susceptible.state = "E"
                new_exposures += 1
        return new_exposures

    def _counts(self) -> dict:
        """Current compartment counts and isolated count."""
        states = [ind.state for ind in self.individuals]
        return {
            "S": states.count("S"), "E": states.count("E"),
            "I": states.count("I"), "R": states.count("R"),
            "isolated": sum(1 for ind in self.individuals if ind.is_isolated),
        }

    def _snapshot(self, day: int) -> dict:
        """Positions and states for animation frames."""
        return {
            "day": day,
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "states": np.array([ind.state for ind in self.individuals]),
            "isolated": np.array([ind.is_isolated for ind in self.individuals]),
        }

    def run_simulation(self) -> dict:
        """Run the agent-based simulation.

        Returns:
            Dict with arrays "time", "S", "E", "I", "R", "isolated" (one value
            per day, day 0..days), and "snapshots" (list of frame dicts taken
            every ``frame_interval`` days).
        """
        records = {key: [] for key in ("S", "E", "I", "R", "isolated")}
        self.snapshots = []

        def record(day: int) -> None:
            counts = self._counts()
            for key in records:
                records[key].append(counts[key])
            if day % self.frame_interval == 0:
                self.snapshots.append(self._snapshot(day))

        record(0)
        for day in range(1, self.days + 1):
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                 self.isolation_duration, self.dt)
            record(day)

        result = {"time": np.arange(self.days + 1)}
        for key, values in records.items():
            result[key] = np.array(values)
        result["snapshots"] = self.snapshots
        return result


def compare_isolation_strategies(base_config=None, strategies=None) -> dict:
    """Run the spatial model under several isolation strategies.

    Each strategy is run with the same random seed so that the initial
    conditions are identical.

    Returns:
        Dict mapping strategy name to a dict with keys "result",
        "peak_infected", "peak_day" and "total_infected".
    """
    strategies = strategies or DEFAULT_ISOLATION_STRATEGIES
    outcomes = {}
    for name, overrides in strategies.items():
        cfg = merge_config(base_config or {}, overrides)
        model = SpatialBrownianModel(cfg)
        result = model.run_simulation()
        peak_idx = int(np.argmax(result["I"]))
        outcomes[name] = {
            "result": result,
            "peak_infected": float(result["I"][peak_idx]),
            "peak_day": int(result["time"][peak_idx]),
            "total_infected": float(model.num_individuals - result["S"][-1]),
        }
        logger.info("strategy %s: peak I=%.1f on day %d",
                    name, outcomes[name]["peak_infected"], outcomes[name]["peak_day"])
    return outcomes
