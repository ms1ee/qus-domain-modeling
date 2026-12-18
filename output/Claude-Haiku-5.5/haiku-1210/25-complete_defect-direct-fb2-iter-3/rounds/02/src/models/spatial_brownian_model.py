"""Spatial SEIR model on a 2-D grid with Brownian motion and isolation.

Each individual performs a reflected Brownian motion on a square grid. The
probability of infection from an infectious neighbour follows a Gaussian
distance kernel whose width is the Brownian motion intensity sigma:

    p_ij = beta * exp(-d_ij^2 / (2 * sigma^2))

Individuals in the exposed or infectious states may be placed in isolation;
isolated individuals stop moving and neither transmit nor receive infection
until they are released after ``isolation_duration``.
"""

import math

import numpy as np

from validation import (require_finite, require_non_negative,
                        require_positive, require_positive_int)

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
    "isolation_duration": 14.0,
    "days": 100,
    "dt": 1.0,
    "initial_infected": 5,
    "kernel_scale": 2.0,
    "seed": None,
}


def _reflect(position, upper):
    """Reflect a coordinate back into the interval [0, upper]."""
    period = 2.0 * upper
    folded = math.fmod(position, period)
    if folded < 0:
        folded += period
    return folded if folded <= upper else period - folded


class Individual:
    """A single agent with a 2-D position, disease state and isolation flag."""

    def __init__(self, x, y, state):
        if state not in VALID_STATES:
            raise ValueError(f"state must be one of {VALID_STATES}, "
                             f"got {state!r}")
        self.x = require_finite("x", x)
        self.y = require_finite("y", y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0
        # State in which the individual was last released from isolation;
        # prevents immediate re-isolation within the same disease state.
        self.released_in_state = None

    def move(self, sigma, grid_size):
        """Perform one Brownian motion step; isolated individuals stay put."""
        if self.is_isolated:
            return
        sigma = require_non_negative("sigma", sigma)
        dx, dy = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + dx, float(grid_size))
        self.y = _reflect(self.y + dy, float(grid_size))

    def _release(self):
        """End the current isolation episode."""
        self.is_isolated = False
        self.isolation_time = 0.0
        self.released_in_state = self.state

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """Advance isolation and disease progression by one time step.

        sigma_rate is the E -> I rate, gamma the I -> R rate, v1 and v2 the
        isolation rates for exposed and infectious individuals, and
        isolation_duration the length of an isolation episode in days.
        """
        step = require_positive("dt", dt)
        if self.is_isolated:
            self.isolation_time += step
            if self.isolation_time >= isolation_duration:
                self._release()
        if (not self.is_isolated and self.state in ("E", "I")
                and self.released_in_state != self.state):
            rate = v1 if self.state == "E" else v2
            if rate > 0 and np.random.random() < 1.0 - math.exp(-rate * step):
                self.is_isolated = True
                self.isolation_time = 0.0
        if self.state == "E":
            if np.random.random() < 1.0 - math.exp(-sigma_rate * step):
                self.state = "I"
        elif self.state == "I":
            if np.random.random() < 1.0 - math.exp(-gamma * step):
                self.state = "R"
        if self.state == "R" and self.is_isolated:
            self._release()


