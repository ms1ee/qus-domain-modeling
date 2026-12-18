"""Spatial SEIR model with Brownian motion on a two-dimensional grid.

Each individual performs a two-dimensional Brownian motion (independent
Gaussian steps with standard deviation ``sigma`` per step) on a
``grid_size`` x ``grid_size`` square with reflecting boundaries.

An infectious individual infects a susceptible one only when their distance
``d`` is at most ``transmission_distance``; within that range the probability
is ``p = beta * exp(-d^2 / transmission_distance^2)``. Probabilities from
several infectious neighbours combine independently. Exposed individuals
become infectious at ``sigma_rate``.

Isolation: exposed individuals are isolated with rate ``v1`` and infectious
individuals with rate ``v2``; isolation lasts ``isolation_duration`` days.
Isolated individuals neither move nor transmit or receive infection.
"""

from __future__ import annotations

import logging
import math
from itertools import chain

import numpy as np
from scipy.spatial import cKDTree

from models.common import merge_config, time_step_count
from validation import check_fraction, check_number, check_positive_int

logger = logging.getLogger(__name__)

VALID_STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "transmission_distance": 4.0,
    "sigma_rate": 0.1,
    "gamma": 0.1,
    "v1": 1.0 / 5.0,
    "v2": 1.0 / 3.0,
    "isolation_duration": 14,
    "days": 150,
    "dt": 1.0,
    "initial_infected": 10,
    "seed": 42,
}


def _event_probability(rate, dt):
    """Probability that an event with the given per-day rate happens in dt."""
    if rate <= 0.0 or dt <= 0.0:
        return 0.0
    return 1.0 - math.exp(-rate * dt)


def _reflect(position, grid_size):
    """Reflect a coordinate back into the interval [0, grid_size]."""
    if position < 0.0:
        position = -position
    elif position > grid_size:
        position = 2.0 * grid_size - position
    return min(max(position, 0.0), grid_size)


