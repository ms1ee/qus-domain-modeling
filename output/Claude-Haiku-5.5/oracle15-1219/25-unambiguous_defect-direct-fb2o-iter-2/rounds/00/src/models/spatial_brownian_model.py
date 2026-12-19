"""Spatial SEIR-type model with Brownian motion and isolation strategies.

Individuals perform two-dimensional Brownian motion on a square grid.
Infection happens between susceptible and infectious individuals within a
transmission distance; isolated individuals neither move nor transmit.
"""

import math

import numpy as np
from scipy.spatial import cKDTree

from config import get_model_config
from validation import (
    require_days,
    require_finite,
    require_non_negative,
    require_positive,
    require_time_step,
)

VALID_STATES = ("S", "E", "I", "R")


def _reflect(coord, grid_size):
    """Reflect a coordinate back into [0, grid_size] at the boundary."""
    if coord < 0.0:
        coord = -coord
    if coord > grid_size:
        coord = 2.0 * grid_size - coord
    return min(max(coord, 0.0), grid_size)


def _event_probability(rate, dt):
    """Probability that a Poisson event with the given rate occurs in dt."""
    return 1.0 - math.exp(-max(rate, 0.0) * dt)


class Individual:
    """A single agent with a position, an epidemiological state and isolation flags."""

    def __init__(self, x, y, state="S"):
        if state not in VALID_STATES:
            raise ValueError(f"invalid state '{state}', expected one of {VALID_STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """One Brownian motion step (one day). Isolated individuals stay put."""
        if self.is_isolated:
            return
        self.x = _reflect(self.x + np.random.normal(0.0, sigma), grid_size)
        self.y = _reflect(self.y + np.random.normal(0.0, sigma), grid_size)

    def isolate(self):
        """Place the individual in isolation."""
        self.is_isolated = True
        self.isolation_time = 0.0

    def release(self):
        """Remove the individual from isolation."""
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of state progression and isolation management.

        sigma_rate: E -> I rate; gamma: I -> R rate;
        v1: isolation rate of exposed individuals; v2: isolation rate of
        infectious individuals; isolation lasts ``isolation_duration`` days.
        """
        if self.state == "E":
            if np.random.random() < _event_probability(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if np.random.random() < _event_probability(gamma, dt):
                self.state = "R"
                self.release()
                return

        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.release()
        elif self.state == "E" and v1 > 0:
            if np.random.random() < _event_probability(v1, dt):
                self.isolate()
        elif self.state == "I" and v2 > 0:
            if np.random.random() < _event_probability(v2, dt):
                self.isolate()


class SpatialBrownianModel:
    """Agent-based spatial epidemic model driven by Brownian motion."""

    def __init__(self, config=None):
        cfg = get_model_config("spatial", config)
        for key, value in cfg.items():
            setattr(self, key, value)

        self.grid_size = require_positive("grid_size", self.grid_size)
        self.num_individuals = int(require_positive("num_individuals", self.num_individuals))
        self.sigma = require_non_negative("sigma", self.sigma)
        self.beta = require_non_negative("beta", self.beta)
        self.sigma_rate = require_non_negative("sigma_rate", self.sigma_rate)
        self.gamma = require_non_negative("gamma", self.gamma)
        self.v1 = require_non_negative("v1", self.v1)
        self.v2 = require_non_negative("v2", self.v2)
        self.isolation_duration = require_non_negative(
            "isolation_duration", self.isolation_duration
        )
        self.days = require_days(self.days)
        self.dt = require_time_step(self.dt)
        self.initial_infected = int(
            require_non_negative("initial_infected", self.initial_infected)
        )
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.transmission_distance = require_positive(
            "transmission_distance", self.transmission_distance
        )
        require_finite("frame_interval", getattr(self, "frame_interval", 1))
        if getattr(self, "seed", None) is not None:
            np.random.seed(int(self.seed))

        self.snapshots = []
        self.individuals = self._initialize_individuals()

    def _initialize_individuals(self):
        """Place individuals uniformly at random and seed the initial infections."""
        n = self.num_individuals
        xs = np.random.uniform(0.0, self.grid_size, n)
        ys = np.random.uniform(0.0, self.grid_size, n)
        states = ["S"] * n
        for idx in np.random.choice(n, self.initial_infected, replace=False):
            states[idx] = "I"
        return [Individual(xs[i], ys[i], states[i]) for i in range(n)]

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals in grid units."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step: susceptibles near infectious individuals become E.

        Each susceptible has infection probability 1 - exp(-beta * k), where k
        is the number of non-isolated infectious individuals within the
        transmission distance. Returns the number of new exposures.
        """
        infectious = [
            ind for ind in self.individuals if ind.state == "I" and not ind.is_isolated
        ]
        susceptible = [
            ind for ind in self.individuals if ind.state == "S" and not ind.is_isolated
        ]
        if not infectious or not susceptible or self.beta == 0:
            return 0
        inf_pts = np.array([(ind.x, ind.y) for ind in infectious], dtype=float)
        sus_pts = np.array([(ind.x, ind.y) for ind in susceptible], dtype=float)
        tree = cKDTree(inf_pts)
        counts = np.asarray(
            tree.query_ball_point(sus_pts, r=self.transmission_distance,
                                  return_length=True),
            dtype=float,
        )
        probs = 1.0 - np.exp(-self.beta * counts)
        infected = np.random.random(len(susceptible)) < probs
        new_cases = 0
        for ind, flag in zip(susceptible, infected):
            if flag:
                ind.state = "E"
                new_cases += 1
        return new_cases

    def _record(self, day, history, new_infections):
        """Store daily counts and a snapshot of positions for animation."""
        states = np.array([ind.state for ind in self.individuals])
        isolated = np.array([ind.is_isolated for ind in self.individuals], dtype=bool)
        xs = np.array([ind.x for ind in self.individuals])
        ys = np.array([ind.y for ind in self.individuals])
        history["S"].append(int(np.sum(states == "S")))
        history["E"].append(int(np.sum(states == "E")))
        history["I"].append(int(np.sum(states == "I")))
        history["R"].append(int(np.sum(states == "R")))
        history["isolated"].append(int(np.sum(isolated)))
        history["new_infections"].append(int(new_infections))
        self.snapshots.append(
            {"day": day, "x": xs, "y": ys, "states": states, "isolated": isolated}
        )

    def run_simulation(self):
        """Run the simulation for ``days`` days.

        Returns a dict with per-day arrays "time", "S", "E", "I", "R",
        "isolated" and "new_infections". Snapshots are kept in ``self.snapshots``.
        """
        self.snapshots = []
        history = {key: [] for key in ("S", "E", "I", "R", "isolated", "new_infections")}
        self._record(0, history, 0)
        for day in range(1, self.days + 1):
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            new_cases = self.transmission_step()
            for ind in self.individuals:
                ind.update_state(
                    self.sigma_rate, self.gamma, self.v1, self.v2,
                    self.isolation_duration, self.dt,
                )
            self._record(day, history, new_cases)

        result = {key: np.asarray(value, dtype=float) for key, value in history.items()}
        result["time"] = np.arange(self.days + 1, dtype=float)
        return result
