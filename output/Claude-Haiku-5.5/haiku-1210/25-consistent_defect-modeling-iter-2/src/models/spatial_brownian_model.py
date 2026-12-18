"""Spatial SEIR model with Brownian motion and isolation strategies.

Individuals live on a square domain of ``grid_size`` x ``grid_size`` units.
Each day they perform a Brownian motion step (isolated individuals stay put).
The domain is partitioned into cells whose side equals the transmission
distance threshold; a contact can only lead to transmission when both
individuals lie in the same cell and within the threshold distance. The
per-contact transmission probability is ``beta * dt * (1 - d / threshold)``.
"""

import logging
import math
from dataclasses import dataclass

import numpy as np

from models.numerics import steps_per_day
from models.validation import is_finite_number, is_integer_value

logger = logging.getLogger(__name__)

STATES = ("S", "E", "I", "R")
_CHUNK = 512


@dataclass(frozen=True)
class IsolationStrategy:
    """Isolation policy: per-day rates for isolating exposed/infectious people."""

    name: str
    exposed_isolation_rate: float
    infectious_isolation_rate: float
    isolation_duration_days: int


ISOLATION_STRATEGIES = {
    "no_isolation": IsolationStrategy("no_isolation", 0.0, 0.0, 14),
    "exposed_only": IsolationStrategy("exposed_only", 1.0 / 5.0, 0.0, 14),
    "infectious_only": IsolationStrategy("infectious_only", 0.0, 1.0 / 3.0, 14),
    "full_isolation": IsolationStrategy("full_isolation", 1.0 / 5.0, 1.0 / 3.0, 14),
    "strict_isolation": IsolationStrategy("strict_isolation", 1.0 / 2.0, 1.0 / 2.0, 14),
}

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
    "transmission_distance": 4.0,
    "seed": None,
}


def _reflect(position, upper):
    """Reflect a coordinate back into [0, upper] at the domain boundary."""
    if position < 0.0:
        position = -position
    if position > upper:
        position = 2.0 * upper - position
    return min(max(position, 0.0), upper)


def _event_probability(rate, dt):
    """Probability that an exponential event with ``rate`` happens within ``dt``."""
    return 1.0 - math.exp(-rate * dt)


