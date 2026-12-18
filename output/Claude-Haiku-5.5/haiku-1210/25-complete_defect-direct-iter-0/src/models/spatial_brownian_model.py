"""Spatial epidemic model with Brownian motion and isolation on a 2D grid."""

import math

import numpy as np

from models.base import check_number, merge_config

VALID_STATES = ("S", "E", "I", "R")
STATE_CODES = {"S": 0, "E": 1, "I": 2, "R": 3}

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,            # Brownian motion intensity
    "beta": 0.04,            # transmission rate
    "sigma_rate": 0.2,       # E -> I rate
    "gamma": 0.1,            # I -> R rate
    "v1": 1.0 / 5.0,         # exposed isolation rate
    "v2": 1.0 / 3.0,         # infectious isolation rate
    "isolation_duration": 14.0,
    "days": 100,
    "dt": 1.0,
    "initial_infected": 5,
    "transmission_radius": 1.0,
    "seed": 42,
}


def _reflect(value, upper):
    """Reflect a coordinate back into [0, upper] at the boundaries."""
    period = 2.0 * upper
    folded = value % period
    if folded > upper:
        folded = period - folded
    return folded


def _probability(rate, dt):
    """Probability of an event with the given rate during a step of length dt."""
    if rate <= 0.0:
        return 0.0
    return -math.expm1(-rate * dt)


