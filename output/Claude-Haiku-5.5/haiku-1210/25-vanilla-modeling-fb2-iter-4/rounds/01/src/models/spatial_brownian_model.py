"""Spatial SEIR model on a 2D grid with Brownian-motion movement and isolation strategies."""

import math
import time
from dataclasses import dataclass

import numpy as np

from validation import ParameterValidator, is_integer_value

STATES = ("S", "E", "I", "R")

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
    "days": 160,
    "dt": 1.0,
    "initial_infected": 5,
    "distance_threshold": 4.0,
    "seed": 42,
    "frame_interval": 5,
}


@dataclass(frozen=True)
class IsolationStrategy:
    """An isolation strategy: exposed/infectious isolation rates and isolation duration."""

    name: str
    exposed_isolation_rate: float
    infectious_isolation_rate: float
    isolation_duration_days: int

    def apply(self, config):
        """Return a copy of config with this strategy's isolation settings."""
        updated = dict(config)
        updated["v1"] = float(self.exposed_isolation_rate)
        updated["v2"] = float(self.infectious_isolation_rate)
        updated["isolation_duration"] = int(self.isolation_duration_days)
        return updated


STANDARD_STRATEGIES = (
    IsolationStrategy("no_isolation", 0.0, 0.0, 14),
    IsolationStrategy("exposed_isolation", 1.0 / 5.0, 0.0, 14),
    IsolationStrategy("infectious_isolation", 0.0, 1.0 / 3.0, 14),
    IsolationStrategy("full_isolation", 1.0 / 5.0, 1.0 / 3.0, 14),
)


def _reflect(position, upper):
    """Reflect a coordinate back into [0, upper] at a reflecting grid boundary."""
    period = 2.0 * upper
    wrapped = math.fmod(position, period)
    if wrapped < 0.0:
        wrapped += period
    return period - wrapped if wrapped > upper else wrapped


