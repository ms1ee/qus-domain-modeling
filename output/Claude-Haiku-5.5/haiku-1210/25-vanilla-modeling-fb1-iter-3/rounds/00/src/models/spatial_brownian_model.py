"""Spatial SEIR-type model with Brownian motion and isolation.

Individuals live on a square grid of side ``grid_size``.  Each day they perform
a Brownian motion step (unless isolated) and infection is transmitted between an
infectious and a susceptible individual with a probability that decays linearly
with their distance, vanishing beyond ``transmission_distance``.
Infected individuals progress E -> I -> R; exposed and infectious individuals
may be placed in isolation for ``isolation_duration`` days, during which they do
not move and an isolated infectious individual does not transmit.
"""

import math
from collections import Counter

import numpy as np

from models.base import (
    is_finite_number,
    is_positive_int,
    nonnegative_issues,
    raise_if_invalid,
    time_parameter_issues,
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
    "days": 160,
    "dt": 1.0,
    "initial_infected": 10,
    "transmission_distance": 4.0,
    "frame_interval": 10,
    "seed": 42,
}


def _probability(rate, dt):
    """Probability of an event with constant rate during time dt."""
    return 1.0 - math.exp(-rate * dt)


def _reflect(coord, size):
    """Reflect a coordinate back into [0, size] at the domain boundaries."""
    period = 2.0 * size
    coord = math.fmod(coord, period)
    if coord < 0:
        coord += period
    if coord > size:
        coord = period - coord
    return coord


