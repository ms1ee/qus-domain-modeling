"""Spatial SEIR-type model with Brownian motion and distance-based transmission.

Individuals live on a grid_size x grid_size plane. Each day they:
  1. may be infected by nearby infectious (or latently infectious) individuals,
     with probability beta*(1 - d/d_max) per source within distance d_max;
  2. progress E->I and I->R and may enter or leave isolation;
  3. perform a Brownian motion step (isolated individuals stay put).
"""
import math

import numpy as np

from models import validation

STATES = ("S", "E", "I", "R")


def _reflect(pos, length):
    """Reflect a coordinate back into [0, length]."""
    if pos < 0:
        pos = -pos
    if pos > length:
        pos = 2.0 * length - pos
    return min(max(pos, 0.0), float(length))


class Individual:
    """One person on the spatial grid."""

    def __init__(self, x, y, state="S"):
        if state not in STATES:
            raise ValueError(f"state must be one of {STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """One Brownian motion step with standard deviation sigma per axis."""
        if self.is_isolated:
            return
        dx, dy = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + dx, grid_size)
        self.y = _reflect(self.y + dy, grid_size)

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression and isolation management.

        sigma_rate: E -> I rate; gamma: I -> R rate;
        v1: isolation rate for exposed individuals; v2: for infectious ones;
        isolation_duration: days of isolation before release;
        isolation_time grows by dt per call while isolated.
        """
        if self.state == "R":
            self.is_isolated = False
            self.isolation_time = 0.0
            return
        if self.state == "S":
            return

        if self.state == "E":
            if np.random.random() < 1.0 - math.exp(-sigma_rate * dt):
                self.state = "I"
        elif self.state == "I":
            if np.random.random() < 1.0 - math.exp(-gamma * dt):
                self.state = "R"
                self.is_isolated = False
                self.isolation_time = 0.0
                return

        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0
        else:
            rate = v1 if self.state == "E" else v2
            if rate > 0 and np.random.random() < 1.0 - math.exp(-rate * dt):
                self.is_isolated = True
                self.isolation_time = 0.0


class SpatialBrownianModel:
    """Spatial epidemic simulation with Brownian motion of 2500 individuals."""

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
        "days": 160,
        "dt": 1.0,
        "initial_infected": 10,
        "transmission_distance": 4.0,
        "latent_infectivity": 0.5,
        "seed": 42,
        "frame_interval": 2,
    }

    def __init__(self, config=None):
        cfg = dict(self.DEFAULT_CONFIG)
        cfg.update(config or {})
        self.config = cfg
        for key, value in cfg.items():
            setattr(self, key, value)
        self._validate()
        if self.seed is not None:
            np.random.seed(int(self.seed))
        self.individuals = []
        self.snapshots = []
        self.result = None
        self.initialize_population()

    def _validate(self):
        """Raise ValueError describing every invalid parameter."""
        errors = []
        validation.check_positive(errors, "grid_size", self.grid_size)
        validation.check_positive(errors, "num_individuals", self.num_individuals)
        if (validation.is_valid_number(self.num_individuals)
                and float(self.num_individuals) != int(float(self.num_individuals))):
            errors.append("num_individuals must be an integer")
        validation.check_positive(errors, "transmission_distance", self.transmission_distance)
        for name in ("sigma", "beta", "sigma_rate", "gamma", "v1", "v2",
                     "isolation_duration"):
            validation.check_nonnegative(errors, name, getattr(self, name))
        if not validation.is_valid_number(self.latent_infectivity) or \
                not (0.0 <= self.latent_infectivity <= 1.0):
            errors.append(f"latent_infectivity must lie in [0, 1], got {self.latent_infectivity!r}")
        validation.check_time_parameters(errors, self.days, self.dt)
        if not errors:
            if not validation.is_valid_number(self.initial_infected) or \
                    not (0 <= self.initial_infected <= self.num_individuals):
                errors.append(f"initial_infected must lie in [0, num_individuals], "
                              f"got {self.initial_infected!r}")
        validation.raise_if_errors(errors)
        self.num_individuals = int(self.num_individuals)
        self.initial_infected = int(self.initial_infected)
        self.days = int(self.days)

    def initialize_population(self):
        """Place individuals uniformly at random; set initial infected ones to I."""
        positions = np.random.uniform(0.0, float(self.grid_size),
                                      size=(self.num_individuals, 2))
        self.individuals = [Individual(x, y, "S") for x, y in positions]
        if self.initial_infected > 0:
            chosen = np.random.choice(self.num_individuals, self.initial_infected,
                                      replace=False)
            for idx in chosen:
                self.individuals[idx].state = "I"

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals on the grid."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step: infected susceptibles become 'E'.

        A susceptible individual is exposed by each non-isolated source (I, or E
        weighted by latent_infectivity) within transmission_distance with
        probability beta*(1 - d/d_max)*weight; contributions are combined as
        1 - prod(1 - p). Positions and other states are not changed.
        """
        susceptible = [ind for ind in self.individuals if ind.state == "S"]
        sources = [ind for ind in self.individuals
                   if ind.state in ("I", "E") and not ind.is_isolated]
        if not susceptible or not sources:
            return
        weights = np.array([1.0 if s.state == "I" else float(self.latent_infectivity)
                            for s in sources])
        keep = weights > 0
        if not np.any(keep):
            return
        src_xy = np.array([[s.x, s.y] for s in sources])[keep]
        weights = weights[keep]
        d_max = float(self.transmission_distance)
        beta = float(self.beta)
        newly_exposed = []
        for ind in susceptible:
            dist = np.hypot(src_xy[:, 0] - ind.x, src_xy[:, 1] - ind.y)
            mask = dist <= d_max
            if not np.any(mask):
                continue
            p_each = beta * (1.0 - dist[mask] / d_max) * weights[mask]
            p_inf = 1.0 - float(np.prod(1.0 - p_each))
            if np.random.random() < p_inf:
                newly_exposed.append(ind)
        for ind in newly_exposed:
            ind.state = "E"

    def step(self):
        """Advance the system by one day: transmission, state update, movement."""
        self.transmission_step()
        for ind in self.individuals:
            ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                             self.isolation_duration, self.dt)
        for ind in self.individuals:
            ind.move(self.sigma, self.grid_size)

    def _record(self, series):
        """Append state counts and a snapshot of positions to the histories."""
        counts = {s: 0 for s in STATES}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        for s in STATES:
            series[s].append(counts[s])
        series["isolated"].append(isolated)
        self.snapshots.append({
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "state": np.array([ind.state for ind in self.individuals]),
            "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
        })

    def run_simulation(self):
        """Run for `days` days.

        Returns dict with "time", "S", "E", "I", "R", "isolated" arrays (one value
        per day from day 0) and "snapshots" (per-day positions and states).
        """
        series = {k: [] for k in ("S", "E", "I", "R", "isolated")}
        self.snapshots = []
        self._record(series)
        for _ in range(self.days):
            self.step()
            self._record(series)
        self.result = {"time": np.arange(self.days + 1, dtype=float)}
        for key, values in series.items():
            self.result[key] = np.array(values, dtype=float)
        self.result["snapshots"] = self.snapshots
        return self.result
