"""Spatial agent-based SEIR model with Brownian motion and isolation (PRD 2.4).

Individuals live on a square grid. Each day they move by an independent Brownian
step, susceptible individuals may be infected by nearby infectious individuals with a
distance-dependent probability, and exposed/infectious individuals may enter isolation,
during which they stop moving and neither infect nor get infected.
"""

import math
from dataclasses import dataclass

import numpy as np

from validation import require_days, require_range, require_time_step

VALID_STATES = ("S", "E", "I", "R")


@dataclass(frozen=True)
class IsolationStrategy:
    """An isolation strategy: exposed/infectious isolation rates and isolation length."""

    name: str
    exposed_isolation_rate: float
    infectious_isolation_rate: float
    isolation_duration_days: int

    def __post_init__(self):
        require_range("exposed_isolation_rate", self.exposed_isolation_rate, low=0, high=1)
        require_range("infectious_isolation_rate", self.infectious_isolation_rate,
                      low=0, high=1)
        require_range("isolation_duration_days", self.isolation_duration_days, low=0)


ISOLATION_STRATEGIES = {
    "no_isolation": IsolationStrategy("no_isolation", 0.0, 0.0, 14),
    "standard": IsolationStrategy("standard", 1.0 / 5.0, 1.0 / 3.0, 14),
    "lenient": IsolationStrategy("lenient", 0.1, 0.1, 7),
}


def _reflect(value, upper):
    """Reflect a coordinate back into [0, upper] at the grid boundary."""
    if value < 0:
        value = -value
    if value > upper:
        value = 2.0 * upper - value
    return float(min(max(value, 0.0), upper))