class Individual:
    """A person with a 2-D position, a health state and an isolation status."""

    def __init__(self, x, y, state="S"):
        if state not in STATES:
            raise ValueError(f"invalid health state {state!r}; expected one of {STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """One Brownian motion step; isolated individuals do not move."""
        if self.is_isolated:
            return
        dx, dy = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + float(dx), grid_size)
        self.y = _reflect(self.y + float(dy), grid_size)

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression and isolation management."""
        if self.state == "R":
            # Recovered individuals leave isolation.
            self.is_isolated = False
            self.isolation_time = 0.0
            return

        # Disease progression (E -> I, I -> R); at most one change per step.
        if self.state == "E":
            if np.random.random() < _event_probability(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if np.random.random() < _event_probability(gamma, dt):
                self.state = "R"
                self.is_isolated = False
                self.isolation_time = 0.0
                return

        # Isolation management.
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0
            return

        if self.state == "E" and v1 > 0:
            if np.random.random() < _event_probability(v1, dt):
                self.is_isolated = True
                self.isolation_time = 0.0
        elif self.state == "I" and v2 > 0:
            if np.random.random() < _event_probability(v2, dt):
                self.is_isolated = True
                self.isolation_time = 0.0


def _validate_config(cfg):
    """Raise ValueError listing every invalid spatial model parameter."""
    problems = []

    def need(condition, message):
        if not condition:
            problems.append(message)

    need(is_integer_value(cfg["grid_size"]) and cfg["grid_size"] > 0,
         "grid_size must be a positive integer")
    need(is_integer_value(cfg["num_individuals"]) and cfg["num_individuals"] > 0,
         "num_individuals must be a positive integer")
    if is_integer_value(cfg["num_individuals"]) and is_integer_value(cfg["initial_infected"]):
        need(0 <= cfg["initial_infected"] <= cfg["num_individuals"],
             "initial_infected must lie between 0 and num_individuals")
    else:
        problems.append("initial_infected must be an integer")
    for name in ("sigma", "beta", "sigma_rate", "gamma", "v1", "v2"):
        value = cfg[name]
        need(is_finite_number(value) and value >= 0,
             f"{name} must be a finite non-negative number, got {value!r}")
    need(is_finite_number(cfg["transmission_distance"]) and cfg["transmission_distance"] > 0,
         "transmission_distance must be a positive number")
    need(is_finite_number(cfg["isolation_duration"]) and cfg["isolation_duration"] > 0,
         "isolation_duration must be a positive number of days")
    need(is_integer_value(cfg["days"]) and cfg["days"] > 0,
         "days must be a positive integer")
    if not is_finite_number(cfg["dt"]):
        problems.append("dt must be a finite number")
    else:
        try:
            steps_per_day(cfg["dt"])
        except ValueError as exc:
            problems.append(str(exc))
    if problems:
        raise ValueError("invalid spatial model configuration: " + "; ".join(problems))


class SpatialBrownianModel:
    """Agent-based spatial SEIR model driven by Brownian motion."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        _validate_config(cfg)
        for key, value in cfg.items():
            setattr(self, key, value)
        self.steps_per_day = steps_per_day(self.dt)
        if self.seed is not None:
            np.random.seed(int(self.seed))
        self.individuals = self._create_individuals()

    def _create_individuals(self):
        """Place individuals uniformly at random; some start infectious."""
        n = int(self.num_individuals)
        xs = np.random.uniform(0.0, self.grid_size, n)
        ys = np.random.uniform(0.0, self.grid_size, n)
        infected = set(
            np.random.choice(n, size=int(self.initial_infected), replace=False).tolist()
        )
        return [
            Individual(float(xs[i]), float(ys[i]), "I" if i in infected else "S")
            for i in range(n)
        ]

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step: infected susceptibles become exposed ("E").

        Only non-isolated individuals take part. Returns the number of new
        exposures. No movement or other state changes occur here.
        """
        infected = [ind for ind in self.individuals
                    if ind.state == "I" and not ind.is_isolated]
        susceptible = [ind for ind in self.individuals
                       if ind.state == "S" and not ind.is_isolated]
        if not infected or not susceptible:
            return 0

        thr = float(self.transmission_distance)
        inf_xy = np.array([[ind.x, ind.y] for ind in infected])
        sus_xy = np.array([[ind.x, ind.y] for ind in susceptible])
        inf_cell = np.floor(inf_xy / thr)
        sus_cell = np.floor(sus_xy / thr)
        rate = float(self.beta) * float(self.dt)

        new_exposed = 0
        for start in range(0, len(susceptible), _CHUNK):
            stop = min(start + _CHUNK, len(susceptible))
            diff = sus_xy[start:stop, None, :] - inf_xy[None, :, :]
            dist = np.sqrt(np.sum(diff ** 2, axis=2))
            same_cell = np.all(sus_cell[start:stop, None, :] == inf_cell[None, :, :], axis=2)
            within = (dist <= thr) & same_cell
            prob = np.clip(rate * (1.0 - dist / thr), 0.0, 1.0 - 1e-12)
            prob = np.where(within, prob, 0.0)
            log_escape = np.sum(np.log1p(-prob), axis=1)
            p_infect = -np.expm1(log_escape)
            draws = np.random.random(p_infect.size) < p_infect
            for ind, hit in zip(susceptible[start:stop], draws):
                if hit:
                    ind.state = "E"
                    new_exposed += 1
        return new_exposed

    def step(self):
        """One simulation step: movement, infection, then state progression."""
        sigma_step = float(self.sigma) * math.sqrt(float(self.dt))
        for ind in self.individuals:
            ind.move(sigma_step, self.grid_size)
        new_exposed = self.transmission_step()
        for ind in self.individuals:
            ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                             self.isolation_duration, self.dt)
        return new_exposed

    def _snapshot(self, day):
        """Capture positions, states and isolation flags for one day."""
        xs = np.array([ind.x for ind in self.individuals])
        ys = np.array([ind.y for ind in self.individuals])
        states = np.array([ind.state for ind in self.individuals])
        isolated = np.array([ind.is_isolated for ind in self.individuals], dtype=bool)
        return {"day": day, "x": xs, "y": ys, "state": states, "isolated": isolated}

    def run_simulation(self):
        """Run ``days`` simulated days and return the time series and snapshots."""
        snapshots = [self._snapshot(0)]
        for day in range(1, int(self.days) + 1):
            for _ in range(self.steps_per_day):
                self.step()
            snapshots.append(self._snapshot(day))

        def counts(state):
            return np.array([int(np.sum(snap["state"] == state)) for snap in snapshots])

        result = {
            "time": np.arange(int(self.days) + 1),
            "S": counts("S"),
            "E": counts("E"),
            "I": counts("I"),
            "R": counts("R"),
            "isolated": np.array([int(np.sum(snap["isolated"])) for snap in snapshots]),
            "snapshots": snapshots,
        }
        return result
