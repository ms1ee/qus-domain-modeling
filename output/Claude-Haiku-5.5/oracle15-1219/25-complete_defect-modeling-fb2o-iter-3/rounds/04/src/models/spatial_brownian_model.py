"""Spatial SEIR model with Brownian motion of individuals.

Individuals move on a square grid with independent Gaussian steps (a
discrete Brownian motion). Infection occurs between susceptible and
infectious individuals with a probability that decays with the distance
between them. Exposed and infectious individuals may be placed in isolation
for a fixed duration; isolated individuals neither move nor take part in
transmission.
"""

import math
from dataclasses import dataclass

import numpy as np

from models.base import EpidemicModel, merge_config, require_number

STATES = ("S", "E", "I", "R")
TRANSMISSION_CHUNK = 500

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "sigma_rate": 0.2,
    "gamma": 0.1,
    "v1": 0.2,
    "v2": 1.0 / 3.0,
    "isolation_duration": 14,
    "days": 100,
    "dt": 1.0,
    "initial_infected": 10,
    "kernel_scale": 1.0,
}


@dataclass(frozen=True)
class IsolationStrategy:
    """A named set of isolation parameters."""

    name: str
    exposed_isolation_rate: float
    infectious_isolation_rate: float
    isolation_duration_days: int


DEFAULT_ISOLATION_STRATEGIES = (
    IsolationStrategy("no_isolation", 0.0, 0.0, 14),
    IsolationStrategy("exposed_isolation", 1.0 / 5.0, 0.0, 14),
    IsolationStrategy("infectious_isolation", 0.0, 1.0 / 3.0, 14),
    IsolationStrategy("full_isolation", 1.0 / 5.0, 1.0 / 3.0, 14),
)


@dataclass(frozen=True)
class SpatialGrid:
    """Rectangular domain of the simulation."""

    width: float
    height: float


def _reflect(position, size):
    """Reflect a coordinate back into [0, size] at the domain boundary."""
    position = abs(position)
    if position > size:
        position = 2.0 * size - position
    return float(min(max(position, 0.0), size))


def _event_probability(rate, dt):
    """Probability that an exponential event with ``rate`` occurs within ``dt``."""
    if rate <= 0.0 or dt <= 0.0:
        return 0.0
    return 1.0 - math.exp(-rate * dt)