class SpatialBrownianModel:
    """Agent-based spatial SEIR model driven by Brownian motion."""

    def __init__(self, config=None):
        user = dict(config or {})
        cfg = {**DEFAULT_CONFIG, **user}
        self.grid_size = require_positive("grid_size", cfg["grid_size"])
        self.num_individuals = require_positive_int(
            "num_individuals", cfg["num_individuals"])
        self.sigma = require_non_negative("sigma", cfg["sigma"])
        self.beta = require_non_negative("beta", cfg["beta"])
        if self.beta > 1.0:
            raise ValueError("beta is a probability and must not exceed 1")
        self.sigma_rate = require_non_negative("sigma_rate", cfg["sigma_rate"])
        self.gamma = require_non_negative("gamma", cfg["gamma"])
        self.v1 = require_non_negative("v1", cfg["v1"])
        self.v2 = require_non_negative("v2", cfg["v2"])
        self.isolation_duration = require_positive(
            "isolation_duration", cfg["isolation_duration"])
        self.days = require_positive_int("days", cfg["days"])
        self.dt = require_positive("dt", cfg["dt"])
        self.initial_infected = int(require_non_negative(
            "initial_infected", cfg["initial_infected"]))
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.kernel_scale = require_positive("kernel_scale",
                                             cfg["kernel_scale"])
        self.seed = cfg["seed"]
        if self.seed is not None:
            np.random.seed(int(self.seed))
        self.individuals = self._create_population()

    def _create_population(self):
        """Place individuals uniformly at random; the first are infectious."""
        positions = np.random.uniform(0.0, self.grid_size,
                                      size=(self.num_individuals, 2))
        population = []
        for k in range(self.num_individuals):
            state = "I" if k < self.initial_infected else "S"
            population.append(Individual(positions[k, 0], positions[k, 1],
                                         state))
        return population

    def calculate_distance(self, ind1, ind2):
        """Return the Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_probability(self, distance):
        """Per-contact infection probability at distance d.

        Returns beta * exp(-d^2 / (2 * sigma^2)). With sigma == 0 the kernel
        is a point mass: beta at d == 0 and zero elsewhere.
        """
        d = float(distance)
        if self.sigma == 0:
            return float(self.beta) if d == 0 else 0.0
        return float(self.beta * math.exp(-d * d / (2.0 * self.sigma ** 2)))

    def transmission_step(self):
        """Apply one infection step; returns the number of new exposures.

        Each susceptible, non-isolated individual is infected by each
        infectious, non-isolated individual with probability p_ij, combined
        over all infectious sources as 1 - prod(1 - p_ij).
        """
        susceptible = [i for i in self.individuals
                       if i.state == "S" and not i.is_isolated]
        infectious = [i for i in self.individuals
                      if i.state == "I" and not i.is_isolated]
        if not susceptible or not infectious:
            return 0
        s_xy = np.array([[i.x, i.y] for i in susceptible])
        i_xy = np.array([[i.x, i.y] for i in infectious])
        d2 = ((s_xy[:, None, :] - i_xy[None, :, :]) ** 2).sum(axis=2)
        if self.sigma == 0:
            prob = np.where(d2 == 0, self.beta, 0.0)
        else:
            prob = self.beta * np.exp(-d2 / (2.0 * self.sigma ** 2))
        prob = np.clip(prob, 0.0, 1.0 - 1e-12)
        survival = np.exp(np.log1p(-prob).sum(axis=1))
        infection_prob = 1.0 - survival
        draws = np.random.random(len(susceptible)) < infection_prob
        new_cases = 0
        for individual, infected in zip(susceptible, draws):
            if infected:
                individual.state = "E"
                new_cases += 1
        return new_cases

    def _counts(self):
        """Return compartment counts at the current time."""
        states = np.array([i.state for i in self.individuals])
        isolated = sum(1 for i in self.individuals if i.is_isolated)
        return {
            "S": int(np.sum(states == "S")),
            "E": int(np.sum(states == "E")),
            "I": int(np.sum(states == "I")),
            "R": int(np.sum(states == "R")),
            "isolated": int(isolated),
        }

    def snapshot(self, day):
        """Return positions and states of all individuals on a given day."""
        return {
            "day": int(day),
            "x": np.array([i.x for i in self.individuals]),
            "y": np.array([i.y for i in self.individuals]),
            "state": np.array([i.state for i in self.individuals]),
            "isolated": np.array([i.is_isolated for i in self.individuals]),
        }

    def run_simulation(self, snapshot_days=None):
        """Simulate the epidemic and return time series and snapshots.

        Returns a dict with arrays "time", "S", "E", "I", "R", "isolated" and
        a "snapshots" dict mapping whole days to position snapshots.
        """
        steps = int(round(self.days / self.dt))
        if steps < 1:
            raise ValueError("days / dt must yield at least one time step")
        wanted = {int(d) for d in (snapshot_days or [])}
        records = {"time": [], "S": [], "E": [], "I": [], "R": [],
                   "isolated": []}
        snapshots = {}

        def record(t):
            counts = self._counts()
            records["time"].append(t)
            for key in ("S", "E", "I", "R", "isolated"):
                records[key].append(counts[key])

        record(0.0)
        if 0 in wanted:
            snapshots[0] = self.snapshot(0)
        for step in range(1, steps + 1):
            for individual in self.individuals:
                individual.move(self.sigma, self.grid_size)
            self.transmission_step()
            for individual in self.individuals:
                individual.update_state(self.sigma_rate, self.gamma,
                                        self.v1, self.v2,
                                        self.isolation_duration, self.dt)
            t = step * self.dt
            record(t)
            day = int(round(t))
            if day in wanted and abs(t - day) < 1e-9 and day not in snapshots:
                snapshots[day] = self.snapshot(day)
        result = {key: np.asarray(val, dtype=float)
                  for key, val in records.items()}
        result["snapshots"] = snapshots
        return result
