"""Spatial SEIR-type model with Brownian motion, contact transmission and isolation."""
from __future__ import annotations

import logging
import math
from collections import Counter
from typing import Dict, List, Optional

import numpy as np

from models.base import (
    InfectiousDiseaseModel,
    merge_config,
    require_days,
    require_dt,
    require_non_negative,
    require_positive,
)
from settings import DEFAULT_CONFIG

logger = logging.getLogger(__name__)

VALID_STATES = ("S", "E", "I", "R")


def _reflect(coord: float, upper: float) -> float:
    """Reflect a coordinate back into [0, upper] at the domain boundary."""
    if coord < 0.0:
        coord = -coord
    if coord > upper:
        coord = 2.0 * upper - coord
    return float(min(max(coord, 0.0), upper))


def _probability(rate: float, dt: float) -> float:
    """Probability of an event with constant rate during an interval dt."""
    return 1.0 - math.exp(-rate * dt)


class Individual:
    """One person on the spatial grid."""

    def __init__(self, x: float, y: float, state: str) -> None:
        if state not in VALID_STATES:
            raise ValueError(f"invalid health state {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0  # days spent in the current isolation

    def move(self, sigma: float, grid_size: float) -> None:
        """One Brownian motion step; isolated individuals stay put."""
        if self.is_isolated or sigma <= 0.0:
            return
        dx, dy = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + float(dx), grid_size)
        self.y = _reflect(self.y + float(dy), grid_size)

    def update_state(self, sigma_rate: float, gamma: float, v1: float, v2: float,
                     isolation_duration: float, dt: float) -> None:
        """One time step of isolation management and disease progression.

        sigma_rate: E -> I rate; gamma: I -> R rate; v1: isolation rate for
        exposed individuals; v2: isolation rate for infectious individuals;
        isolation_duration: days of isolation before release.
        """
        # 1. release individuals whose isolation period is over
        if self.is_isolated and self.isolation_time >= isolation_duration:
            self.is_isolated = False
            self.isolation_time = 0.0
        # 2. new isolation for exposed / infectious individuals
        if not self.is_isolated:
            if self.state == "E":
                rate = v1
            elif self.state == "I":
                rate = v2
            else:
                rate = 0.0
            if rate > 0.0 and np.random.random() < _probability(rate, dt):
                self.is_isolated = True
                self.isolation_time = 0.0
        # 3. disease progression
        if self.state == "E" and sigma_rate > 0.0:
            if np.random.random() < _probability(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I" and gamma > 0.0:
            if np.random.random() < _probability(gamma, dt):
                self.state = "R"
                self.is_isolated = False
                self.isolation_time = 0.0
        # 4. isolated time grows while isolated
        if self.is_isolated:
            self.isolation_time += dt


class SpatialBrownianModel(InfectiousDiseaseModel):
    """Agent-based SEIR model on a 2-D grid with Brownian movement."""

    def __init__(self, config: Optional[dict] = None) -> None:
        cfg = merge_config(DEFAULT_CONFIG["spatial"], config)
        grid_size = require_positive("grid_size", cfg["grid_size"])
        num = int(require_positive("num_individuals", cfg["num_individuals"]))
        sigma = require_non_negative("sigma", cfg["sigma"])
        beta = require_non_negative("beta", cfg["beta"])
        if beta > 1.0:
            raise ValueError("beta is a per-contact probability and must be <= 1")
        distance = require_positive("transmission_distance", cfg["transmission_distance"])
        sigma_rate = require_non_negative("sigma_rate", cfg["sigma_rate"])
        gamma = require_non_negative("gamma", cfg["gamma"])
        v1 = require_non_negative("v1", cfg["v1"])
        v2 = require_non_negative("v2", cfg["v2"])
        isolation_duration = require_non_negative("isolation_duration", cfg["isolation_duration"])
        days = require_days(cfg["days"])
        dt = require_dt(cfg["dt"])
        initial_infected = int(require_non_negative("initial_infected", cfg["initial_infected"]))
        if initial_infected > num:
            raise ValueError("initial_infected cannot exceed num_individuals")
        frame_interval = int(require_positive("frame_interval", cfg["frame_interval"]))
        seed = None if cfg.get("seed") is None else int(cfg["seed"])
        latent_infectious = bool(cfg.get("latent_infectious", False))

        checked = {
            "grid_size": grid_size, "num_individuals": num, "sigma": sigma,
            "beta": beta, "transmission_distance": distance, "sigma_rate": sigma_rate,
            "gamma": gamma, "v1": v1, "v2": v2, "isolation_duration": isolation_duration,
            "days": days, "dt": dt, "initial_infected": initial_infected,
            "frame_interval": frame_interval, "seed": seed,
            "latent_infectious": latent_infectious,
        }
        # Every config value is stored under its own name (extra keys included).
        for key, value in cfg.items():
            setattr(self, key, checked.get(key, value))
        self.population_count = num
        self.frames: List[Dict[str, object]] = []
        self.individuals: List[Individual] = []
        super().__init__("SpatialBrownianSEIR", num, days)
        self._initialise_individuals()

    # ------------------------------------------------------------------ setup
    def _initialise_individuals(self) -> None:
        """Place individuals uniformly at random and seed initial infections."""
        if self.seed is not None:
            np.random.seed(self.seed)
        n = self.num_individuals
        xs = np.random.uniform(0.0, self.grid_size, size=n)
        ys = np.random.uniform(0.0, self.grid_size, size=n)
        infected: set = set()
        if self.initial_infected > 0:
            infected = set(np.random.choice(n, size=self.initial_infected,
                                            replace=False).tolist())
        self.individuals = [
            Individual(xs[i], ys[i], "I" if i in infected else "S") for i in range(n)
        ]

    # ---------------------------------------------------------------- helpers
    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals in grid units."""
        return float(math.hypot(ind1.x - ind2.x, ind1.y - ind2.y))

    def state_counts(self) -> Dict[str, int]:
        """Counts of each health state plus the number of isolated individuals."""
        counter = Counter(ind.state for ind in self.individuals)
        counts = {state: int(counter.get(state, 0)) for state in VALID_STATES}
        counts["isolated"] = int(sum(1 for ind in self.individuals if ind.is_isolated))
        return counts

    def transmission_step(self) -> int:
        """One infection step: infected susceptibles become "E".

        Each susceptible (not isolated) is infected with probability
        1 - (1 - beta)^k, where k is the number of infectious (not isolated)
        individuals within ``transmission_distance``. Returns the number of new
        exposures. Movement and other state changes are not performed here.
        """
        if self.beta <= 0.0:
            return 0
        sources = [
            ind for ind in self.individuals
            if not ind.is_isolated and (ind.state == "I" or (
                self.latent_infectious and ind.state == "E"))
        ]
        targets = [ind for ind in self.individuals
                   if not ind.is_isolated and ind.state == "S"]
        if not sources or not targets:
            return 0
        src_x = np.array([s.x for s in sources])
        src_y = np.array([s.y for s in sources])
        tgt_x = np.array([t.x for t in targets])
        tgt_y = np.array([t.y for t in targets])
        radius2 = float(self.transmission_distance) ** 2
        contacts = np.zeros(len(targets), dtype=float)
        chunk = 512  # bounds memory of the pairwise distance matrix
        for start in range(0, len(targets), chunk):
            stop = min(start + chunk, len(targets))
            dx = tgt_x[start:stop, None] - src_x[None, :]
            dy = tgt_y[start:stop, None] - src_y[None, :]
            contacts[start:stop] = np.count_nonzero(dx * dx + dy * dy <= radius2, axis=1)
        probabilities = 1.0 - (1.0 - self.beta) ** contacts
        draws = np.random.random(len(targets)) < probabilities
        new_exposures = 0
        for target, infected in zip(targets, draws):
            if infected:
                target.state = "E"
                new_exposures += 1
        return new_exposures

    def _record(self, history: Dict[str, List[float]], time: float, step: int) -> None:
        """Append counts to the history and store a frame when due."""
        counts = self.state_counts()
        for key in VALID_STATES:
            history[key].append(counts[key])
        history["isolated"].append(counts["isolated"])
        history["time"].append(time)
        if step % self.frame_interval == 0:
            self.frames.append({
                "time": time,
                "x": np.array([ind.x for ind in self.individuals]),
                "y": np.array([ind.y for ind in self.individuals]),
                "state": np.array([ind.state for ind in self.individuals]),
                "isolated": np.array([ind.is_isolated for ind in self.individuals]),
            })

    # ------------------------------------------------------------- simulation
    def run_simulation(self) -> Dict[str, np.ndarray]:
        """Run the agent-based simulation from a fresh, seeded population.

        Each step: Brownian movement, transmission, then state/isolation update.
        Returns arrays "time", "S", "E", "I", "R", "isolated". Animation frames
        are stored in ``self.frames``.
        """
        self._initialise_individuals()
        self.frames = []
        steps = max(1, int(round(self.days / self.dt)))
        history: Dict[str, List[float]] = {k: [] for k in
                                           ("time", "S", "E", "I", "R", "isolated")}
        self._record(history, 0.0, 0)
        for step in range(1, steps + 1):
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                 self.isolation_duration, self.dt)
            self._record(history, step * self.dt, step)
        logger.info("Spatial simulation finished: %d steps, %d frames",
                    steps, len(self.frames))
        return {k: np.asarray(v, dtype=float) for k, v in history.items()}
