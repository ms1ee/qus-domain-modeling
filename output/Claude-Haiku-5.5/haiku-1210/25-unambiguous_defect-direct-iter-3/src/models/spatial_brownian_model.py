"""Spatial SEIR-type model with Brownian motion and isolation strategies.

Individuals live on a square grid, perform independent Brownian steps,
and infect susceptible neighbours within a transmission distance.
"""

import logging
import math

import numpy as np
from scipy.spatial import cKDTree

from models.numerics import check_number, check_time_settings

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
    "days": 100,
    "dt": 1.0,
    "initial_infected": 10,
    "transmission_distance": 4.0,
    "frame_interval": 10,
}


def _event_probability(rate, dt):
    """Probability that a Poisson event with ``rate`` occurs within ``dt``."""
    return 1.0 - math.exp(-max(rate, 0.0) * dt)


def _reflect(position, upper):
    """Reflect a coordinate back into [0, upper] at the boundaries."""
    if position < 0.0:
        position = -position
    if position > upper:
        position = 2.0 * upper - position
    return min(max(position, 0.0), upper)


class Individual:
    """A single agent with position, epidemic state and isolation status."""

    def __init__(self, x, y, state):
        """Create an individual.

        Raises:
            ValueError: If ``state`` is not one of S, E, I, R.
        """
        if state not in VALID_STATES:
            raise ValueError(f"invalid state {state!r}; expected one of {VALID_STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """Perform one Brownian motion step; isolated individuals stay put."""
        if self.is_isolated or sigma <= 0:
            return
        dx, dy = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + float(dx), grid_size)
        self.y = _reflect(self.y + float(dy), grid_size)

    def _release(self):
        """End any isolation episode."""
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression and isolation management.

        Args:
            sigma_rate: E -> I rate.
            gamma: I -> R recovery rate.
            v1: Isolation rate for exposed individuals.
            v2: Isolation rate for infectious individuals.
            isolation_duration: Days of isolation before release.
            dt: Time step length in days.
        """
        if self.state == "E":
            if np.random.random() < _event_probability(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if np.random.random() < _event_probability(gamma, dt):
                self.state = "R"
                self._release()
                return

        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release()
        elif self.state in ("E", "I"):
            rate = v1 if self.state == "E" else v2
            if np.random.random() < _event_probability(rate, dt):
                self.is_isolated = True
                self.isolation_time = 0.0


class SpatialBrownianModel:
    """Agent-based spatial epidemic model driven by Brownian motion."""

    def __init__(self, config=None):
        """Create the model and its individuals.

        Raises:
            ValueError: On invalid configuration values.
        """
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.config = cfg
        self.grid_size = check_number("grid_size", cfg["grid_size"], minimum=0, strict=True)
        self.num_individuals = int(check_number("num_individuals", cfg["num_individuals"], minimum=1))
        self.sigma = check_number("sigma", cfg["sigma"], minimum=0)
        self.beta = check_number("beta", cfg["beta"], minimum=0)
        if self.beta > 1.0:
            raise ValueError(f"beta is a per-contact probability and must be <= 1, got {self.beta}")
        self.sigma_rate = check_number("sigma_rate", cfg["sigma_rate"], minimum=0)
        self.gamma = check_number("gamma", cfg["gamma"], minimum=0)
        self.v1 = check_number("v1", cfg["v1"], minimum=0)
        self.v2 = check_number("v2", cfg["v2"], minimum=0)
        self.isolation_duration = check_number("isolation_duration", cfg["isolation_duration"], minimum=0)
        self.days, self.dt = check_time_settings(cfg["days"], cfg["dt"])
        self.initial_infected = int(check_number("initial_infected", cfg["initial_infected"], minimum=0))
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.transmission_distance = check_number(
            "transmission_distance", cfg["transmission_distance"], minimum=0, strict=True
        )
        self.frame_interval = max(1, int(cfg["frame_interval"]))
        for key, value in cfg.items():
            if not hasattr(self, key):
                setattr(self, key, value)
        self.individuals = self._create_individuals()

    def _create_individuals(self):
        """Place individuals uniformly at random; the first ones are infectious."""
        individuals = []
        for index in range(self.num_individuals):
            x = np.random.uniform(0.0, self.grid_size)
            y = np.random.uniform(0.0, self.grid_size)
            state = "I" if index < self.initial_infected else "S"
            individuals.append(Individual(x, y, state))
        return individuals

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals."""
        return float(math.hypot(ind1.x - ind2.x, ind1.y - ind2.y))

    def transmission_step(self):
        """Infect susceptibles near infectious (non-isolated) individuals.

        Each susceptible with k infectious neighbours within
        ``transmission_distance`` becomes exposed with probability
        1 - (1 - beta)^k. Returns the number of new exposures.
        """
        infectious = [ind for ind in self.individuals if ind.state == "I" and not ind.is_isolated]
        susceptible = [ind for ind in self.individuals if ind.state == "S"]
        if not infectious or not susceptible:
            return 0
        inf_points = np.array([[ind.x, ind.y] for ind in infectious])
        sus_points = np.array([[ind.x, ind.y] for ind in susceptible])
        tree = cKDTree(inf_points)
        counts = tree.query_ball_point(
            sus_points, r=self.transmission_distance, return_length=True
        )
        counts = np.asarray(counts, dtype=float)
        probabilities = 1.0 - (1.0 - self.beta) ** counts
        draws = np.random.random(len(susceptible)) < probabilities
        new_exposed = 0
        for ind, infected in zip(susceptible, draws):
            if infected:
                ind.state = "E"
                new_exposed += 1
        return new_exposed

    def _count_states(self):
        """Return counts of each state and of isolated individuals."""
        counts = {state: 0 for state in VALID_STATES}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        counts["isolated"] = isolated
        return counts

    def run_simulation(self, frame_callback=None):
        """Run the spatial simulation.

        Args:
            frame_callback: Optional callable ``f(day, individuals)`` invoked
                at day 0 and every ``frame_interval`` days.

        Returns:
            dict of arrays: "time", "S", "E", "I", "R", "isolated", "new_infections".
        """
        steps = max(1, int(round(self.days / self.dt)))
        records = {key: [] for key in ("time", "S", "E", "I", "R", "isolated", "new_infections")}

        def record(time_value, new_count):
            counts = self._count_states()
            records["time"].append(time_value)
            records["S"].append(counts["S"])
            records["E"].append(counts["E"])
            records["I"].append(counts["I"])
            records["R"].append(counts["R"])
            records["isolated"].append(counts["isolated"])
            records["new_infections"].append(new_count)

        record(0.0, 0)
        if frame_callback is not None:
            frame_callback(0, self.individuals)
        for step in range(1, steps + 1):
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            new_count = self.transmission_step()
            for ind in self.individuals:
                ind.update_state(
                    self.sigma_rate,
                    self.gamma,
                    self.v1,
                    self.v2,
                    self.isolation_duration,
                    self.dt,
                )
            record(step * self.dt, new_count)
            if frame_callback is not None and step % self.frame_interval == 0:
                frame_callback(step, self.individuals)
        return {key: np.asarray(values, dtype=float) for key, values in records.items()}
