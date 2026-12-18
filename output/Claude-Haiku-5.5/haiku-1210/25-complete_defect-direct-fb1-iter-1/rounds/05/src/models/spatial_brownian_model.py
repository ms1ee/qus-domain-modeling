"""Spatial SEIR model on a 2D grid with Brownian motion of individuals.

Individuals perform Brownian motion on a square grid with reflecting
boundaries. Infection probability depends on the spatial distance between
susceptible and infectious individuals through a Gaussian kernel. Exposed and
infectious individuals may enter isolation for a fixed duration, during which
they do not move and do not transmit infection.
"""

from __future__ import annotations

import math

import numpy as np

from validation import (
    check_count,
    check_days,
    check_dt,
    check_nonnegative,
    check_positive,
    check_probability,
    merge_config,
)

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
    "initial_infected": 10,
    "kernel_length": 2.0,
    "enable_isolation": True,
    "frame_stride": 5,
    "seed": None,
}

VALID_STATES = ("S", "E", "I", "R")


def _reflect(value: float, upper: float) -> float:
    """Reflect a coordinate back into the interval [0, upper]."""
    period = 2.0 * upper
    v = value % period
    return period - v if v > upper else v


def _event_probability(rate: float, dt: float) -> float:
    """Probability of at least one event in a time interval dt."""
    return 1.0 - math.exp(-rate * dt)


