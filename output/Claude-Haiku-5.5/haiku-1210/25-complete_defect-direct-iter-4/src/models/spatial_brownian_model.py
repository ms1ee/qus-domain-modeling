"""Spatial SEIR model on a 2D grid with Brownian motion and isolation.

Individuals move on a square grid of side ``grid_size`` with independent
Brownian increments. Infection depends on the spatial distance between
infectious and susceptible individuals through the Gaussian kernel
exp(-d^2 / (2 * kernel_width^2)). Exposed and infectious individuals may be
placed in isolation: isolated individuals do not move and infectious isolated
individuals do not transmit. Isolation ends after ``isolation_duration`` days.
"""

from __future__ import annotations

import math

import numpy as np

from .common import get_float, merge_config, validate_days, validate_dt

VALID_STATES = ("S", "E", "I", "R")
STATE_CODES = {"S": 0, "E": 1, "I": 2, "R": 3}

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
    "days": 200,
    "dt": 1.0,
    "initial_infected": 10,
    "kernel_width": 1.0,
    "seed": None,
    "store_snapshots": True,
}


def _reflect(coord: float, upper: float) -> float:
    """Reflect a coordinate back into [0, upper] at the domain boundary."""
    if coord < 0.0:
        coord = -coord
    if coord > upper:
        coord = 2.0 * upper - coord
    return min(max(coord, 0.0), upper)


def _event_happens(rate: float, dt: float) -> bool:
    """Bernoulli trial with success probability min(1, rate * dt)."""
    probability = min(1.0, rate * dt)
    return bool(np.random.random() < probability)


class Individual:
    """A single agent with a position, an epidemic state and isolation flags."""

    def __init__(self, x, y, state="S"):
        """Create an individual.

        Args:
            x: Horizontal coordinate.
            y: Vertical coordinate.
            state: One of "S", "E", "I", "R".

        Raises:
            ValueError: If ``state`` is invalid.
        """
        if state not in VALID_STATES:
            raise ValueError(f"invalid state {state!r}; use one of {VALID_STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma: float, grid_size: float) -> None:
        """Perform one Brownian motion step.

        Each coordinate receives an independent N(0, sigma^2) increment and
        is reflected at the boundary of the grid. Isolated individuals do not
        move.
        """
        if self.is_isolated:
            return
        dx, dy = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + float(dx), grid_size)
        self.y = _reflect(self.y + float(dy), grid_size)

    def _isolate(self) -> None:
        """Place the individual in isolation (starting its isolation clock)."""
        self.is_isolated = True
        self.isolation_time = 0.0

    def _release(self) -> None:
        """End isolation."""
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration,
                     dt) -> None:
        """Advance the epidemic state and isolation by one time step.

        Args:
            sigma_rate: Rate of progression E -> I (per day).
            gamma: Recovery rate I -> R (per day).
            v1: Isolation rate of exposed individuals (per day).
            v2: Isolation rate of infectious individuals (per day).
            isolation_duration: Length of isolation in days.
            dt: Time step in days.
        """
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release()

        if self.state == "E":
            if _event_happens(sigma_rate, dt):
                self.state = "I"
            elif not self.is_isolated and _event_happens(v1, dt):
                self._isolate()
        elif self.state == "I":
            if _event_happens(gamma, dt):
                self.state = "R"
                self._release()
            elif not self.is_isolated and _event_happens(v2, dt):
                self._isolate()


