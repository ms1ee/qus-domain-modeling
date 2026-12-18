"""Spatial SEIR model on a 2-D grid with Brownian motion of individuals.

* Individuals move by independent Gaussian steps (Brownian motion) with
  standard deviation ``sigma`` per day, reflected at the grid boundary.
* Transmission happens between a susceptible and each infectious individual
  within ``distance_threshold`` grid units. The per-contact probability is
  beta * (1 - d / distance_threshold), so it decreases with distance and
  vanishes at the threshold.
* Isolation: exposed individuals are isolated with rate v1, infectious ones
  with rate v2; isolated individuals neither move nor transmit or receive
  infection, and are released after ``isolation_duration`` days.
"""

import logging
import math

import numpy as np

from models.validation import (
    check_rate,
    check_time,
    is_real_number,
    raise_if_errors,
)

logger = logging.getLogger(__name__)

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
    "initial_infected": 20,
    "distance_threshold": 4.0,
    "seed": 42,
    "store_snapshots": True,
}


def _event_probability(rate, dt):
    """Probability that a Poisson event of given rate happens within dt."""
    if rate <= 0:
        return 0.0
    return 1.0 - math.exp(-rate * dt)


def _reflect(pos, size):
    """Reflect a coordinate back into [0, size)."""
    span = 2.0 * size
    p = math.fmod(pos, span)
    if p < 0:
        p += span
    if p > size:
        p = span - p
    return min(max(p, 0.0), size - 1e-9)


def validate_spatial_parameters(config):
    """Return a list of parameter errors (empty if valid)."""
    errors = []
    grid = config["grid_size"]
    if not is_real_number(grid) or grid <= 0:
        errors.append(f"abnormal population/grid value: grid_size must be positive, got {grid!r}")
    n = config["num_individuals"]
    if not is_real_number(n) or n <= 0 or float(n) != math.floor(float(n)):
        errors.append(f"abnormal population value: num_individuals must be a positive integer, got {n!r}")
    check_rate("sigma", config["sigma"], errors)
    check_rate("beta", config["beta"], errors, maximum=1.0)
    check_rate("sigma_rate", config["sigma_rate"], errors)
    check_rate("gamma", config["gamma"], errors)
    check_rate("v1", config["v1"], errors)
    check_rate("v2", config["v2"], errors)
    check_rate("isolation_duration", config["isolation_duration"], errors)
    thr = config["distance_threshold"]
    if not is_real_number(thr) or thr <= 0:
        errors.append(f"out-of-range parameter: distance_threshold must be positive, got {thr!r}")
    init = config["initial_infected"]
    if not is_real_number(init) or init < 0 or (is_real_number(n) and init > n):
        errors.append(f"abnormal initial condition: initial_infected must be in [0, num_individuals], got {init!r}")
    check_time(config["days"], config["dt"], errors)
    return errors


