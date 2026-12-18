"""Spatial SEIR-type model with Brownian motion on a 2D grid.

Individuals live on a square grid. Each day they perform a Brownian motion step
(unless isolated) and infection spreads between nearby individuals with a
distance-dependent probability p_ij = beta * exp(-d_ij^2 / (2 * sigma^2)), where
sigma is the Brownian motion intensity. Exposed and infectious individuals can be
placed in isolation with per-day rates v1 (exposed) and v2 (infectious); isolated
individuals stop moving, neither transmit nor receive infection, and are released
after ``isolation_duration`` days.
"""

import math
import random

import numpy as np

from models._checks import (
    check_days,
    check_dt,
    check_nonnegative,
    check_positive,
    merge_config,
    to_float,
)

STATE_CODES = {"S": 0, "E": 1, "I": 2, "R": 3}
VALID_STATES = tuple(STATE_CODES)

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
    "days": 100,
    "dt": 1.0,
    "initial_infected": 10,
    "contact_range": 2.0,
    "seed": 42,
}

ISOLATION_STRATEGIES = {
    "no_isolation": {"v1": 0.0, "v2": 0.0},
    "exposed_isolation": {"v1": 1.0 / 5.0, "v2": 0.0},
    "infectious_isolation": {"v1": 0.0, "v2": 1.0 / 3.0},
    "full_isolation": {"v1": 1.0 / 5.0, "v2": 1.0 / 3.0},
}


def _reflect(position, upper):
    """Reflect a coordinate back into [0, upper] at the grid boundaries."""
    if position < 0.0:
        position = -position
    if position > upper:
        position = 2.0 * upper - position
    return min(max(position, 0.0), upper)


def _as_count(name, value, minimum=0):
    """Convert ``value`` to an integer that is at least ``minimum``."""
    number = to_float(name, value)
    if number < minimum or not number.is_integer():
        raise ValueError(f"{name} must be an integer >= {minimum}, got {value!r}")
    return int(number)


