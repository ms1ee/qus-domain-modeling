"""Spatial agent-based SEIR model with Brownian motion and isolation.

Individuals move on a square grid with reflecting boundaries using independent
Brownian increments.  Infection spreads from each non-isolated infectious
individual to susceptible individuals within ``transmission_distance``.  The
per-contact transmission probability decreases with distance:

    p_ij = beta * (1 - d_ij / transmission_distance)   for d_ij < transmission_distance

and a susceptible individual is exposed with probability 1 - prod_j (1 - p_ij).
Exposed and infectious individuals may be placed in isolation (rates v1 and
v2); isolated individuals stop moving and isolated infectious individuals do
not transmit.
"""

import math
import random
from collections import Counter
from dataclasses import dataclass

import numpy as np

from config import DEFAULT_CONFIG
from utils import get_logger
from validation import (
    check_conservation,
    require_nonnegative,
    require_positive,
    require_probability,
    validate_time_settings,
)

logger = get_logger(__name__)

VALID_STATES = ("S", "E", "I", "R")


def _event_probability(rate, dt):
    """Probability that a Poisson event of rate ``rate`` occurs within ``dt``."""
    if rate <= 0:
        return 0.0
    return 1.0 - math.exp(-rate * dt)


def _reflect(value, length):
    """Reflect a coordinate back into [0, length]."""
    if value < 0.0:
        value = -value
    if value > length:
        value = 2.0 * length - value
    return min(max(value, 0.0), length)


@dataclass
class IsolationStrategy:
    """Isolation policy: exposed/infectious isolation rates and duration."""

    exposed_isolation_rate: float = 1.0 / 5.0
    infectious_isolation_rate: float = 1.0 / 3.0
    isolation_duration_days: int = 14

    def __post_init__(self):
        """Validate the strategy values."""
        self.exposed_isolation_rate = require_nonnegative(
            "exposed_isolation_rate", self.exposed_isolation_rate)
        self.infectious_isolation_rate = require_nonnegative(
            "infectious_isolation_rate", self.infectious_isolation_rate)
        self.isolation_duration_days = require_nonnegative(
            "isolation_duration_days", self.isolation_duration_days)

    def to_config(self):
        """Translate the strategy into SpatialBrownianModel config keys."""
        return {
            "v1": self.exposed_isolation_rate,
            "v2": self.infectious_isolation_rate,
            "isolation_duration": self.isolation_duration_days,
        }

    @classmethod
    def none(cls):
        """Strategy with no isolation at all."""
        return cls(0.0, 0.0, 0)


