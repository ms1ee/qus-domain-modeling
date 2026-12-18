"""Spatial SEIR model with Brownian motion on a 2-D grid.

Individuals live on a grid_size x grid_size square. Each day every
non-isolated individual performs a Brownian motion step (Gaussian increments
with standard deviation sigma, reflected at the borders). Transmission from
infectious, non-isolated individuals to susceptible individuals depends on the
spatial distance through the kernel beta * exp(-d^2 / (2 * contact_scale^2)).
Exposed individuals become infectious at rate sigma_rate. Exposed and infectious
individuals may enter isolation (rates v1 and v2) for isolation_duration days,
during which they do not move and do not transmit.
"""

import math

import numpy as np

from models.numerics import (merge_config, steps_per_day, validate_days,
                             validate_non_negative, validate_positive)

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,            # Brownian motion intensity (cells per day)
    "beta": 0.04,            # transmission probability scale
    "sigma_rate": 0.2,       # E -> I rate (per day)
    "gamma": 0.1,            # I -> R rate (per day)
    "v1": 1.0 / 5.0,         # exposed isolation rate (per day)
    "v2": 1.0 / 3.0,         # infectious isolation rate (per day)
    "isolation_duration": 14,
    "days": 160,
    "dt": 1.0,
    "initial_infected": 5,
    "contact_scale": 1.5,    # spatial scale of the transmission kernel (cells)
    "seed": 2024,
}

_STATES = ("S", "E", "I", "R")
_STATE_CODE = {"S": 0, "E": 1, "I": 2, "R": 3}

# Module-level random generator shared by individuals; reseeded by the model.
_RNG = np.random.default_rng(2024)


def set_random_seed(seed):
    """Reseed the random generator used for all individuals."""
    global _RNG
    _RNG = np.random.default_rng(seed)


def _prob(rate, dt):
    """Probability of at least one event of a Poisson process in time dt."""
    return 1.0 - math.exp(-rate * dt)


def _reflect(value, limit):
    """Reflect a coordinate at the borders 0 and limit."""
    if value < 0.0:
        value = -value
    if value > limit:
        value = 2.0 * limit - value
    return min(max(value, 0.0), limit)


