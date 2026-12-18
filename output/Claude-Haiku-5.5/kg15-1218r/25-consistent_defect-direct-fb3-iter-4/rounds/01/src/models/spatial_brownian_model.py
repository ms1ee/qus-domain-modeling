"""Spatial SEIR-type model with Brownian motion of individuals.

Individuals live on a square grid of ``grid_size`` x ``grid_size`` units and
perform independent Brownian motion (Gaussian steps with standard deviation
``sigma * sqrt(dt)``, reflected at the borders).

Transmission: a susceptible individual can be infected by an infectious
individual only when both are in the same grid cell (unit cells given by
floor(x), floor(y)) and their distance does not exceed
``transmission_distance``. The per-contact probability is
``beta * (1 - distance / transmission_distance)``. Isolated individuals
neither infect nor get infected.
"""

import logging
import math

import numpy as np

from .validation import (check_non_negative, check_positive, check_range,
                         check_time_settings, merge_config, raise_on_errors)

logger = logging.getLogger(__name__)

MODEL_NAME = "Spatial Brownian model"
VALID_STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "transmission_distance": 4.0,
    "sigma_rate": 0.1,
    "gamma": 0.1,
    "v1": 1.0 / 5.0,           # exposed isolation rate (per day)
    "v2": 1.0 / 3.0,           # infectious isolation rate (per day)
    "isolation_duration": 14.0,
    "days": 160,
    "dt": 1.0,
    "initial_infected": 10,
    "seed": None,
}


def _reflect(coord, size):
    """Reflect a coordinate back into the interval [0, size]."""
    period = 2.0 * size
    value = coord % period
    if value > size:
        value = period - value
    return min(max(value, 0.0), size - 1e-9)


def _event(rate, dt):
    """Return True with probability min(1, rate * dt)."""
    return np.random.random() < min(1.0, max(rate * dt, 0.0))


