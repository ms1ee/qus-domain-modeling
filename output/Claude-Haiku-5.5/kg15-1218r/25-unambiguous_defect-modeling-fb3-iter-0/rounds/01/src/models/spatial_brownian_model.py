"""Spatial SEIR model on a 2-D grid with Brownian motion and isolation strategies.

Each individual performs a Brownian random walk on a square grid with reflecting
boundaries. Susceptible individuals near infectious individuals become exposed
with a probability that decreases linearly with distance up to the transmission
distance. Exposed and infectious individuals may be placed into isolation
(rates v1 and v2 respectively) for ``isolation_duration`` days, during which they
neither move nor transmit infection.
"""

import math
from dataclasses import dataclass

import numpy as np
from scipy.spatial import cKDTree

from models._numerics import (
    check_number,
    check_positive_int,
    check_time_step,
    merge_config,
)

# Brownian motion intensity: the per-day displacement along each axis is
# normally distributed with standard deviation sigma (grid units per sqrt(day)).
BROWNIAN_STEP_SCALE = 1.0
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
    "days": 100,
    "dt": 1.0,
    "initial_infected": 5,
    "transmission_distance": 4.0,
    "snapshot_interval": 5,
}


@dataclass(frozen=True)
class IsolationStrategy:
    """A named isolation policy (exposed rate v1, infectious rate v2, duration)."""

    name: str
    exposed_isolation_rate: float
    infectious_isolation_rate: float
    isolation_duration_days: int

    def apply(self, base_config):
        """Return a copy of ``base_config`` with this strategy's isolation settings."""
        cfg = dict(base_config)
        cfg["v1"] = self.exposed_isolation_rate
        cfg["v2"] = self.infectious_isolation_rate
        cfg["isolation_duration"] = self.isolation_duration_days
        return cfg


ISOLATION_STRATEGIES = (
    IsolationStrategy("no_isolation", 0.0, 0.0, 14),
    IsolationStrategy("exposed_only", 1.0 / 5.0, 0.0, 14),
    IsolationStrategy("infectious_only", 0.0, 1.0 / 3.0, 14),
    IsolationStrategy("full_isolation", 1.0 / 5.0, 1.0 / 3.0, 14),
    IsolationStrategy("full_isolation_7d", 1.0 / 5.0, 1.0 / 3.0, 7),
)


def _reflect(value, size):
    """Fold a coordinate into [0, size] with reflecting boundaries.

    Works for displacements of any magnitude: the position is taken modulo the
    period 2*size, and the upper half of each period is mirrored back.
    """
    period = 2.0 * size
    folded = math.fmod(value, period)
    if folded < 0.0:
        folded += period
    if folded > size:
        folded = period - folded
    return min(max(folded, 0.0), size)


