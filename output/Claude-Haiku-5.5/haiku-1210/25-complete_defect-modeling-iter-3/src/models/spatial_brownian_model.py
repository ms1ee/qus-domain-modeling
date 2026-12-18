"""Spatial SEIR model on a 2D grid where individuals move by Brownian motion."""

import math
from dataclasses import dataclass

import numpy as np

from models.numerics import (check_int, check_nonnegative, check_positive,
                             merge_config, validate_days)

VALID_STATES = ("S", "E", "I", "R")

_rng = np.random.default_rng(42)


def set_random_seed(seed):
    """Re-create the module random generator so that runs are reproducible."""
    global _rng
    _rng = np.random.default_rng(seed)


def _reflect(value, length):
    """Reflect a coordinate back into [0, length] at the grid boundary."""
    period = 2.0 * length
    value = math.fmod(value, period)
    if value < 0:
        value += period
    if value > length:
        value = period - value
    return value


@dataclass(frozen=True)
class IsolationStrategy:
    """Isolation configuration: rates are per day and the duration is in days."""

    name: str
    exposed_isolation_rate: float
    infectious_isolation_rate: float
    isolation_duration_days: int

    def __post_init__(self):
        check_nonnegative("exposed_isolation_rate", self.exposed_isolation_rate)
        check_nonnegative("infectious_isolation_rate", self.infectious_isolation_rate)
        check_int("isolation_duration_days", self.isolation_duration_days, minimum=0)


def default_isolation_strategies():
    """Four strategies: no isolation, exposed only, infectious only, and combined."""
    return [
        IsolationStrategy("no_isolation", 0.0, 0.0, 14),
        IsolationStrategy("exposed_isolation", 1 / 5, 0.0, 14),
        IsolationStrategy("infectious_isolation", 0.0, 1 / 3, 14),
        IsolationStrategy("combined_isolation", 1 / 5, 1 / 3, 14),
    ]


class SpatialGrid:
    """Square 2D domain [0, width] x [0, height]."""

    def __init__(self, width, height):
        self.width = check_positive("width", width)
        self.height = check_positive("height", height)

    def random_position(self):
        """Return a uniformly random (x, y) position on the grid."""
        return _rng.uniform(0.0, self.width), _rng.uniform(0.0, self.height)