class Individual:
    """A single person on the spatial grid."""

    def __init__(self, x, y, state):
        if state not in VALID_STATES:
            raise ValueError(f"invalid individual state {state!r}; "
                             f"expected one of {VALID_STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """One Brownian motion step. Isolated individuals do not move."""
        if self.is_isolated:
            return
        step_x, step_y = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + step_x, grid_size)
        self.y = _reflect(self.y + step_y, grid_size)

    def _isolate(self):
        """Put the individual into isolation (timer restarts)."""
        self.is_isolated = True
        self.isolation_time = 0.0

    def _release(self):
        """End the isolation period."""
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression and isolation management.

        - An isolated individual's isolation_time grows by dt; the isolation
          ends when it reaches ``isolation_duration``.
        - Exposed individuals become infectious at rate ``sigma_rate`` and
          enter isolation at rate ``v1`` (exposed isolation).
        - Infectious individuals enter isolation at rate ``v2`` and recover
          at rate ``gamma``.
        """
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release()

        if self.state == "E":
            if _event(sigma_rate, dt):
                self.state = "I"
            elif not self.is_isolated and _event(v1, dt):
                self._isolate()
        elif self.state == "I":
            if not self.is_isolated and _event(v2, dt):
                self._isolate()
            if _event(gamma, dt):
                self.state = "R"
                self._release()


def validate_spatial_config(cfg):
    """Return a list of parameter error messages (empty when valid).

    Missing keys take their default values.
    """
    cfg = merge_config(DEFAULT_CONFIG, cfg)
    errors = []
    check_positive("grid_size", cfg["grid_size"], errors)
    check_positive("num_individuals", cfg["num_individuals"], errors)
    check_non_negative("sigma", cfg["sigma"], errors)
    check_range("beta", cfg["beta"], 0.0, 1.0, errors)
    check_positive("transmission_distance", cfg["transmission_distance"],
                   errors)
    check_non_negative("sigma_rate", cfg["sigma_rate"], errors)
    check_non_negative("gamma", cfg["gamma"], errors)
    check_non_negative("v1", cfg["v1"], errors)
    check_non_negative("v2", cfg["v2"], errors)
    check_positive("isolation_duration", cfg["isolation_duration"], errors)
    if isinstance(cfg["num_individuals"], (int, float)):
        if float(cfg["num_individuals"]) != int(cfg["num_individuals"]):
            errors.append("num_individuals must be an integer")
    if isinstance(cfg["initial_infected"], (int, float)):
        upper = int(cfg["num_individuals"]) if isinstance(
            cfg["num_individuals"], (int, float)) else 0
        check_range("initial_infected", cfg["initial_infected"], 0, upper,
                    errors)
    check_time_settings(cfg["days"], cfg["dt"], errors)
    if cfg["seed"] is not None and not isinstance(cfg["seed"], int):
        errors.append(f"seed must be an integer or None, got {cfg['seed']!r}")
    return errors


class SpatialBrownianModel:
    """Agent-based spatial epidemic model with Brownian motion."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        raise_on_errors(MODEL_NAME, validate_spatial_config(cfg))
        for key, value in cfg.items():
            setattr(self, key, value)
        self.num_individuals = int(cfg["num_individuals"])
        self.initial_infected = int(cfg["initial_infected"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        if self.seed is not None:
            np.random.seed(int(self.seed))
        self.individuals = self._create_individuals()

    def _create_individuals(self):
        """Place individuals uniformly; the first ones are infectious."""
        xs = np.random.uniform(0.0, self.grid_size, self.num_individuals)
        ys = np.random.uniform(0.0, self.grid_size, self.num_individuals)
        individuals = []
        for idx in range(self.num_individuals):
            state = "I" if idx < self.initial_infected else "S"
            individuals.append(Individual(xs[idx], ys[idx], state))
        return individuals

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals (grid units)."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step using ``self.beta``.

        Each susceptible, non-isolated individual is exposed to every
        infectious, non-isolated individual located in the same grid cell
        (floor of coordinates) within the distance threshold. Infected
        susceptibles become "E". Returns the number of new exposures.
        """
        infectious = [ind for ind in self.individuals
                      if ind.state == "I" and not ind.is_isolated]
        susceptible = [ind for ind in self.individuals
                       if ind.state == "S" and not ind.is_isolated]
        if not infectious or not susceptible:
            return 0

        sx = np.array([ind.x for ind in susceptible])
        sy = np.array([ind.y for ind in susceptible])
        ix = np.array([ind.x for ind in infectious])
        iy = np.array([ind.y for ind in infectious])

        threshold = float(self.transmission_distance)
        dist = np.hypot(sx[:, None] - ix[None, :], sy[:, None] - iy[None, :])
        same_cell = ((np.floor(sx)[:, None] == np.floor(ix)[None, :])
                     & (np.floor(sy)[:, None] == np.floor(iy)[None, :]))
        within = dist <= threshold
        kernel = np.clip(1.0 - dist / threshold, 0.0, 1.0)
        prob = np.clip(float(self.beta) * kernel, 0.0, 1.0 - 1e-9)
        prob = prob * (same_cell & within)

        escape = np.exp(np.sum(np.log1p(-prob), axis=1))
        infected = np.random.random(len(susceptible)) < (1.0 - escape)
        count = 0
        for ind, hit in zip(susceptible, infected):
            if hit:
                ind.state = "E"
                count += 1
        return count

    def state_counts(self):
        """Return a dict with the number of individuals in each state."""
        counts = {state: 0 for state in VALID_STATES}
        for ind in self.individuals:
            counts[ind.state] += 1
        counts["isolated"] = sum(1 for ind in self.individuals
                                 if ind.is_isolated)
        return counts

    def _snapshot(self, time_value):
        """Return positions and states of all individuals at one time."""
        return {
            "time": time_value,
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "state": [ind.state for ind in self.individuals],
            "isolated": np.array([ind.is_isolated
                                  for ind in self.individuals]),
        }

    def run_simulation(self, snapshot_every=0):
        """Run the simulation over ``days`` (in steps of ``dt``).

        Each step: Brownian motion, transmission, then state update.
        If ``snapshot_every`` > 0 a snapshot is stored every that many steps.
        Returns a dict with numpy arrays "time", "S", "E", "I", "R",
        "isolated" and the list "snapshots".
        """
        raise_on_errors(MODEL_NAME, validate_spatial_config(
            {key: getattr(self, key) for key in DEFAULT_CONFIG}))
        n_steps = int(round(self.days / self.dt))
        sigma_step = self.sigma * math.sqrt(self.dt)

        history = {"S": [], "E": [], "I": [], "R": [], "isolated": []}
        times = []
        snapshots = []

        def record(step_idx):
            counts = self.state_counts()
            for key in ("S", "E", "I", "R"):
                history[key].append(counts[key])
            history["isolated"].append(counts["isolated"])
            times.append(step_idx * self.dt)

        record(0)
        if snapshot_every > 0:
            snapshots.append(self._snapshot(0.0))

        for step in range(1, n_steps + 1):
            for ind in self.individuals:
                ind.move(sigma_step, self.grid_size)
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(self.sigma_rate, self.gamma, self.v1,
                                 self.v2, self.isolation_duration, self.dt)
            record(step)
            if snapshot_every > 0 and step % snapshot_every == 0:
                snapshots.append(self._snapshot(step * self.dt))

        return {
            "time": np.array(times),
            "S": np.array(history["S"], dtype=float),
            "E": np.array(history["E"], dtype=float),
            "I": np.array(history["I"], dtype=float),
            "R": np.array(history["R"], dtype=float),
            "isolated": np.array(history["isolated"], dtype=float),
            "snapshots": snapshots,
        }