class Individual:
    """A single individual with position, health state and isolation status."""

    def __init__(self, x, y, state="S"):
        self.x = float(x)
        self.y = float(y)
        self.state = state  # "S" | "E" | "I" | "R"
        self.is_isolated = False
        self.isolation_time = 0.0  # days spent in the current isolation
        self.has_been_isolated = False  # each individual is isolated at most once

    def move(self, sigma, grid_size):
        """One Brownian motion step (one day); isolated individuals do not move."""
        if self.is_isolated:
            return
        self.x = _reflect(self.x + np.random.normal(0.0, sigma), grid_size)
        self.y = _reflect(self.y + np.random.normal(0.0, sigma), grid_size)

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression and isolation management.

        Parameters
        ----------
        sigma_rate : float
            Rate of progression E -> I (per day).
        gamma : float
            Recovery rate I -> R (per day).
        v1 : float
            Isolation rate for exposed individuals (per day).
        v2 : float
            Isolation rate for infectious individuals (per day).
        isolation_duration : float
            Length of an isolation episode in days.
        dt : float
            Time step in days.
        """
        if self.state == "E":
            if np.random.random() < _probability(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if np.random.random() < _probability(gamma, dt):
                self.state = "R"

        if self.state in ("E", "I") and not self.is_isolated and not self.has_been_isolated:
            rate = v1 if self.state == "E" else v2
            if rate > 0 and np.random.random() < _probability(rate, dt):
                self.is_isolated = True
                self.has_been_isolated = True
                self.isolation_time = 0.0

        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration or self.state == "R":
                self.is_isolated = False
                self.isolation_time = 0.0


class SpatialBrownianModel:
    """Spatial epidemic model driven by Brownian motion of individuals."""

    def __init__(self, config=None):
        self.config = dict(DEFAULT_CONFIG)
        self.config.update(config or {})
        for key, value in self.config.items():
            setattr(self, key, value)
        raise_if_invalid(self.validate(), "spatial Brownian")
        if self.seed is not None:
            np.random.seed(int(self.seed))
        self.individuals = self._create_individuals()
        self.history = None

    def validate(self):
        """Return the list of (issue_type, message) found in the parameters."""
        issues = []
        if not is_finite_number(self.grid_size) or self.grid_size <= 0:
            issues.append(("invalid_grid", f"grid_size must be positive, got {self.grid_size!r}"))
        if not is_positive_int(self.num_individuals):
            issues.append(("abnormal_population",
                           f"num_individuals must be a positive integer, got {self.num_individuals!r}"))
        elif not is_finite_number(self.initial_infected) or not (
                0 <= self.initial_infected <= self.num_individuals):
            issues.append(("abnormal_initial_condition",
                           f"initial_infected={self.initial_infected!r} must lie in [0, num_individuals]"))
        issues += nonnegative_issues({
            "sigma": self.sigma, "beta": self.beta, "sigma_rate": self.sigma_rate,
            "gamma": self.gamma, "v1": self.v1, "v2": self.v2,
        })
        if is_finite_number(self.beta) and self.beta > 1:
            issues.append(("out_of_range_parameter",
                           f"transmission probability beta={self.beta} must not exceed 1"))
        if not is_finite_number(self.transmission_distance) or self.transmission_distance <= 0:
            issues.append(("invalid_parameter",
                           f"transmission_distance must be > 0, got {self.transmission_distance!r}"))
        if not is_finite_number(self.isolation_duration) or self.isolation_duration <= 0:
            issues.append(("invalid_parameter",
                           f"isolation_duration must be > 0, got {self.isolation_duration!r}"))
        issues += time_parameter_issues(self.days, self.dt)
        return issues

    def _create_individuals(self):
        """Place individuals uniformly at random; mark initial infections as "I"."""
        count = int(self.num_individuals)
        xs = np.random.uniform(0.0, float(self.grid_size), count)
        ys = np.random.uniform(0.0, float(self.grid_size), count)
        individuals = [Individual(xs[i], ys[i], "S") for i in range(count)]
        chosen = np.random.choice(count, int(self.initial_infected), replace=False)
        for idx in chosen:
            individuals[idx].state = "I"
        return individuals

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals in grid units."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step using self.beta.

        Each susceptible individual is exposed by every non-isolated infectious
        individual with probability beta * max(0, 1 - d / threshold), where d is
        their distance.  Newly infected individuals become "E".  No movement or
        other state changes happen here.
        """
        infectious = [ind for ind in self.individuals if ind.state == "I" and not ind.is_isolated]
        susceptible = [ind for ind in self.individuals if ind.state == "S"]
        if not infectious or not susceptible or self.beta <= 0:
            return
        src = np.array([[ind.x, ind.y] for ind in infectious], dtype=float)
        tgt = np.array([[ind.x, ind.y] for ind in susceptible], dtype=float)
        new_infected = np.zeros(len(susceptible), dtype=bool)
        chunk = 500  # limit memory use of the pairwise distance matrix
        threshold = float(self.transmission_distance)
        for start in range(0, len(susceptible), chunk):
            block = tgt[start:start + chunk]
            diff = block[:, None, :] - src[None, :, :]
            dist = np.sqrt(np.sum(diff ** 2, axis=2))
            prob = float(self.beta) * np.clip(1.0 - dist / threshold, 0.0, 1.0)
            p_infect = 1.0 - np.prod(1.0 - prob, axis=1)
            new_infected[start:start + chunk] = np.random.random(len(block)) < p_infect
        for ind, flag in zip(susceptible, new_infected):
            if flag:
                ind.state = "E"

    def _snapshot(self, step):
        """Return a copy of positions and states for animation frames."""
        return {
            "day": step * float(self.dt),
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "state": np.array([ind.state for ind in self.individuals]),
            "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
        }

    def run_simulation(self):
        """Run the spatial simulation.

        Returns
        -------
        dict
            Arrays "time", "S", "E", "I", "R", "isolated", "cumulative_infected"
            (one value per step), "snapshots" (list of frame dicts), and
            "final_size" (total individuals ever infected).
        """
        raise_if_invalid(self.validate(), "spatial Brownian")
        dt = float(self.dt)
        steps = max(1, int(round(float(self.days) / dt)))
        frame_every = max(1, int(round(float(self.frame_interval) / dt)))
        counts = {key: [] for key in ("S", "E", "I", "R", "isolated")}
        snapshots = []

        def record():
            tally = Counter(ind.state for ind in self.individuals)
            for state in ("S", "E", "I", "R"):
                counts[state].append(tally.get(state, 0))
            counts["isolated"].append(sum(1 for ind in self.individuals if ind.is_isolated))

        record()
        snapshots.append(self._snapshot(0))
        for step in range(1, steps + 1):
            for ind in self.individuals:
                ind.move(float(self.sigma), float(self.grid_size))
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(float(self.sigma_rate), float(self.gamma), float(self.v1),
                                 float(self.v2), float(self.isolation_duration), dt)
            record()
            if step % frame_every == 0 or step == steps:
                snapshots.append(self._snapshot(step))

        history = {key: np.array(values, dtype=float) for key, values in counts.items()}
        history["time"] = np.arange(steps + 1, dtype=float) * dt
        total = float(self.num_individuals)
        history["cumulative_infected"] = total - history["S"]
        history["final_size"] = float(total - history["S"][-1])
        history["snapshots"] = snapshots
        self.history = history
        return history
