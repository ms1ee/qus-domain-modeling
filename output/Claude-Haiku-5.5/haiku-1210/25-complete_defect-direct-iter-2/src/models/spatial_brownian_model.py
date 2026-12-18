"""Spatial SEIR-type model with Brownian motion on a two-dimensional grid.

Individuals move on a square grid of side ``grid_size`` following independent
Brownian motions with intensity ``sigma``. Infection is transmitted between
individuals according to a spatial kernel: the per-day probability that a
susceptible individual at distance d from an infectious individual becomes
exposed is beta * exp(-d^2 / (2 sigma^2)). Exposed individuals become
infectious at rate ``sigma_rate`` and infectious individuals recover at rate
``gamma``. Exposed individuals are isolated at rate v1 and infectious
individuals at rate v2; isolated individuals stop moving and do not transmit
the disease. Isolation lasts ``isolation_duration`` days.
"""

import logging
import math

import numpy as np

from models.common import (
    check_dt,
    check_int,
    check_non_negative,
    check_positive,
    merge_config,
)
from settings import SPATIAL_DEFAULTS

logger = logging.getLogger(__name__)

STATES = ("S", "E", "I", "R")
_CHUNK_SIZE = 512


def _occurs(rate, dt):
    """Return True if a Poisson event with ``rate`` happens within ``dt`` days."""
    if rate <= 0.0:
        return False
    probability = -math.expm1(-rate * dt)
    return np.random.random() < probability


def _reflect(position, size):
    """Reflect a coordinate back into the interval [0, size]."""
    position = abs(position)
    if position > size:
        position = 2.0 * size - position
    return min(max(position, 0.0), size)