class Individual:
    """A single agent on the spatial grid."""

    def __init__(self, x, y, state="S"):
        """Create an individual at (x, y) in compartment ``state``."""
        if state not in VALID_STATES:
            raise ValueError(f"invalid state {state!r}; expected one of {VALID_STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """One Brownian motion step (one day). Isolated individuals stay put."""
        if self.is_isolated:
            return
        self.x = _reflect(self.x + random.gauss(0.0, sigma), grid_size)
        self.y = _reflect(self.y + random.gauss(0.0, sigma), grid_size)

    def start_isolation(self):
        """Place the individual in isolation."""
        self.is_isolated = True
        self.isolation_time = 0.0

    def end_isolation(self):
        """Release the individual from isolation."""
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of state progression and isolation.

        sigma_rate: E -> I rate; gamma: I -> R rate; v1/v2: exposed/infectious
        isolation rates; isolation_duration: days in isolation before release.
        ``isolation_time`` grows by ``dt`` per call while the individual is
        isolated at the end of the call.
        """
        if self.state == "E":
            if random.random() < _event_probability(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if random.random() < _event_probability(gamma, dt):
                self.state = "R"
                self.end_isolation()
                return

        if not self.is_isolated:
            rate = 0.0
            if self.state == "E":
                rate = v1
            elif self.state == "I":
                rate = v2
            if rate > 0 and random.random() < _event_probability(rate, dt):
                self.start_isolation()

        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.end_isolation()


class SpatialBrownianModel:
    """Spatial stochastic SEIR model driven by Brownian motion of individuals."""

    def __init__(self, config=None):
        """Create the population from a configuration dict.

        Every config value is stored as an attribute under the same name.
        If ``seed`` is given the global random generator is seeded for
        reproducibility.
        """
        cfg = dict(DEFAULT_CONFIG["spatial"])
        cfg.update(config or {})
        self.config = cfg
        for key, value in cfg.items():
            setattr(self, key, value)
        self.validate()
        if self.seed is not None:
            random.seed(self.seed)
        self.individuals = self._create_population()

    def validate(self):
        """Validate parameters; raise ValueError on invalid values."""
        self.grid_size = require_positive("grid_size", self.grid_size)
        self.num_individuals = int(require_positive("num_individuals", self.num_individuals))
        self.sigma = require_nonnegative("sigma", self.sigma)
        self.beta = require_probability("beta", self.beta)
        self.transmission_distance = require_positive(
            "transmission_distance", self.transmission_distance)
        self.sigma_rate = require_nonnegative("sigma_rate", self.sigma_rate)
        self.gamma = require_nonnegative("gamma", self.gamma)
        self.v1 = require_nonnegative("v1", self.v1)
        self.v2 = require_nonnegative("v2", self.v2)
        self.isolation_duration = require_nonnegative("isolation_duration", self.isolation_duration)
        self.days = validate_time_settings(self.days, self.dt)
        self.dt = float(self.dt)
        self.initial_infected = int(require_nonnegative("initial_infected", self.initial_infected))
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.frame_interval = int(require_positive("frame_interval", self.frame_interval))

    def _create_population(self):
        """Place individuals uniformly at random; the first ones are infectious."""
        individuals = []
        for index in range(self.num_individuals):
            state = "I" if index < self.initial_infected else "S"
            individuals.append(Individual(
                random.uniform(0.0, self.grid_size),
                random.uniform(0.0, self.grid_size),
                state,
            ))
        return individuals

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step: susceptibles near infectious individuals become E.

        Each contact between a susceptible and a non-isolated infectious
        individual transmits with probability beta * (1 - d / transmission_distance)
        for d below the transmission distance.  A susceptible individual is
        exposed with probability 1 - prod(1 - p_ij).  Returns the number of new
        exposures.  Positions and other states are not changed.
        """
        inds = self.individuals
        susceptible = [i for i, ind in enumerate(inds) if ind.state == "S"]
        infectious = [i for i, ind in enumerate(inds)
                      if ind.state == "I" and not ind.is_isolated]
        if not susceptible or not infectious:
            return 0
        sx = np.array([inds[i].x for i in susceptible])
        sy = np.array([inds[i].y for i in susceptible])
        ix = np.array([inds[i].x for i in infectious])
        iy = np.array([inds[i].y for i in infectious])
        dist = np.hypot(sx[:, None] - ix[None, :], sy[:, None] - iy[None, :])
        length = float(self.transmission_distance)
        contact_probs = np.where(dist < length,
                                 self.beta * (1.0 - dist / length), 0.0)
        no_infection = np.prod(1.0 - contact_probs, axis=1)
        probs = 1.0 - no_infection
        draws = np.array([random.random() for _ in susceptible])
        newly = [idx for idx, prob, draw in zip(susceptible, probs, draws) if draw < prob]
        for idx in newly:
            inds[idx].state = "E"
        return len(newly)

    def _record(self, day, history, snapshots):
        """Store compartment counts and, on frame days, a position snapshot."""
        counts = Counter(ind.state for ind in self.individuals)
        for state in VALID_STATES:
            history[state].append(counts.get(state, 0))
        history["isolated"].append(sum(1 for ind in self.individuals if ind.is_isolated))
        if day % self.frame_interval == 0 or day == self.days:
            snapshots.append({
                "day": day,
                "x": np.array([ind.x for ind in self.individuals]),
                "y": np.array([ind.y for ind in self.individuals]),
                "state": [ind.state for ind in self.individuals],
                "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
            })

    def run_simulation(self):
        """Run the agent-based simulation for ``days`` days.

        Returns a dict with numpy arrays "time", "S", "E", "I", "R", "isolated"
        (counts per day), "N" (population size) and "snapshots" (list of frame
        dicts with keys day, x, y, state, isolated).
        """
        self.validate()
        history = {state: [] for state in VALID_STATES}
        history["isolated"] = []
        snapshots = []
        self._record(0, history, snapshots)
        for day in range(1, self.days + 1):
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                 self.isolation_duration, self.dt)
            self._record(day, history, snapshots)
        result = {"time": np.arange(self.days + 1, dtype=float), "N": len(self.individuals),
                  "snapshots": snapshots}
        for key in ("S", "E", "I", "R", "isolated"):
            result[key] = np.array(history[key], dtype=float)
        check_conservation(
            "spatial SEIR",
            [result["S"], result["E"], result["I"], result["R"]],
            len(self.individuals),
        )
        return result