class Individual:
    """A single individual with position, epidemic state and isolation status."""

    def __init__(self, x: float, y: float, state: str) -> None:
        if state not in VALID_STATES:
            raise ValueError(f"state must be one of {VALID_STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma: float, grid_size: float) -> None:
        """One Brownian motion step (one day); isolated individuals stay put."""
        if self.is_isolated:
            return
        if sigma < 0 or grid_size <= 0:
            raise ValueError("sigma must be >= 0 and grid_size must be > 0")
        dx, dy = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + dx, grid_size)
        self.y = _reflect(self.y + dy, grid_size)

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

        Parameters
        ----------
        sigma_rate : float
            Rate of E -> I progression (per day).
        gamma : float
            Recovery rate of infectious individuals (per day).
        v1 : float
            Isolation rate for exposed individuals (per day).
        v2 : float
            Isolation rate for infectious individuals (per day).
        isolation_duration : float
            Length of an isolation episode in days.
        dt : float
            Time step in days.
        """
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0

        if self.state == "E":
            if not self.is_isolated and np.random.random() < _event_probability(v1, dt):
                self.is_isolated = True
                self.isolation_time = 0.0
            if np.random.random() < _event_probability(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if not self.is_isolated and np.random.random() < _event_probability(v2, dt):
                self.is_isolated = True
                self.isolation_time = 0.0
            if np.random.random() < _event_probability(gamma, dt):
                self.state = "R"
                self.is_isolated = False
                self.isolation_time = 0.0


class SpatialBrownianModel:
    """Spatial SEIR simulation with Brownian motion and isolation."""

    def __init__(self, config: dict | None = None) -> None:
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.grid_size = check_positive("grid_size", cfg["grid_size"])
        self.num_individuals = check_count("num_individuals", cfg["num_individuals"], 1)
        self.sigma = check_nonnegative("sigma", cfg["sigma"])
        self.beta = check_probability("beta", cfg["beta"])
        self.sigma_rate = check_nonnegative("sigma_rate", cfg["sigma_rate"])
        self.gamma = check_nonnegative("gamma", cfg["gamma"])
        self.v1 = check_nonnegative("v1", cfg["v1"])
        self.v2 = check_nonnegative("v2", cfg["v2"])
        self.isolation_duration = check_nonnegative(
            "isolation_duration", cfg["isolation_duration"]
        )
        self.days = check_days(cfg["days"])
        self.steps_per_day = check_dt(cfg["dt"])
        self.dt = float(cfg["dt"])
        self.initial_infected = check_count("initial_infected", cfg["initial_infected"], 0)
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.kernel_length = check_positive("kernel_length", cfg["kernel_length"])
        self.enable_isolation = bool(cfg["enable_isolation"])
        self.frame_stride = check_count("frame_stride", cfg["frame_stride"], 1)
        self.seed = cfg["seed"]
        self.config = cfg

        self.time = 0
        self.history: dict[str, list] = {}
        self.snapshots: list[dict] = []
        if self.seed is not None:
            np.random.seed(check_count("seed", self.seed, 0))
        self.individuals: list[Individual] = self._initialise_individuals()

    # ------------------------------------------------------------------ setup
    def _initialise_individuals(self) -> list[Individual]:
        """Place individuals uniformly at random; mark some as infectious."""
        n = self.num_individuals
        xs = np.random.uniform(0.0, self.grid_size, n)
        ys = np.random.uniform(0.0, self.grid_size, n)
        states = ["S"] * n
        for idx in np.random.choice(n, self.initial_infected, replace=False):
            states[int(idx)] = "I"
        return [Individual(xs[i], ys[i], states[i]) for i in range(n)]

    # ---------------------------------------------------------------- queries
    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals on the grid."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self) -> int:
        """One infection step: susceptibles near infectious individuals become E.

        The probability that susceptible i is infected is
        1 - prod_j (1 - p_ij), where p_ij = beta * exp(-d_ij^2 / (2 L^2)) over
        infectious (non-isolated) individuals j, and L is ``kernel_length``.
        Isolated individuals neither transmit nor receive infection.

        Returns
        -------
        int
            Number of newly exposed individuals.
        """
        if not self.individuals:
            return 0
        xs = np.array([ind.x for ind in self.individuals])
        ys = np.array([ind.y for ind in self.individuals])
        states = np.array([ind.state for ind in self.individuals])
        isolated = np.array([ind.is_isolated for ind in self.individuals], dtype=bool)

        susceptible = np.flatnonzero((states == "S") & ~isolated)
        infectious = np.flatnonzero((states == "I") & ~isolated)
        if susceptible.size == 0 or infectious.size == 0:
            return 0

        dx = xs[susceptible][:, None] - xs[infectious][None, :]
        dy = ys[susceptible][:, None] - ys[infectious][None, :]
        p_pair = self.beta * np.exp(-(dx ** 2 + dy ** 2) / (2.0 * self.kernel_length ** 2))
        p_infect = 1.0 - np.prod(1.0 - p_pair, axis=1)
        draws = np.random.random(susceptible.size) < p_infect
        for idx in susceptible[draws]:
            self.individuals[int(idx)].state = "E"
        return int(np.count_nonzero(draws))

    # ------------------------------------------------------------- simulation
    def _reset_records(self) -> None:
        self.history = {key: [] for key in ("time", "S", "E", "I", "R", "isolated")}
        self.snapshots = []

    def _record(self) -> None:
        """Store compartment counts and a position snapshot for the current day."""
        counts = {state: 0 for state in VALID_STATES}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            isolated += int(ind.is_isolated)
        self.history["time"].append(self.time)
        for state in VALID_STATES:
            self.history[state].append(counts[state])
        self.history["isolated"].append(isolated)
        self.snapshots.append(
            {
                "time": self.time,
                "x": np.array([ind.x for ind in self.individuals]),
                "y": np.array([ind.y for ind in self.individuals]),
                "state": np.array([ind.state for ind in self.individuals], dtype=str),
                "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
            }
        )

    def run_simulation(self) -> dict:
        """Simulate ``days`` days starting from the current individuals.

        The current population (``self.individuals``) is used as the starting
        state, so callers may set up individuals before running. Only the time
        counter and the recorded history are reset.

        Returns
        -------
        dict
            "time", "S", "E", "I", "R", "isolated" arrays (one value per day)
            and "snapshots", a list of per-day position/state dictionaries.
        """
        self.time = 0
        self._reset_records()
        self._record()

        if self.enable_isolation:
            v1, v2 = self.v1, self.v2
        else:
            v1, v2 = 0.0, 0.0

        for day in range(1, self.days + 1):
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            for _ in range(self.steps_per_day):
                self.transmission_step()
                for ind in self.individuals:
                    ind.update_state(
                        self.sigma_rate,
                        self.gamma,
                        v1,
                        v2,
                        self.isolation_duration,
                        self.dt,
                    )
            self.time = day
            self._record()

        return {
            "time": np.array(self.history["time"]),
            "S": np.array(self.history["S"]),
            "E": np.array(self.history["E"]),
            "I": np.array(self.history["I"]),
            "R": np.array(self.history["R"]),
            "isolated": np.array(self.history["isolated"]),
            "snapshots": self.snapshots,
        }