class Individual:
    """A single person on the grid."""

    def __init__(self, x, y, state):
        if state not in STATES:
            raise ValueError(f"invalid state {state!r}; expected one of {STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = str(state)
        self.is_isolated = False
        self.isolation_time = 0.0  # days spent in the current isolation episode
        self.isolation_completed = False  # an individual is isolated at most once

    def move(self, sigma, grid_size):
        """One Brownian motion step; isolated individuals stay still."""
        if self.is_isolated:
            return
        self.x = _reflect(self.x + np.random.normal(0.0, sigma), grid_size)
        self.y = _reflect(self.y + np.random.normal(0.0, sigma), grid_size)

    def _may_isolate(self):
        return not self.is_isolated and not self.isolation_completed

    def _start_isolation(self):
        self.is_isolated = True
        self.isolation_time = 0.0

    def _release(self):
        self.is_isolated = False
        self.isolation_time = 0.0
        self.isolation_completed = True

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression and isolation.

        sigma_rate: E -> I rate; gamma: I -> R rate;
        v1: isolation rate of exposed individuals; v2: isolation rate of infectious ones;
        isolation_duration: isolation length in days; dt: step length in days.
        """
        if self.state == "E":
            if np.random.random() < sigma_rate * dt:
                self.state = "I"
            elif self._may_isolate() and np.random.random() < v1 * dt:
                self._start_isolation()
        elif self.state == "I":
            if np.random.random() < gamma * dt:
                self.state = "R"
                self.is_isolated = False
                self.isolation_time = 0.0
            elif self._may_isolate() and np.random.random() < v2 * dt:
                self._start_isolation()

        if self.state == "R" or not self.is_isolated:
            return
        self.isolation_time += dt
        if self.isolation_time >= isolation_duration:
            self._release()


class SpatialBrownianModel:
    """Agent-based spatial SEIR model with Brownian motion and isolation."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self._validate(cfg)
        for key, value in cfg.items():
            setattr(self, key, value)
        self.name = "SpatialBrownianSEIR"
        self.individuals = []
        self.snapshots = []
        self.history = {}

    @staticmethod
    def _validate(cfg):
        """Validate the configuration; raise ValueError listing every problem."""
        ParameterValidator().validate(
            cfg,
            rate_keys=("beta", "sigma_rate", "gamma", "v1", "v2"),
            nonnegative_keys=("sigma",),
            population_key="num_individuals",
        )
        problems = []
        if not (is_integer_value(cfg["grid_size"]) and cfg["grid_size"] > 0):
            problems.append(f"[E006_ABNORMAL_POPULATION] grid_size must be a positive integer, got {cfg['grid_size']!r}")
        if not (is_integer_value(cfg["initial_infected"]) and 0 <= cfg["initial_infected"] <= cfg["num_individuals"]):
            problems.append(
                "[E004_ABNORMAL_INITIAL_CONDITION] initial_infected must be an integer between 0 "
                f"and num_individuals, got {cfg['initial_infected']!r}"
            )
        if not (is_integer_value(cfg["isolation_duration"]) and cfg["isolation_duration"] > 0):
            problems.append(f"[E003_OUT_OF_RANGE] isolation_duration must be a positive integer, got {cfg['isolation_duration']!r}")
        if not cfg["distance_threshold"] > 0:
            problems.append(f"[E007_DIVISION_BY_ZERO] distance_threshold must be > 0, got {cfg['distance_threshold']}")
        dt = float(cfg["dt"])
        for key in ("beta", "sigma_rate", "gamma", "v1", "v2"):
            if float(cfg[key]) * dt > 1.0:
                problems.append(f"[E003_OUT_OF_RANGE] {key}*dt must not exceed 1 (per-step probability), got {cfg[key]}*{dt}")
        if problems:
            raise ValueError("Invalid parameters: " + "; ".join(problems))

    def _create_population(self):
        """Place individuals uniformly at random; the first random ones are infected."""
        size = int(self.num_individuals)
        grid = float(self.grid_size)
        xs = np.random.uniform(0.0, grid, size)
        ys = np.random.uniform(0.0, grid, size)
        n_infected = int(self.initial_infected)
        states = ["I"] * n_infected + ["S"] * (size - n_infected)
        np.random.shuffle(states)
        return [Individual(x, y, s) for x, y, s in zip(xs, ys, states)]

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals in grid units."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step: susceptibles near non-isolated infectious individuals become E.

        Per-pair contact probability: beta*(1 - d/threshold) for d <= threshold, else 0.
        Infection probability of a susceptible is 1 - prod(1 - p_pair).
        """
        infectious = [ind for ind in self.individuals if ind.state == "I" and not ind.is_isolated]
        susceptible = [ind for ind in self.individuals if ind.state == "S"]
        if not infectious or not susceptible:
            return
        sx = np.array([ind.x for ind in susceptible])
        sy = np.array([ind.y for ind in susceptible])
        ix = np.array([ind.x for ind in infectious])
        iy = np.array([ind.y for ind in infectious])
        dist = np.hypot(sx[:, None] - ix[None, :], sy[:, None] - iy[None, :])
        threshold = float(self.distance_threshold)
        pair_prob = np.where(dist <= threshold, self.beta * (1.0 - dist / threshold), 0.0)
        pair_prob = np.clip(pair_prob, 0.0, 1.0)
        infection_prob = 1.0 - np.prod(1.0 - pair_prob, axis=1)
        hits = np.random.random(len(susceptible)) < infection_prob
        for ind, hit in zip(susceptible, hits):
            if hit:
                ind.state = "E"

    def _count_states(self):
        counts = {state: 0 for state in STATES}
        counts["isolated"] = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                counts["isolated"] += 1
        return counts

    def _record_snapshot(self, day):
        self.snapshots.append(
            {
                "day": int(day),
                "x": np.array([ind.x for ind in self.individuals]),
                "y": np.array([ind.y for ind in self.individuals]),
                "states": np.array([ind.state for ind in self.individuals]),
                "isolated": np.array([ind.is_isolated for ind in self.individuals]),
            }
        )

    def run_simulation(self):
        """Run the agent-based simulation.

        Returns a dict with daily arrays 'time', 'S', 'E', 'I', 'R', 'isolated'
        and 'run_time_seconds'. Spatial snapshots for animation are stored in self.snapshots.
        """
        start = time.perf_counter()
        np.random.seed(int(self.seed))
        self.individuals = self._create_population()
        self.snapshots = []
        steps_per_day = max(1, int(round(1.0 / float(self.dt))))
        total_steps = int(round(float(self.days) / float(self.dt)))
        sigma_step = float(self.sigma) * math.sqrt(float(self.dt))

        counts_log = [self._count_states()]
        self._record_snapshot(0)
        for step in range(1, total_steps + 1):
            for ind in self.individuals:
                ind.move(sigma_step, float(self.grid_size))
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(
                    float(self.sigma_rate),
                    float(self.gamma),
                    float(self.v1),
                    float(self.v2),
                    float(self.isolation_duration),
                    float(self.dt),
                )
            if step % steps_per_day == 0:
                day = step // steps_per_day
                counts_log.append(self._count_states())
                if day % int(self.frame_interval) == 0:
                    self._record_snapshot(day)

        self.history = {
            "time": np.arange(len(counts_log)),
            "S": np.array([c["S"] for c in counts_log], dtype=float),
            "E": np.array([c["E"] for c in counts_log], dtype=float),
            "I": np.array([c["I"] for c in counts_log], dtype=float),
            "R": np.array([c["R"] for c in counts_log], dtype=float),
            "isolated": np.array([c["isolated"] for c in counts_log], dtype=float),
            "run_time_seconds": time.perf_counter() - start,
        }
        return self.history
