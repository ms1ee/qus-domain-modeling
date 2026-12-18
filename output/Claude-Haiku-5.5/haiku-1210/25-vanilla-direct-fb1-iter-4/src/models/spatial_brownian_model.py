"""Spatial SEIR model with Brownian motion on a 2D grid.

Each individual has a position on a ``grid_size`` x ``grid_size`` square with
reflecting boundaries. Every time step:
    1. infection: susceptible individuals near infectious individuals may
       become exposed; the probability of each contact depends on distance,
       p_ij = beta * (1 - d_ij / threshold) for d_ij < threshold;
    2. movement: non-isolated individuals perform a Gaussian random walk;
    3. state update: E -> I, I -> R, and isolation of exposed (rate v1) and
       infectious (rate v2) individuals for ``isolation_duration`` days.
Isolated individuals neither move nor take part in transmission.
"""

from __future__ import annotations

import math

import numpy as np

from .ode_utils import validate_number, validate_time_params

VALID_STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "sigma_rate": 0.2,
    "gamma": 0.1,
    "v1": 1.0 / 5.0,
    "v2": 1.0 / 3.0,
    "isolation_duration": 14,
    "days": 100,
    "dt": 1.0,
    "initial_infected": 5,
    "transmission_distance": 4.0,
    "seed": None,
}


def _probability(rate: float, dt: float) -> float:
    """Probability that an exponential event with ``rate`` occurs within dt."""
    return 1.0 - math.exp(-rate * dt)


def _reflect(value: float, upper: float) -> float:
    """Reflect a coordinate back into the interval [0, upper]."""
    period = 2.0 * upper
    value = value % period
    if value > upper:
        value = period - value
    return value


