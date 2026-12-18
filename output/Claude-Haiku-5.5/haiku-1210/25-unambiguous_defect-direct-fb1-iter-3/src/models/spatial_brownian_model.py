"""Spatial SEIR model with Brownian motion and isolation (PRD 2.4).

Individuals live on a square grid of side ``grid_size``. Each step:
1. infection: susceptible individuals may be infected by nearby infectious,
   non-isolated individuals (probability decays with distance);
2. state progression and isolation management;
3. Brownian movement (isolated individuals stay still).
"""

import math

import numpy as np

from config import DEFAULT_CONFIG
from models._common import (
    as_number,
    check_days,
    check_dt,
    check_nonnegative,
    check_positive,
    merge_config,
)

VALID_STATES = ("S", "E", "I", "R")


def _reflect(position, limit):
    """Reflect a coordinate back into [0, limit] at the grid boundary."""
    if position < 0.0:
        position = -position
    if position > limit:
        position = 2.0 * limit - position
    return min(max(position, 0.0), limit)


def _check_count(name, value, minimum):
    """Validate an integer count not smaller than ``minimum``."""
    number = as_number(name, value)
    if not number.is_integer() or number < minimum:
        raise ValueError(f"{name} must be an integer >= {minimum}, got {value!r}")
    return int(number)


