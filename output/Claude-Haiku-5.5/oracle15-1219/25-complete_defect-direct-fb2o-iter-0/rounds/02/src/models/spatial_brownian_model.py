"""Spatial SEIR-type model on a 2-D grid with Brownian motion and isolation."""

import math
from collections import Counter

import numpy as np

from .utils import require_non_negative, require_positive, resolve_time_grid

STATES = ("S", "E", "I", "R")
STATE_CODES = {"S": 0, "E": 1, "I": 2, "R": 3}
TRANSMISSION_CHUNK = 512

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
    "initial_infected": 5,
    "seed": 42,
}


def _event_probability(rate, dt):
    """Probability that a Poisson event with the given rate occurs within dt."""
    return 1.0 - math.exp(-max(float(rate), 0.0) * float(dt))


def _reflect(position, upper):
    """Reflect a coordinate back into [0, upper] at the grid boundary."""
    if position < 0.0:
        position = -position
    if position > upper:
        position = 2.0 * upper - position
    return float(min(max(position, 0.0), upper))


class Individual:
    """One agent with a 2-D position, infection state and isolation status."""

    def __init__(self, x, y, state):
        if state not in STATES:
            raise ValueError(f"state must be one of {STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """One Brownian motion step (one day); isolated individuals stay still."""
        if sigma < 0:
            raise ValueError("sigma must be non-negative")
        if self.is_isolated:
            return
        dx, dy = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + dx, grid_size)
        self.y = _reflect(self.y + dy, grid_size)

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression and isolation management."""
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release()

        if self.state == "E":
            if np.random.random() < _event_probability(sigma_rate, dt):
                self.state = "I"
            elif not self.is_isolated and np.random.random() < _event_probability(v1, dt):
                self._isolate()
        elif self.state == "I":
            if np.random.random() < _event_probability(gamma, dt):
                self.state = "R"
                self._release()
            elif not self.is_isolated and np.random.random() < _event_probability(v2, dt):
                self._isolate()

    def _isolate(self):
        self.is_isolated = True
        self.isolation_time = 0.0

    def _release(self):
        self.is_isolated = False
        self.isolation_time = 0.0


class SpatialBrownianModel:
    """Agent-based spatial epidemic model on a grid_size x grid_size lattice.

    Individuals start in distinct grid cells (integer coordinates).
    The per-contact transmission probability at distance d is
    beta * exp(-d^2 / (2 sigma^2)); a susceptible becomes exposed with probability
    1 - prod(1 - p_ij) over all non-isolated infectious individuals j.
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.config = cfg
        self.grid_size = int(require_positive("grid_size", cfg["grid_size"]))
        self.num_individuals = int(require_positive("num_individuals", cfg["num_individuals"]))
        if self.num_individuals > self.grid_size * self.grid_size:
            raise ValueError("num_individuals cannot exceed the number of grid cells")
        self.sigma = require_positive("sigma", cfg["sigma"])
        self.beta = require_non_negative("beta", cfg["beta"])
        if self.beta > 1.0:
            raise ValueError("beta is a probability-like parameter and must be <= 1")
        self.sigma_rate = require_non_negative("sigma_rate", cfg["sigma_rate"])
        self.gamma = require_non_negative("gamma", cfg["gamma"])
        self.v1 = require_non_negative("v1", cfg["v1"])
        self.v2 = require_non_negative("v2", cfg["v2"])
        self.isolation_duration = require_positive("isolation_duration", cfg["isolation_duration"])
        self.days, self.steps_per_day = resolve_time_grid(cfg["days"], cfg["dt"])
        self.dt = 1.0 / self.steps_per_day
        self.initial_infected = int(require_non_negative("initial_infected",
                                                         cfg["initial_infected"]))
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.seed = cfg.get("seed")
        if self.seed is not None:
            np.random.seed(int(self.seed))
        self.individuals = self._create_population()
        self.results = None

    def _create_population(self):
        """Place individuals in distinct grid cells; seed initial infections."""
        n = self.num_individuals
        cells = np.random.choice(self.grid_size * self.grid_size, n, replace=False)
        infected = set(np.random.choice(n, self.initial_infected, replace=False).tolist())
        individuals = []
        for i, cell in enumerate(cells):
            x = float(cell % self.grid_size)
            y = float(cell // self.grid_size)
            individuals.append(Individual(x, y, "I" if i in infected else "S"))
        return individuals

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals on the grid."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_probability(self, distance):
        """Per-contact infection probability at a given spatial distance."""
        return self.beta * math.exp(-(float(distance) ** 2) / (2.0 * self.sigma ** 2))

    def transmission_step(self):
        """Infect susceptibles near non-isolated infectious individuals; return new E count."""
        susceptible = [ind for ind in self.individuals if ind.state == "S"]
        infectious = [ind for ind in self.individuals
                      if ind.state == "I" and not ind.is_isolated]
        if not susceptible or not infectious:
            return 0

        sx = np.array([ind.x for ind in susceptible])
        sy = np.array([ind.y for ind in susceptible])
        ix = np.array([ind.x for ind in infectious])
        iy = np.array([ind.y for ind in infectious])

        escape = np.ones(len(susceptible))
        denom = 2.0 * self.sigma ** 2
        for start in range(0, len(susceptible), TRANSMISSION_CHUNK):
            stop = start + TRANSMISSION_CHUNK
            dx = sx[start:stop, None] - ix[None, :]
            dy = sy[start:stop, None] - iy[None, :]
            kernel = self.beta * np.exp(-(dx * dx + dy * dy) / denom)
            escape[start:stop] = np.prod(1.0 - kernel, axis=1)

        p_infection = 1.0 - escape
        draws = np.random.random(len(susceptible))
        newly = draws < p_infection
        for ind, flag in zip(susceptible, newly):
            if flag:
                ind.state = "E"
        return int(newly.sum())

    def _record(self, history, snapshots, new_infections):
        counts = Counter(ind.state for ind in self.individuals)
        history["S"].append(counts.get("S", 0))
        history["E"].append(counts.get("E", 0))
        history["I"].append(counts.get("I", 0))
        history["R"].append(counts.get("R", 0))
        history["isolated"].append(sum(1 for ind in self.individuals if ind.is_isolated))
        history["new_infections"].append(new_infections)
        snapshots.append(np.array(
            [[ind.x, ind.y, STATE_CODES[ind.state], float(ind.is_isolated)]
             for ind in self.individuals], dtype=float))

    def run_simulation(self):
        """Run the simulation and return daily time series plus per-day position snapshots."""
        history = {key: [] for key in ("S", "E", "I", "R", "isolated", "new_infections")}
        snapshots = []
        self._record(history, snapshots, 0)
        for _ in range(self.days):
            new_inf = 0
            for _ in range(self.steps_per_day):
                new_inf += self.transmission_step()
                for ind in self.individuals:
                    ind.move(self.sigma, self.grid_size)
                for ind in self.individuals:
                    ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                     self.isolation_duration, self.dt)
            self._record(history, snapshots, new_inf)

        result = {key: np.asarray(value, dtype=float) for key, value in history.items()}
        result["time"] = np.arange(self.days + 1, dtype=float)
        result["snapshots"] = snapshots
        self.results = result
        return result