class Individual:
    """A single agent with position, epidemiological state and isolation status."""

    def __init__(self, x, y, state):
        if state not in STATES:
            raise ValueError(f"state must be one of {STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """Apply one Brownian motion step; isolated individuals stay put."""
        if self.is_isolated:
            return
        step = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + float(step[0]), grid_size)
        self.y = _reflect(self.y + float(step[1]), grid_size)

    def _progress(self, sigma_rate, gamma, dt):
        """Stochastic E -> I and I -> R transitions over one time step."""
        if self.state == "E":
            if np.random.random() < _event_probability(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if np.random.random() < _event_probability(gamma, dt):
                self.state = "R"

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of state progression and isolation management.

        Parameters
        ----------
        sigma_rate : float
            E -> I rate.
        gamma : float
            I -> R rate.
        v1 : float
            Isolation rate for exposed individuals.
        v2 : float
            Isolation rate for infectious individuals.
        isolation_duration : float
            Days an individual stays isolated.
        dt : float
            Time step length in days.
        """
        self._progress(sigma_rate, gamma, dt)
        if self.is_isolated:
            self.isolation_time += dt
            if self.state == "R" or self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0
            return
        if self.state == "E":
            rate = v1
        elif self.state == "I":
            rate = v2
        else:
            rate = 0.0
        if rate > 0.0 and np.random.random() < _event_probability(rate, dt):
            self.is_isolated = True
            self.isolation_time = 0.0


class SpatialBrownianModel(EpidemicModel):
    """Agent-based spatial SEIR model driven by Brownian motion."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        grid_size = require_number("grid_size", cfg["grid_size"], positive=True)
        count = require_number("num_individuals", cfg["num_individuals"], positive=True)
        self.grid_size = grid_size
        self.num_individuals = int(round(count))
        self.sigma = require_number("sigma", cfg["sigma"], nonnegative=True)
        self.beta = require_number("beta", cfg["beta"], nonnegative=True)
        if self.beta > 1.0:
            raise ValueError("beta must be a probability in [0, 1]")
        self.sigma_rate = require_number("sigma_rate", cfg["sigma_rate"], nonnegative=True)
        self.gamma = require_number("gamma", cfg["gamma"], nonnegative=True)
        self.v1 = require_number("v1", cfg["v1"], nonnegative=True)
        self.v2 = require_number("v2", cfg["v2"], nonnegative=True)
        self.isolation_duration = require_number(
            "isolation_duration", cfg["isolation_duration"], nonnegative=True
        )
        self.dt = require_number("dt", cfg["dt"], positive=True)
        self.kernel_scale = require_number("kernel_scale", cfg["kernel_scale"], positive=True)
        self.initial_infected = int(round(require_number(
            "initial_infected", cfg["initial_infected"], nonnegative=True)))
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        super().__init__("SpatialBrownian", self.num_individuals, cfg["days"])
        self.days = self.simulation_days
        self.grid = SpatialGrid(self.grid_size, self.grid_size)
        self.individuals = []
        self.result = None
        self.reset()

    # ------------------------------------------------------------------
    # Setup and geometry
    # ------------------------------------------------------------------
    def reset(self):
        """(Re)create individuals at uniform random positions.

        The first ``initial_infected`` randomly chosen individuals are
        infectious; all others are susceptible.
        """
        positions = np.random.uniform(0.0, self.grid_size, size=(self.num_individuals, 2))
        infected = set(np.random.choice(
            self.num_individuals, size=self.initial_infected, replace=False).tolist())
        self.individuals = [
            Individual(positions[k, 0], positions[k, 1], "I" if k in infected else "S")
            for k in range(self.num_individuals)
        ]

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_probability(self, distance):
        """Per-contact infection probability at a given distance (scalar or array)."""
        distance = np.asarray(distance, dtype=float)
        return self.beta * np.exp(-np.square(distance) / (2.0 * self.kernel_scale ** 2))

    # ------------------------------------------------------------------
    # Dynamics
    # ------------------------------------------------------------------
    def transmission_step(self):
        """Infect susceptible individuals near infectious ones.

        Only non-isolated susceptible and infectious individuals take part.
        A susceptible becomes exposed ("E") with probability
        ``1 - prod(1 - p_ij)`` over all infectious neighbours j.

        Returns
        -------
        int
            Number of new exposures in this step.
        """
        susceptible = [ind for ind in self.individuals
                       if ind.state == "S" and not ind.is_isolated]
        infectious = [ind for ind in self.individuals
                      if ind.state == "I" and not ind.is_isolated]
        if not susceptible or not infectious:
            return 0
        s_xy = np.array([[ind.x, ind.y] for ind in susceptible])
        i_xy = np.array([[ind.x, ind.y] for ind in infectious])
        log_escape = np.zeros(len(susceptible))
        for start in range(0, len(susceptible), TRANSMISSION_CHUNK):
            block = s_xy[start:start + TRANSMISSION_CHUNK]
            diff = block[:, None, :] - i_xy[None, :, :]
            distance = np.sqrt(np.sum(diff ** 2, axis=2))
            prob = np.clip(self.transmission_probability(distance), 0.0, 1.0 - 1e-12)
            log_escape[start:start + TRANSMISSION_CHUNK] = np.sum(np.log1p(-prob), axis=1)
        infection_prob = -np.expm1(log_escape)
        infected = np.random.random(len(susceptible)) < infection_prob
        for ind, flag in zip(susceptible, infected):
            if flag:
                ind.state = "E"
        return int(infected.sum())

    def _record(self, day, records, snapshots, record_snapshots):
        """Store counts and, optionally, a positional snapshot for one day."""
        states = np.array([ind.state for ind in self.individuals])
        isolated = np.array([ind.is_isolated for ind in self.individuals])
        for key in STATES:
            records[key].append(float(np.sum(states == key)))
        records["isolated"].append(float(np.sum(isolated)))
        if record_snapshots:
            snapshots.append({
                "day": day,
                "x": np.array([ind.x for ind in self.individuals]),
                "y": np.array([ind.y for ind in self.individuals]),
                "state": states,
                "isolated": isolated,
            })

    def run_simulation(self, record_snapshots=True):
        """Run the agent-based simulation for ``days`` days.

        Each day: all individuals move, transmission occurs, then every
        individual updates its state with time step ``dt``.

        Parameters
        ----------
        record_snapshots : bool
            If True, store per-day positions and states for animation.

        Returns
        -------
        dict
            ``"time"``, ``"S"``, ``"E"``, ``"I"``, ``"R"``, ``"isolated"``
            arrays (one value per day) and ``"snapshots"`` (list of dicts).
        """
        self.reset()
        records = {key: [] for key in STATES + ("isolated",)}
        snapshots = []
        self._record(0, records, snapshots, record_snapshots)
        for day in range(1, self.days + 1):
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                 self.isolation_duration, self.dt)
            self._record(day, records, snapshots, record_snapshots)
        self.result = {
            "time": np.arange(self.days + 1, dtype=float),
            "S": np.array(records["S"]),
            "E": np.array(records["E"]),
            "I": np.array(records["I"]),
            "R": np.array(records["R"]),
            "isolated": np.array(records["isolated"]),
            "snapshots": snapshots,
        }
        return self.result