class Individual:
    """A single agent with position, health state and isolation status."""

    def __init__(self, x, y, state):
        if state not in VALID_STATES:
            raise ValueError(f"state must be one of {VALID_STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """Perform one Brownian motion step; isolated individuals stay put."""
        if sigma < 0:
            raise ValueError("sigma must be non-negative")
        if grid_size <= 0:
            raise ValueError("grid_size must be positive")
        if self.is_isolated:
            return
        d_x, d_y = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + float(d_x), grid_size)
        self.y = _reflect(self.y + float(d_y), grid_size)

    def _isolate(self):
        self.is_isolated = True
        self.isolation_time = 0.0

    def _release(self):
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """Advance one time step of disease progression and isolation.

        Args:
            sigma_rate: E -> I rate (per day).
            gamma: I -> R recovery rate (per day).
            v1: exposed isolation rate (per day).
            v2: infectious isolation rate (per day).
            isolation_duration: days an individual stays isolated.
            dt: time step in days.
        """
        if dt <= 0:
            raise ValueError("dt must be positive")
        if self.is_isolated:
            self.isolation_time += dt

        if self.state == "E":
            if np.random.random() < min(1.0, sigma_rate * dt):
                self.state = "I"
        elif self.state == "I":
            if np.random.random() < min(1.0, gamma * dt):
                self.state = "R"

        if self.is_isolated and (self.state == "R" or
                                 self.isolation_time >= isolation_duration):
            self._release()

        if not self.is_isolated and self.state != "R":
            if self.state == "E" and np.random.random() < min(1.0, v1 * dt):
                self._isolate()
            elif self.state == "I" and np.random.random() < min(1.0, v2 * dt):
                self._isolate()

    def __repr__(self):
        return (f"Individual(x={self.x:.2f}, y={self.y:.2f}, state={self.state}, "
                f"isolated={self.is_isolated})")


class SpatialBrownianModel:
    """Spatial SEIR simulation with Brownian movement and isolation strategies."""

    def __init__(self, config=None):
        defaults = {
            "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
            "sigma_rate": 0.2, "gamma": 0.1, "v1": 1.0 / 5.0, "v2": 1.0 / 3.0,
            "isolation_duration": 14, "days": 60, "dt": 1.0, "initial_infected": 5,
            "transmission_distance": 4.0, "frame_interval": 5, "seed": None,
        }
        cfg = dict(defaults)
        cfg.update(config or {})
        self.config = cfg
        self.grid_size = require_range("grid_size", cfg["grid_size"], low=1)
        self.num_individuals = int(require_range("num_individuals", cfg["num_individuals"],
                                                 low=1))
        self.sigma = require_range("sigma", cfg["sigma"], low=0)
        self.beta = require_range("beta", cfg["beta"], low=0, high=1)
        self.sigma_rate = require_range("sigma_rate", cfg["sigma_rate"], low=0)
        self.gamma = require_range("gamma", cfg["gamma"], low=0)
        self.v1 = require_range("v1", cfg["v1"], low=0)
        self.v2 = require_range("v2", cfg["v2"], low=0)
        self.isolation_duration = require_range("isolation_duration",
                                                cfg["isolation_duration"], low=0)
        self.days = require_days(cfg["days"])
        self.dt = require_time_step(cfg["dt"])
        self.initial_infected = int(require_range(
            "initial_infected", cfg["initial_infected"], low=0, high=self.num_individuals))
        self.transmission_distance = require_range(
            "transmission_distance", cfg["transmission_distance"], low=1e-9)
        self.frame_interval = int(require_range("frame_interval", cfg["frame_interval"],
                                                low=1))
        self.seed = cfg.get("seed")
        if self.seed is not None:
            np.random.seed(int(self.seed))
        self.time = 0.0
        self.individuals = self._initialize_individuals()

    def _initialize_individuals(self):
        """Place individuals uniformly at random; the first initial_infected are infectious."""
        n = self.num_individuals
        xs = np.random.uniform(0.0, self.grid_size, n)
        ys = np.random.uniform(0.0, self.grid_size, n)
        states = ["I"] * self.initial_infected + ["S"] * (n - self.initial_infected)
        order = np.random.permutation(n)
        return [Individual(xs[i], ys[i], states[order[i]]) for i in range(n)]

    def apply_strategy(self, strategy):
        """Apply an IsolationStrategy by setting v1, v2 and the isolation duration."""
        if not isinstance(strategy, IsolationStrategy):
            raise ValueError("strategy must be an IsolationStrategy instance")
        self.v1 = strategy.exposed_isolation_rate
        self.v2 = strategy.infectious_isolation_rate
        self.isolation_duration = strategy.isolation_duration_days
        self.config.update({"v1": self.v1, "v2": self.v2,
                            "isolation_duration": self.isolation_duration})

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals on the grid."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step: susceptibles near infectious individuals may become E.

        Transmission probability for an infectious-susceptible pair at distance d is
        beta * max(0, 1 - d / d0), where d0 is transmission_distance. Probabilities from
        all infectious neighbours combine as 1 - prod(1 - p_i). Isolated individuals
        neither infect nor get infected. Updates are applied synchronously.

        Returns:
            number of newly exposed individuals.
        """
        infectious = [ind for ind in self.individuals
                      if ind.state == "I" and not ind.is_isolated]
        susceptible = [ind for ind in self.individuals
                       if ind.state == "S" and not ind.is_isolated]
        if not infectious or not susceptible:
            return 0
        inf_xy = np.array([[ind.x, ind.y] for ind in infectious])
        sus_xy = np.array([[ind.x, ind.y] for ind in susceptible])
        d0 = self.transmission_distance
        new_exposed = []
        chunk = 512
        for start in range(0, len(susceptible), chunk):
            block = sus_xy[start:start + chunk]
            diff = block[:, None, :] - inf_xy[None, :, :]
            dist = np.sqrt((diff ** 2).sum(axis=2))
            prob = self.beta * np.clip(1.0 - dist / d0, 0.0, 1.0)
            log_survive = np.log1p(-np.minimum(prob, 1.0 - 1e-12)).sum(axis=1)
            p_infect = -np.expm1(log_survive)
            draws = np.random.random(len(block))
            for idx in np.nonzero(draws < p_infect)[0]:
                new_exposed.append(susceptible[start + idx])
        for ind in new_exposed:
            ind.state = "E"
        return len(new_exposed)

    def _counts(self):
        counts = {"S": 0, "E": 0, "I": 0, "R": 0, "isolated": 0}
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                counts["isolated"] += 1
        return counts

    def run_simulation(self):
        """Run the spatial simulation.

        Each step (one day by default): transmission, state/isolation update, then movement.

        Returns:
            dict with numpy arrays "time", "S", "E", "I", "R", "isolated" (counts per
            step, including step 0) and "snapshots" (list of dicts with keys "time", "x",
            "y", "states", "isolated" recorded every frame_interval days and at the end).
        """
        steps = int(round(self.days / self.dt))
        record_every = max(1, int(round(self.frame_interval / self.dt)))
        history = {key: [] for key in ("S", "E", "I", "R", "isolated")}
        times = []
        snapshots = []
        move_sigma = self.sigma * math.sqrt(self.dt)

        def record(step):
            counts = self._counts()
            for key in history:
                history[key].append(counts[key])
            times.append(step * self.dt)
            if step % record_every == 0 or step == steps:
                snapshots.append({
                    "time": step * self.dt,
                    "x": np.array([ind.x for ind in self.individuals]),
                    "y": np.array([ind.y for ind in self.individuals]),
                    "states": [ind.state for ind in self.individuals],
                    "isolated": np.array([ind.is_isolated for ind in self.individuals]),
                })

        record(0)
        for step in range(1, steps + 1):
            self.time = step * self.dt
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                 self.isolation_duration, self.dt)
            for ind in self.individuals:
                ind.move(move_sigma, self.grid_size)
            record(step)

        result = {"time": np.array(times, dtype=float), "snapshots": snapshots}
        for key, values in history.items():
            result[key] = np.array(values, dtype=float)
        return result