class Individual:
    """A single person located on the grid."""

    def __init__(self, x, y, state="S"):
        if state not in STATES:
            raise ValueError(f"invalid state {state!r}; expected one of {STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0
        self.isolation_completed = False

    def move(self, sigma, grid_size):
        """One Brownian motion step (one day).

        Each coordinate changes by an independent N(0, sigma^2) increment, then
        is reflected back into [0, grid_size]. Isolated individuals do not move,
        and sigma = 0 leaves the position unchanged.
        """
        sigma = check_number("sigma", sigma, minimum=0.0)
        size = check_number("grid_size", grid_size)
        if size <= 0:
            raise ValueError(f"grid_size must be positive, got {grid_size}")
        if self.is_isolated or sigma == 0.0:
            return
        dx, dy = np.random.normal(0.0, sigma * BROWNIAN_STEP_SCALE, size=2)
        self.x = _reflect(self.x + float(dx), size)
        self.y = _reflect(self.y + float(dy), size)

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression and isolation management.

        sigma_rate: E -> I rate; gamma: I -> R rate; v1 / v2: isolation rates for
        exposed / infectious individuals; isolation_duration: days in isolation.
        """
        # Advance the isolation clock and release after the isolation period.
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._end_isolation()

        # Disease progression.
        if self.state == "E":
            if np.random.random() < 1.0 - math.exp(-sigma_rate * dt):
                self.state = "I"
        elif self.state == "I":
            if np.random.random() < 1.0 - math.exp(-gamma * dt):
                self.state = "R"
                if self.is_isolated:
                    self._end_isolation()

        # Isolation trigger (one isolation episode per individual).
        if not self.is_isolated and not self.isolation_completed and self.state in ("E", "I"):
            rate = v1 if self.state == "E" else v2
            if rate > 0 and np.random.random() < 1.0 - math.exp(-rate * dt):
                self.is_isolated = True
                self.isolation_time = 0.0

    def _end_isolation(self):
        self.is_isolated = False
        self.isolation_completed = True


class SpatialBrownianModel:
    """Individual-based spatial SEIR model with Brownian movement."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.config = cfg
        self.grid_size = check_positive_int("grid_size", cfg["grid_size"])
        self.num_individuals = check_positive_int("num_individuals", cfg["num_individuals"])
        self.sigma = check_number("sigma", cfg["sigma"], minimum=0.0)
        self.beta = check_number("beta", cfg["beta"], minimum=0.0)
        self.sigma_rate = check_number("sigma_rate", cfg["sigma_rate"], minimum=0.0)
        self.gamma = check_number("gamma", cfg["gamma"], minimum=0.0)
        self.v1 = check_number("v1", cfg["v1"], minimum=0.0)
        self.v2 = check_number("v2", cfg["v2"], minimum=0.0)
        self.isolation_duration = check_number("isolation_duration", cfg["isolation_duration"], minimum=0.0)
        self.days = check_positive_int("days", cfg["days"])
        self.dt = check_time_step(cfg["dt"])
        initial = check_number("initial_infected", cfg["initial_infected"], minimum=0.0)
        if initial > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.initial_infected = int(initial)
        self.transmission_distance = check_number("transmission_distance", cfg["transmission_distance"])
        if self.transmission_distance <= 0:
            raise ValueError("transmission_distance must be positive")
        self.snapshot_interval = check_positive_int("snapshot_interval", cfg["snapshot_interval"])
        self.individuals = self._create_population()
        self.snapshots = []
        self.history = None

    def _create_population(self):
        """Place individuals uniformly at random; mark a random subset as infectious."""
        n = self.num_individuals
        positions = np.random.uniform(0.0, self.grid_size, size=(n, 2))
        infected = set(np.random.choice(n, size=self.initial_infected, replace=False).tolist())
        return [
            Individual(positions[k, 0], positions[k, 1], "I" if k in infected else "S")
            for k in range(n)
        ]

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance (grid units) between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step: susceptible individuals near infectious ones may become exposed.

        Only non-isolated individuals take part. The probability of infection from
        an infectious neighbour at distance d is beta * dt * (1 - d / R) for d < R,
        and the contributions of all neighbours are combined multiplicatively.
        Returns the number of newly exposed individuals.
        """
        infectious = [ind for ind in self.individuals if ind.state == "I" and not ind.is_isolated]
        susceptible = [ind for ind in self.individuals if ind.state == "S" and not ind.is_isolated]
        if not infectious or not susceptible:
            return 0
        inf_xy = np.array([(ind.x, ind.y) for ind in infectious], dtype=float)
        sus_xy = np.array([(ind.x, ind.y) for ind in susceptible], dtype=float)
        radius = self.transmission_distance
        tree = cKDTree(inf_xy)
        neighbour_lists = tree.query_ball_point(sus_xy, r=radius)
        newly_exposed = 0
        for j, neighbours in enumerate(neighbour_lists):
            if not neighbours:
                continue
            idx = np.asarray(neighbours, dtype=int)
            dists = np.hypot(inf_xy[idx, 0] - sus_xy[j, 0], inf_xy[idx, 1] - sus_xy[j, 1])
            p = np.clip(self.beta * self.dt * (1.0 - dists / radius), 0.0, 1.0)
            p_infect = 1.0 - float(np.prod(1.0 - p))
            if np.random.random() < p_infect:
                susceptible[j].state = "E"
                newly_exposed += 1
        return newly_exposed

    def count_states(self):
        """Return counts of S, E, I, R and isolated individuals."""
        counts = {state: 0 for state in STATES}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        counts["isolated"] = isolated
        return counts

    def _snapshot(self, day):
        """Capture positions and states for animation frames."""
        return {
            "day": day,
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "state": np.array([ind.state for ind in self.individuals]),
            "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
        }

    def run_simulation(self):
        """Run the spatial simulation day by day.

        Each day: transmission and state/isolation updates (once per time step
        of length dt), followed by one Brownian movement step.

        Returns a dict with numpy arrays "time", "S", "E", "I", "R", "isolated"
        (one value per day, day 0 .. days). Snapshots for animation are stored in
        ``self.snapshots`` every ``snapshot_interval`` days.
        """
        steps_per_day = max(1, int(round(1.0 / self.dt)))
        records = {key: [] for key in ("time", "S", "E", "I", "R", "isolated")}
        self.snapshots = []
        for day in range(self.days + 1):
            counts = self.count_states()
            records["time"].append(day)
            for key in ("S", "E", "I", "R", "isolated"):
                records[key].append(counts[key])
            if day % self.snapshot_interval == 0:
                self.snapshots.append(self._snapshot(day))
            if day == self.days:
                break
            for _ in range(steps_per_day):
                self.transmission_step()
                for ind in self.individuals:
                    ind.update_state(
                        self.sigma_rate, self.gamma, self.v1, self.v2,
                        self.isolation_duration, self.dt,
                    )
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
        self.history = {key: np.asarray(val, dtype=float) for key, val in records.items()}
        return {key: val.copy() for key, val in self.history.items()}
