"""Spatial SEIR model with Brownian motion on a 2-D grid.

Individuals diffuse on a continuous square domain [0, grid_size)^2 with
Gaussian increments of standard deviation ``sigma`` per day. The domain is
partitioned into coarse grid cells of side ``distance_threshold``; an
infection can only occur between individuals located in the same cell and
within the distance threshold of each other, with probability
``beta * (1 - d / threshold)`` per infectious contact.
"""

from __future__ import annotations

import logging
import math
from collections import Counter

import numpy as np

from models.validation import ParameterValidator, raise_if_invalid

logger = logging.getLogger(__name__)

STATE_CODE = {"S": 0, "E": 1, "I": 2, "R": 3}


def _event(rate: float, dt: float) -> bool:
    """Return True with probability 1 - exp(-rate*dt) (False for rate 0)."""
    if rate <= 0:
        return False
    return np.random.random() < 1.0 - math.exp(-rate * dt)


def _reflect(position: float, length: float) -> float:
    """Reflect a coordinate back into [0, length] at the domain boundaries."""
    period = 2.0 * length
    position = math.fmod(position, period)
    if position < 0:
        position += period
    if position > length:
        position = period - position
    return min(max(position, 0.0), length - 1e-9)


class Individual:
    """A single person with a 2-D position, an SEIR state and isolation status."""

    def __init__(self, x, y, state):
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """One Brownian motion step; isolated individuals do not move."""
        if self.is_isolated:
            return
        self.x = _reflect(self.x + np.random.normal(0.0, sigma), grid_size)
        self.y = _reflect(self.y + np.random.normal(0.0, sigma), grid_size)

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of isolation management and state progression.

        * Isolated individuals accumulate ``isolation_time`` by ``dt`` per call
          and are released once it reaches ``isolation_duration``.
        * Exposed individuals are isolated with rate ``v1``; infectious ones
          with rate ``v2``.
        * E -> I occurs at rate ``sigma_rate``; I -> R at rate ``gamma``.
        """
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0
        elif self.state == "E" and _event(v1, dt):
            self.is_isolated = True
            self.isolation_time = 0.0
        elif self.state == "I" and _event(v2, dt):
            self.is_isolated = True
            self.isolation_time = 0.0

        if self.state == "E" and _event(sigma_rate, dt):
            self.state = "I"
        elif self.state == "I" and _event(gamma, dt):
            self.state = "R"


class SpatialBrownianModel:
    """Agent-based spatial SEIR model driven by Brownian motion."""

    DEFAULTS = {
        "grid_size": 50,
        "num_individuals": 2500,
        "sigma": 2.0,
        "beta": 0.04,
        "sigma_rate": 0.2,
        "gamma": 0.1,
        "v1": 1.0 / 5.0,
        "v2": 1.0 / 3.0,
        "isolation_duration": 14,
        "days": 160,
        "dt": 1.0,
        "initial_infected": 10,
        "distance_threshold": 4.0,
        "frame_interval": 10,
        "seed": None,
    }

    def __init__(self, config=None):
        cfg = dict(self.DEFAULTS)
        cfg.update(config or {})
        raise_if_invalid(ParameterValidator().validate_spatial(cfg))
        for key, value in cfg.items():
            setattr(self, key, value)
        self.config = cfg
        self.grid_size = int(cfg["grid_size"])
        self.num_individuals = int(cfg["num_individuals"])
        self.initial_infected = int(cfg["initial_infected"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.individuals: list[Individual] = []
        self.snapshots: dict[int, np.ndarray] = {}
        self.history = {"time": [], "S": [], "E": [], "I": [], "R": [], "isolated": []}
        if cfg.get("seed") is not None:
            np.random.seed(int(cfg["seed"]))

    @staticmethod
    def calculate_distance(ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def initialize_population(self):
        """Place individuals uniformly at random; pick initial infectious ones."""
        n = self.num_individuals
        xs = np.random.uniform(0.0, self.grid_size, n)
        ys = np.random.uniform(0.0, self.grid_size, n)
        infected = set(np.random.choice(n, self.initial_infected, replace=False).tolist())
        self.individuals = [
            Individual(xs[i], ys[i], "I" if i in infected else "S") for i in range(n)
        ]

    def transmission_step(self) -> int:
        """Infect susceptibles in contact with infectious individuals.

        Returns the number of newly exposed individuals. Newly exposed
        individuals become "E" and do not change any other state.
        """
        susceptible = [i for i in self.individuals if i.state == "S" and not i.is_isolated]
        infectious = [i for i in self.individuals if i.state == "I" and not i.is_isolated]
        if not susceptible or not infectious:
            return 0
        s_pos = np.array([[i.x, i.y] for i in susceptible])
        i_pos = np.array([[i.x, i.y] for i in infectious])
        threshold = float(self.distance_threshold)
        dx = s_pos[:, None, 0] - i_pos[None, :, 0]
        dy = s_pos[:, None, 1] - i_pos[None, :, 1]
        dist = np.hypot(dx, dy)
        s_cell = np.floor(s_pos / threshold)
        i_cell = np.floor(i_pos / threshold)
        same_cell = np.all(s_cell[:, None, :] == i_cell[None, :, :], axis=2)
        contact = same_cell & (dist <= threshold)
        prob = np.where(contact, self.beta * (1.0 - dist / threshold), 0.0)
        prob = np.clip(prob, 0.0, 1.0)
        infection_prob = 1.0 - np.prod(1.0 - prob, axis=1)
        hits = np.random.random(len(susceptible)) < infection_prob
        count = 0
        for individual, hit in zip(susceptible, hits):
            if hit:
                individual.state = "E"
                count += 1
        return count

    def _record(self, day: float) -> None:
        counts = Counter(i.state for i in self.individuals)
        self.history["time"].append(day)
        for state in ("S", "E", "I", "R"):
            self.history[state].append(counts.get(state, 0))
        self.history["isolated"].append(sum(1 for i in self.individuals if i.is_isolated))

    def _save_snapshot(self, day: int) -> None:
        self.snapshots[day] = np.array(
            [[i.x, i.y, STATE_CODE[i.state], float(i.is_isolated)] for i in self.individuals]
        )

    def run_simulation(self) -> dict:
        """Run the agent-based simulation and return daily counts.

        Returns a dict with arrays time, S, E, I, R, isolated (one per day).
        Snapshots of positions every ``frame_interval`` days are stored in
        ``self.snapshots`` for frame rendering.
        """
        self.initialize_population()
        self.history = {"time": [], "S": [], "E": [], "I": [], "R": [], "isolated": []}
        self.snapshots = {}
        steps = int(round(self.days / self.dt))
        per_day = max(1, int(round(1.0 / self.dt)))
        step_sigma = float(self.sigma) * math.sqrt(self.dt)
        self._record(0.0)
        self._save_snapshot(0)
        for step in range(1, steps + 1):
            for individual in self.individuals:
                individual.move(step_sigma, self.grid_size)
            self.transmission_step()
            for individual in self.individuals:
                individual.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                        self.isolation_duration, self.dt)
            if step % per_day == 0:
                day = step // per_day
                self._record(float(day))
                if self.frame_interval > 0 and day % int(self.frame_interval) == 0:
                    self._save_snapshot(day)
        return {key: np.asarray(values) for key, values in self.history.items()}
