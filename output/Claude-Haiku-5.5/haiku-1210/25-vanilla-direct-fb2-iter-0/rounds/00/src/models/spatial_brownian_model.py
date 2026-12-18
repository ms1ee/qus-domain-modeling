"""Spatial SEIR model on a 2-D grid with Brownian-motion movement.

Each day: every individual performs a Brownian step (isolated individuals stay put),
infection is applied between non-isolated susceptibles and non-isolated infectious
individuals with probability beta * max(0, 1 - d / threshold) per contact, and then
every individual updates its state (E->I, I->R, isolation and release).
"""

from __future__ import annotations

import math
from collections import Counter

import numpy as np

from common_utils import get_logger
from models._validation import (
    check_non_negative,
    check_number,
    check_positive,
    check_rate,
    check_time,
    merge_config,
)
from settings import SPATIAL_DEFAULTS

logger = get_logger()

STATES = ("S", "E", "I", "R")
_DEFAULT_RNG = np.random.default_rng()


def _reflect(position: float, length: float) -> float:
    """Reflect a coordinate back into [0, length] (reflecting boundaries)."""
    period = 2.0 * length
    p = math.fmod(position, period)
    if p < 0:
        p += period
    if p > length:
        p = period - p
    return p


def _probability(rate: float, dt: float) -> float:
    """Probability of an event with the given per-day rate during a step of length dt."""
    return 1.0 - math.exp(-rate * dt)


class Individual:
    """One individual with a 2-D position, an epidemiological state and isolation status."""

    def __init__(self, x: float, y: float, state: str = "S"):
        if state not in STATES:
            raise ValueError(f"invalid individual state '{state}'; expected one of {STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma: float, grid_size: float, rng=None) -> None:
        """One Brownian motion step (one day); isolated individuals do not move."""
        if self.is_isolated:
            return
        rng = _DEFAULT_RNG if rng is None else rng
        dx, dy = rng.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + dx, grid_size)
        self.y = _reflect(self.y + dy, grid_size)

    def _isolate(self) -> None:
        self.is_isolated = True
        self.isolation_time = 0.0

    def _release(self) -> None:
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt, rng=None) -> None:
        """One time step of disease progression and isolation.

        sigma_rate: E -> I rate; gamma: I -> R rate; v1: exposed isolation rate;
        v2: infectious isolation rate; isolation_duration: days in isolation before release.
        isolation_time grows by dt per call while the individual is isolated.
        """
        rng = _DEFAULT_RNG if rng is None else rng

        if self.state == "E" and rng.random() < _probability(sigma_rate, dt):
            self.state = "I"
        if self.state == "I" and rng.random() < _probability(gamma, dt):
            self.state = "R"
            self._release()

        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release()
        else:
            if self.state == "E" and rng.random() < _probability(v1, dt):
                self._isolate()
            elif self.state == "I" and rng.random() < _probability(v2, dt):
                self._isolate()


