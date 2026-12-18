"""Spatial SEIR-type model with Brownian motion on a 2-D grid.

Individuals move on a ``grid_size x grid_size`` square with reflecting
boundaries, performing independent Gaussian (Brownian) steps. Susceptible
individuals are infected by infectious neighbours within a distance threshold,
with probability depending on the spatial distance. Exposed and infectious
individuals can be isolated under configurable strategies.
"""
import math

import numpy as np

from models.validation import (
    as_finite_float,
    check_non_negative,
    check_positive,
    check_rate,
    check_range,
    check_time_parameters,
)

_rng = np.random.default_rng()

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
    "days": 100,
    "dt": 1.0,
    "initial_infected": 10,
    "transmission_distance": 4.0,
    "seed": 2024,
    "snapshot_interval": 5,
}


def set_random_seed(seed=None):
    """Reset the module-level random generator (``None`` for fresh entropy)."""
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
    """Probability that a Poisson event with ``rate`` occurs within ``dt``."""
    return 1.0 - math.exp(-rate * dt)


class Individual:
    """A single agent with a 2-D position, disease state and isolation status."""

    VALID_STATES = ("S", "E", "I", "R")

    def __init__(self, x, y, state):
        if state not in self.VALID_STATES:
            raise ValueError(f"invalid state {state!r}; expected one of {self.VALID_STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """One Brownian motion step (one day). Isolated individuals stay put."""
        if self.is_isolated or sigma == 0:
            return
        step_x, step_y = _rng.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + step_x, grid_size)
        self.y = _reflect(self.y + step_y, grid_size)

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression and isolation management.

        * Isolated individuals accumulate ``isolation_time`` by ``dt`` and are
          released once it reaches ``isolation_duration``.
        * E -> I with rate ``sigma_rate``; I -> R with rate ``gamma``.
        * Exposed individuals are isolated with rate ``v1``, infectious ones
          with rate ``v2``; recovered individuals are never isolated.
        """
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0

        if self.state == "E" and _rng.random() < _event_probability(sigma_rate, dt):
            self.state = "I"
        elif self.state == "I" and _rng.random() < _event_probability(gamma, dt):
            self.state = "R"
            self.is_isolated = False
            self.isolation_time = 0.0

        if not self.is_isolated:
            if self.state == "E" and _rng.random() < _event_probability(v1, dt):
                self.is_isolated = True
                self.isolation_time = 0.0
            elif self.state == "I" and _rng.random() < _event_probability(v2, dt):
                self.is_isolated = True
                self.isolation_time = 0.0


class SpatialBrownianModel:
    """Agent-based spatial epidemic model driven by Brownian motion."""

    def __init__(self, config=None):
        user = dict(config or {})
        cfg = {**DEFAULT_CONFIG, **user}
        self.grid_size = check_positive("grid_size", cfg["grid_size"])

        n_raw = as_finite_float("num_individuals", cfg["num_individuals"])
        if n_raw < 1 or abs(n_raw - round(n_raw)) > 1e-9:
            raise ValueError(f"num_individuals must be a positive integer, got {cfg['num_individuals']}")
        self.num_individuals = int(round(n_raw))

        self.sigma = check_non_negative("Brownian motion intensity sigma", cfg["sigma"])
        self.beta = check_non_negative("transmission rate beta", cfg["beta"])
        if self.beta > 1.0:
            raise ValueError(f"transmission rate beta = {self.beta} is out of range [0, 1]")
        self.sigma_rate = check_rate("E->I transition rate sigma_rate", cfg["sigma_rate"])
        self.gamma = check_rate("recovery rate gamma", cfg["gamma"])
        self.v1 = check_rate("exposed isolation rate v1", cfg["v1"])
        self.v2 = check_rate("infectious isolation rate v2", cfg["v2"])
        self.isolation_duration = check_non_negative("isolation_duration", cfg["isolation_duration"])
        self.transmission_distance = check_positive("transmission_distance", cfg["transmission_distance"])

        init_raw = as_finite_float("initial_infected", cfg["initial_infected"])
        if abs(init_raw - round(init_raw)) > 1e-9 or not 0 <= init_raw <= self.num_individuals:
            raise ValueError(
                f"initial_infected must be an integer in [0, {self.num_individuals}], got {cfg['initial_infected']}"
            )
        self.initial_infected = int(round(init_raw))

        snap_raw = as_finite_float("snapshot_interval", cfg["snapshot_interval"])
        if snap_raw < 1:
            raise ValueError(f"snapshot_interval must be >= 1, got {cfg['snapshot_interval']}")
        self.snapshot_interval = int(snap_raw)

        self.days, steps = check_time_parameters(cfg["days"], cfg["dt"])
        if steps != 1:
            raise ValueError("the spatial model advances one day per step: dt must equal 1")
        self.dt = 1.0
        self.seed = cfg["seed"]
        self.config = cfg
        for key, value in cfg.items():
            if not hasattr(self, key):
                setattr(self, key, value)

        set_random_seed(self.seed)
        positions = _rng.uniform(0.0, self.grid_size, size=(self.num_individuals, 2))
        infected_idx = set(
            _rng.choice(self.num_individuals, size=self.initial_infected, replace=False).tolist()
        )
        self.individuals = [
            Individual(x, y, "I" if idx in infected_idx else "S")
            for idx, (x, y) in enumerate(positions.tolist())
        ]
        self.snapshots = []

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals (grid units)."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step: infectious neighbours infect susceptibles.

        For a susceptible individual the probability of infection is
        ``1 - prod(1 - p_ij)`` over infectious non-isolated individuals j, with
        ``p_ij = beta * max(0, 1 - d_ij / transmission_distance)``.
        Newly infected individuals become "E". Returns the number of new exposures.
        """
        infectious = [ind for ind in self.individuals if ind.state == "I" and not ind.is_isolated]
        susceptible = [ind for ind in self.individuals if ind.state == "S" and not ind.is_isolated]
        if not infectious or not susceptible:
            return 0

        src = np.array([[ind.x, ind.y] for ind in infectious])
        dst = np.array([[ind.x, ind.y] for ind in susceptible])
        dist = np.hypot(
            dst[:, None, 0] - src[None, :, 0],
            dst[:, None, 1] - src[None, :, 1],
        )
        pair_prob = self.beta * np.clip(1.0 - dist / self.transmission_distance, 0.0, None)
        p_infection = 1.0 - np.prod(1.0 - pair_prob, axis=1)
        hits = _rng.random(len(susceptible)) < p_infection

        exposed = 0
        for ind, hit in zip(susceptible, hits):
            if hit:
                ind.state = "E"
                exposed += 1
        return exposed

    def _counts(self):
        """Return state counts and the number of isolated individuals."""
        counts = {"S": 0, "E": 0, "I": 0, "R": 0}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        return counts, isolated

    def _snapshot(self, day):
        """Store positions and states for animation frames."""
        self.snapshots.append(
            {
                "day": day,
                "x": np.array([ind.x for ind in self.individuals]),
                "y": np.array([ind.y for ind in self.individuals]),
                "state": np.array([ind.state for ind in self.individuals]),
                "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
            }
        )

    def run_simulation(self):
        """Run the agent-based simulation day by day.

        Each day: Brownian movement, transmission, then state/isolation update.

        Returns
        -------
        dict
            "time", "S", "E", "I", "R", "isolated" numpy arrays (day 0..days).
        """
        days = self.days
        history = {key: np.zeros(days + 1) for key in ("S", "E", "I", "R", "isolated")}
        self.snapshots = []

        def record(day):
            counts, isolated = self._counts()
            for key in ("S", "E", "I", "R"):
                history[key][day] = counts[key]
            history["isolated"][day] = isolated
            if day % self.snapshot_interval == 0 or day == days:
                self._snapshot(day)

        record(0)
        for day in range(1, days + 1):
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(
                    self.sigma_rate,
                    self.gamma,
                    self.v1,
                    self.v2,
                    self.isolation_duration,
                    self.dt,
                )
            record(day)

        history["time"] = np.arange(days + 1)
        return history
