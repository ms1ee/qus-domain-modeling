"""Spatial SEIR-type model with Brownian motion and isolation.

Individuals live on a square grid of side ``grid_size``. Each day they:
  1. may infect nearby susceptibles (probability decays with distance),
  2. progress through E -> I -> R and enter or leave isolation,
  3. perform a Brownian motion step (isolated individuals stay still).
"""

import math
import random

import numpy as np

from settings import (
    SPATIAL_CONFIG,
    check_count,
    check_days,
    check_nonnegative,
    check_positive,
    check_probability,
    check_time_step,
    merge_config,
)

VALID_STATES = ("S", "E", "I", "R")


def _reflect(value, upper):
    """Reflect a coordinate back into [0, upper] at the grid boundary."""
    if value < 0.0:
        value = -value
    if value > upper:
        value = 2.0 * upper - value
    return min(max(value, 0.0), upper)


def _event_probability(rate, dt):
    """Probability that an event with exponential rate ``rate`` occurs in dt."""
    return -math.expm1(-rate * dt)


class Individual:
    """One person on the spatial grid."""

    def __init__(self, x, y, state):
        """Create an individual at (x, y) with infection state S, E, I or R."""
        if state not in VALID_STATES:
            raise ValueError(f"state must be one of {VALID_STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0
        self.has_been_isolated = False

    def move(self, sigma, grid_size):
        """Perform one Brownian motion step (one day) with intensity ``sigma``.

        Isolated individuals do not move. Positions are reflected at the
        grid boundaries.
        """
        if self.is_isolated:
            return
        self.x = _reflect(self.x + random.gauss(0.0, sigma), grid_size)
        self.y = _reflect(self.y + random.gauss(0.0, sigma), grid_size)

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """Advance the individual by one time step ``dt`` (days).

        sigma_rate : E -> I rate.
        gamma      : I -> R rate.
        v1         : isolation rate for exposed (E) individuals.
        v2         : isolation rate for infectious (I) individuals.
        isolation_duration : days an individual stays isolated.
        isolation_time grows by dt per call while isolated.
        """
        if self.state == "R":
            self._end_isolation()
            return

        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._end_isolation()

        if self.state == "E":
            if random.random() < _event_probability(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if random.random() < _event_probability(gamma, dt):
                self.state = "R"
                self._end_isolation()
                return

        # Isolation entry: each person is isolated at most once.
        if not self.is_isolated and not self.has_been_isolated and self.state in ("E", "I"):
            rate = v1 if self.state == "E" else v2
            if random.random() < _event_probability(rate, dt):
                self.is_isolated = True
                self.has_been_isolated = True
                self.isolation_time = 0.0

    def _end_isolation(self):
        """Release the individual from isolation."""
        self.is_isolated = False
        self.isolation_time = 0.0


class SpatialBrownianModel:
    """Agent-based spatial epidemic model driven by Brownian motion."""

    def __init__(self, config=None):
        """Create the model and its population.

        config keys: grid_size, num_individuals, sigma, beta, sigma_rate, gamma,
        v1, v2, isolation_duration, days, dt, initial_infected, and optional seed.
        dt must be 1.0 because one call to step() advances one day.
        """
        cfg = merge_config(SPATIAL_CONFIG, config)
        self.grid_size = check_positive("grid_size", cfg["grid_size"])
        self.num_individuals = check_count("num_individuals", cfg["num_individuals"])
        self.initial_infected = check_count(
            "initial_infected", cfg["initial_infected"], allow_zero=True
        )
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.sigma = check_positive("sigma", cfg["sigma"])
        self.beta = check_probability("beta", cfg["beta"])
        self.sigma_rate = check_nonnegative("sigma_rate", cfg["sigma_rate"])
        self.gamma = check_nonnegative("gamma", cfg["gamma"])
        self.v1 = check_nonnegative("v1", cfg["v1"])
        self.v2 = check_nonnegative("v2", cfg["v2"])
        self.isolation_duration = check_nonnegative(
            "isolation_duration", cfg["isolation_duration"]
        )
        self.days = check_days(cfg["days"])
        self.dt = check_time_step(cfg["dt"])
        if abs(self.dt - 1.0) > 1e-12:
            raise ValueError("the spatial model advances one day per step; dt must be 1.0")
        self.seed = cfg.get("seed")
        if self.seed is not None:
            seed = int(self.seed)
            random.seed(seed)
            np.random.seed(seed)
        self.time = 0
        self.individuals = self._create_population()

    def _create_population(self):
        """Place individuals uniformly at random; the first draws are infected."""
        positions = np.random.uniform(0.0, self.grid_size, size=(self.num_individuals, 2))
        infected_ids = set(
            np.random.choice(self.num_individuals, self.initial_infected, replace=False).tolist()
        )
        population = []
        for idx in range(self.num_individuals):
            state = "I" if idx in infected_ids else "S"
            population.append(Individual(positions[idx, 0], positions[idx, 1], state))
        return population

    def reset(self):
        """Recreate the population and clear the time counter."""
        self.time = 0
        self.individuals = self._create_population()

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step using ``self.beta``.

        Each non-isolated susceptible is infected with probability
        1 - prod_j(1 - p_ij), where p_ij = beta * exp(-d_ij^2 / (2 sigma^2))
        over non-isolated infectious individuals j. Newly infected individuals
        become "E". No movement or other state changes happen here.
        """
        infectious = [
            ind for ind in self.individuals if ind.state == "I" and not ind.is_isolated
        ]
        if not infectious:
            return
        susceptible = [
            ind for ind in self.individuals if ind.state == "S" and not ind.is_isolated
        ]
        if not susceptible:
            return

        ix = np.array([ind.x for ind in infectious])
        iy = np.array([ind.y for ind in infectious])
        sx = np.array([ind.x for ind in susceptible])
        sy = np.array([ind.y for ind in susceptible])
        squared_dist = (sx[:, None] - ix[None, :]) ** 2 + (sy[:, None] - iy[None, :]) ** 2
        p = self.beta * np.exp(-squared_dist / (2.0 * self.sigma ** 2))
        p = np.clip(p, 0.0, 1.0 - 1e-12)
        log_survival = np.log1p(-p).sum(axis=1)
        infection_probability = -np.expm1(log_survival)

        draws = np.random.random(len(susceptible)) < infection_probability
        for individual, infected in zip(susceptible, draws):
            if infected:
                individual.state = "E"

    def count_states(self):
        """Return counts of S, E, I, R and of isolated individuals."""
        counts = {"S": 0, "E": 0, "I": 0, "R": 0, "isolated": 0}
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                counts["isolated"] += 1
        return counts

    def snapshot(self, day):
        """Return positions, states and isolation flags for animation frames."""
        return {
            "day": int(day),
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "state": np.array([ind.state for ind in self.individuals]),
            "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
        }

    def step(self):
        """Advance the model by one day."""
        self.transmission_step()
        for ind in self.individuals:
            ind.update_state(
                self.sigma_rate, self.gamma, self.v1, self.v2,
                self.isolation_duration, self.dt,
            )
        for ind in self.individuals:
            ind.move(self.sigma, self.grid_size)
        self.time += 1

    def run_simulation(self, frame_interval=None):
        """Run the simulation from a fresh population.

        Parameters
        ----------
        frame_interval : int or None
            If given, store a snapshot every ``frame_interval`` days (including day 0).

        Returns
        -------
        dict with "time", "S", "E", "I", "R", "isolated" (arrays of length
        days + 1) and "frames" (list of snapshot dicts, empty if no interval).
        """
        self.reset()
        series = {key: np.zeros(self.days + 1) for key in ("S", "E", "I", "R", "isolated")}
        frames = []

        def record(day):
            counts = self.count_states()
            for key in series:
                series[key][day] = counts[key]
            if frame_interval and day % int(frame_interval) == 0:
                frames.append(self.snapshot(day))

        record(0)
        for day in range(1, self.days + 1):
            self.step()
            record(day)

        result = {"time": np.arange(self.days + 1, dtype=float)}
        result.update(series)
        result["frames"] = frames
        return result