class SpatialBrownianModel:
    """Agent-based spatial epidemic model driven by Brownian motion.

    Call :meth:`run_simulation` once per instance; it records daily counts
    and, if ``store_snapshots`` is True, positions for animation frames.
    """

    def __init__(self, config=None):
        """Create the model and place the individuals.

        Raises:
            ValueError: On invalid parameters.
        """
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.config = cfg
        self.grid_size = get_float(cfg, "grid_size", minimum=0, strict=True)
        self.num_individuals = int(
            get_float(cfg, "num_individuals", minimum=0, strict=True))
        self.sigma = get_float(cfg, "sigma", minimum=0)
        self.beta = get_float(cfg, "beta", minimum=0)
        if self.beta > 1.0:
            raise ValueError("beta must be a probability in [0, 1]")
        self.sigma_rate = get_float(cfg, "sigma_rate", minimum=0)
        self.gamma = get_float(cfg, "gamma", minimum=0)
        self.v1 = get_float(cfg, "v1", minimum=0)
        self.v2 = get_float(cfg, "v2", minimum=0)
        self.isolation_duration = get_float(cfg, "isolation_duration", minimum=0)
        self.days = validate_days(cfg["days"])
        self.steps_per_day = validate_dt(cfg["dt"])
        self.dt = float(cfg["dt"])
        self.step_dt = 1.0 / self.steps_per_day
        self.initial_infected = int(
            get_float(cfg, "initial_infected", minimum=0))
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.kernel_width = get_float(cfg, "kernel_width", minimum=0,
                                      strict=True)
        self.store_snapshots = bool(cfg.get("store_snapshots", True))
        self.seed = cfg.get("seed")
        if self.seed is not None:
            np.random.seed(int(self.seed))

        self.individuals = []
        self.snapshots = []
        self.history = {}
        self._initialise()

    def _initialise(self) -> None:
        """Place individuals uniformly at random and seed the infection."""
        positions = np.random.uniform(0.0, self.grid_size,
                                      size=(self.num_individuals, 2))
        infected = set(np.random.choice(
            self.num_individuals, self.initial_infected,
            replace=False).tolist())
        self.individuals = [
            Individual(x, y, "I" if idx in infected else "S")
            for idx, (x, y) in enumerate(positions)
        ]

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Return the Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self) -> None:
        """Infect susceptible individuals near non-isolated infectious ones.

        For every susceptible individual the infection probability is
        1 - prod_j (1 - beta * k(d_j)), where the product runs over the
        non-isolated infectious individuals j at distance d_j and
        k(d) = exp(-d^2 / (2 * kernel_width^2)). Infected susceptibles become
        "E". Positions and other states are not changed.
        """
        infectious = [ind for ind in self.individuals
                      if ind.state == "I" and not ind.is_isolated]
        susceptible = [ind for ind in self.individuals if ind.state == "S"]
        if not infectious or not susceptible:
            return

        sx = np.array([ind.x for ind in susceptible])
        sy = np.array([ind.y for ind in susceptible])
        ix = np.array([ind.x for ind in infectious])
        iy = np.array([ind.y for ind in infectious])
        d2 = (sx[:, None] - ix[None, :]) ** 2 + (sy[:, None] - iy[None, :]) ** 2
        kernel = np.exp(-d2 / (2.0 * self.kernel_width ** 2))
        escape = np.prod(1.0 - self.beta * kernel, axis=1)
        p_infect = 1.0 - escape
        draws = np.random.random(len(susceptible)) < p_infect
        for ind, infected in zip(susceptible, draws):
            if infected:
                ind.state = "E"

    def step(self) -> None:
        """Advance the model by one time step (transmission, motion, states)."""
        self.transmission_step()
        sigma_step = self.sigma * math.sqrt(self.step_dt)
        for ind in self.individuals:
            ind.move(sigma_step, self.grid_size)
        for ind in self.individuals:
            ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                             self.isolation_duration, self.step_dt)

    def _counts(self) -> dict:
        """Return the number of individuals in each epidemic state."""
        counts = {state: 0 for state in VALID_STATES}
        for ind in self.individuals:
            counts[ind.state] += 1
        return counts

    def _record(self, day: int) -> None:
        """Store daily counts and (optionally) a position snapshot."""
        counts = self._counts()
        for state in VALID_STATES:
            self.history[state].append(counts[state])
        isolated = sum(1 for ind in self.individuals if ind.is_isolated)
        self.history["isolated"].append(isolated)
        if self.store_snapshots:
            self.snapshots.append({
                "day": day,
                "x": np.array([ind.x for ind in self.individuals]),
                "y": np.array([ind.y for ind in self.individuals]),
                "state": np.array(
                    [STATE_CODES[ind.state] for ind in self.individuals]),
                "isolated": np.array(
                    [ind.is_isolated for ind in self.individuals], dtype=bool),
            })

    def run_simulation(self) -> dict:
        """Simulate ``days`` days and return daily counts.

        Returns:
            dict with numpy arrays "time", "S", "E", "I", "R" and "isolated"
            (number of isolated individuals), one value per day from day 0 to
            ``days``.
        """
        self.history = {key: [] for key in
                        ("S", "E", "I", "R", "isolated")}
        self.snapshots = []
        self._record(0)
        for day in range(1, self.days + 1):
            for _ in range(self.steps_per_day):
                self.step()
            self._record(day)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": np.array(self.history["S"], dtype=float),
            "E": np.array(self.history["E"], dtype=float),
            "I": np.array(self.history["I"], dtype=float),
            "R": np.array(self.history["R"], dtype=float),
            "isolated": np.array(self.history["isolated"], dtype=float),
        }