class Individual:
    """One agent with a position, an epidemiological state and isolation status."""

    def __init__(self, x, y, state):
        if state not in VALID_STATES:
            raise ValueError(f"state must be one of {VALID_STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma: float, grid_size: float) -> None:
        """One Brownian motion step; isolated individuals stay in place."""
        if self.is_isolated:
            return
        step_x, step_y = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + step_x, grid_size)
        self.y = _reflect(self.y + step_y, grid_size)

    def update_state(self, sigma_rate: float, gamma: float, v1: float,
                     v2: float, isolation_duration: float, dt: float) -> None:
        """One time step of state progression and isolation management."""
        # Disease progression
        if self.state == "E":
            if np.random.random() < _probability(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if np.random.random() < _probability(gamma, dt):
                self.state = "R"

        # Isolation management
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration or self.state == "R":
                self.is_isolated = False
                self.isolation_time = 0.0
        elif self.state == "E":
            if np.random.random() < _probability(v1, dt):
                self.is_isolated = True
                self.isolation_time = 0.0
        elif self.state == "I":
            if np.random.random() < _probability(v2, dt):
                self.is_isolated = True
                self.isolation_time = 0.0


class SpatialBrownianModel:
    """Agent-based spatial epidemic model driven by Brownian motion."""

    def __init__(self, config=None):
        cfg = {**DEFAULT_CONFIG, **(config or {})}
        self.grid_size = validate_number("grid_size", cfg["grid_size"], 0, strict=True)
        n = validate_number("num_individuals", cfg["num_individuals"], 1)
        if n != int(n):
            raise ValueError(f"num_individuals must be an integer, got {n}")
        self.num_individuals = int(n)
        self.sigma = validate_number("sigma", cfg["sigma"], 0)
        self.beta = validate_number("beta", cfg["beta"], 0)
        if self.beta >= 1.0:
            raise ValueError(f"beta must be < 1 for a probability, got {self.beta}")
        self.sigma_rate = validate_number("sigma_rate", cfg["sigma_rate"], 0)
        self.gamma = validate_number("gamma", cfg["gamma"], 0)
        self.v1 = validate_number("v1", cfg["v1"], 0)
        self.v2 = validate_number("v2", cfg["v2"], 0)
        if self.v1 > 1.0 or self.v2 > 1.0:
            raise ValueError("isolation rates v1 and v2 must not exceed 1 per day")
        self.isolation_duration = validate_number(
            "isolation_duration", cfg["isolation_duration"], 0)
        self.days, self.dt = validate_time_params(cfg["days"], cfg["dt"])
        init_inf = validate_number("initial_infected", cfg["initial_infected"], 0)
        if init_inf != int(init_inf) or init_inf > self.num_individuals:
            raise ValueError("initial_infected must be an integer no larger than num_individuals")
        self.initial_infected = int(init_inf)
        self.transmission_distance = validate_number(
            "transmission_distance", cfg["transmission_distance"], 0, strict=True)
        self.seed = cfg["seed"]
        self.frames: list = []
        self.individuals: list = []
        self._initialize_population()

    def _initialize_population(self) -> None:
        """(Re)create the individuals at random positions."""
        if self.seed is not None:
            np.random.seed(int(self.seed))
        self.individuals = []
        for i in range(self.num_individuals):
            state = "I" if i < self.initial_infected else "S"
            x, y = np.random.uniform(0.0, self.grid_size, size=2)
            self.individuals.append(Individual(x, y, state))

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals on the grid."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self) -> int:
        """Infect susceptibles near infectious individuals.

        Each susceptible (not isolated) is infected with probability
        1 - prod(1 - p_ij) over non-isolated infectious individuals j, where
        p_ij = beta * (1 - d_ij / threshold) if d_ij < threshold else 0.
        Infected susceptibles become "E". Returns the number of new infections.
        """
        infectious = [i for i in self.individuals
                      if i.state == "I" and not i.is_isolated]
        susceptible = [i for i in self.individuals
                       if i.state == "S" and not i.is_isolated]
        if not infectious or not susceptible:
            return 0
        sx = np.array([i.x for i in susceptible])
        sy = np.array([i.y for i in susceptible])
        ix = np.array([i.x for i in infectious])
        iy = np.array([i.y for i in infectious])
        dist = np.hypot(sx[:, None] - ix[None, :], sy[:, None] - iy[None, :])
        thr = self.transmission_distance
        p_pair = np.where(dist < thr, self.beta * (1.0 - dist / thr), 0.0)
        log_escape = np.log1p(-p_pair).sum(axis=1)
        p_infect = -np.expm1(log_escape)
        hits = np.random.random(len(susceptible)) < p_infect
        for individual, hit in zip(susceptible, hits):
            if hit:
                individual.state = "E"
        return int(hits.sum())

    def _step(self) -> None:
        """One simulation step: transmission, movement, state update."""
        self.transmission_step()
        move_sigma = self.sigma * math.sqrt(self.dt)
        for individual in self.individuals:
            individual.move(move_sigma, self.grid_size)
            individual.update_state(self.sigma_rate, self.gamma, self.v1,
                                    self.v2, self.isolation_duration, self.dt)

    def _record(self, day: int, history: dict) -> None:
        """Store state counts and a snapshot of positions for one day."""
        states = np.array([ind.state for ind in self.individuals])
        isolated = np.array([ind.is_isolated for ind in self.individuals], dtype=bool)
        xs = np.array([ind.x for ind in self.individuals])
        ys = np.array([ind.y for ind in self.individuals])
        for state in VALID_STATES:
            history[state].append(int(np.sum(states == state)))
        history["isolated"].append(int(isolated.sum()))
        self.frames.append({"day": day, "x": xs, "y": ys,
                            "states": states, "isolated": isolated})

    def run_simulation(self) -> dict:
        """Run the spatial simulation from a fresh population.

        Returns arrays "S", "E", "I", "R", "isolated" and "time" (days 0..days).
        Position snapshots per day are stored in ``self.frames``.
        """
        self._initialize_population()
        self.frames = []
        history = {state: [] for state in VALID_STATES}
        history["isolated"] = []
        self._record(0, history)
        steps_per_day = int(round(1.0 / self.dt))
        for day in range(1, self.days + 1):
            for _ in range(steps_per_day):
                self._step()
            self._record(day, history)
        result = {key: np.asarray(vals, dtype=float) for key, vals in history.items()}
        result["time"] = np.arange(self.days + 1, dtype=float)
        return result
