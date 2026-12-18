"""Spatial SEIR model on a 2D grid.

Individuals perform Brownian motion on a grid, infection spreads between
individuals close to each other, and isolation management removes exposed and
infectious individuals from contact for a fixed period.
"""

import math
import numbers

import numpy as np

from models.base_model import Model, merge_config, steps_per_day
from models.validation import (
    check_probability,
    check_rate,
    check_time_parameters,
    is_real_number,
    raise_on_errors,
)

HEALTH_STATES = ("S", "E", "I", "R")


def _reflect(value, low, high):
    """Reflect a coordinate back into [low, high] at the grid boundary."""
    if value < low:
        value = 2.0 * low - value
    if value > high:
        value = 2.0 * high - value
    return min(max(value, low), high)


def _event_happens(rate, dt):
    """Return True with probability min(1, rate*dt)."""
    probability = min(1.0, max(0.0, rate * dt))
    return bool(np.random.random() < probability)


class Grid:
    """Rectangular spatial grid spanning [0, columns] x [0, rows]."""

    def __init__(self, rows, columns):
        if rows <= 0 or columns <= 0:
            raise ValueError(f"grid dimensions must be positive, got {rows}x{columns}")
        self.rows = rows
        self.columns = columns

    def contains(self, x, y):
        """Return True when the point lies inside the grid."""
        return 0 <= x <= self.columns and 0 <= y <= self.rows