class Individual:
    """A single person on the grid."""

    def __init__(self, x, y, state):
        if state not in ("S", "E", "I", "R"):
            raise ValueError(f"invalid state {state!r}; expected one of S, E, I, R")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """One Brownian motion step; isolated individuals stay still."""
        if self.is_isolated:
            return
        dx, dy = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + dx, grid_size)
        self.y = _reflect(self.y + dy, grid_size)

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression and isolation management."""
        # Disease progression: E -> I (rate sigma_rate), I -> R (rate gamma).
        if self.state == "E" and np.random.random() < _event_probability(sigma_rate, dt):
            self.state = "I"
        elif self.state == "I" and np.random.random() < _event_probability(gamma, dt):
            self.state = "R"

        # Isolation management.
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration or self.state == "R":
                self.is_isolated = False
                self.isolation_time = 0.0
        elif self.state == "E" and np.random.random() < _event_probability(v1, dt):
            self.is_isolated = True
            self.isolation_time = 0.0
        elif self.state == "I" and np.random.random() < _event_probability(v2, dt):
            self.is_isolated = True
            self.isolation_time = 0.0


class SpatialBrownianModel:
    """Agent-based spatial SEIR model driven by Brownian motion."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
        raise_if_errors(validate_spatial_parameters(cfg), "spatial Brownian")
        self.config = cfg
        for key, value in cfg.items():
            setattr(self, key, value)
        self.num_individuals = int(self.num_individuals)
        self.days = int(self.days)
        self.initial_infected = int(self.initial_infected)
        if self.seed is not None:
            np.random.seed(int(self.seed))
        self.individuals = self._create_population()
        self.history = None
        self.snapshots = []

    def _create_population(self):
        """Place individuals uniformly at random; mark the first ones as infectious."""
        n = self.num_individuals
        xs = np.random.uniform(0.0, self.grid_size, n)
        ys = np.random.uniform(0.0, self.grid_size, n)
        infected_idx = set(np.random.choice(n, size=self.initial_infected, replace=False).tolist())
        return [
            Individual(xs[i], ys[i], "I" if i in infected_idx else "S")
            for i in range(n)
        ]

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals in grid units."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def _bucket(self, ind):
        """Spatial bucket of width distance_threshold containing an individual.

        Any individual within the threshold lies in the same or an adjacent
        bucket, so a 3x3 bucket search finds every candidate contact.
        """
        width = float(self.distance_threshold)
        return (math.floor(ind.x / width), math.floor(ind.y / width))

    def transmission_step(self):
        """One infection step: infected susceptibles become exposed ("E").

        Only non-isolated infectious individuals transmit, and only non-isolated
        susceptibles can be infected. Each infectious individual within
        ``distance_threshold`` contributes an independent infection chance
        beta * (1 - d / distance_threshold). Returns the number of new exposures.
        """
        threshold = float(self.distance_threshold)
        buckets = {}
        for ind in self.individuals:
            if ind.state == "I" and not ind.is_isolated:
                buckets.setdefault(self._bucket(ind), []).append(ind)

        new_exposed = []
        for ind in self.individuals:
            if ind.state != "S" or ind.is_isolated:
                continue
            bx, by = self._bucket(ind)
            escape = 1.0
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for src in buckets.get((bx + dx, by + dy), ()):
                        d = self.calculate_distance(ind, src)
                        if d >= threshold:
                            continue
                        p = self.beta * (1.0 - d / threshold)
                        escape *= (1.0 - p)
            if escape < 1.0 and np.random.random() < 1.0 - escape:
                new_exposed.append(ind)

        for ind in new_exposed:
            ind.state = "E"
        return len(new_exposed)

    def _record(self, day, history):
        """Store compartment counts (and optionally positions) for ``day``."""
        states = [ind.state for ind in self.individuals]
        history["S"][day] = states.count("S")
        history["E"][day] = states.count("E")
        history["I"][day] = states.count("I")
        history["R"][day] = states.count("R")
        history["isolated"][day] = sum(ind.is_isolated for ind in self.individuals)
        if self.store_snapshots:
            self.snapshots.append({
                "day": day,
                "x": np.array([ind.x for ind in self.individuals]),
                "y": np.array([ind.y for ind in self.individuals]),
                "state": np.array(states),
                "isolated": np.array([ind.is_isolated for ind in self.individuals]),
            })

    def run_simulation(self):
        """Run the spatial simulation for ``days`` days.

        Returns a dict with arrays "time", "S", "E", "I", "R", "isolated".
        Snapshots of positions are stored in ``self.snapshots`` when enabled.
        """
        self.individuals = self._create_population()
        self.snapshots = []
        keys = ("S", "E", "I", "R", "isolated")
        history = {k: np.zeros(self.days + 1) for k in keys}
        history["time"] = np.arange(self.days + 1, dtype=float)
        for day in range(self.days + 1):
            self._record(day, history)
            if day == self.days:
                break
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                 self.isolation_duration, self.dt)
        self.history = history
        return history


def run_isolation_strategies(base_config, strategies):
    """Run the spatial model for each isolation strategy with the same seed.

    ``strategies`` maps a name to a dict with keys v1 and v2. Returns a dict of
    summary metrics per strategy.
    """
    results = {}
    for name, rates in strategies.items():
        cfg = dict(base_config)
        cfg.update(rates)
        model = SpatialBrownianModel(cfg)
        hist = model.run_simulation()
        total_infected = float(model.num_individuals - hist["S"][-1])
        results[name] = {
            "v1": float(rates["v1"]),
            "v2": float(rates["v2"]),
            "peak_I": float(np.max(hist["I"])),
            "peak_day": float(hist["time"][int(np.argmax(hist["I"]))]),
            "total_infected": total_infected,
            "attack_rate": total_infected / model.num_individuals,
            "final_R": float(hist["R"][-1]),
        }
        logger.info("Strategy %s: total infected=%d, peak I=%d",
                    name, int(total_infected), int(np.max(hist["I"])))
    return results
