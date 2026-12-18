"""Agent-based SEIR model on a 2-D grid with Brownian motion and isolation."""

import math

import numpy as np
from scipy.spatial import cKDTree

from config import get_parameters
from validation import (
    require_int,
    require_nonnegative,
    require_positive,
    require_positive_int,
    require_probability,
)

STATES = ("S", "E", "I", "R")


def _reflect(value, upper):
    """Reflect a coordinate back into [0, upper] at the domain boundaries."""
    if upper <= 0:
        return 0.0
    period = 2.0 * upper
    folded = math.fmod(value, period)
    if folded < 0:
        folded += period
    if folded > upper:
        folded = period - folded
    return min(max(folded, 0.0), upper)


def _event_occurs(rate, dt):
    """Return True if a Poisson event with ``rate`` happens within ``dt`` days."""
    if rate <= 0:
        return False
    probability = 1.0 - math.exp(-rate * dt)
    return np.random.random() < probability


class Individual:
    """A single person located on the grid."""

    def __init__(self, x, y, state="S"):
        if state not in STATES:
            raise ValueError(f"state must be one of {STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """One Brownian motion step (one day); isolated individuals stay put."""
        if self.is_isolated or sigma <= 0:
            return
        dx, dy = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + dx, grid_size)
        self.y = _reflect(self.y + dy, grid_size)

    def _isolate(self):
        self.is_isolated = True
        self.isolation_time = 0.0

    def _release(self):
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression and isolation management.

        * E -> I with rate ``sigma_rate``
        * E is isolated with rate ``v1`` (exposed isolation)
        * I -> R with rate ``gamma``
        * I is isolated with rate ``v2`` (infectious isolation)
        * Isolation lasts ``isolation_duration`` days (or until recovery).
        """
        if dt <= 0:
            raise ValueError("dt must be positive")
        if self.state == "E":
            if _event_occurs(sigma_rate, dt):
                self.state = "I"
            elif not self.is_isolated and _event_occurs(v1, dt):
                self._isolate()
        elif self.state == "I":
            if _event_occurs(gamma, dt):
                self.state = "R"
            elif not self.is_isolated and _event_occurs(v2, dt):
                self._isolate()
        if self.is_isolated:
            self.isolation_time += dt
            if self.state == "R" or self.isolation_time >= isolation_duration:
                self._release()


class SpatialBrownianModel:
    """Spatial SEIR simulation with Brownian movement and isolation strategies.

    Infection: a susceptible, non-isolated individual with k infectious,
    non-isolated neighbours within ``radius`` becomes exposed with probability
    1 - (1 - beta)^k.
    """

    def __init__(self, config=None):
        cfg = get_parameters("spatial", config)
        self.grid_size = require_positive("grid_size", cfg["grid_size"])
        self.num_individuals = require_positive_int("num_individuals", cfg["num_individuals"])
        self.sigma = require_nonnegative("sigma", cfg["sigma"])
        self.beta = require_probability("beta", cfg["beta"])
        self.radius = require_positive("radius", cfg["radius"])
        self.sigma_rate = require_nonnegative("sigma_rate", cfg["sigma_rate"])
        self.gamma = require_nonnegative("gamma", cfg["gamma"])
        self.v1 = require_nonnegative("v1", cfg["v1"])
        self.v2 = require_nonnegative("v2", cfg["v2"])
        self.isolation_duration = require_positive("isolation_duration", cfg["isolation_duration"])
        self.days = require_positive("days", cfg["days"])
        self.dt = require_positive("dt", cfg["dt"])
        self.initial_infected = require_int("initial_infected", cfg["initial_infected"], 0)
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.frame_interval = require_positive_int("frame_interval", cfg.get("frame_interval", 10))
        self.seed = None if cfg.get("seed") is None else require_int("seed", cfg["seed"], 0)
        for key, value in cfg.items():
            if not hasattr(self, key):
                setattr(self, key, value)
        self.config = cfg
        self._initialise_population()

    def _initialise_population(self):
        """Place individuals uniformly at random and seed the initial infections."""
        if self.seed is not None:
            np.random.seed(self.seed)
        xs = np.random.uniform(0.0, self.grid_size, self.num_individuals)
        ys = np.random.uniform(0.0, self.grid_size, self.num_individuals)
        infected = set(
            np.random.choice(self.num_individuals, size=self.initial_infected, replace=False).tolist()
        )
        self.individuals = [
            Individual(xs[i], ys[i], "I" if i in infected else "S")
            for i in range(self.num_individuals)
        ]

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals in grid units."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step: infected susceptibles become exposed.

        Only non-isolated individuals take part in transmission. Neighbour
        counts use a k-d tree equivalent to ``calculate_distance <= radius``.
        """
        susceptible = [ind for ind in self.individuals if ind.state == "S" and not ind.is_isolated]
        infectious = [ind for ind in self.individuals if ind.state == "I" and not ind.is_isolated]
        if not susceptible or not infectious or self.beta == 0:
            return
        inf_pos = np.array([[ind.x, ind.y] for ind in infectious])
        sus_pos = np.array([[ind.x, ind.y] for ind in susceptible])
        tree = cKDTree(inf_pos)
        contacts = tree.query_ball_point(sus_pos, r=self.radius, return_length=True)
        probabilities = 1.0 - (1.0 - self.beta) ** np.asarray(contacts, dtype=float)
        draws = np.random.random(len(susceptible)) < probabilities
        for individual, hit in zip(susceptible, draws):
            if hit:
                individual.state = "E"

    def _snapshot(self):
        """Return states, isolation flags and coordinates of all individuals."""
        states = np.array([ind.state for ind in self.individuals])
        isolated = np.array([ind.is_isolated for ind in self.individuals], dtype=bool)
        xs = np.array([ind.x for ind in self.individuals])
        ys = np.array([ind.y for ind in self.individuals])
        return states, isolated, xs, ys

    def _record(self, step, time_value, history, frames):
        """Store population counts and, periodically, an animation frame."""
        states, isolated, xs, ys = self._snapshot()
        for state in STATES:
            history[state][step] = np.count_nonzero(states == state)
        history["isolated"][step] = np.count_nonzero(isolated)
        if step % self.frame_interval == 0:
            frames.append({
                "day": float(time_value), "x": xs, "y": ys,
                "state": states, "isolated": isolated,
            })

    def run_simulation(self):
        """Run the simulation.

        Returns a dict with arrays ``time``, ``S``, ``E``, ``I``, ``R``,
        ``isolated`` (counts per day) and ``frames`` (list of snapshots).
        """
        steps = int(round(self.days / self.dt))
        if steps < 1:
            raise ValueError("simulation must contain at least one step")
        time = np.arange(steps + 1, dtype=float) * self.dt
        history = {state: np.zeros(steps + 1) for state in STATES}
        history["isolated"] = np.zeros(steps + 1)
        frames = []
        self._record(0, time[0], history, frames)
        for step in range(1, steps + 1):
            self.transmission_step()
            for individual in self.individuals:
                individual.update_state(
                    self.sigma_rate, self.gamma, self.v1, self.v2,
                    self.isolation_duration, self.dt,
                )
                individual.move(self.sigma, self.grid_size)
            self._record(step, time[step], history, frames)
        return {
            "time": time,
            "S": history["S"],
            "E": history["E"],
            "I": history["I"],
            "R": history["R"],
            "isolated": history["isolated"],
            "frames": frames,
        }