class Individual:
    """A single person with a position, a health state and an isolation status."""

    def __init__(self, x, y, state):
        if state not in HEALTH_STATES:
            raise ValueError(f"invalid health state {state!r}; expected one of {HEALTH_STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """Perform one Brownian motion step; isolated individuals stay in place."""
        if self.is_isolated:
            return
        self.x = _reflect(self.x + np.random.normal(0.0, sigma), 0.0, float(grid_size))
        self.y = _reflect(self.y + np.random.normal(0.0, sigma), 0.0, float(grid_size))

    def _isolate(self):
        self.is_isolated = True
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression followed by isolation management.

        sigma_rate: E -> I rate; gamma: I -> R rate;
        v1: isolation rate for exposed individuals; v2: isolation rate for infectious ones;
        isolation_duration: days an individual stays isolated; dt: step length in days.
        """
        # Disease progression
        if self.state == "E" and _event_happens(sigma_rate, dt):
            self.state = "I"
        elif self.state == "I" and _event_happens(gamma, dt):
            self.state = "R"

        # Isolation management
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0
        elif self.state == "E" and _event_happens(v1, dt):
            self._isolate()
        elif self.state == "I" and _event_happens(v2, dt):
            self._isolate()


class SpatialBrownianModel(Model):
    """Spatial SEIR model with Brownian motion and isolation strategies.

    Config keys (see DEFAULT_CONFIG); every value is stored as an attribute of
    the same name.  ``distance_threshold`` is the transmission distance in grid
    units; ``latent_infectious`` controls whether exposed individuals transmit.
    """

    DEFAULT_CONFIG = {
        "grid_size": 50,
        "num_individuals": 2500,
        "sigma": 2.0,
        "beta": 0.04,
        "distance_threshold": 4.0,
        "sigma_rate": 0.2,
        "gamma": 0.1,
        "v1": 1.0 / 5.0,
        "v2": 1.0 / 3.0,
        "isolation_duration": 14,
        "days": 100,
        "dt": 1.0,
        "initial_infected": 5,
        "latent_infectious": True,
    }

    def __init__(self, config=None):
        cfg = merge_config(self.DEFAULT_CONFIG, config)
        for key, value in cfg.items():
            setattr(self, key, value)
        super().__init__("SpatialSEIR", cfg["num_individuals"], cfg["days"], cfg["dt"])
        self.validate_parameters()
        self.grid = Grid(self.grid_size, self.grid_size)
        self.individuals = []
        self.history = []
        self._initialize_population()

    def validate_parameters(self):
        """Raise ValueError describing every invalid parameter."""
        errors = []
        errors += check_time_parameters(self.days, self.dt)
        if not is_real_number(self.grid_size) or self.grid_size <= 0:
            errors.append(f"invalid spatial parameter grid_size: must be positive, got {self.grid_size!r}")
        if not isinstance(self.num_individuals, numbers.Integral) or self.num_individuals <= 0:
            errors.append(
                f"invalid spatial parameter num_individuals: must be a positive integer, got {self.num_individuals!r}"
            )
        errors += check_rate("sigma", self.sigma)
        errors += check_probability("beta", self.beta)
        errors += check_rate("sigma_rate", self.sigma_rate)
        errors += check_rate("gamma", self.gamma)
        errors += check_probability("v1", self.v1)
        errors += check_probability("v2", self.v2)
        errors += check_rate("isolation_duration", self.isolation_duration)
        if not is_real_number(self.distance_threshold) or self.distance_threshold <= 0:
            errors.append(
                f"invalid spatial parameter distance_threshold: must be positive, got {self.distance_threshold!r}"
            )
        if (
            not isinstance(self.initial_infected, numbers.Integral)
            or not 0 <= self.initial_infected <= max(0, int(self.num_individuals) if is_real_number(self.num_individuals) else 0)
        ):
            errors.append(
                f"invalid spatial parameter initial_infected: must be an integer within [0, num_individuals], got {self.initial_infected!r}"
            )
        raise_on_errors(errors)

    def _initialize_population(self):
        """Place individuals uniformly at random and seed the initial infections."""
        n = int(self.num_individuals)
        size = float(self.grid_size)
        self.individuals = [
            Individual(np.random.uniform(0.0, size), np.random.uniform(0.0, size), "S")
            for _ in range(n)
        ]
        if int(self.initial_infected) > 0:
            seeds = np.random.choice(n, size=int(self.initial_infected), replace=False)
            for idx in seeds:
                self.individuals[int(idx)].state = "I"
        self.history = []

    @staticmethod
    def calculate_distance(ind1, ind2):
        """Euclidean distance between two individuals on the grid."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step: susceptible, non-isolated individuals may become exposed.

        Each infectious (and, if latent_infectious is set, exposed) non-isolated
        individual within distance_threshold contributes an infection probability
        beta * (1 - d / threshold).  Contacts are combined as independent events.
        All new infections are applied simultaneously.  Returns the number of new
        infections.  Positions and other states are not changed.
        """
        infectious_states = ("I", "E") if self.latent_infectious else ("I",)
        infectious = [
            ind for ind in self.individuals if ind.state in infectious_states and not ind.is_isolated
        ]
        susceptible = [ind for ind in self.individuals if ind.state == "S" and not ind.is_isolated]
        if not infectious or not susceptible or self.beta <= 0:
            return 0

        sx = np.array([ind.x for ind in susceptible])
        sy = np.array([ind.y for ind in susceptible])
        ix = np.array([ind.x for ind in infectious])
        iy = np.array([ind.y for ind in infectious])
        dist = np.hypot(sx[:, None] - ix[None, :], sy[:, None] - iy[None, :])
        threshold = float(self.distance_threshold)
        contact = np.clip(1.0 - dist / threshold, 0.0, None) * (dist < threshold)
        escape = np.prod(1.0 - self.beta * contact, axis=1)
        p_infect = 1.0 - escape
        draws = np.random.random(len(susceptible)) < p_infect

        new_exposed = [ind for ind, hit in zip(susceptible, draws) if hit]
        for ind in new_exposed:
            ind.state = "E"
        return len(new_exposed)

    def state_counts(self):
        """Return (counts per health state, number of isolated individuals)."""
        counts = {s: 0 for s in HEALTH_STATES}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        return counts, isolated

    def _record(self, day):
        """Store a snapshot of positions and states for the given day."""
        xs = np.array([ind.x for ind in self.individuals])
        ys = np.array([ind.y for ind in self.individuals])
        states = np.array([ind.state for ind in self.individuals])
        isolated = np.array([ind.is_isolated for ind in self.individuals], dtype=bool)
        counts = {s: int(np.sum(states == s)) for s in HEALTH_STATES}
        self.history.append(
            {"day": day, "x": xs, "y": ys, "state": states, "isolated": isolated, "counts": counts}
        )
        return counts, int(isolated.sum())

    def run_simulation(self):
        """Run the simulation from a fresh population.

        Returns a dict with daily arrays "S", "E", "I", "R", "isolated" and "time".
        Per-day position snapshots are kept in self.history.
        """
        self.validate_parameters()
        self._initialize_population()
        days = int(self.days)
        spd = steps_per_day(self.dt)
        h = 1.0 / spd
        series = {k: np.zeros(days + 1) for k in HEALTH_STATES + ("isolated",)}

        counts, isolated = self._record(0)
        for s in HEALTH_STATES:
            series[s][0] = counts[s]
        series["isolated"][0] = isolated

        for day in range(1, days + 1):
            for _ in range(spd):
                self.transmission_step()
                for ind in self.individuals:
                    ind.update_state(
                        self.sigma_rate, self.gamma, self.v1, self.v2, self.isolation_duration, h
                    )
                for ind in self.individuals:
                    ind.move(self.sigma * math.sqrt(h), self.grid_size)
            counts, isolated = self._record(day)
            for s in HEALTH_STATES:
                series[s][day] = counts[s]
            series["isolated"][day] = isolated

        series["time"] = np.arange(days + 1, dtype=float)
        return series