class Individual:
    """A single person on the grid with disease state and isolation status."""

    def __init__(self, x, y, state):
        if state not in VALID_STATES:
            raise ValueError(
                f"state must be one of {VALID_STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """Perform one Brownian motion step; isolated individuals stay put."""
        if self.is_isolated or sigma <= 0:
            return
        dx, dy = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + float(dx), grid_size)
        self.y = _reflect(self.y + float(dy), grid_size)

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression and isolation management.

        sigma_rate: E -> I rate; gamma: I -> R rate; v1: isolation rate of
        exposed individuals; v2: isolation rate of infectious individuals.
        """
        # Disease progression (only one transition per call).
        if self.state == "E":
            if np.random.random() < _event_probability(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if np.random.random() < _event_probability(gamma, dt):
                self.state = "R"

        # Isolation management.
        if self.is_isolated:
            self.isolation_time += dt
            if self.state == "R" or self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0
            return

        if self.state == "E":
            rate = v1
        elif self.state == "I":
            rate = v2
        else:
            rate = 0.0
        if rate > 0.0 and np.random.random() < _event_probability(rate, dt):
            self.is_isolated = True
            self.isolation_time = 0.0


def _validate_config(cfg):
    """Validate every spatial-model parameter and return a cleaned copy."""
    out = dict(cfg)
    out["grid_size"] = check_number("grid_size", cfg["grid_size"], minimum=0,
                                    strict_min=True)
    out["num_individuals"] = check_positive_int("num_individuals",
                                                cfg["num_individuals"])
    out["sigma"] = check_number("sigma", cfg["sigma"], minimum=0)
    out["beta"] = check_fraction("beta", cfg["beta"])
    out["transmission_distance"] = check_number(
        "transmission_distance", cfg["transmission_distance"], minimum=0,
        strict_min=True)
    out["sigma_rate"] = check_number("sigma_rate", cfg["sigma_rate"],
                                     minimum=0)
    out["gamma"] = check_number("gamma", cfg["gamma"], minimum=0)
    out["v1"] = check_number("v1", cfg["v1"], minimum=0)
    out["v2"] = check_number("v2", cfg["v2"], minimum=0)
    out["isolation_duration"] = check_number(
        "isolation_duration", cfg["isolation_duration"], minimum=0)
    out["days"] = check_positive_int("days", cfg["days"])
    out["dt"] = check_number("dt", cfg["dt"], minimum=0, strict_min=True)
    time_step_count(out["dt"])
    infected = check_number("initial_infected", cfg["initial_infected"],
                            minimum=0)
    out["initial_infected"] = int(round(infected))
    if out["initial_infected"] > out["num_individuals"]:
        raise ValueError("initial_infected cannot exceed num_individuals")
    seed = cfg.get("seed")
    out["seed"] = None if seed is None else int(seed)
    return out


class SpatialBrownianModel:
    """Agent-based spatial SEIR model driven by Brownian motion."""

    def __init__(self, config=None):
        cfg = _validate_config(merge_config(DEFAULT_CONFIG, config))
        for key, value in cfg.items():
            setattr(self, key, value)
        if self.seed is not None:
            np.random.seed(self.seed)
        self.individuals = self._create_population()

    def _create_population(self):
        """Place individuals uniformly at random; seed the initial infections."""
        n = self.num_individuals
        xs = np.random.uniform(0.0, self.grid_size, n)
        ys = np.random.uniform(0.0, self.grid_size, n)
        states = (["I"] * self.initial_infected
                  + ["S"] * (n - self.initial_infected))
        return [Individual(x, y, s) for x, y, s in zip(xs, ys, states)]

    def calculate_distance(self, ind1, ind2):
        """Return the Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step: infected susceptibles become exposed ("E").

        Only non-isolated susceptibles and non-isolated infectious individuals
        take part. Pairs farther apart than ``transmission_distance`` never
        transmit. Returns the number of new exposures.
        """
        infectious = [ind for ind in self.individuals
                      if ind.state == "I" and not ind.is_isolated]
        susceptible = [ind for ind in self.individuals
                       if ind.state == "S" and not ind.is_isolated]
        if not infectious or not susceptible or self.beta == 0.0:
            return 0

        sus_xy = np.array([[ind.x, ind.y] for ind in susceptible])
        inf_xy = np.array([[ind.x, ind.y] for ind in infectious])
        d0 = self.transmission_distance
        tree = cKDTree(sus_xy)
        # Hard cutoff: only pairs within the transmission distance interact.
        neighbour_lists = tree.query_ball_point(inf_xy, r=d0)
        counts = np.fromiter((len(lst) for lst in neighbour_lists),
                             dtype=np.int64, count=len(neighbour_lists))
        total_pairs = int(counts.sum())
        if total_pairs == 0:
            return 0
        sus_idx = np.fromiter(chain.from_iterable(neighbour_lists),
                              dtype=np.int64, count=total_pairs)
        inf_idx = np.repeat(np.arange(len(infectious)), counts)
        diff = sus_xy[sus_idx] - inf_xy[inf_idx]
        d2 = np.sum(diff * diff, axis=1)
        prob = np.clip(self.beta * np.exp(-d2 / (d0 * d0)), 0.0, 1.0 - 1e-12)
        log_escape = np.bincount(sus_idx, weights=np.log1p(-prob),
                                 minlength=len(susceptible))
        p_infection = -np.expm1(log_escape)
        hits = np.random.random(len(susceptible)) < p_infection
        for ind, hit in zip(susceptible, hits):
            if hit:
                ind.state = "E"
        return int(hits.sum())

    def _count_states(self):
        counts = {state: 0 for state in VALID_STATES}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        return counts, isolated

    def _snapshot(self):
        return {
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "state": [ind.state for ind in self.individuals],
            "isolated": np.array([ind.is_isolated for ind in self.individuals],
                                 dtype=bool),
        }

    def run_simulation(self, record_snapshots=True):
        """Run the simulation for ``days`` days.

        Returns a dict with daily arrays "time", "S", "E", "I", "R" and
        "isolated" (number of isolated individuals), the float
        "total_infected" (individuals that left the susceptible state) and,
        when ``record_snapshots`` is True, the list "snapshots" with one
        position/state snapshot per day for animation.
        """
        series = {key: [] for key in ("S", "E", "I", "R", "isolated")}
        snapshots = []

        def record():
            counts, isolated = self._count_states()
            for state in VALID_STATES:
                series[state].append(counts[state])
            series["isolated"].append(isolated)
            if record_snapshots:
                snapshots.append(self._snapshot())

        record()
        steps_per_day = time_step_count(self.dt)
        for step in range(1, self.days * steps_per_day + 1):
            self.transmission_step()
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            for ind in self.individuals:
                ind.update_state(self.sigma_rate, self.gamma, self.v1,
                                 self.v2, self.isolation_duration, self.dt)
            if step % steps_per_day == 0:
                record()

        result = {"time": np.arange(self.days + 1, dtype=float)}
        for key, values in series.items():
            result[key] = np.asarray(values, dtype=float)
        result["total_infected"] = float(self.num_individuals
                                         - result["S"][-1])
        result["snapshots"] = snapshots
        return result
