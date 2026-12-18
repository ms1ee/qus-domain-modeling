"""Spatial SEIR-type model on a 2D grid with Brownian motion and distance-based transmission."""
import math

import numpy as np

from config import SPATIAL_DEFAULTS
from models.common import is_finite_number, merge_config

STATES = ("S", "E", "I", "R")


def _reflect(position, length):
    """Reflect a coordinate back into [0, length] (reflecting walls)."""
    period = 2.0 * length
    p = math.fmod(position, period)
    if p < 0:
        p += period
    if p > length:
        p = period - p
    return p


def _event_probability(rate, dt):
    """Probability of at least one event within dt for a per-day rate."""
    return -math.expm1(-rate * dt)


class Individual:
    """A single person on the grid with position, epidemic state and isolation status."""

    def __init__(self, x, y, state):
        if state not in STATES:
            raise ValueError(f"Invalid state {state!r}; expected one of {STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0      # days spent in the current isolation
        self.isolation_used = False    # each individual is isolated at most once

    def move(self, sigma, grid_size):
        """One Brownian motion step; isolated individuals do not move."""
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

        sigma_rate: E -> I rate; gamma: I -> R rate;
        v1: isolation rate of exposed individuals; v2: isolation rate of infectious ones;
        isolation_duration: days of isolation before release.
        """
        # E -> I progression
        if self.state == "E" and np.random.random() < _event_probability(sigma_rate, dt):
            self.state = "I"
        # I -> R recovery
        if self.state == "I" and np.random.random() < _event_probability(gamma, dt):
            self.state = "R"
            self._release()
        # Isolation timer for isolated individuals
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release()
        # New isolation for exposed / infectious individuals
        elif not self.isolation_used and self.state in ("E", "I"):
            rate = v1 if self.state == "E" else v2
            if rate > 0 and np.random.random() < _event_probability(rate, dt):
                self.is_isolated = True
                self.isolation_used = True
                self.isolation_time = 0.0


class SpatialBrownianModel:
    """Individuals perform Brownian motion on a grid; infection depends on distance.

    Each infectious, non-isolated individual contributes to the infection probability
    of susceptible, non-isolated individuals within transmission_distance with
    probability beta * (1 - d / transmission_distance).
    """

    def __init__(self, config=None):
        self.config = merge_config(SPATIAL_DEFAULTS, config)
        self._validate(self.config)
        c = self.config
        self.grid_size = float(c["grid_size"])
        self.num_individuals = int(c["num_individuals"])
        self.sigma = float(c["sigma"])
        self.beta = float(c["beta"])
        self.transmission_distance = float(c["transmission_distance"])
        self.sigma_rate = float(c["sigma_rate"])
        self.gamma = float(c["gamma"])
        self.v1 = float(c["v1"])
        self.v2 = float(c["v2"])
        self.isolation_duration = float(c["isolation_duration"])
        self.days = int(c["days"])
        self.dt = float(c["dt"])
        self.initial_infected = int(c["initial_infected"])
        self.isolation_enabled = bool(c["isolation_enabled"])
        self.seed = c.get("seed")
        if self.seed is not None:
            np.random.seed(int(self.seed))
        self.individuals = []
        self.snapshots = []
        self.reset()

    @staticmethod
    def _validate(config):
        """Raise ValueError with a clear message for invalid spatial parameters."""
        def fail(msg):
            raise ValueError("Invalid spatial model parameters: " + msg)

        if not is_finite_number(config["grid_size"]) or config["grid_size"] <= 0:
            fail(f"grid_size must be positive, got {config['grid_size']!r}")
        n = config["num_individuals"]
        if not is_finite_number(n) or n < 1 or int(n) != n:
            fail(f"num_individuals must be a positive integer, got {n!r}")
        if not is_finite_number(config["sigma"]) or config["sigma"] < 0:
            fail(f"sigma (Brownian intensity) must be >= 0, got {config['sigma']!r}")
        beta = config["beta"]
        if not is_finite_number(beta) or beta < 0 or beta > 1:
            fail(f"beta must be a probability in [0, 1], got {beta!r}")
        if not is_finite_number(config["transmission_distance"]) or config["transmission_distance"] <= 0:
            fail("transmission_distance must be positive")
        for key in ("sigma_rate", "gamma", "v1", "v2", "isolation_duration"):
            if not is_finite_number(config[key]) or config[key] < 0:
                fail(f"{key} must be a non-negative number, got {config[key]!r}")
        init = config["initial_infected"]
        if not is_finite_number(init) or init < 0 or init > n or int(init) != init:
            fail(f"initial_infected must be an integer in [0, num_individuals], got {init!r}")
        days = config["days"]
        if not is_finite_number(days) or days <= 0 or int(days) != days:
            fail(f"days must be a positive integer, got {days!r}")
        dt = config["dt"]
        if not is_finite_number(dt) or dt <= 0 or dt > 1 or abs(1.0 / dt - round(1.0 / dt)) > 1e-9:
            fail(f"dt must be in (0, 1] with 1/dt an integer, got {dt!r}")

    def reset(self):
        """Create a fresh population: random positions, initial infected individuals."""
        n = self.num_individuals
        xs = np.random.uniform(0.0, self.grid_size, n)
        ys = np.random.uniform(0.0, self.grid_size, n)
        infected = set(np.random.choice(n, self.initial_infected, replace=False).tolist())
        self.individuals = [
            Individual(xs[i], ys[i], "I" if i in infected else "S") for i in range(n)
        ]
        self.snapshots = []

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals on the grid."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step: infected susceptibles become 'E'.

        Only non-isolated infectious individuals transmit to non-isolated susceptibles.
        Returns the number of new exposures. No movement or other state changes occur.
        """
        infectious = [i for i in self.individuals if i.state == "I" and not i.is_isolated]
        susceptible = [i for i in self.individuals if i.state == "S" and not i.is_isolated]
        if not infectious or not susceptible or self.beta == 0:
            return 0
        src_x = np.array([i.x for i in infectious])
        src_y = np.array([i.y for i in infectious])
        tgt_x = np.array([i.x for i in susceptible])
        tgt_y = np.array([i.y for i in susceptible])
        dist = np.hypot(tgt_x[:, None] - src_x[None, :], tgt_y[:, None] - src_y[None, :])
        p_pair = self.beta * np.clip(1.0 - dist / self.transmission_distance, 0.0, None)
        # Probability of at least one successful contact: 1 - prod(1 - p_ij)
        log_escape = np.log1p(-p_pair).sum(axis=1)
        p_infect = -np.expm1(log_escape)
        hits = np.random.random(len(susceptible)) < p_infect
        for ind, hit in zip(susceptible, hits):
            if hit:
                ind.state = "E"
        return int(hits.sum())

    def count_states(self):
        """Return counts of S, E, I, R and of isolated individuals."""
        counts = {s: 0 for s in STATES}
        counts["isolated"] = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                counts["isolated"] += 1
        return counts

    def _record(self, day, history, new_infections):
        counts = self.count_states()
        history["time"].append(day)
        for key in STATES:
            history[key].append(counts[key])
        history["isolated"].append(counts["isolated"])
        history["new_infections"].append(new_infections)
        self.snapshots.append((
            day,
            np.array([i.x for i in self.individuals]),
            np.array([i.y for i in self.individuals]),
            np.array([i.state for i in self.individuals]),
            np.array([i.is_isolated for i in self.individuals], dtype=bool),
        ))

    def run_simulation(self):
        """Simulate the spatial epidemic from a fresh population.

        Returns a dict of arrays: time, S, E, I, R, isolated, new_infections (one value per day).
        """
        self.reset()
        v1 = self.v1 if self.isolation_enabled else 0.0
        v2 = self.v2 if self.isolation_enabled else 0.0
        steps = int(round(1.0 / self.dt))
        history = {k: [] for k in ("time", "S", "E", "I", "R", "isolated", "new_infections")}
        self._record(0, history, 0)
        for day in range(1, self.days + 1):
            new_inf = 0
            for _ in range(steps):
                new_inf += self.transmission_step()
                for ind in self.individuals:
                    ind.move(self.sigma, self.grid_size)
                for ind in self.individuals:
                    ind.update_state(self.sigma_rate, self.gamma, v1, v2,
                                     self.isolation_duration, self.dt)
            self._record(day, history, new_inf)
        return {k: np.asarray(v) for k, v in history.items()}