class Individual:
    """A single person with a position, an epidemic state and isolation status."""

    def __init__(self, x, y, state):
        if state not in VALID_STATES:
            raise ValueError(f"state must be one of {VALID_STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """Perform one Brownian motion step; isolated individuals do not move."""
        if self.is_isolated:
            return
        dx, dy = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + dx, grid_size)
        self.y = _reflect(self.y + dy, grid_size)

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """Advance the epidemic state and isolation status by one time step.

        sigma_rate: E -> I rate; gamma: I -> R rate;
        v1: isolation rate of exposed individuals;
        v2: isolation rate of infectious individuals;
        isolation_duration: days an individual stays isolated.
        """
        # Existing isolation grows by dt and ends after the configured duration.
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0

        # Disease progression.
        if self.state == "E":
            if np.random.random() < min(sigma_rate * dt, 1.0):
                self.state = "I"
        elif self.state == "I":
            if np.random.random() < min(gamma * dt, 1.0):
                self.state = "R"
                self.is_isolated = False
                self.isolation_time = 0.0

        # New isolation for exposed or infectious individuals.
        if self.state in ("E", "I") and not self.is_isolated:
            rate = v1 if self.state == "E" else v2
            if np.random.random() < min(rate * dt, 1.0):
                self.is_isolated = True
                self.isolation_time = 0.0


class SpatialBrownianModel:
    """Agent-based spatial SEIR model driven by Brownian motion.

    Config keys: grid_size, num_individuals, sigma, beta, sigma_rate, gamma,
    v1, v2, isolation_duration, days, dt, initial_infected,
    transmission_distance, frame_interval, seed.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG["spatial"], config)
        # Keep every configuration value as an attribute, as documented.
        for key, value in cfg.items():
            setattr(self, key, value)

        self.grid_size = check_positive("grid_size", cfg["grid_size"])
        self.num_individuals = _check_count("num_individuals", cfg["num_individuals"], 1)
        self.sigma = check_nonnegative("sigma", cfg["sigma"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        if self.beta >= 1.0:
            raise ValueError("beta must be < 1 because it is a per-step probability")
        self.sigma_rate = check_nonnegative("sigma_rate", cfg["sigma_rate"])
        self.gamma = check_nonnegative("gamma", cfg["gamma"])
        self.v1 = check_nonnegative("v1", cfg["v1"])
        self.v2 = check_nonnegative("v2", cfg["v2"])
        self.isolation_duration = check_nonnegative(
            "isolation_duration", cfg["isolation_duration"])
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])
        self.initial_infected = _check_count(
            "initial_infected", cfg["initial_infected"], 0)
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.transmission_distance = check_positive(
            "transmission_distance", cfg["transmission_distance"])
        self.frame_interval = _check_count(
            "frame_interval", cfg.get("frame_interval", 5), 1)
        self.seed = cfg.get("seed")

        self.steps = max(1, int(round(self.days / self.dt)))
        if self.seed is not None:
            np.random.seed(int(self.seed))
        self.individuals = self._create_population()
        self.time = 0.0
        self.history = []

    # ------------------------------------------------------------------
    # Construction and geometry
    # ------------------------------------------------------------------
    def _create_population(self):
        """Place individuals uniformly at random; some start infected."""
        n = self.num_individuals
        xs = np.random.uniform(0.0, self.grid_size, n)
        ys = np.random.uniform(0.0, self.grid_size, n)
        infected = set(np.random.choice(n, size=self.initial_infected,
                                        replace=False).tolist())
        return [Individual(xs[i], ys[i], "I" if i in infected else "S")
                for i in range(n)]

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    # ------------------------------------------------------------------
    # Dynamics
    # ------------------------------------------------------------------
    def transmission_step(self):
        """Infect susceptibles near infectious, non-isolated individuals.

        The per-contact probability is beta * dt * exp(-d^2 / (2 R^2)) for
        distance d <= R (R = transmission_distance). The probability of
        infection combines all contacts. Newly infected individuals become "E".
        Returns the number of new infections.
        """
        infectious = [ind for ind in self.individuals
                      if ind.state == "I" and not ind.is_isolated]
        susceptible = [ind for ind in self.individuals if ind.state == "S"]
        if not infectious or not susceptible:
            return 0

        i_xy = np.array([[ind.x, ind.y] for ind in infectious])
        s_xy = np.array([[ind.x, ind.y] for ind in susceptible])
        radius = float(self.transmission_distance)
        beta_eff = self.beta * self.dt
        new_count = 0
        chunk = 500  # limits memory use of the pairwise distance matrix
        for start in range(0, len(susceptible), chunk):
            block = s_xy[start:start + chunk]
            diff = block[:, None, :] - i_xy[None, :, :]
            dist_sq = np.sum(diff ** 2, axis=2)
            kernel = np.exp(-dist_sq / (2.0 * radius ** 2))
            prob = np.where(dist_sq <= radius ** 2, beta_eff * kernel, 0.0)
            escape = np.exp(np.sum(np.log1p(-prob), axis=1))
            p_infect = 1.0 - escape
            draws = np.random.random(block.shape[0])
            for idx in np.nonzero(draws < p_infect)[0]:
                susceptible[start + int(idx)].state = "E"
                new_count += 1
        return new_count

    def update_states(self):
        """Apply disease progression and isolation to every individual."""
        for ind in self.individuals:
            ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                             self.isolation_duration, self.dt)

    def move_individuals(self):
        """Apply one Brownian motion step to every individual."""
        step_sigma = self.sigma * math.sqrt(self.dt)
        for ind in self.individuals:
            ind.move(step_sigma, self.grid_size)

    def state_counts(self):
        """Return counts of each state and of isolated individuals."""
        counts = {state: 0 for state in VALID_STATES}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        counts["isolated"] = isolated
        return counts

    def _record(self, new_infections):
        """Store a snapshot of the current counts with the time stamp."""
        counts = self.state_counts()
        return {
            "time": self.time,
            "S": float(counts["S"]),
            "E": float(counts["E"]),
            "I": float(counts["I"]),
            "R": float(counts["R"]),
            "isolated": float(counts["isolated"]),
            "new_infections": float(new_infections),
        }

    def step(self):
        """Advance the model by one time step (dt days) and return the snapshot."""
        new_infections = self.transmission_step()
        self.update_states()
        self.move_individuals()
        self.time += self.dt
        record = self._record(new_infections)
        self.history.append(record)
        return record

    def run_simulation(self, callback=None):
        """Run all steps.

        ``callback(model, step_index)`` is called before the first step
        (index 0) and after each step (index 1..steps); it may draw frames.
        Returns a dict of arrays: "time", "S", "E", "I", "R", "isolated",
        "new_infections".
        """
        self.history = [self._record(0)]
        if callback is not None:
            callback(self, 0)
        for index in range(1, self.steps + 1):
            self.step()
            if callback is not None:
                callback(self, index)
        keys = ("time", "S", "E", "I", "R", "isolated", "new_infections")
        return {key: np.array([h[key] for h in self.history], dtype=float)
                for key in keys}
