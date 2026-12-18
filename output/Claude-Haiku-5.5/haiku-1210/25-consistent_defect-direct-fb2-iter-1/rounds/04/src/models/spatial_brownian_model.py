"""Spatial SEIR-type model with Brownian motion and isolation management.

Individuals move on a square grid of side ``grid_size`` following independent
Brownian motion (one step per day). Infection passes between susceptible and
infectious individuals that are within ``transmission_distance`` grid units of
each other, with per-contact probability beta * (1 - d / transmission_distance).
Isolation is triggered by exposure (rate v1) or infectiousness (rate v2) and
lasts ``isolation_duration`` days; isolated individuals do not move and do not
take part in transmission.
"""

from __future__ import annotations

import math

import numpy as np

from models._validation import (
    check_number,
    check_time_parameters,
    is_real_number,
    raise_if_errors,
)

STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "sigma_rate": 0.1,
    "gamma": 0.1,
    "v1": 0.2,
    "v2": 1.0 / 3.0,
    "isolation_duration": 14,
    "days": 160,
    "dt": 1.0,
    "initial_infected": 10,
    "transmission_distance": 4.0,
    "seed": 42,
}

_CHUNK = 512  # susceptibles processed per block in the vectorised transmission step


def _probability(rate: float, dt: float) -> float:
    """Probability of an event with the given rate during time dt."""
    return 1.0 - math.exp(-max(rate, 0.0) * dt)


def _reflect(value: float, size: float) -> float:
    """Reflect a coordinate back into the domain [0, size)."""
    if value < 0.0:
        value = -value
    if value > size:
        value = 2.0 * size - value
    return min(max(value, 0.0), size - 1e-9)


def validate_spatial_config(cfg: dict) -> list:
    """Return parameter problems for the spatial model."""
    errors: list = []
    check_number("grid_size", cfg["grid_size"], errors, positive=True)
    check_number("num_individuals", cfg["num_individuals"], errors, positive=True)
    if is_real_number(cfg["num_individuals"]) and float(cfg["num_individuals"]) != int(cfg["num_individuals"]):
        errors.append("invalid value: num_individuals must be an integer")
    check_number("initial_infected", cfg["initial_infected"], errors, nonnegative=True)
    if is_real_number(cfg["initial_infected"]) and is_real_number(cfg["num_individuals"]) \
            and cfg["initial_infected"] > cfg["num_individuals"]:
        errors.append("abnormal initial conditions: initial_infected cannot exceed num_individuals")
    check_number("sigma", cfg["sigma"], errors, nonnegative=True)
    check_number("beta", cfg["beta"], errors, nonnegative=True)
    if is_real_number(cfg["beta"]) and cfg["beta"] > 1:
        errors.append("out-of-range parameter: beta must be <= 1 per contact-day")
    for name in ("sigma_rate", "gamma", "v1", "v2"):
        check_number(name, cfg[name], errors, nonnegative=True)
    check_number("isolation_duration", cfg["isolation_duration"], errors, positive=True)
    check_number("transmission_distance", cfg["transmission_distance"], errors, positive=True)
    check_time_parameters(cfg["days"], cfg["dt"], errors)
    if is_real_number(cfg["dt"]) and cfg["dt"] != 1.0:
        errors.append("incorrect time parameter: the spatial model advances one day per step; dt must equal 1.0")
    return errors


