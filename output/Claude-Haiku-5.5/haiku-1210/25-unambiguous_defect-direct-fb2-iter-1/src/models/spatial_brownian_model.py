"""Spatial SEIR-type model with Brownian motion on a 2-D grid.

Individuals move with independent Gaussian (Brownian) steps on a square
grid with reflecting boundaries. Infection spreads from infectious,
non-isolated individuals to susceptible individuals within a transmission
radius, with probability ``beta`` per infectious contact. Exposed and
infectious individuals can be placed into isolation with rates v1 and v2.
"""

from __future__ import annotations

import math

import numpy as np

from validation import (check_count, check_dt, check_days, check_fraction,
                        check_nonnegative, check_positive, merge_config)

STATES = ("S", "E", "I", "R")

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
    "initial_infected": 10,
    "transmission_radius": 4.0,
}

# Module-level random generator; use set_random_seed() for reproducibility.
_rng = np.random.default_rng()


def set_random_seed(seed: int | None) -> None:
    """Reseed the module random generator used by all spatial models."""
    global _rng
    _rng = np.random.default_rng(seed)


def _prob(rate: float, dt: float) -> float:
    """Convert a rate into a per-step probability (clipped to [0, 1])."""
    return min(1.0, max(0.0, float(rate) * float(dt)))


def _reflect(position: float, upper: float) -> float:
    """Reflect a coordinate back into [0, upper]."""
    period = 2.0 * upper
    p = math.fmod(position, period)
    if p < 0:
        p += period
    if p > upper:
        p = period - p
    return p


class Individual:
    """A single agent with a 2-D position, epidemiological state and isolation status."""

    def __init__(self, x: float, y: float, state: str):
        if state not in STATES:
            raise ValueError(f"state must be one of {STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0
        self.ever_isolated = False  # an individual is isolated at most once

    def move(self, sigma: float, grid_size: float) -> None:
        """One Brownian motion step; isolated individuals stay still."""
        if self.is_isolated:
            return
        if sigma < 0:
            raise ValueError("sigma must be non-negative")
        dx, dy = _rng.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + dx, grid_size)
        self.y = _reflect(self.y + dy, grid_size)

    def update_state(self, sigma_rate: float, gamma: float, v1: float, v2: float,
                     isolation_duration: float, dt: float) -> None:
        """One time step of state progression and isolation management.

        * E -> I with probability sigma_rate * dt.
        * I -> R with probability gamma * dt (releases isolation).
        * Exposed individuals are isolated with probability v1 * dt,
          infectious individuals with probability v2 * dt (each at most once).
        * Isolated individuals accumulate ``isolation_time`` by dt and are
          released once it reaches ``isolation_duration``.
        """
        if self.state == "E" and _rng.random() < _prob(sigma_rate, dt):
            self.state = "I"
        elif self.state == "I" and _rng.random() < _prob(gamma, dt):
            self.state = "R"
            self._release()

        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release()
        elif not self.ever_isolated and self.state in ("E", "I"):
            rate = v1 if self.state == "E" else v2
            if _rng.random() < _prob(rate, dt):
                self.is_isolated = True
                self.ever_isolated = True
                self.isolation_time = 0.0

    def _release(self) -> None:
        self.is_isolated = False
        self.isolation_time = 0.0


class SpatialBrownianModel:
    """Agent-based spatial transmission model driven by Brownian motion."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.config = cfg
        self.grid_size = check_positive("grid_size", cfg["grid_size"])
        self.num_individuals = check_count("num_individuals", cfg["num_individuals"], 1)
        self.sigma = check_nonnegative("sigma", cfg["sigma"])
        self.beta = check_fraction("beta", cfg["beta"])
        self.sigma_rate = check_nonnegative("sigma_rate", cfg["sigma_rate"])
        self.gamma = check_nonnegative("gamma", cfg["gamma"])
        self.v1 = check_nonnegative("v1", cfg["v1"])
        self.v2 = check_nonnegative("v2", cfg["v2"])
        self.isolation_duration = check_nonnegative("isolation_duration",
                                                    cfg["isolation_duration"])
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])
        self.initial_infected = check_count("initial_infected", cfg["initial_infected"], 0)
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.transmission_radius = check_positive("transmission_radius",
                                                  cfg["transmission_radius"])
        self.individuals: list[Individual] = self._initialise()
        self.history: dict = {}

    def _initialise(self) -> list[Individual]:
        """Place individuals uniformly at random; the first infected ones are random."""
        n = self.num_individuals
        xs = _rng.uniform(0.0, self.grid_size, n)
        ys = _rng.uniform(0.0, self.grid_size, n)
        infected = set(int(i) for i in
                       _rng.choice(n, size=self.initial_infected, replace=False))
        return [Individual(xs[i], ys[i], "I" if i in infected else "S")
                for i in range(n)]

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals on the grid."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self) -> int:
        """One infection step.

        Each susceptible individual is exposed with probability
        1 - (1 - beta)^k, where k is the number of infectious, non-isolated
        individuals within ``transmission_radius``. Returns the number of new
        exposures. No movement or other state changes occur here.
        """
        susceptible = [ind for ind in self.individuals if ind.state == "S"]
        sources = [ind for ind in self.individuals
                   if ind.state == "I" and not ind.is_isolated]
        if not susceptible or not sources:
            return 0

        src = np.array([[s.x, s.y] for s in sources], dtype=float)
        new_exposures = 0
        chunk = 512  # bounded memory for the pairwise distance matrix
        for start in range(0, len(susceptible), chunk):
            block = susceptible[start:start + chunk]
            pts = np.array([[p.x, p.y] for p in block], dtype=float)
            diff = pts[:, None, :] - src[None, :, :]
            dist = np.hypot(diff[..., 0], diff[..., 1])
            counts = np.count_nonzero(dist <= self.transmission_radius, axis=1)
            probs = 1.0 - (1.0 - self.beta) ** counts
            hits = _rng.random(len(block)) < probs
            for ind, hit in zip(block, hits):
                if hit:
                    ind.state = "E"
                    new_exposures += 1
        return new_exposures

    def _record(self, history: dict, time_value: float, new_infections: int) -> None:
        counts = {state: 0 for state in STATES}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        history["time"].append(float(time_value))
        for state in STATES:
            history[state].append(counts[state])
        history["isolated"].append(isolated)
        history["new_infections"].append(new_infections)

    def run_simulation(self, frame_callback=None) -> dict:
        """Run the agent-based simulation from a fresh random initial state.

        ``frame_callback(index, model)`` is called for the initial state and after
        every recorded day, where ``index`` is the index into the returned arrays.

        Returns a dict with arrays ``time``, ``S``, ``E``, ``I``, ``R``,
        ``isolated`` and ``new_infections``.
        """
        self.individuals = self._initialise()
        n_steps = int(round(self.days / self.dt))
        record_every = max(1, int(round(1.0 / self.dt)))
        history = {key: [] for key in
                   ("time", "S", "E", "I", "R", "isolated", "new_infections")}
        pending_new = 0
        self._record(history, 0.0, 0)
        if frame_callback is not None:
            frame_callback(0, self)

        for step in range(1, n_steps + 1):
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            pending_new += self.transmission_step()
            for ind in self.individuals:
                ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                 self.isolation_duration, self.dt)
            if step % record_every == 0:
                self._record(history, step * self.dt, pending_new)
                pending_new = 0
                if frame_callback is not None:
                    frame_callback(len(history["time"]) - 1, self)

        self.history = {key: np.asarray(val, dtype=float) for key, val in history.items()}
        return self.history