class Individual:
    """A person located on the grid with an epidemic state and isolation status."""

    def __init__(self, x, y, state):
        if state not in VALID_STATES:
            raise ValueError(f"state must be one of {VALID_STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0
        self.has_been_isolated = False  # each individual is isolated at most once

    def move(self, sigma, grid_size):
        """One Brownian motion step; isolated individuals stay still."""
        if self.is_isolated or sigma <= 0:
            return
        dx, dy = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + dx, grid_size)
        self.y = _reflect(self.y + dy, grid_size)

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression and isolation management."""
        # 1) Disease progression: E -> I and I -> R.
        if self.state == "E" and np.random.random() < _probability(sigma_rate, dt):
            self.state = "I"
        elif self.state == "I" and np.random.random() < _probability(gamma, dt):
            self.state = "R"

        # 2) Isolation timer: grows by dt while isolated; release when finished
        #    or when the individual recovers.
        if self.is_isolated:
            self.isolation_time += dt
            if self.state == "R" or self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0

        # 3) New isolation for exposed (v1) or infectious (v2) individuals.
        if self.is_isolated or self.has_been_isolated:
            return
        if self.state == "E":
            rate = v1
        elif self.state == "I":
            rate = v2
        else:
            return
        if np.random.random() < _probability(rate, dt):
            self.is_isolated = True
            self.isolation_time = 0.0
            self.has_been_isolated = True


def _as_count(name, value, minimum):
    """Validate an integer-valued count parameter."""
    checked = check_number(name, value, minimum=minimum)
    if not float(checked).is_integer():
        raise ValueError(f"{name} must be an integer, got {value}")
    return int(checked)


class SpatialBrownianModel:
    """Individual-based SEIR model on a 2D grid with Brownian movement.

    Each step (of length dt days): infection, then movement, then state update.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.config = cfg
        for key, value in cfg.items():
            setattr(self, key, value)
        self.grid_size = check_number("grid_size", cfg["grid_size"], minimum=0, strict=True)
        self.num_individuals = _as_count("num_individuals", cfg["num_individuals"], 1)
        self.sigma = check_number("sigma", cfg["sigma"], minimum=0)
        self.beta = check_number("beta", cfg["beta"], minimum=0)
        self.sigma_rate = check_number("sigma_rate", cfg["sigma_rate"], minimum=0)
        self.gamma = check_number("gamma", cfg["gamma"], minimum=0)
        self.v1 = check_number("v1", cfg["v1"], minimum=0)
        self.v2 = check_number("v2", cfg["v2"], minimum=0)
        self.isolation_duration = check_number(
            "isolation_duration", cfg["isolation_duration"], minimum=0)
        self.days = check_number("days", cfg["days"], minimum=0, strict=True)
        self.dt = check_number("dt", cfg["dt"], minimum=0, strict=True, maximum=1.0)
        self.initial_infected = _as_count("initial_infected", cfg["initial_infected"], 0)
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.transmission_radius = check_number(
            "transmission_radius", cfg["transmission_radius"], minimum=0, strict=True)

        steps_float = self.days / self.dt
        self.num_steps = int(round(steps_float))
        if self.num_steps < 1 or abs(steps_float - self.num_steps) > 1e-8:
            raise ValueError("days/dt must be a positive integer number of steps")

        if cfg.get("seed") is not None:
            np.random.seed(int(cfg["seed"]))
        self.individuals = self._create_individuals()

    def _create_individuals(self):
        """Place individuals uniformly at random and seed initial infections."""
        n = self.num_individuals
        xs = np.random.uniform(0.0, self.grid_size, n)
        ys = np.random.uniform(0.0, self.grid_size, n)
        individuals = [Individual(xs[k], ys[k], "S") for k in range(n)]
        if self.initial_infected > 0:
            seeds = np.random.choice(n, size=self.initial_infected, replace=False)
            for idx in seeds:
                individuals[int(idx)].state = "I"
        return individuals

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step: susceptibles near non-isolated infectious individuals
        become exposed.

        The per-step infection probability is 1 - exp(-h), where
        h = beta * dt * sum_j exp(-d_ij^2 / (2 r^2)) over infectious neighbours j.
        Returns the number of new exposures. No movement or other state changes.
        """
        infectious = [ind for ind in self.individuals
                      if ind.state == "I" and not ind.is_isolated]
        susceptible = [ind for ind in self.individuals if ind.state == "S"]
        if not infectious or not susceptible or self.beta == 0:
            return 0
        ix = np.array([ind.x for ind in infectious])
        iy = np.array([ind.y for ind in infectious])
        sx = np.array([ind.x for ind in susceptible])
        sy = np.array([ind.y for ind in susceptible])
        denom = 2.0 * self.transmission_radius ** 2
        new_flags = np.zeros(len(susceptible), dtype=bool)
        chunk = 512  # process susceptibles in blocks to limit memory use
        for start in range(0, len(susceptible), chunk):
            stop = start + chunk
            dx = sx[start:stop, None] - ix[None, :]
            dy = sy[start:stop, None] - iy[None, :]
            kernel = np.exp(-(dx * dx + dy * dy) / denom)
            hazard = self.beta * self.dt * kernel.sum(axis=1)
            prob = -np.expm1(-hazard)
            new_flags[start:stop] = np.random.random(kernel.shape[0]) < prob
        for ind, flag in zip(susceptible, new_flags):
            if flag:
                ind.state = "E"
        return int(new_flags.sum())

    def step(self):
        """One full simulation step: infection, movement, then state update."""
        new_exposures = self.transmission_step()
        move_sigma = self.sigma * math.sqrt(self.dt)
        for ind in self.individuals:
            ind.move(move_sigma, self.grid_size)
        for ind in self.individuals:
            ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                             self.isolation_duration, self.dt)
        return new_exposures

    def _snapshot(self):
        """Capture positions, state codes and isolation flags of all individuals."""
        return {
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "state": np.array([STATE_CODES[ind.state] for ind in self.individuals],
                              dtype=int),
            "isolated": np.array([ind.is_isolated for ind in self.individuals],
                                 dtype=bool),
        }

    def run_simulation(self):
        """Run the simulation and return counts per step and snapshots.

        Returns dict with arrays "time", "S", "E", "I", "R", "isolated",
        "cumulative_infected" (N minus susceptible count) and the list
        "snapshots" with one snapshot per recorded step (including step 0).
        """
        steps = self.num_steps
        series = {key: np.zeros(steps + 1) for key in VALID_STATES + ("isolated",)}
        snapshots = []

        def record(k):
            snap = self._snapshot()
            snapshots.append(snap)
            for code, state in enumerate(VALID_STATES):
                series[state][k] = np.count_nonzero(snap["state"] == code)
            series["isolated"][k] = np.count_nonzero(snap["isolated"])

        record(0)
        for k in range(1, steps + 1):
            self.step()
            record(k)
        series["time"] = np.arange(steps + 1) * self.dt
        series["cumulative_infected"] = self.num_individuals - series["S"]
        series["snapshots"] = snapshots
        return series
