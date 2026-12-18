"""Spatial epidemic model with Brownian motion and isolation management.

Individuals live on a square grid of side ``grid_size``. Each day they perform
a two-dimensional Gaussian random-walk step (intensity ``sigma``) with
reflecting boundaries. Infection spreads from infectious individuals to
susceptible individuals with a distance-dependent probability
    p_ij = beta * exp(-d_ij^2 / (2 * transmission_range^2)).
Exposed and infectious individuals may be placed in isolation with rates v1
and v2; isolated individuals neither move nor transmit, and leave isolation
after ``isolation_duration`` days.
"""
import math

import numpy as np

from models.numerics import (check_nonnegative, check_positive)

VALID_STATES = ("S", "E", "I", "R")
_RNG = np.random.default_rng()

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
    "initial_infected": 10,
    "transmission_range": 2.0,
    "isolation_enabled": True,
    "seed": None,
}


def set_random_seed(seed):
    """Re-seed the module random generator for reproducible runs."""
    global _RNG
    _RNG = np.random.default_rng(seed)


def _reflect(coordinate, upper):
    """Reflect a coordinate back into [0, upper]."""
    if coordinate < 0.0:
        coordinate = -coordinate
    if coordinate > upper:
        coordinate = 2.0 * upper - coordinate
    return min(max(coordinate, 0.0), upper)


def _event_occurs(rate, dt):
    """Bernoulli trial for a Poisson event of given rate over time dt."""
    if rate <= 0.0:
        return False
    return _RNG.random() < 1.0 - math.exp(-rate * dt)


