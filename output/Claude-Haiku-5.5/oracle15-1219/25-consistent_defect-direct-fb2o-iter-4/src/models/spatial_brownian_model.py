"""Spatial SEIR-type model with Brownian motion on a 2-D grid.

Individuals move on a ``grid_size x grid_size`` domain with independent
Brownian increments (standard deviation ``sigma`` per day, reflecting
boundaries).  Infection spreads between susceptible and infectious individuals
whose Euclidean distance is below the transmission distance threshold.  The
per-contact infection probability is ``beta * (1 - d / threshold)``.  Isolation
of exposed (rate v1) and infectious (rate v2) individuals lasts
``isolation_duration`` days; isolated individuals neither move nor transmit.
"""

from __future__ import annotations

import math

import numpy as np

from models.validation import (check_range, check_rate, check_time, to_float)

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
    "transmission_distance": 4.0,
    "isolation_enabled": True,
    "seed": 2024,
}


def _probability(rate: float, dt: float) -> float:
    """Probability that a Poisson event of ``rate`` occurs within ``dt``."""
    return 1.0 - math.exp(-max(rate, 0.0) * dt)


def _reflect(pos: float, upper: float) -> float:
    """Reflect a coordinate back into [0, upper]."""
    if pos < 0.0:
        pos = -pos
    if pos > upper:
        pos = 2.0 * upper - pos
    return min(max(pos, 0.0), upper)