class Individual:
    """A single person located on the grid with an epidemiological state."""

    def __init__(self, x, y, state):
        """Create an individual.

        Args:
            x, y: float coordinates.
            state: one of "S", "E", "I", "R".

        Raises:
            ValueError: if the state is unknown.
        """
        if state not in STATES:
            raise ValueError(f"invalid state {state!r}; expected one of {STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """Perform one Brownian motion step; isolated individuals do not move.

        Args:
            sigma: standard deviation of the displacement per coordinate.
            grid_size: side length of the square domain (reflecting boundaries).
        """
        if self.is_isolated:
            return
        dx, dy = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + dx, grid_size)
        self.y = _reflect(self.y + dy, grid_size)

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """Advance the epidemiological state and the isolation status by ``dt``.

        Args:
            sigma_rate: E -> I rate (per day).
            gamma: I -> R rate (per day).
            v1: isolation rate of exposed individuals (per day).
            v2: isolation rate of infectious individuals (per day).
            isolation_duration: length of an isolation episode in days.
            dt: time increment in days; isolation_time grows by dt while isolated.
        """
        if self.state == "E":
            if _occurs(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if _occurs(gamma, dt):
                self.state = "R"

        if self.is_isolated:
            self.isolation_time += dt
            if self.state == "R" or self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0
        elif self.state == "E" and _occurs(v1, dt):
            self.is_isolated = True
            self.isolation_time = 0.0
        elif self.state == "I" and _occurs(v2, dt):
            self.is_isolated = True
            self.isolation_time = 0.0


class SpatialBrownianModel:
    """Agent-based spatial epidemic model driven by Brownian motion."""

    def __init__(self, config=None):
        """Create the model.

        Args:
            config: dict with keys grid_size, num_individuals, sigma, beta,
                sigma_rate, gamma, v1, v2, isolation_duration, days, dt,
                initial_infected (plus optional latent_infectious and seed).
                None selects the PRD values.

        Raises:
            ValueError: if a parameter is invalid.
        """
        cfg = merge_config(SPATIAL_DEFAULTS, config)
        self.config = cfg
        self.grid_size = check_positive("grid_size", cfg["grid_size"])
        self.num_individuals = check_int("num_individuals", cfg["num_individuals"], 1)
        self.sigma = check_positive("sigma", cfg["sigma"])
        self.beta = check_non_negative("beta", cfg["beta"])
        self.sigma_rate = check_non_negative("sigma_rate", cfg["sigma_rate"])
        self.gamma = check_non_negative("gamma", cfg["gamma"])
        self.v1 = check_non_negative("v1", cfg["v1"])
        self.v2 = check_non_negative("v2", cfg["v2"])
        self.isolation_duration = check_positive("isolation_duration", cfg["isolation_duration"])
        self.days = check_int("days", cfg["days"], 1)
        self.dt = check_dt(cfg["dt"])
        self.initial_infected = check_int("initial_infected", cfg["initial_infected"], 0)
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.latent_infectious = bool(cfg.get("latent_infectious", False))
        seed = cfg.get("seed")
        self.seed = None if seed is None else check_int("seed", seed, 0)
        self.substeps = max(1, int(round(1.0 / self.dt)))
        self.h = 1.0 / self.substeps
        self.time = 0
        self.history = []
        self.results = None
        self.individuals = []
        self._initialise()

    def _initialise(self):
        """Create the individuals with uniform random positions and initial infections."""
        if self.seed is not None:
            np.random.seed(self.seed)
        n = self.num_individuals
        positions = np.random.uniform(0.0, self.grid_size, size=(n, 2))
        infected = np.random.choice(n, size=self.initial_infected, replace=False)
        infected_set = {int(i) for i in infected}
        self.individuals = [
            Individual(positions[i, 0], positions[i, 1], "I" if i in infected_set else "S")
            for i in range(n)
        ]
        self.time = 0
        self.history = []

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals."""
        return float(math.hypot(ind1.x - ind2.x, ind1.y - ind2.y))

    def _infect(self, beta_eff):
        """Expose susceptibles according to the spatial kernel with per-step rate beta_eff."""
        if beta_eff <= 0.0 or not self.individuals:
            return
        states = np.array([ind.state for ind in self.individuals])
        isolated = np.array([ind.is_isolated for ind in self.individuals], dtype=bool)
        xy = np.array([[ind.x, ind.y] for ind in self.individuals], dtype=float)
        infectious = ((states == "I") | ((states == "E") & self.latent_infectious)) & ~isolated
        source_idx = np.flatnonzero(infectious)
        target_idx = np.flatnonzero(states == "S")
        if source_idx.size == 0 or target_idx.size == 0:
            return
        sources = xy[source_idx]
        two_sigma_sq = 2.0 * self.sigma * self.sigma
        new_exposed = []
        for start in range(0, target_idx.size, _CHUNK_SIZE):
            chunk = target_idx[start:start + _CHUNK_SIZE]
            diff = xy[chunk][:, None, :] - sources[None, :, :]
            dist_sq = np.sum(diff * diff, axis=2)
            prob = np.clip(beta_eff * np.exp(-dist_sq / two_sigma_sq), 0.0, 1.0 - 1e-12)
            log_escape = np.sum(np.log1p(-prob), axis=1)
            infection_prob = -np.expm1(log_escape)
            hit = np.random.random(chunk.size) < infection_prob
            new_exposed.extend(chunk[hit].tolist())
        for idx in new_exposed:
            self.individuals[idx].state = "E"

    def transmission_step(self):
        """One infection step over all individuals using self.beta.

        Infected susceptibles become "E". No movement or other state change occurs.
        """
        self._infect(self.beta)

    def step_day(self):
        """Advance the simulation by one day (split into sub-steps when dt < 1)."""
        sigma_step = self.sigma * math.sqrt(self.h)
        for _ in range(self.substeps):
            for ind in self.individuals:
                ind.move(sigma_step, self.grid_size)
            self._infect(self.beta * self.h)
            for ind in self.individuals:
                ind.update_state(
                    self.sigma_rate, self.gamma, self.v1, self.v2,
                    self.isolation_duration, self.h,
                )
        self.time += 1

    def _snapshot(self):
        """Store positions, states and isolation flags for animation frames."""
        return {
            "day": self.time,
            "x": np.array([ind.x for ind in self.individuals], dtype=float),
            "y": np.array([ind.y for ind in self.individuals], dtype=float),
            "state": np.array([ind.state for ind in self.individuals], dtype="<U1"),
            "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
        }

    def _counts(self):
        """Return the number of individuals in each state and in isolation."""
        states = np.array([ind.state for ind in self.individuals])
        counts = {state: int(np.count_nonzero(states == state)) for state in STATES}
        counts["isolated"] = int(sum(1 for ind in self.individuals if ind.is_isolated))
        return counts

    def run_simulation(self):
        """Run the full simulation from the initial configuration.

        Returns:
            dict with numpy arrays "time", "S", "E", "I", "R", "isolated"
            (one value per day, day 0 included). Frame snapshots are stored in
            ``self.history``.
        """
        self._initialise()
        records = {"time": [], "S": [], "E": [], "I": [], "R": [], "isolated": []}

        def record():
            counts = self._counts()
            records["time"].append(self.time)
            for state in STATES:
                records[state].append(counts[state])
            records["isolated"].append(counts["isolated"])

        record()
        self.history = [self._snapshot()]
        for _ in range(self.days):
            self.step_day()
            record()
            self.history.append(self._snapshot())
        self.results = {key: np.asarray(values) for key, values in records.items()}
        return dict(self.results)
