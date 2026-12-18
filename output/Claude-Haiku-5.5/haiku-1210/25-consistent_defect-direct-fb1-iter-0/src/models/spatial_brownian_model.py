"""Spatial epidemic model with Brownian motion on a 2-D grid.

* Individuals move by independent Brownian steps with reflecting boundaries.
* The grid is partitioned into spatial cells of side ``distance_threshold``;
  transmission happens only between individuals located in the same cell.
  Within a shared cell the infection probability is beta * (1 - d / threshold),
  where d is the distance between the infectious and the susceptible individual;
  pairs farther apart than ``distance_threshold`` never interact.
* Isolation: exposed individuals are isolated with rate v1, infectious
  individuals with rate v2; isolated individuals neither move nor transmit
  and are released after ``isolation_duration`` days.
"""

import logging
import math
from collections import Counter, defaultdict

import numpy as np

from .common import (
    check_finite_number,
    check_non_negative,
    check_positive,
    check_time_parameters,
    merge_config,
)

logger = logging.getLogger(__name__)

VALID_STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,                 # Brownian motion intensity (std. dev. per step)
    "beta": 0.04,                 # transmission rate
    "distance_threshold": 4.0,    # transmission distance threshold (grid units)
    "sigma_rate": 0.1,            # E -> I rate
    "gamma": 0.1,                 # I -> R rate
    "v1": 1.0 / 5.0,              # exposed isolation rate
    "v2": 1.0 / 3.0,              # infectious isolation rate
    "isolation_duration": 14.0,   # days
    "days": 100,
    "dt": 1.0,
    "initial_infected": 10,
    "snapshot_interval": 5,       # store positions every k steps for animation
}

# Module-level random generator; call set_random_seed() for reproducibility.
_rng = np.random.default_rng()


def set_random_seed(seed):
    """Re-seed the random generator used by the spatial model."""
    global _rng
    _rng = np.random.default_rng(seed)


def _reflect(position, grid_size):
    """Reflect a coordinate back into [0, grid_size]."""
    if position < 0.0:
        position = -position
    if position > grid_size:
        position = 2.0 * grid_size - position
    return min(max(position, 0.0), grid_size)


def _event_probability(rate, dt):
    """Probability that an event with per-day rate happens within a step of length dt."""
    return 1.0 - math.exp(-rate * dt)


