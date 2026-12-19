"""Spatial SEIR-type model on a 2-D grid with Brownian motion, transmission by proximity
and isolation management.

Each individual performs a reflected Brownian motion on a square grid. A susceptible
individual becomes exposed with probability 1 - (1 - beta)^k, where k is the number of
infectious, non-isolated individuals within ``transmission_distance``. Exposed and
infectious individuals may be placed in isolation (rates v1 and v2); isolated individuals
do not move, neither infect nor get infected, and leave isolation after
``isolation_duration`` days.
"""

import logging
import math

import numpy as np
from scipy.spatial import cKDTree

from models.base_model import Model
from models.numerics import check_int, check_number, check_time_settings

logger = logging.getLogger(__name__)

STATES = ("S", "E", "I", "R")
STATE_CODES = {state: idx for idx, state in enumerate(STATES)}

ISOLATION_STRATEGIES = {
    "none": {"v1": 0.0, "v2": 0.0, "isolation_duration": 14},
    "exposed_only": {"v1": 1.0 / 5.0, "v2": 0.0, "isolation_duration": 14},
    "infectious_only": {"v1": 0.0, "v2": 1.0 / 3.0, "isolation_duration": 14},
    "combined": {"v1": 1.0 / 5.0, "v2": 1.0 / 3.0, "isolation_duration": 14},
}


def _probability(rate, dt):
    """Probability of at least one event of a Poisson process with ``rate`` in time ``dt``."""
    if rate <= 0:
        return 0.0
    return 1.0 - math.exp(-rate * dt)


def _reflect(value, limit):
    """Reflect a coordinate back into [0, limit] at the grid boundary."""
    if value < 0.0:
        value = -value
    if value > limit:
        value = 2.0 * limit - value
    return min(max(value, 0.0), limit)