class SpatialBrownianModel:
    """Spatial SEIR simulation with Brownian movement and distance-based transmission."""

    def __init__(self, config=None):
        cfg = merge_config(SPATIAL_DEFAULTS, config)
        cleaned = self._validate(cfg)
        for key, value in cleaned.items():
            setattr(self, key, value)
        self.rng = np.random.default_rng(self.seed)
        self.individuals = self._initialize_population()
        self.current_step = 0
        self._reset_histories()
        logger.debug("spatial model initialised with %d individuals", self.num_individuals)

    @staticmethod
    def _validate(cfg: dict) -> dict:
        cleaned = dict(cfg)
        grid = check_positive("grid_size", cfg["grid_size"])
        count = check_number("num_individuals", cfg["num_individuals"])
        if count <= 0 or abs(count - round(count)) > 1e-9:
            raise ValueError(
                "abnormal population value: num_individuals must be a positive integer, "
                f"got {cfg['num_individuals']}"
            )
        count = int(round(count))
        init = check_number("initial_infected", cfg["initial_infected"])
        if init < 0 or init > count or abs(init - round(init)) > 1e-9:
            raise ValueError(
                f"abnormal initial conditions: initial_infected must be an integer in "
                f"[0, {count}], got {cfg['initial_infected']}"
            )
        seed = cfg.get("seed")
        if seed is not None:
            seed = int(check_number("seed", seed))
        days, dt = check_time(cfg["days"], cfg["dt"])
        cleaned.update(
            {
                "grid_size": grid,
                "num_individuals": count,
                "initial_infected": int(round(init)),
                "sigma": check_non_negative("sigma", cfg["sigma"]),
                "beta": check_rate("beta", cfg["beta"], upper=1.0),
                "sigma_rate": check_non_negative("sigma_rate", cfg["sigma_rate"]),
                "gamma": check_non_negative("gamma", cfg["gamma"]),
                "v1": check_rate("v1", cfg["v1"], upper=1.0),
                "v2": check_rate("v2", cfg["v2"], upper=1.0),
                "isolation_duration": check_non_negative(
                    "isolation_duration", cfg["isolation_duration"]
                ),
                "distance_threshold": check_positive(
                    "distance_threshold", cfg["distance_threshold"]
                ),
                "days": days,
                "dt": dt,
                "seed": seed,
            }
        )
        return cleaned

    def _initialize_population(self) -> list:
        positions = self.rng.uniform(0.0, self.grid_size, size=(self.num_individuals, 2))
        infected = set(
            self.rng.choice(self.num_individuals, size=self.initial_infected, replace=False).tolist()
        )
        return [
            Individual(positions[idx, 0], positions[idx, 1], "I" if idx in infected else "S")
            for idx in range(self.num_individuals)
        ]

    def _reset_histories(self) -> None:
        self.time_history = []
        self.count_history = {state: [] for state in STATES}
        self.isolated_history = []
        self.snapshots = []

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals (grid units)."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self) -> int:
        """Infect susceptibles near infectious individuals; returns number of new infections.

        Per contact, infection probability is beta * max(0, 1 - d / distance_threshold).
        Susceptibles become 'E'; no movement or other state changes happen here.
        """
        infectious = [i for i in self.individuals if i.state == "I" and not i.is_isolated]
        susceptible = [i for i in self.individuals if i.state == "S" and not i.is_isolated]
        if not infectious or not susceptible or self.beta == 0.0:
            return 0

        sx = np.array([ind.x for ind in susceptible])
        sy = np.array([ind.y for ind in susceptible])
        ix = np.array([ind.x for ind in infectious])
        iy = np.array([ind.y for ind in infectious])
        dist = np.hypot(sx[:, None] - ix[None, :], sy[:, None] - iy[None, :])
        weight = np.clip(1.0 - dist / self.distance_threshold, 0.0, None)
        p_escape = np.prod(1.0 - self.beta * weight, axis=1)
        p_infect = 1.0 - p_escape
        draws = self.rng.random(len(susceptible)) < p_infect

        new_infections = 0
        for individual, hit in zip(susceptible, draws):
            if hit:
                individual.state = "E"
                new_infections += 1
        return new_infections

    def step(self) -> int:
        """Advance the system by one time step dt; returns number of new infections."""
        for individual in self.individuals:
            individual.move(self.sigma, self.grid_size, rng=self.rng)
        new_infections = self.transmission_step()
        for individual in self.individuals:
            individual.update_state(
                self.sigma_rate, self.gamma, self.v1, self.v2,
                self.isolation_duration, self.dt, rng=self.rng,
            )
        self.current_step += 1
        return new_infections

    def state_counts(self) -> dict:
        counts = Counter(ind.state for ind in self.individuals)
        return {state: int(counts.get(state, 0)) for state in STATES}

    def _record(self) -> None:
        counts = self.state_counts()
        for state in STATES:
            self.count_history[state].append(counts[state])
        self.isolated_history.append(sum(1 for ind in self.individuals if ind.is_isolated))
        self.time_history.append(self.current_step * self.dt)
        self.snapshots.append(
            {
                "x": np.array([ind.x for ind in self.individuals]),
                "y": np.array([ind.y for ind in self.individuals]),
                "state": np.array([ind.state for ind in self.individuals]),
                "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
            }
        )

    def run_simulation(self) -> dict:
        """Run from a fresh population for `days` days.

        Returns arrays 'time', 'S', 'E', 'I', 'R', 'isolated' (counts per step),
        and 'snapshots' (list of per-step positions and states for animation frames).
        """
        self.individuals = self._initialize_population()
        self.current_step = 0
        self._reset_histories()
        n_steps = int(round(self.days / self.dt))
        self._record()
        for _ in range(n_steps):
            self.step()
            self._record()
        return {
            "time": np.array(self.time_history, dtype=float),
            "S": np.array(self.count_history["S"], dtype=float),
            "E": np.array(self.count_history["E"], dtype=float),
            "I": np.array(self.count_history["I"], dtype=float),
            "R": np.array(self.count_history["R"], dtype=float),
            "isolated": np.array(self.isolated_history, dtype=float),
            "snapshots": self.snapshots,
        }