class Individual:
    """A person on the grid with position, epidemiological state and isolation status."""

    def __init__(self, x, y, state="S"):
        if state not in VALID_STATES:
            raise ValueError(f"Individual state must be one of {VALID_STATES}, got {state!r}")
        self.x = check_finite_number("x", x)
        self.y = check_finite_number("y", y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """One Brownian motion step (one day). Isolated individuals stay put."""
        if self.is_isolated:
            return
        if sigma < 0:
            raise ValueError(f"Brownian intensity sigma must be non-negative, got {sigma}")
        dx, dy = _rng.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + dx, grid_size)
        self.y = _reflect(self.y + dy, grid_size)

    def _start_isolation(self):
        self.is_isolated = True
        self.isolation_time = 0.0

    def _release(self):
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression and isolation management.

        * E -> I with rate ``sigma_rate``; exposed people are isolated with rate v1.
        * I -> R with rate ``gamma``; infectious people are isolated with rate v2.
        * Isolated individuals accumulate ``isolation_time`` by ``dt`` per call
          (including the call in which isolation started) and are released once
          it reaches ``isolation_duration``.
        """
        if self.state == "R":
            self._release()
            return

        if self.state == "E":
            if _rng.random() < _event_probability(sigma_rate, dt):
                self.state = "I"
            elif not self.is_isolated and _rng.random() < _event_probability(v1, dt):
                self._start_isolation()
        elif self.state == "I":
            if _rng.random() < _event_probability(gamma, dt):
                self.state = "R"
                self._release()
            elif not self.is_isolated and _rng.random() < _event_probability(v2, dt):
                self._start_isolation()

        if self.state != "R" and self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release()


class SpatialBrownianModel:
    """Spatial SEIR-type simulation with Brownian motion and isolation."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.grid_size = check_positive("grid_size", cfg["grid_size"])

        n = check_positive("num_individuals", cfg["num_individuals"])
        if n != int(n):
            raise ValueError(f"num_individuals must be an integer, got {cfg['num_individuals']}")
        self.num_individuals = int(n)

        k = check_non_negative("initial_infected", cfg["initial_infected"])
        if k != int(k) or k > self.num_individuals:
            raise ValueError(
                "initial_infected must be an integer between 0 and num_individuals"
            )
        self.initial_infected = int(k)

        self.sigma = check_non_negative("sigma", cfg["sigma"])
        self.beta = check_non_negative("beta", cfg["beta"])
        if self.beta > 1.0:
            raise ValueError(f"beta is a probability scale and must be <= 1, got {self.beta}")
        self.distance_threshold = check_positive("distance_threshold", cfg["distance_threshold"])
        self.sigma_rate = check_non_negative("sigma_rate", cfg["sigma_rate"])
        self.gamma = check_non_negative("gamma", cfg["gamma"])
        self.v1 = check_non_negative("v1", cfg["v1"])
        self.v2 = check_non_negative("v2", cfg["v2"])
        if self.v1 > 1.0 or self.v2 > 1.0:
            raise ValueError("Isolation rates v1 and v2 must lie in [0, 1]")
        self.isolation_duration = check_non_negative("isolation_duration", cfg["isolation_duration"])
        snap = check_positive("snapshot_interval", cfg["snapshot_interval"])
        if snap != int(snap):
            raise ValueError("snapshot_interval must be a positive integer")
        self.snapshot_interval = int(snap)
        self.days, self.dt = check_time_parameters(cfg["days"], cfg["dt"])

        # Store any remaining (extra) configuration values as attributes too.
        for key, value in cfg.items():
            if not hasattr(self, key):
                setattr(self, key, value)

        self.individuals = []
        xs = _rng.uniform(0.0, self.grid_size, self.num_individuals)
        ys = _rng.uniform(0.0, self.grid_size, self.num_individuals)
        infected = set(
            _rng.choice(self.num_individuals, size=self.initial_infected, replace=False).tolist()
        ) if self.initial_infected > 0 else set()
        for i in range(self.num_individuals):
            state = "I" if i in infected else "S"
            self.individuals.append(Individual(xs[i], ys[i], state))

        self.time = 0.0
        self.snapshots = []
        self.history = None

    def calculate_distance(self, ind1, ind2) -> float:
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def _cell_index(self, ind):
        """Index of the spatial cell (side length distance_threshold) containing ind."""
        return (int(ind.x // self.distance_threshold), int(ind.y // self.distance_threshold))

    def transmission_step(self):
        """One infection step: susceptibles in the same cell as an infectious,
        non-isolated individual become exposed ("E") with a distance-dependent
        probability. Positions and other states are not changed."""
        cells = defaultdict(list)
        for ind in self.individuals:
            if not ind.is_isolated:
                cells[self._cell_index(ind)].append(ind)

        for members in cells.values():
            sources = [m for m in members if m.state == "I"]
            if not sources:
                continue
            for target in members:
                if target.state != "S":
                    continue
                for src in sources:
                    d = self.calculate_distance(src, target)
                    if d > self.distance_threshold:
                        continue
                    p = self.beta * (1.0 - d / self.distance_threshold)
                    if _rng.random() < p:
                        target.state = "E"
                        break

    def _record(self, step, counts):
        tally = Counter(ind.state for ind in self.individuals)
        for s in VALID_STATES:
            counts[s][step] = tally.get(s, 0)
        counts["isolated"][step] = sum(1 for ind in self.individuals if ind.is_isolated)

    def _maybe_snapshot(self, step, time):
        if step % self.snapshot_interval == 0:
            self.snapshots.append({
                "step": step,
                "time": time,
                "x": np.array([ind.x for ind in self.individuals]),
                "y": np.array([ind.y for ind in self.individuals]),
                "state": [ind.state for ind in self.individuals],
                "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
            })

    def run_simulation(self) -> dict:
        """Run the spatial simulation.

        Each step: Brownian movement, transmission, then state/isolation update.

        Returns
        -------
        dict with numpy arrays "time", "S", "E", "I", "R", "isolated"
        (counts per step, including step 0).
        """
        steps = int(round(self.days / self.dt))
        counts = {k: np.zeros(steps + 1) for k in VALID_STATES + ("isolated",)}
        self.snapshots = []
        self._record(0, counts)
        self._maybe_snapshot(0, 0.0)

        for step in range(1, steps + 1):
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(
                    self.sigma_rate, self.gamma, self.v1, self.v2,
                    self.isolation_duration, self.dt,
                )
            self.time = step * self.dt
            self._record(step, counts)
            self._maybe_snapshot(step, self.time)

        self.history = {"time": np.arange(steps + 1) * self.dt, **counts}
        return self.history


def compare_isolation_strategies(base_config, strategies) -> dict:
    """Run the spatial model under several isolation strategies.

    Parameters
    ----------
    base_config : dict
        Spatial model configuration.
    strategies : dict
        Maps strategy name -> dict of overridden config keys (e.g. {"v1": 0.0}).

    Returns
    -------
    dict mapping strategy name -> simulation history dict.
    """
    results = {}
    for name, overrides in strategies.items():
        cfg = merge_config(base_config, overrides)
        model = SpatialBrownianModel(cfg)
        results[name] = model.run_simulation()
        logger.info("Spatial strategy '%s' simulated", name)
    return results