class Individual:
    """An agent with a 2-D position, a health state and an isolation status."""

    def __init__(self, x, y, state="S"):
        if state not in STATES:
            raise ValueError(f"invalid health state {state!r}; expected one of {STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0  # days spent in the current isolation episode

    def move(self, sigma, grid_size):
        """One Brownian motion step; isolated individuals stay where they are."""
        if self.is_isolated:
            return
        dx, dy = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + dx, grid_size)
        self.y = _reflect(self.y + dy, grid_size)

    def _release(self):
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression and isolation management.

        Args:
            sigma_rate: E -> I rate.
            gamma: I -> R recovery rate.
            v1: isolation rate for exposed individuals.
            v2: isolation rate for infectious individuals.
            isolation_duration: length of an isolation episode in days.
            dt: time step in days.
        """
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release()

        if self.state == "E" and np.random.random() < _probability(sigma_rate, dt):
            self.state = "I"
        elif self.state == "I" and np.random.random() < _probability(gamma, dt):
            self.state = "R"
            self._release()

        if self.state in ("E", "I") and not self.is_isolated:
            rate = v1 if self.state == "E" else v2
            if np.random.random() < _probability(rate, dt):
                self.is_isolated = True
                self.isolation_time = 0.0


class SpatialBrownianModel(Model):
    """Spatial epidemic model driven by Brownian motion of individuals."""

    DEFAULT_CONFIG = {
        "grid_size": 50,
        "num_individuals": 2500,
        "sigma": 2.0,
        "beta": 0.04,
        "transmission_distance": 4.0,
        "sigma_rate": 0.1,
        "gamma": 0.1,
        "v1": 1.0 / 5.0,
        "v2": 1.0 / 3.0,
        "isolation_duration": 14,
        "days": 100,
        "dt": 1.0,
        "initial_infected": 10,
        "seed": 42,
    }

    def __init__(self, config=None):
        cfg = dict(self.DEFAULT_CONFIG)
        cfg.update(config or {})
        self.grid_size = check_int("grid_size", cfg["grid_size"], minimum=1)
        self.num_individuals = check_int("num_individuals", cfg["num_individuals"], minimum=1)
        self.sigma = check_number("sigma (Brownian intensity)", cfg["sigma"], minimum=0)
        self.beta = check_number("beta", cfg["beta"], minimum=0)
        if self.beta > 1.0:
            raise ValueError(f"beta must be a probability in [0, 1], got {self.beta}")
        self.transmission_distance = check_number(
            "transmission_distance", cfg["transmission_distance"], minimum=0, strict=True)
        self.sigma_rate = check_number("sigma_rate", cfg["sigma_rate"], minimum=0)
        self.gamma = check_number("gamma", cfg["gamma"], minimum=0)
        self.v1 = check_number("v1", cfg["v1"], minimum=0)
        self.v2 = check_number("v2", cfg["v2"], minimum=0)
        self.isolation_duration = check_number(
            "isolation_duration", cfg["isolation_duration"], minimum=0)
        self.days, self.dt = check_time_settings(cfg["days"], cfg["dt"])
        self.initial_infected = check_int("initial_infected", cfg["initial_infected"], minimum=0)
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.seed = None if cfg.get("seed") is None else check_int("seed", cfg["seed"], minimum=0)
        if self.seed is not None:
            np.random.seed(self.seed)
        self.individuals = self._create_individuals()
        super().__init__("SpatialBrownianSEIR", self.num_individuals, self.days)

    def _create_individuals(self):
        """Place individuals uniformly at random; the first ones start infectious."""
        positions = np.random.uniform(0.0, self.grid_size, size=(self.num_individuals, 2))
        individuals = []
        for idx in range(self.num_individuals):
            state = "I" if idx < self.initial_infected else "S"
            individuals.append(Individual(positions[idx, 0], positions[idx, 1], state))
        return individuals

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals in grid units."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step: infected susceptibles become exposed ("E").

        Only non-isolated infectious individuals transmit and only non-isolated
        susceptibles can be infected. Returns the number of new exposures.
        """
        if self.beta == 0.0:
            return 0
        infectious = [ind for ind in self.individuals if ind.state == "I" and not ind.is_isolated]
        susceptible = [ind for ind in self.individuals
                       if ind.state == "S" and not ind.is_isolated]
        if not infectious or not susceptible:
            return 0
        inf_points = np.array([[ind.x, ind.y] for ind in infectious])
        sus_points = np.array([[ind.x, ind.y] for ind in susceptible])
        tree = cKDTree(inf_points)
        counts = np.asarray(
            tree.query_ball_point(sus_points, r=self.transmission_distance, return_length=True),
            dtype=float)
        probabilities = 1.0 - (1.0 - self.beta) ** counts
        draws = np.random.random(len(susceptible)) < probabilities
        new_exposures = 0
        for ind, hit in zip(susceptible, draws):
            if hit:
                ind.state = "E"
                new_exposures += 1
        return new_exposures

    def _store(self, step, positions, codes, isolated, counts):
        """Record positions, state codes, isolation flags and state counts for one step."""
        for idx, ind in enumerate(self.individuals):
            positions[step, idx, 0] = ind.x
            positions[step, idx, 1] = ind.y
            codes[step, idx] = STATE_CODES[ind.state]
            isolated[step, idx] = ind.is_isolated
        for code in range(len(STATES)):
            counts[step, code] = np.count_nonzero(codes[step] == code)

    def run_simulation(self):
        """Run the spatial simulation.

        Each step performs: transmission, state/isolation update, Brownian movement.
        Returns a dict with arrays "time", "S", "E", "I", "R", "isolated" (counts per
        step), "positions" (steps x n x 2), "state_codes" (steps x n), "is_isolated"
        (steps x n bool), plus "grid_size" and "num_individuals".
        """
        n_steps = max(int(round(self.days / self.dt)), 1)
        n = len(self.individuals)
        positions = np.zeros((n_steps + 1, n, 2))
        codes = np.zeros((n_steps + 1, n), dtype=np.int8)
        isolated = np.zeros((n_steps + 1, n), dtype=bool)
        counts = np.zeros((n_steps + 1, len(STATES)))
        self._store(0, positions, codes, isolated, counts)
        sigma_step = self.sigma * math.sqrt(self.dt)
        for step in range(1, n_steps + 1):
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                 self.isolation_duration, self.dt)
            for ind in self.individuals:
                ind.move(sigma_step, self.grid_size)
            self._store(step, positions, codes, isolated, counts)
        time = np.arange(n_steps + 1) * self.dt
        return {
            "time": time,
            "S": counts[:, 0],
            "E": counts[:, 1],
            "I": counts[:, 2],
            "R": counts[:, 3],
            "isolated": isolated.sum(axis=1).astype(float),
            "positions": positions,
            "state_codes": codes,
            "is_isolated": isolated,
            "grid_size": self.grid_size,
            "num_individuals": n,
        }


def summarize_spatial_history(history):
    """Summary metrics (peak infectious count, time of peak, final totals) of a spatial run."""
    infectious = history["I"]
    idx = int(np.argmax(infectious))
    return {
        "peak_infected": float(infectious[idx]),
        "peak_time": float(history["time"][idx]),
        "final_total_infected": float(history["E"][-1] + history["I"][-1] + history["R"][-1]),
        "final_recovered": float(history["R"][-1]),
        "max_isolated": float(np.max(history["isolated"])),
    }