class Individual:
    """A single agent with position, epidemiological state and isolation."""

    def __init__(self, x, y, state="S"):
        if state not in VALID_STATES:
            raise ValueError(f"invalid state {state!r}; expected one of "
                             f"{VALID_STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """Perform one Brownian motion step; isolated individuals stay put."""
        if self.is_isolated:
            return
        dx, dy = _RNG.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + dx, grid_size)
        self.y = _reflect(self.y + dy, grid_size)

    def _start_isolation(self):
        """Put the individual into isolation (new isolation period)."""
        self.is_isolated = True
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of isolation management and state progression.

        sigma_rate: E -> I rate; gamma: I -> R rate; v1: exposed isolation
        rate; v2: infectious isolation rate. ``isolation_time`` grows by dt
        per call while isolated; the individual is released once it reaches
        ``isolation_duration``. The accumulated time is kept at release and
        is reset only when a new isolation period starts.
        """
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.is_isolated = False

        if self.state == "E":
            if not self.is_isolated and _event_occurs(v1, dt):
                self._start_isolation()
            elif _event_occurs(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if not self.is_isolated and _event_occurs(v2, dt):
                self._start_isolation()
            elif _event_occurs(gamma, dt):
                self.state = "R"
                self.is_isolated = False
                self.isolation_time = 0.0


class SpatialBrownianModel:
    """Agent-based spatial SEIR-type model with Brownian motion."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        if config is not None:
            cfg.update(dict(config))
        self.grid_size = check_positive("grid_size", cfg["grid_size"])
        self.num_individuals = int(check_positive("num_individuals",
                                                  cfg["num_individuals"]))
        self.sigma = check_positive("sigma", cfg["sigma"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.sigma_rate = check_nonnegative("sigma_rate", cfg["sigma_rate"])
        self.gamma = check_nonnegative("gamma", cfg["gamma"])
        self.v1 = check_nonnegative("v1", cfg["v1"])
        self.v2 = check_nonnegative("v2", cfg["v2"])
        self.isolation_duration = check_nonnegative(
            "isolation_duration", cfg["isolation_duration"])
        self.days = check_positive("days", cfg["days"])
        self.dt = check_positive("dt", cfg["dt"])
        if self.dt > 1.0:
            raise ValueError("dt must not exceed 1 day")
        requested_infected = int(cfg["initial_infected"])
        if requested_infected < 0:
            raise ValueError("initial_infected must be non-negative")
        # Clamp to the population size so small populations remain valid.
        self.initial_infected = min(requested_infected, self.num_individuals)
        self.transmission_range = check_positive(
            "transmission_range", cfg["transmission_range"])
        self.isolation_enabled = bool(cfg["isolation_enabled"])
        self.seed = cfg["seed"]
        if self.seed is not None:
            set_random_seed(int(self.seed))
        self._v1 = self.v1 if self.isolation_enabled else 0.0
        self._v2 = self.v2 if self.isolation_enabled else 0.0
        self.individuals = self._create_individuals()
        self.frames = []
        self.history = None

    def _create_individuals(self):
        """Place individuals uniformly at random; seed initial infections."""
        xs = _RNG.uniform(0.0, self.grid_size, self.num_individuals)
        ys = _RNG.uniform(0.0, self.grid_size, self.num_individuals)
        infected = set(_RNG.choice(self.num_individuals,
                                   size=self.initial_infected,
                                   replace=False).tolist())
        return [Individual(xs[i], ys[i], "I" if i in infected else "S")
                for i in range(self.num_individuals)]

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """Infect susceptibles near infectious individuals.

        Only non-isolated infectious individuals transmit and only non-isolated
        susceptibles can be infected. Newly infected individuals become "E".
        Returns the number of new infections.
        """
        sources = [ind for ind in self.individuals
                   if ind.state == "I" and not ind.is_isolated]
        targets = [ind for ind in self.individuals
                   if ind.state == "S" and not ind.is_isolated]
        if not sources or not targets or self.beta == 0.0:
            return 0
        target_xy = np.array([[t.x, t.y] for t in targets])
        source_xy = np.array([[s.x, s.y] for s in sources])
        log_survival = np.zeros(len(targets))
        chunk = 256
        scale = 2.0 * self.transmission_range ** 2
        for start in range(0, len(sources), chunk):
            block = source_xy[start:start + chunk]
            dx = block[:, 0, None] - target_xy[None, :, 0]
            dy = block[:, 1, None] - target_xy[None, :, 1]
            prob = self.beta * np.exp(-(dx * dx + dy * dy) / scale)
            log_survival += np.log1p(-np.minimum(prob, 1.0 - 1e-12)).sum(axis=0)
        infection_prob = -np.expm1(log_survival)
        hits = _RNG.random(len(targets)) < infection_prob
        for target, hit in zip(targets, hits):
            if hit:
                target.state = "E"
        return int(hits.sum())

    def state_counts(self):
        """Count individuals in each state and the number isolated."""
        counts = {state: 0 for state in VALID_STATES}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        counts["isolated"] = isolated
        return counts

    def _snapshot(self, time_value):
        """Capture positions and states for animation frames."""
        return {
            "time": float(time_value),
            "grid_size": self.grid_size,
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "state": [ind.state for ind in self.individuals],
            "isolated": np.array([ind.is_isolated for ind in self.individuals],
                                 dtype=bool),
        }

    def run_simulation(self, frame_interval=None):
        """Simulate the epidemic.

        Each step: transmission, state/isolation update, then movement.
        Returns arrays time, S, E, I, R and isolated (count of isolated people)
        sampled at every step (one per day when dt = 1). If ``frame_interval``
        is given, snapshots are stored in ``self.frames`` every that many steps.
        """
        n_steps = int(round(self.days / self.dt))
        if n_steps < 1:
            raise ValueError("simulation horizon is shorter than one step")
        self.frames = []
        time_axis = np.arange(n_steps + 1) * self.dt
        history = {key: np.zeros(n_steps + 1)
                   for key in ("S", "E", "I", "R", "isolated")}

        def record(index):
            counts = self.state_counts()
            for key in history:
                history[key][index] = counts[key]

        record(0)
        if frame_interval:
            self.frames.append(self._snapshot(time_axis[0]))
        for step in range(1, n_steps + 1):
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(self.sigma_rate, self.gamma, self._v1,
                                 self._v2, self.isolation_duration, self.dt)
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            record(step)
            if frame_interval and step % int(frame_interval) == 0:
                self.frames.append(self._snapshot(time_axis[step]))
        self.history = {"time": time_axis, **history}
        return dict(self.history)
