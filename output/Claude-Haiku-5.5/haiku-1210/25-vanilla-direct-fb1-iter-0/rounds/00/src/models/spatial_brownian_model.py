"""Spatial SEIR model with Brownian motion on a 2-D grid.

Individuals perform independent Brownian motion on a square grid with
reflecting boundaries. Susceptible individuals become exposed through contact
with non-isolated infectious individuals within a distance threshold; the
transmission probability decreases linearly with distance. Exposed and
infectious individuals can be isolated (rates v1 and v2) for a fixed number of
days, during which they do not move and do not transmit.
"""
from __future__ import annotations

import math

import numpy as np

from models.validation import check_rate, check_time, require_int, require_number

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
    "days": 120,
    "dt": 1.0,
    "initial_infected": 5,
    "transmission_distance": 4.0,
    "seed": None,
}


def _reflect(position: float, upper: float) -> float:
    """Reflect a coordinate back into [0, upper] at the grid boundary."""
    if position < 0:
        position = -position
    if position > upper:
        position = 2.0 * upper - position
    return min(max(position, 0.0), upper)


class Individual:
    """A single person with a 2-D position, disease state and isolation status."""

    def __init__(self, x, y, state):
        if state not in VALID_STATES:
            raise ValueError(f"invalid state {state!r}; expected one of S, E, I, R")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """Perform one Brownian motion step with standard deviation ``sigma``.

        An isolated individual does not move.
        """
        if self.is_isolated:
            return
        dx, dy = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + dx, grid_size)
        self.y = _reflect(self.y + dy, grid_size)

    def _isolate(self):
        self.is_isolated = True
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """Advance isolation and disease progression by one time step.

        Args:
            sigma_rate: E -> I progression rate (per day).
            gamma: I -> R recovery rate (per day).
            v1: Isolation rate for exposed individuals (per day).
            v2: Isolation rate for infectious individuals (per day).
            isolation_duration: Days an isolation lasts before release.
            dt: Time step in days.
        """
        # Isolation management: isolation_time grows by dt while isolated.
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0
        elif self.state == "E" and np.random.random() < v1 * dt:
            self._isolate()
        elif self.state == "I" and np.random.random() < v2 * dt:
            self._isolate()

        # Disease progression.
        if self.state == "E" and np.random.random() < sigma_rate * dt:
            self.state = "I"
        elif self.state == "I" and np.random.random() < gamma * dt:
            self.state = "R"
            self.is_isolated = False
            self.isolation_time = 0.0