class Individual:
    """A single agent with position, epidemic state and isolation status."""

    def __init__(self, x: float, y: float, state: str):
        if state not in STATES:
            raise ValueError(f"Individual state must be one of {STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma: float, grid_size: float) -> None:
        """One Brownian motion step; isolated individuals stay put."""
        if self.is_isolated:
            return
        dx, dy = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + float(dx), grid_size)
        self.y = _reflect(self.y + float(dy), grid_size)

    def _release(self) -> None:
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate: float, gamma: float, v1: float, v2: float,
                     isolation_duration: float, dt: float) -> None:
        """One time step of isolation management and disease progression.

        sigma_rate: E -> I rate; gamma: I -> R rate; v1: isolation rate of exposed
        individuals; v2: isolation rate of infectious individuals.
        """
        if self.state == "R":
            self._release()
            return
        # Isolation management
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release()
        else:
            if self.state == "E":
                iso_rate = v1
            elif self.state == "I":
                iso_rate = v2
            else:
                iso_rate = 0.0
            if iso_rate > 0 and np.random.random() < _probability(iso_rate, dt):
                self.is_isolated = True
                self.isolation_time = 0.0
        # Disease progression
        if self.state == "E":
            if np.random.random() < _probability(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if np.random.random() < _probability(gamma, dt):
                self.state = "R"
                self._release()


class SpatialBrownianModel:
    """Agent-based spatial epidemic model driven by Brownian motion."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
        raise_if_errors(validate_spatial_config(cfg), "spatial model")
        for key, value in cfg.items():
            setattr(self, key, value)
        self.config = cfg
        self.grid_size = float(cfg["grid_size"])
        self.num_individuals = int(cfg["num_individuals"])
        self.initial_infected = int(cfg["initial_infected"])
        self.days = int(cfg["days"])
        if cfg.get("seed") is not None:
            np.random.seed(int(cfg["seed"]))
        self.individuals = self._create_population()

    def _create_population(self) -> list:
        """Place individuals uniformly at random; the first ones are infected."""
        individuals = []
        positions = np.random.uniform(0.0, self.grid_size, size=(self.num_individuals, 2))
        for idx in range(self.num_individuals):
            state = "I" if idx < self.initial_infected else "S"
            individuals.append(Individual(positions[idx, 0], positions[idx, 1], state))
        return individuals

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals in grid units."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self) -> int:
        """One infection step: each susceptible (not isolated) may become exposed
        ('E') through contact with non-isolated infectious individuals.

        For a pair at distance d <= transmission_distance the per-contact
        infection probability is beta * (1 - d / transmission_distance); the
        susceptible is infected with probability 1 - prod(1 - p_contact).
        Returns the number of new exposures.
        """
        infectious = [ind for ind in self.individuals if ind.state == "I" and not ind.is_isolated]
        if not infectious:
            return 0
        susceptible = [ind for ind in self.individuals if ind.state == "S" and not ind.is_isolated]
        if not susceptible:
            return 0
        inf_x = np.array([ind.x for ind in infectious])
        inf_y = np.array([ind.y for ind in infectious])
        threshold = float(self.transmission_distance)
        newly_exposed = []
        for start in range(0, len(susceptible), _CHUNK):
            block = susceptible[start:start + _CHUNK]
            sx = np.array([ind.x for ind in block])[:, None]
            sy = np.array([ind.y for ind in block])[:, None]
            dist = np.hypot(sx - inf_x[None, :], sy - inf_y[None, :])
            prob = np.where(dist <= threshold, float(self.beta) * (1.0 - dist / threshold), 0.0)
            prob = np.clip(prob, 0.0, 1.0)
            escape = np.prod(1.0 - prob, axis=1)
            draws = np.random.random(len(block))
            for ind, esc, draw in zip(block, escape, draws):
                if esc < 1.0 and draw < 1.0 - esc:
                    newly_exposed.append(ind)
        for ind in newly_exposed:
            ind.state = "E"
        return len(newly_exposed)

    def step(self) -> int:
        """Advance the system by one day: move, transmit, update states."""
        for ind in self.individuals:
            ind.move(self.sigma, self.grid_size)
        new_cases = self.transmission_step()
        for ind in self.individuals:
            ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                             self.isolation_duration, self.dt)
        return new_cases

    def _counts(self) -> dict:
        counts = {state: 0 for state in STATES}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        counts["isolated"] = isolated
        return counts

    def snapshot(self) -> dict:
        """Positions, states and isolation flags of all individuals."""
        return {
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "state": np.array([ind.state for ind in self.individuals]),
            "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
        }

    def run_simulation(self, snapshot_days=None) -> dict:
        """Run for `days` days.

        Returns daily arrays S, E, I, R, isolated and time, the number of
        individuals ever infected (total_infections), and a dict 'snapshots'
        mapping the requested days to individual positions and states.
        """
        wanted = set(int(d) for d in (snapshot_days or []))
        history = {key: [] for key in ("S", "E", "I", "R", "isolated")}
        snapshots = {}

        def record():
            counts = self._counts()
            for key in history:
                history[key].append(counts[key])

        record()
        if 0 in wanted:
            snapshots[0] = self.snapshot()
        for day in range(1, self.days + 1):
            self.step()
            record()
            if day in wanted:
                snapshots[day] = self.snapshot()
        result = {key: np.array(values) for key, values in history.items()}
        result["time"] = np.arange(self.days + 1)
        result["snapshots"] = snapshots
        result["total_infections"] = int(self.num_individuals - result["S"][-1])
        return result