class Individual:
    """A single agent with a position, epidemiological state and isolation status."""

    def __init__(self, x, y, state):
        if state not in VALID_STATES:
            raise ValueError(f"invalid state {state!r}; expected one of {VALID_STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma: float, grid_size: float) -> None:
        """Perform one Brownian motion step (one day).  Isolated agents stay still."""
        if self.is_isolated:
            return
        dx, dy = np.random.normal(0.0, sigma, 2)
        self.x = _reflect(self.x + float(dx), grid_size)
        self.y = _reflect(self.y + float(dy), grid_size)

    def update_state(self, sigma_rate: float, gamma: float, v1: float, v2: float,
                     isolation_duration: float, dt: float) -> None:
        """One time step of disease progression and isolation management.

        Parameters
        ----------
        sigma_rate:
            E -> I rate (per day).
        gamma:
            I -> R rate (per day).
        v1:
            Isolation rate of exposed individuals (per day).
        v2:
            Isolation rate of infectious individuals (per day).
        isolation_duration:
            Days an individual stays isolated before being released.
        dt:
            Time step in days; ``isolation_time`` grows by ``dt`` per call.
        """
        # Advance the isolation clock and release individuals whose term ended.
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0

        # Disease progression.
        if self.state == "E" and np.random.random() < _probability(sigma_rate, dt):
            self.state = "I"
        elif self.state == "I" and np.random.random() < _probability(gamma, dt):
            self.state = "R"
            self.is_isolated = False
            self.isolation_time = 0.0

        # New isolation decisions for exposed and infectious individuals.
        if not self.is_isolated:
            if self.state == "E" and np.random.random() < _probability(v1, dt):
                self.is_isolated = True
                self.isolation_time = 0.0
            elif self.state == "I" and np.random.random() < _probability(v2, dt):
                self.is_isolated = True
                self.isolation_time = 0.0


class SpatialBrownianModel:
    """Agent-based spatial epidemic model driven by Brownian motion."""

    def __init__(self, config=None):
        user = dict(config or {})
        cfg = {**DEFAULT_CONFIG, **user}
        self.config = cfg

        grid = to_float("grid_size", cfg["grid_size"])
        if grid <= 0:
            raise ValueError(f"incorrect grid parameter: grid_size must be positive, got {grid:g}")
        count = to_float("num_individuals", cfg["num_individuals"])
        if count <= 0 or count != int(count):
            raise ValueError("incorrect population parameter: num_individuals must be a positive integer")
        n_infected = to_float("initial_infected", cfg["initial_infected"])
        if n_infected < 0 or n_infected > count or n_infected != int(n_infected):
            raise ValueError(
                f"abnormal initial condition: initial_infected must be an integer in [0, {int(count)}]"
            )
        distance = to_float("transmission_distance", cfg["transmission_distance"])
        if distance <= 0:
            raise ValueError("incorrect parameter: transmission_distance must be positive")
        days, dt = check_time(cfg["days"], cfg["dt"])

        values = {
            "grid_size": grid,
            "num_individuals": int(count),
            "sigma": check_rate("sigma", cfg["sigma"]),
            "beta": check_rate("beta", cfg["beta"]),
            "sigma_rate": check_rate("sigma_rate", cfg["sigma_rate"]),
            "gamma": check_rate("gamma", cfg["gamma"]),
            "v1": check_range("v1", cfg["v1"], 0.0, 1.0),
            "v2": check_range("v2", cfg["v2"], 0.0, 1.0),
            "isolation_duration": check_rate("isolation_duration", cfg["isolation_duration"]),
            "days": days,
            "dt": dt,
            "initial_infected": int(n_infected),
            "transmission_distance": distance,
            "isolation_enabled": bool(cfg["isolation_enabled"]),
            "seed": cfg["seed"],
        }
        for key, value in values.items():
            setattr(self, key, value)

        self.individuals: list = []
        self.history: dict = {}
        self.snapshots: list = []

    # ------------------------------------------------------------------ setup
    def _initialise(self) -> list:
        """Create individuals at uniform random positions."""
        if self.seed is not None:
            np.random.seed(int(self.seed))
        individuals = []
        for idx in range(self.num_individuals):
            x, y = np.random.uniform(0.0, self.grid_size, 2)
            state = "I" if idx < self.initial_infected else "S"
            individuals.append(Individual(x, y, state))
        return individuals

    # --------------------------------------------------------------- dynamics
    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals in grid units."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self) -> None:
        """One infection step: susceptibles near infectious individuals become E.

        Only non-isolated individuals take part.  A susceptible individual is
        exposed to every non-isolated infectious individual closer than the
        transmission distance threshold; the contact probability is
        ``beta * (1 - d / threshold)``.  The infection probability of a
        susceptible is ``1 - prod(1 - p_contact)``.  States are updated only
        after all probabilities have been evaluated, so the step does not depend
        on the order of individuals.
        """
        infectious = [ind for ind in self.individuals
                      if ind.state == "I" and not ind.is_isolated]
        susceptible = [ind for ind in self.individuals
                       if ind.state == "S" and not ind.is_isolated]
        if not infectious or not susceptible:
            return

        inf_x = np.array([ind.x for ind in infectious])
        inf_y = np.array([ind.y for ind in infectious])
        threshold = self.transmission_distance
        draws = np.random.random(len(susceptible))

        newly_exposed = []
        for idx, sus in enumerate(susceptible):
            dist = np.hypot(inf_x - sus.x, inf_y - sus.y)
            contact = dist < threshold
            if not np.any(contact):
                continue
            prob = self.beta * (1.0 - dist[contact] / threshold)
            escape = float(np.prod(1.0 - prob))
            if draws[idx] < 1.0 - escape:
                newly_exposed.append(sus)

        for ind in newly_exposed:
            ind.state = "E"

    # -------------------------------------------------------------- simulation
    def _record(self, day: int, store: dict) -> None:
        """Store compartment counts and a snapshot of positions for ``day``."""
        states = np.array([ind.state for ind in self.individuals])
        xs = np.array([ind.x for ind in self.individuals])
        ys = np.array([ind.y for ind in self.individuals])
        iso = np.array([ind.is_isolated for ind in self.individuals], dtype=bool)
        store["time"].append(day)
        for state in VALID_STATES:
            store[state].append(int(np.sum(states == state)))
        store["isolated"].append(int(np.sum(iso)))
        self.snapshots.append({"day": day, "x": xs, "y": ys, "state": states, "isolated": iso})

    def run_simulation(self) -> dict:
        """Run the agent-based simulation.

        Each day: all non-isolated individuals move, the transmission step is
        applied, then every individual updates its state.  Returns a dict with
        numpy arrays ``time``, ``S``, ``E``, ``I``, ``R`` and ``isolated``
        (length ``days + 1``).  Position snapshots are stored in
        ``self.snapshots``.
        """
        self.individuals = self._initialise()
        self.snapshots = []
        store = {"time": [], "S": [], "E": [], "I": [], "R": [], "isolated": []}
        self._record(0, store)
        v1 = self.v1 if self.isolation_enabled else 0.0
        v2 = self.v2 if self.isolation_enabled else 0.0
        for day in range(1, self.days + 1):
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(self.sigma_rate, self.gamma, v1, v2,
                                 self.isolation_duration, self.dt)
            self._record(day, store)
        self.history = {key: np.asarray(val) for key, val in store.items()}
        return dict(self.history)
