"""Spatial SEIR-type model on a 2-D grid with Brownian motion of individuals.

Each day every individual performs a Brownian step (unless isolated), new
infections are drawn from proximity-weighted contacts with infectious individuals,
and the disease state and isolation status are updated.
"""

import math
import random

import numpy as np

from config import DEFAULT_SPATIAL_CONFIG, merge_config
from validation import (
    check_count,
    check_days,
    check_dt,
    check_non_negative,
    check_positive,
    check_probability,
)

STATES = ("S", "E", "I", "R")


def _reflect(position, upper):
    """Reflect a coordinate back into [0, upper] at the grid boundary."""
    if position < 0.0:
        position = -position
    if position > upper:
        position = 2.0 * upper - position
    return min(max(position, 0.0), upper)


def _event_occurs(rate, dt):
    """Return True when a Poisson event with the given rate occurs in time dt."""
    if rate <= 0.0:
        return False
    return random.random() < 1.0 - math.exp(-rate * dt)


class Individual:
    """A single agent with a position, a disease state and an isolation status."""

    def __init__(self, x, y, state="S"):
        """Create an individual.

        Args:
            x, y: float coordinates on the grid.
            state: one of "S", "E", "I", "R".

        Raises:
            ValueError: if the state is not recognised.
        """
        if state not in STATES:
            raise ValueError(f"state must be one of {STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """Perform one Brownian motion step; isolated individuals stay still."""
        if self.is_isolated:
            return
        self.x = _reflect(self.x + random.gauss(0.0, sigma), grid_size)
        self.y = _reflect(self.y + random.gauss(0.0, sigma), grid_size)

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """Advance disease state and isolation by one time step of length dt.

        Args:
            sigma_rate: E -> I progression rate.
            gamma: I -> R recovery rate.
            v1: isolation rate for exposed individuals.
            v2: isolation rate for infectious individuals.
            isolation_duration: length of an isolation period (days).
            dt: time step (days). isolation_time grows by dt while isolated.
        """
        if self.state == "E" and _event_occurs(sigma_rate, dt):
            self.state = "I"
        elif self.state == "I" and _event_occurs(gamma, dt):
            self.state = "R"
            self._end_isolation()

        if self.state in ("E", "I") and not self.is_isolated:
            isolation_rate = v1 if self.state == "E" else v2
            if _event_occurs(isolation_rate, dt):
                self.is_isolated = True
                self.isolation_time = 0.0

        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._end_isolation()

    def _end_isolation(self):
        """Release the individual from isolation."""
        self.is_isolated = False
        self.isolation_time = 0.0


class SpatialBrownianModel:
    """Agent-based spatial epidemic model with Brownian movement and isolation."""

    def __init__(self, config=None):
        """Create the population and validate parameters.

        Args:
            config: optional dict overriding DEFAULT_SPATIAL_CONFIG. Every config value
                is also available as an attribute with the same name. An integer
                "seed" value seeds the random module for reproducibility.

        Raises:
            ValueError: if any parameter is invalid.
        """
        cfg = merge_config(DEFAULT_SPATIAL_CONFIG, config)
        for key, value in cfg.items():
            setattr(self, key, value)
        self.config = cfg
        self.grid_size = check_positive("grid_size", cfg["grid_size"])
        self.num_individuals = check_count("num_individuals", cfg["num_individuals"], 1)
        self.sigma = check_non_negative("sigma", cfg["sigma"])
        self.beta = check_probability("beta", cfg["beta"])
        self.transmission_distance = check_positive(
            "transmission_distance", cfg["transmission_distance"]
        )
        self.sigma_rate = check_non_negative("sigma_rate", cfg["sigma_rate"])
        self.gamma = check_non_negative("gamma", cfg["gamma"])
        self.v1 = check_non_negative("v1", cfg["v1"])
        self.v2 = check_non_negative("v2", cfg["v2"])
        self.isolation_duration = check_non_negative(
            "isolation_duration", cfg["isolation_duration"]
        )
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])
        self.initial_infected = check_count("initial_infected", cfg["initial_infected"], 0)
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        seed = cfg.get("seed")
        if seed is not None:
            random.seed(seed)
        self.individuals = self._create_population()
        self.history = None

    def _create_population(self):
        """Place individuals uniformly on the grid and seed the initial infections."""
        population = [
            Individual(
                random.uniform(0.0, self.grid_size),
                random.uniform(0.0, self.grid_size),
                "S",
            )
            for _ in range(self.num_individuals)
        ]
        for individual in random.sample(population, self.initial_infected):
            individual.state = "I"
        return population

    def calculate_distance(self, ind1, ind2):
        """Return the Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """Infect susceptibles according to proximity to infectious individuals.

        For a susceptible at distance d from an infectious individual (d < the
        transmission distance) the per-pair probability is beta * (1 - d / distance).
        Isolated individuals neither transmit nor receive infection. Newly infected
        individuals become "E" and do not transmit in the same step.
        """
        susceptible = [
            ind for ind in self.individuals if ind.state == "S" and not ind.is_isolated
        ]
        infectious = [
            ind for ind in self.individuals if ind.state == "I" and not ind.is_isolated
        ]
        if not susceptible or not infectious or self.beta == 0.0:
            return
        sx = np.array([ind.x for ind in susceptible])
        sy = np.array([ind.y for ind in susceptible])
        ix = np.array([ind.x for ind in infectious])
        iy = np.array([ind.y for ind in infectious])
        distance = np.hypot(sx[:, None] - ix[None, :], sy[:, None] - iy[None, :])
        within = distance < self.transmission_distance
        pair_prob = np.where(
            within,
            self.beta * (1.0 - distance / self.transmission_distance),
            0.0,
        )
        p_infect = 1.0 - np.prod(1.0 - pair_prob, axis=1)
        for individual, probability in zip(susceptible, p_infect):
            if probability > 0.0 and random.random() < probability:
                individual.state = "E"

    def _record(self, history, day):
        """Append today's state counts to the history dictionary."""
        counts = {state: 0 for state in STATES}
        isolated = 0
        for individual in self.individuals:
            counts[individual.state] += 1
            if individual.is_isolated:
                isolated += 1
        history["time"].append(day)
        for state in STATES:
            history[state].append(counts[state])
        history["isolated"].append(isolated)

    def _snapshot(self):
        """Return the current positions, states and isolation flags as arrays."""
        return {
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "state": np.array([ind.state for ind in self.individuals]),
            "isolated": np.array([ind.is_isolated for ind in self.individuals]),
        }

    def run_simulation(self):
        """Run the spatial simulation for ``days`` days.

        Returns:
            dict with numpy arrays "time", "S", "E", "I", "R", "isolated" (counts per
            day, length days+1) and "snapshots" (list of per-day position/state dicts).
        """
        updates_per_day = max(1, int(round(1.0 / self.dt)))
        history = {"time": [], "S": [], "E": [], "I": [], "R": [], "isolated": []}
        snapshots = []
        self._record(history, 0)
        snapshots.append(self._snapshot())
        for day in range(1, self.days + 1):
            for individual in self.individuals:
                individual.move(self.sigma, self.grid_size)
            self.transmission_step()
            for _ in range(updates_per_day):
                for individual in self.individuals:
                    individual.update_state(
                        self.sigma_rate,
                        self.gamma,
                        self.v1,
                        self.v2,
                        self.isolation_duration,
                        self.dt,
                    )
            self._record(history, day)
            snapshots.append(self._snapshot())
        self.history = {key: np.asarray(values) for key, values in history.items()}
        result = dict(self.history)
        result["snapshots"] = snapshots
        return result