class Individual:
    """One person on the grid with position, infection state and isolation status."""

    def __init__(self, x, y, state):
        """Create an individual. state must be one of "S", "E", "I", "R"."""
        if state not in _STATES:
            raise ValueError(f"state must be one of {_STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0       # days spent in the current isolation
        self.isolation_done = False     # isolation has been completed once

    def move(self, sigma, grid_size):
        """One Brownian motion step (one day). Isolated individuals do not move."""
        if self.is_isolated or sigma <= 0:
            return
        d_x, d_y = _RNG.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + d_x, grid_size)
        self.y = _reflect(self.y + d_y, grid_size)

    def _release(self):
        """End the current isolation."""
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of state progression and isolation management.

        sigma_rate: E -> I rate; gamma: I -> R rate; v1 / v2: isolation rates of
        exposed / infectious individuals; isolation_duration: days in isolation;
        dt: length of the time step in days.
        """
        rng = _RNG
        if self.state == "R":
            self._release()
            return
        if self.state == "E":
            if rng.random() < _prob(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if rng.random() < _prob(gamma, dt):
                self.state = "R"
                self._release()
                return

        if self.state in ("E", "I") and not self.is_isolated and not self.isolation_done:
            rate = v1 if self.state == "E" else v2
            if rate > 0 and rng.random() < _prob(rate, dt):
                self.is_isolated = True
                self.isolation_time = 0.0

        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release()
                self.isolation_done = True


class SpatialBrownianModel:
    """Agent-based spatial SEIR model driven by Brownian motion."""

    def __init__(self, config=None):
        """Create the model. config keys are listed in DEFAULT_CONFIG."""
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.config = cfg
        for key, value in cfg.items():
            setattr(self, key, value)
        self._validate()
        self._steps = steps_per_day(self.dt)
        self._step_dt = 1.0 / self._steps
        self.individuals = []
        self.snapshots = []

    def _validate(self):
        """Parameter validity checks; raises ValueError on invalid input."""
        validate_positive("grid_size", self.grid_size)
        validate_positive("num_individuals", self.num_individuals)
        if isinstance(self.num_individuals, float) or int(self.num_individuals) < 1:
            raise ValueError("num_individuals must be a positive integer")
        if not isinstance(self.initial_infected, (int, np.integer)) or \
                not 0 <= self.initial_infected <= int(self.num_individuals):
            raise ValueError("initial_infected must be an integer in [0, num_individuals]")
        for name in ("sigma", "beta", "sigma_rate", "gamma", "v1", "v2"):
            validate_non_negative(name, getattr(self, name))
        validate_positive("isolation_duration", self.isolation_duration)
        validate_positive("contact_scale", self.contact_scale)
        self.days = validate_days(self.days)
        steps_per_day(self.dt)

    def _create_population(self):
        """Place individuals uniformly at random; the first ones are infected."""
        positions = _RNG.uniform(0.0, float(self.grid_size),
                                 size=(int(self.num_individuals), 2))
        people = []
        for index, (x_pos, y_pos) in enumerate(positions):
            state = "I" if index < self.initial_infected else "S"
            people.append(Individual(x_pos, y_pos, state))
        return people

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals on the grid."""
        return float(math.hypot(ind1.x - ind2.x, ind1.y - ind2.y))

    def transmission_step(self):
        """One infection step: infected susceptibles become exposed ("E").

        Each non-isolated infectious individual contributes an infection
        probability beta * step_dt * exp(-d^2 / (2 contact_scale^2)) to every
        susceptible individual; contributions are combined as independent
        events. Returns the number of new exposures.
        """
        sources = [ind for ind in self.individuals
                   if ind.state == "I" and not ind.is_isolated]
        targets = [ind for ind in self.individuals if ind.state == "S"]
        if not sources or not targets:
            return 0
        t_x = np.array([ind.x for ind in targets])
        t_y = np.array([ind.y for ind in targets])
        log_survival = np.zeros(len(targets))
        scale_sq = 2.0 * float(self.contact_scale) ** 2
        for src in sources:
            d_sq = (t_x - src.x) ** 2 + (t_y - src.y) ** 2
            prob = float(self.beta) * self._step_dt * np.exp(-d_sq / scale_sq)
            prob = np.clip(prob, 0.0, 1.0 - 1e-12)
            log_survival += np.log1p(-prob)
        infection_prob = -np.expm1(log_survival)
        hits = _RNG.random(len(targets)) < infection_prob
        for ind, hit in zip(targets, hits):
            if hit:
                ind.state = "E"
        return int(hits.sum())

    def _counts(self):
        """Counts [S, E, I, R, isolated] of the current population."""
        counts = dict.fromkeys(_STATES, 0)
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        return [counts["S"], counts["E"], counts["I"], counts["R"], isolated]

    def _snapshot(self):
        """Positions, state codes and isolation flags of all individuals."""
        return {
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "state": np.array([_STATE_CODE[ind.state] for ind in self.individuals]),
            "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
        }

    def run_simulation(self):
        """Run the spatial simulation for `days` days.

        Returns a dict with numpy arrays "time", "S", "E", "I", "R" and
        "isolated" (number of isolated individuals), each of length days + 1.
        Per-day snapshots of positions and states are kept in `self.snapshots`.
        """
        set_random_seed(self.seed)
        self.individuals = self._create_population()
        self.snapshots = [self._snapshot()]
        history = [self._counts()]
        for _ in range(self.days):
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            for _ in range(self._steps):
                self.transmission_step()
                for ind in self.individuals:
                    ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                     self.isolation_duration, self._step_dt)
            history.append(self._counts())
            self.snapshots.append(self._snapshot())
        table = np.array(history, dtype=float)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": table[:, 0].copy(),
            "E": table[:, 1].copy(),
            "I": table[:, 2].copy(),
            "R": table[:, 3].copy(),
            "isolated": table[:, 4].copy(),
        }