class Individual:
    """A single person with a position, a health state and an isolation status."""

    def __init__(self, x, y, state):
        if state not in VALID_STATES:
            raise ValueError(f"state must be one of {VALID_STATES}, got {state!r}")
        self.id = None
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0
        self.isolation_completed = False

    def move(self, sigma, grid_size):
        """One Brownian motion step (one day) with standard deviation ``sigma``.

        Isolated individuals do not move. Positions are reflected at the boundary.
        """
        if self.is_isolated or sigma <= 0:
            return
        step_x, step_y = _rng.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + step_x, grid_size)
        self.y = _reflect(self.y + step_y, grid_size)

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression and isolation management.

        sigma_rate: E -> I rate; gamma: I -> R rate; v1: isolation rate of exposed
        individuals; v2: isolation rate of infectious individuals; isolation lasts
        ``isolation_duration`` days (isolation_time grows by dt per call).
        """
        # 1. Disease progression.
        if self.state == "E":
            if _rng.random() < min(1.0, sigma_rate * dt):
                self.state = "I"
        elif self.state == "I":
            if _rng.random() < min(1.0, gamma * dt):
                self.state = "R"

        # 2. Ongoing isolation: count down and release.
        if self.is_isolated:
            self.isolation_time += dt
            if self.state == "R" or self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_completed = True
        # 3. Start a new isolation for exposed or infectious individuals.
        elif not self.isolation_completed:
            if self.state == "E":
                rate = v1
            elif self.state == "I":
                rate = v2
            else:
                rate = 0.0
            if rate > 0 and _rng.random() < min(1.0, rate * dt):
                self.is_isolated = True
                self.isolation_time = 0.0


DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "sigma_rate": 0.1,
    "gamma": 0.1,
    "v1": 1 / 5,
    "v2": 1 / 3,
    "isolation_duration": 14,
    "days": 200,
    "dt": 1.0,
    "initial_infected": 10,
    "latent_infectiousness": 0.5,
    "seed": 42,
    "snapshot_interval": 5,
}


class SpatialBrownianModel:
    """Agent-based spatial SEIR model with Brownian movement and isolation.

    Infection probability between a source and a susceptible individual at distance d
    is beta * exp(-d^2 / (2 sigma^2)) (times the source's relative infectiousness);
    the daily probability combines all sources.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.grid_size = check_positive("grid_size", cfg["grid_size"])
        self.num_individuals = check_int("num_individuals", cfg["num_individuals"], minimum=1)
        self.sigma = check_nonnegative("sigma", cfg["sigma"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        if self.beta > 1.0:
            raise ValueError("beta is a probability and must lie in [0, 1]")
        self.sigma_rate = check_nonnegative("sigma_rate", cfg["sigma_rate"])
        self.gamma = check_nonnegative("gamma", cfg["gamma"])
        self.v1 = check_nonnegative("v1", cfg["v1"])
        self.v2 = check_nonnegative("v2", cfg["v2"])
        self.isolation_duration = check_nonnegative("isolation_duration", cfg["isolation_duration"])
        self.days = validate_days(cfg["days"])
        self.dt = check_positive("dt", cfg["dt"])
        self.initial_infected = check_int("initial_infected", cfg["initial_infected"], minimum=0)
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.latent_infectiousness = check_nonnegative(
            "latent_infectiousness", cfg["latent_infectiousness"])
        self.snapshot_interval = check_int("snapshot_interval", cfg["snapshot_interval"], minimum=1)
        self.seed = None if cfg["seed"] is None else check_int("seed", cfg["seed"], minimum=0)

        self.grid = SpatialGrid(self.grid_size, self.grid_size)
        self.individuals = []
        self.snapshots = []
        if self.seed is not None:
            set_random_seed(self.seed)
        self._initialize_individuals()

    def _initialize_individuals(self):
        """Place individuals uniformly at random; the first few are infectious."""
        self.individuals = []
        for index in range(self.num_individuals):
            x, y = self.grid.random_position()
            individual = Individual(x, y, "S")
            individual.id = index
            self.individuals.append(individual)
        chosen = _rng.choice(self.num_individuals, size=self.initial_infected, replace=False)
        for index in chosen:
            self.individuals[int(index)].state = "I"

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step: infected susceptibles become exposed.

        Returns the number of new exposures. No movement or other state changes occur.
        """
        sources = [ind for ind in self.individuals
                   if not ind.is_isolated and ind.state in ("E", "I")]
        targets = [ind for ind in self.individuals if ind.state == "S"]
        if not sources or not targets or self.beta == 0.0:
            return 0
        weights = np.array([1.0 if s.state == "I" else self.latent_infectiousness
                            for s in sources], dtype=float)
        keep = weights > 0
        if not keep.any():
            return 0
        src_x = np.array([s.x for s in sources])[keep]
        src_y = np.array([s.y for s in sources])[keep]
        weights = weights[keep]
        tgt_x = np.array([t.x for t in targets])
        tgt_y = np.array([t.y for t in targets])

        dx = tgt_x[:, None] - src_x[None, :]
        dy = tgt_y[:, None] - src_y[None, :]
        dist_sq = dx * dx + dy * dy
        sigma = max(self.sigma, 1e-9)
        prob_pair = self.beta * np.exp(-dist_sq / (2.0 * sigma * sigma)) * weights[None, :]
        prob_pair = np.clip(prob_pair, 0.0, 1.0 - 1e-12)
        prob_any = -np.expm1(np.log1p(-prob_pair).sum(axis=1))

        infected = _rng.random(len(targets)) < prob_any
        for target, flag in zip(targets, infected):
            if flag:
                target.state = "E"
        return int(np.count_nonzero(infected))

    def _record(self, day, history):
        """Store state counts and, at the snapshot interval, the individual positions."""
        states = np.array([ind.state for ind in self.individuals])
        isolated = np.array([ind.is_isolated for ind in self.individuals], dtype=bool)
        for state in VALID_STATES:
            history[state][day] = np.count_nonzero(states == state)
        history["isolated"][day] = np.count_nonzero(isolated)
        if day % self.snapshot_interval == 0:
            self.snapshots.append({
                "day": day,
                "x": np.array([ind.x for ind in self.individuals]),
                "y": np.array([ind.y for ind in self.individuals]),
                "states": states,
                "isolated": isolated,
            })

    def run_simulation(self):
        """Run the daily loop: movement, transmission, then state update.

        Returns a dict with arrays time, S, E, I, R and isolated (count of isolated people),
        one value per day from day 0 to ``days``. Snapshots are stored in ``self.snapshots``.
        """
        self.snapshots = []
        history = {key: np.zeros(self.days + 1) for key in ("S", "E", "I", "R", "isolated")}
        self._record(0, history)
        for day in range(1, self.days + 1):
            for individual in self.individuals:
                individual.move(self.sigma, self.grid_size)
            self.transmission_step()
            for individual in self.individuals:
                individual.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                        self.isolation_duration, self.dt)
            self._record(day, history)
        return {"time": np.arange(self.days + 1, dtype=float), **history}