class SpatialBrownianModel:
    """Brownian-motion spatial SEIR model on a square grid.

    One simulation step equals one day (dt must be 1.0); dt is passed to
    ``Individual.update_state`` for the state-transition probabilities.
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        for key, value in cfg.items():
            setattr(self, key, value)
        self.individuals = []
        self.validate_parameters()
        self.reset()

    def validate_parameters(self):
        """Check every spatial parameter; raise ValueError on anomalies."""
        self.grid_size = require_number(
            "grid_size", self.grid_size, minimum=0.0, strict=True, maximum=1e4
        )
        self.num_individuals = require_int("num_individuals", self.num_individuals, minimum=1, maximum=1_000_000)
        self.initial_infected = require_int(
            "initial_infected", self.initial_infected, minimum=0, maximum=self.num_individuals
        )
        self.sigma = require_number(
            "Brownian motion intensity sigma", self.sigma, minimum=0.0, maximum=1e3
        )
        self.beta = require_number(
            "transmission rate beta", self.beta, minimum=0.0, maximum=1.0
        )
        self.transmission_distance = require_number(
            "transmission distance threshold", self.transmission_distance,
            minimum=0.0, strict=True, maximum=self.grid_size,
        )
        self.sigma_rate = check_rate("E -> I rate sigma_rate", self.sigma_rate, maximum=100.0)
        self.gamma = check_rate("recovery rate gamma", self.gamma, maximum=100.0)
        self.v1 = require_number("exposed isolation rate v1", self.v1, minimum=0.0, maximum=1.0)
        self.v2 = require_number("infectious isolation rate v2", self.v2, minimum=0.0, maximum=1.0)
        self.isolation_duration = require_number(
            "isolation_duration", self.isolation_duration, minimum=0.0, maximum=10000.0
        )
        self.days, self.dt = check_time(self.days, self.dt)
        if self.dt != 1.0:
            raise ValueError(
                f"the spatial model uses one-day steps: dt must be 1.0 (got {self.dt})"
            )
        return True

    def reset(self):
        """Re-create the population with random positions and initial infections."""
        self.validate_parameters()
        if self.seed is not None:
            np.random.seed(int(self.seed))
        n = self.num_individuals
        xs = np.random.uniform(0.0, self.grid_size, n)
        ys = np.random.uniform(0.0, self.grid_size, n)
        states = ["S"] * n
        for idx in np.random.choice(n, self.initial_infected, replace=False):
            states[int(idx)] = "I"
        self.individuals = [Individual(x, y, s) for x, y, s in zip(xs, ys, states)]

    def calculate_distance(self, ind1, ind2) -> float:
        """Euclidean distance between two individuals (grid units)."""
        return float(math.hypot(ind1.x - ind2.x, ind1.y - ind2.y))

    def transmission_step(self) -> int:
        """Infect susceptibles near infectious individuals.

        For each susceptible individual the infection probability is
        1 - prod_j(1 - p_j), where p_j = beta * (1 - d_j / threshold) for every
        non-isolated infectious individual j closer than the threshold.
        Newly infected individuals become "E". No movement or other state
        changes happen here.

        Returns:
            Number of individuals newly exposed in this step.
        """
        infectious = [ind for ind in self.individuals if ind.state == "I" and not ind.is_isolated]
        susceptible = [ind for ind in self.individuals if ind.state == "S"]
        if not infectious or not susceptible or self.beta == 0:
            return 0
        src = np.array([[ind.x, ind.y] for ind in infectious], dtype=float)
        tgt = np.array([[ind.x, ind.y] for ind in susceptible], dtype=float)
        dx = tgt[:, 0, None] - src[None, :, 0]
        dy = tgt[:, 1, None] - src[None, :, 1]
        dist = np.hypot(dx, dy)
        threshold = self.transmission_distance
        pair_prob = np.where(dist < threshold, self.beta * (1.0 - dist / threshold), 0.0)
        p_infect = 1.0 - np.prod(1.0 - pair_prob, axis=1)
        flags = np.random.random(len(susceptible)) < p_infect
        for ind, flag in zip(susceptible, flags):
            if flag:
                ind.state = "E"
        return int(flags.sum())

    def step(self):
        """One simulated day: movement, transmission, then state update."""
        for ind in self.individuals:
            ind.move(self.sigma, self.grid_size)
        self.transmission_step()
        for ind in self.individuals:
            ind.update_state(
                self.sigma_rate, self.gamma, self.v1, self.v2,
                self.isolation_duration, self.dt,
            )

    def _record(self, history, day):
        counts = {state: 0 for state in VALID_STATES}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        history["time"].append(day)
        for state in VALID_STATES:
            history[state].append(counts[state])
        history["isolated"].append(isolated)

    def run_simulation(self, callback=None) -> dict:
        """Run the full simulation from a freshly initialised population.

        Args:
            callback: Optional ``callback(day, model)`` invoked after day 0 and
                after every simulated day (used for animation frames).

        Returns:
            Dict of numpy arrays: "time", "S", "E", "I", "R", "isolated".
        """
        self.reset()
        history = {"time": [], "S": [], "E": [], "I": [], "R": [], "isolated": []}
        self._record(history, 0)
        if callback is not None:
            callback(0, self)
        for day in range(1, self.days + 1):
            self.step()
            self._record(history, day)
            if callback is not None:
                callback(day, self)
        return {key: np.asarray(values) for key, values in history.items()}
