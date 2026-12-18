"""Agent-based SEIR model on a 2-D grid with Brownian motion and isolation."""

import math

import numpy as np

from app_config import DEFAULT_PARAMETERS
from models._common import (require_days, require_number, require_time_step)

VALID_STATES = ("S", "E", "I", "R")


def _reflect(value, size):
    """Reflect a coordinate back into [0, size] (reflecting boundaries)."""
    period = 2.0 * size
    value = math.fmod(value, period)
    if value < 0:
        value += period
    if value > size:
        value = period - value
    return value


def _event_probability(rate, dt):
    """Probability that an event with the given per-day rate occurs in dt."""
    return 1.0 - math.exp(-rate * dt)


class Individual:
    """A single agent with a 2-D position, an SEIR state and isolation status."""

    def __init__(self, x, y, state="S"):
        if state not in VALID_STATES:
            raise ValueError(f"invalid state {state!r}; expected one of {VALID_STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0
        self.isolation_completed = False

    def move(self, sigma, grid_size):
        """One Brownian motion step (one day) with reflecting boundaries.

        Isolated individuals do not move.
        """
        if self.is_isolated or sigma == 0:
            return
        dx, dy = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + dx, grid_size)
        self.y = _reflect(self.y + dy, grid_size)

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression and isolation management.

        sigma_rate: E -> I rate; gamma: I -> R rate;
        v1: isolation rate for exposed individuals; v2: for infectious ones;
        isolation_duration: days of isolation before release.
        """
        # Disease progression.
        if self.state == "E":
            if np.random.random() < _event_probability(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if np.random.random() < _event_probability(gamma, dt):
                self.state = "R"

        # Start isolation (an individual is isolated at most once).
        if (not self.is_isolated and not self.isolation_completed
                and self.state in ("E", "I")):
            rate = v1 if self.state == "E" else v2
            if rate > 0 and np.random.random() < _event_probability(rate, dt):
                self.is_isolated = True
                self.isolation_time = 0.0

        # Advance and check the isolation period (includes the starting call).
        if self.is_isolated:
            self.isolation_time += dt
            if self.state == "R" or self.isolation_time >= isolation_duration:
                self._release()

    def _release(self):
        """End isolation; an individual is isolated at most once."""
        self.is_isolated = False
        self.isolation_completed = True


class SpatialBrownianModel:
    """Spatial SEIR simulation with Brownian movement and isolation strategies.

    Each simulated step is one day: individuals move, transmission happens
    between nearby susceptible and infectious individuals, and disease states
    and isolation are updated.
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_PARAMETERS["SPATIAL"])
        cfg.update(config or {})
        self.config = cfg
        # Expose every configuration value under the same attribute name.
        for key, value in cfg.items():
            setattr(self, key, value)

        self.grid_size = require_number("grid_size", cfg["grid_size"],
                                        minimum=0, allow_equal=False)
        n = require_number("num_individuals", cfg["num_individuals"], minimum=1)
        if n != int(n):
            raise ValueError(f"num_individuals must be an integer, got {cfg['num_individuals']!r}")
        self.num_individuals = int(n)
        self.sigma = require_number("sigma", cfg["sigma"], minimum=0)
        self.beta = require_number("beta", cfg["beta"], minimum=0)
        self.transmission_distance = require_number(
            "transmission_distance", cfg["transmission_distance"],
            minimum=0, allow_equal=False)
        self.sigma_rate = require_number("sigma_rate", cfg["sigma_rate"], minimum=0)
        self.gamma = require_number("gamma", cfg["gamma"], minimum=0)
        self.v1 = require_number("v1", cfg["v1"], minimum=0)
        self.v2 = require_number("v2", cfg["v2"], minimum=0)
        self.isolation_duration = require_number("isolation_duration",
                                                 cfg["isolation_duration"], minimum=0)
        self.days = require_days(cfg["days"])
        self.dt = require_time_step(cfg["dt"])
        n_inf = require_number("initial_infected", cfg["initial_infected"], minimum=0)
        if n_inf > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.initial_infected = int(n_inf)
        self.frame_interval = max(1, int(cfg.get("frame_interval", 5)))
        self.seed = cfg.get("seed")
        if self.seed is not None:
            np.random.seed(int(self.seed))

        self.individuals = self._create_individuals()
        self.history = {}
        self.frames = []

    def _create_individuals(self):
        """Place individuals uniformly at random and seed initial infections."""
        positions = np.random.uniform(0.0, self.grid_size,
                                      size=(self.num_individuals, 2))
        individuals = [Individual(x, y, "S") for x, y in positions]
        chosen = np.random.choice(self.num_individuals, size=self.initial_infected,
                                  replace=False)
        for idx in chosen:
            individuals[int(idx)].state = "I"
        return individuals

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals (grid units)."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step: susceptibles near infectious individuals become E.

        Each infectious non-isolated individual within transmission_distance of a
        susceptible contributes probability beta*(1 - d/d0) of infection; the
        contributions are combined as independent events. Returns the number of
        new exposures.
        """
        susceptible = [i for i in self.individuals if i.state == "S" and not i.is_isolated]
        infectious = [i for i in self.individuals if i.state == "I" and not i.is_isolated]
        if not susceptible or not infectious:
            return 0
        sx = np.array([i.x for i in susceptible])
        sy = np.array([i.y for i in susceptible])
        ix = np.array([i.x for i in infectious])
        iy = np.array([i.y for i in infectious])
        dist = np.hypot(sx[:, None] - ix[None, :], sy[:, None] - iy[None, :])
        d0 = self.transmission_distance
        pair_prob = np.where(dist <= d0, self.beta * (1.0 - dist / d0), 0.0)
        p_infect = 1.0 - np.prod(1.0 - pair_prob, axis=1)
        hits = np.random.random(len(susceptible)) < p_infect
        for ind, hit in zip(susceptible, hits):
            if hit:
                ind.state = "E"
        return int(hits.sum())

    def _counts(self):
        """Return (state counts dict, number of isolated individuals)."""
        counts = {state: 0 for state in VALID_STATES}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            isolated += int(ind.is_isolated)
        return counts, isolated

    def _save_frame(self, day):
        """Store a snapshot of positions and states for animation."""
        self.frames.append({
            "day": day,
            "x": np.array([i.x for i in self.individuals]),
            "y": np.array([i.y for i in self.individuals]),
            "states": np.array([i.state for i in self.individuals]),
            "isolated": np.array([i.is_isolated for i in self.individuals], dtype=bool),
        })

    def run_simulation(self):
        """Run the spatial simulation for `days` days.

        Returns a dict of arrays: "time", "S", "E", "I", "R", "isolated"
        (isolated count) and "new_infections" (day 0..days).
        """
        records = {k: [] for k in ("S", "E", "I", "R", "isolated", "new_infections")}

        def record(new):
            counts, isolated = self._counts()
            for state in VALID_STATES:
                records[state].append(counts[state])
            records["isolated"].append(isolated)
            records["new_infections"].append(new)

        self.frames = []
        record(0)
        self._save_frame(0)
        for day in range(1, self.days + 1):
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            new = self.transmission_step()
            for ind in self.individuals:
                ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                 self.isolation_duration, self.dt)
            record(new)
            if day % self.frame_interval == 0:
                self._save_frame(day)

        self.history = {k: np.asarray(v, dtype=float) for k, v in records.items()}
        self.history["time"] = np.arange(self.days + 1, dtype=float)
        return self.history