class Individual:
    """A single person with a position, an epidemic state and an isolation status."""

    def __init__(self, x, y, state):
        if state not in VALID_STATES:
            raise ValueError(f"state must be one of {VALID_STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """Apply one Brownian motion step; isolated individuals stay in place."""
        if sigma < 0 or grid_size <= 0:
            raise ValueError("sigma must be non-negative and grid_size positive")
        if self.is_isolated:
            return
        self.x = _reflect(self.x + random.gauss(0.0, sigma), grid_size)
        self.y = _reflect(self.y + random.gauss(0.0, sigma), grid_size)

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of isolation timing and epidemic progression.

        E -> I occurs with rate sigma_rate; I -> R with rate gamma. Exposed
        individuals are isolated with rate v1 and infectious ones with rate v2.
        """
        if dt <= 0:
            raise ValueError("dt must be positive")
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release()

        if self.state == "E":
            if random.random() < min(1.0, sigma_rate * dt):
                self.state = "I"
            elif not self.is_isolated and random.random() < min(1.0, v1 * dt):
                self._isolate()
        elif self.state == "I":
            if random.random() < min(1.0, gamma * dt):
                self.state = "R"
                self._release()
            elif not self.is_isolated and random.random() < min(1.0, v2 * dt):
                self._isolate()

    def _isolate(self):
        self.is_isolated = True
        self.isolation_time = 0.0

    def _release(self):
        self.is_isolated = False
        self.isolation_time = 0.0


class SpatialBrownianModel:
    """Agent-based spatial epidemic model driven by Brownian motion."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        # Every configuration value is also exposed under its own name.
        for key, value in cfg.items():
            setattr(self, key, value)
        self.config = cfg
        self.grid_size = check_positive("grid_size", cfg["grid_size"])
        self.num_individuals = _as_count("num_individuals", cfg["num_individuals"], 1)
        self.sigma = check_nonnegative("sigma", cfg["sigma"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.sigma_rate = check_nonnegative("sigma_rate", cfg["sigma_rate"])
        self.gamma = check_nonnegative("gamma", cfg["gamma"])
        self.v1 = check_nonnegative("v1", cfg["v1"])
        self.v2 = check_nonnegative("v2", cfg["v2"])
        self.isolation_duration = check_nonnegative(
            "isolation_duration", cfg["isolation_duration"]
        )
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])
        self.initial_infected = _as_count("initial_infected", cfg["initial_infected"], 0)
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.contact_range = check_positive("contact_range", cfg["contact_range"])

        self.time = 0
        self.snapshots = []
        seed = cfg.get("seed")
        if seed is not None:
            random.seed(_as_count("seed", seed, 0))
        self.individuals = self._initialize_population()

    def _initialize_population(self):
        """Scatter individuals uniformly and seed the initial infectious cases."""
        size = float(self.grid_size)
        people = [
            Individual(random.uniform(0.0, size), random.uniform(0.0, size), "S")
            for _ in range(self.num_individuals)
        ]
        for index in random.sample(range(self.num_individuals), self.initial_infected):
            people[index].state = "I"
        return people

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """Infect susceptibles near infectious individuals; returns the number of new cases.

        Only non-isolated susceptibles and non-isolated infectious individuals take part.
        The infection probability of a susceptible is 1 - prod(1 - p_ij), where
        p_ij = beta * exp(-d_ij^2 / (2 * sigma^2)) and sigma is the Brownian intensity.
        """
        susceptible = [
            ind for ind in self.individuals if ind.state == "S" and not ind.is_isolated
        ]
        infectious = [
            ind for ind in self.individuals if ind.state == "I" and not ind.is_isolated
        ]
        if not susceptible or not infectious:
            return 0

        ix = np.array([ind.x for ind in infectious])
        iy = np.array([ind.y for ind in infectious])
        spread = max(float(self.sigma), 1e-9)
        scale = 2.0 * spread ** 2
        new_cases = []
        chunk = 500
        for start in range(0, len(susceptible), chunk):
            block = susceptible[start:start + chunk]
            sx = np.array([ind.x for ind in block])
            sy = np.array([ind.y for ind in block])
            dx = sx[:, None] - ix[None, :]
            dy = sy[:, None] - iy[None, :]
            prob = self.beta * np.exp(-(dx * dx + dy * dy) / scale)
            prob = np.minimum(prob, 1.0 - 1e-12)
            escape = np.exp(np.sum(np.log1p(-prob), axis=1))
            for ind, survive in zip(block, escape):
                if random.random() < 1.0 - survive:
                    new_cases.append(ind)
        for ind in new_cases:
            ind.state = "E"
        return len(new_cases)

    def _record(self, day, history):
        """Store compartment counts and a snapshot of positions for the given day."""
        states = [ind.state for ind in self.individuals]
        counts = {state: states.count(state) for state in VALID_STATES}
        isolated = np.array([ind.is_isolated for ind in self.individuals], dtype=bool)
        xs = np.array([ind.x for ind in self.individuals])
        ys = np.array([ind.y for ind in self.individuals])
        codes = np.array([STATE_CODES[s] for s in states], dtype=int)

        history["time"].append(day)
        for state in VALID_STATES:
            history[state].append(counts[state])
        history["isolated"].append(int(isolated.sum()))
        self.snapshots.append(
            {"day": day, "x": xs, "y": ys, "state": codes, "isolated": isolated}
        )

    def run_simulation(self):
        """Run the simulation for ``days`` days.

        Returns a dict with arrays "time", "S", "E", "I", "R", "isolated" (one value per
        day from day 0 to day ``days``) and "snapshots" (list of per-day position dicts).
        """
        self.snapshots = []
        self.time = 0
        history = {"time": [], "S": [], "E": [], "I": [], "R": [], "isolated": []}
        self._record(0, history)

        sub_steps = max(1, int(round(1.0 / self.dt)))
        for day in range(1, self.days + 1):
            self.transmission_step()
            for _ in range(sub_steps):
                for ind in self.individuals:
                    ind.update_state(
                        self.sigma_rate,
                        self.gamma,
                        self.v1,
                        self.v2,
                        self.isolation_duration,
                        self.dt,
                    )
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            self.time = day
            self._record(day, history)

        result = {key: np.array(values) for key, values in history.items()}
        result["snapshots"] = self.snapshots
        return result


def summarize_result(result, total):
    """Key epidemic metrics of a spatial simulation run."""
    infected = np.asarray(result["I"], dtype=float)
    peak_index = int(np.argmax(infected))
    susceptible_end = float(result["S"][-1])
    return {
        "peak_infected": float(infected[peak_index]),
        "peak_day": peak_index,
        "attack_rate": float((total - susceptible_end) / total),
        "final_recovered": float(result["R"][-1]),
        "peak_isolated": float(np.max(result["isolated"])),
    }


def compare_isolation_strategies(base_config, strategies=None):
    """Run the spatial model once per isolation strategy with identical initial conditions.

    Returns a dict mapping strategy name to the run_simulation() result.
    """
    strategies = ISOLATION_STRATEGIES if strategies is None else strategies
    results = {}
    for name, overrides in strategies.items():
        cfg = dict(base_config)
        cfg.update(overrides)
        model = SpatialBrownianModel(cfg)
        results[name] = model.run_simulation()
    return results
