"""Spatial SEIR-type model with Brownian motion and isolation management."""

from __future__ import annotations

import logging
import math
from typing import Callable, Dict, List, Optional

import numpy as np

from .numerics import check_days, check_number, merge_config

logger = logging.getLogger(__name__)

VALID_STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,                  # Brownian motion std per step
    "beta": 0.04,                  # transmission probability scale
    "transmission_distance": 4.0,  # grid units
    "sigma_rate": 0.1,             # E -> I rate per day
    "gamma": 0.1,                  # I -> R rate per day
    "v1": 1.0 / 5.0,               # exposed isolation rate
    "v2": 1.0 / 3.0,               # infectious isolation rate
    "isolation_duration": 14,      # days
    "days": 120,
    "dt": 1.0,
    "initial_infected": 5,
    "latent_infectiousness": 0.0,  # infectiousness of E individuals (0..1)
    "seed": 42,
}


def _event_occurs(rate: float, dt: float) -> bool:
    """Return True if a Poisson event with ``rate`` happens within ``dt``."""
    if rate <= 0.0:
        return False
    probability = 1.0 - math.exp(-rate * dt)
    return bool(np.random.random() < probability)


def _reflect(position: float, upper: float) -> float:
    """Reflect a coordinate back into the interval [0, upper]."""
    if position < 0.0:
        position = -position
    if position > upper:
        position = 2.0 * upper - position
    return min(max(position, 0.0), upper)


class Individual:
    """A single individual moving on the 2D grid."""

    def __init__(self, x, y, state):
        if state not in VALID_STATES:
            raise ValueError(f"state must be one of {VALID_STATES}, "
                             f"got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma: float, grid_size: float) -> None:
        """One Brownian motion step; isolated individuals stay put."""
        if self.is_isolated:
            return
        if sigma < 0:
            raise ValueError("sigma must be non-negative")
        dx, dy = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + float(dx), grid_size)
        self.y = _reflect(self.y + float(dy), grid_size)

    def start_isolation(self) -> None:
        """Place the individual in isolation."""
        self.is_isolated = True
        self.isolation_time = 0.0

    def release_isolation(self) -> None:
        """Release the individual from isolation."""
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate: float, gamma: float, v1: float,
                     v2: float, isolation_duration: float, dt: float) -> None:
        """One time step of state progression and isolation management.

        Args:
            sigma_rate: E -> I rate.
            gamma: I -> R rate.
            v1: isolation rate for exposed individuals.
            v2: isolation rate for infectious individuals.
            isolation_duration: days an individual stays isolated.
            dt: time step length in days.
        """
        if self.is_isolated:
            self.isolation_time += dt

        if self.state == "E" and _event_occurs(sigma_rate, dt):
            self.state = "I"
        elif self.state == "I" and _event_occurs(gamma, dt):
            self.state = "R"

        if self.is_isolated and (self.isolation_time >= isolation_duration
                                 or self.state == "R"):
            self.release_isolation()

        if not self.is_isolated:
            if self.state == "E" and _event_occurs(v1, dt):
                self.start_isolation()
            elif self.state == "I" and _event_occurs(v2, dt):
                self.start_isolation()


class SpatialBrownianModel:
    """Agent-based SEIR model on a 2D grid with Brownian movement."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.grid_size = check_number("grid_size", cfg["grid_size"], 0.0,
                                      strict=True)
        self.num_individuals = int(check_number(
            "num_individuals", cfg["num_individuals"], 1.0))
        self.sigma = check_number("sigma (Brownian intensity)", cfg["sigma"],
                                  0.0)
        self.beta = check_number("beta", cfg["beta"], 0.0)
        self.transmission_distance = check_number(
            "transmission_distance", cfg["transmission_distance"], 0.0,
            strict=True)
        self.sigma_rate = check_number("sigma_rate", cfg["sigma_rate"], 0.0)
        self.gamma = check_number("gamma", cfg["gamma"], 0.0)
        self.v1 = check_number("v1 (exposed isolation rate)", cfg["v1"], 0.0)
        self.v2 = check_number("v2 (infectious isolation rate)", cfg["v2"],
                               0.0)
        self.isolation_duration = check_number(
            "isolation_duration", cfg["isolation_duration"], 0.0)
        self.days = check_days(cfg["days"])
        self.dt = check_number("dt", cfg["dt"], 0.0, strict=True)
        self.initial_infected = int(check_number(
            "initial_infected", cfg["initial_infected"], 0.0))
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.latent_infectiousness = check_number(
            "latent_infectiousness", cfg["latent_infectiousness"], 0.0)
        self.seed = cfg["seed"]
        if self.seed is not None:
            np.random.seed(int(self.seed))
        self.time = 0.0
        self.individuals: List[Individual] = self._create_individuals()

    def _create_individuals(self) -> List[Individual]:
        """Place individuals uniformly at random; the first are infected."""
        xs = np.random.uniform(0.0, self.grid_size, self.num_individuals)
        ys = np.random.uniform(0.0, self.grid_size, self.num_individuals)
        return [
            Individual(xs[i], ys[i], "I" if i < self.initial_infected else "S")
            for i in range(self.num_individuals)
        ]

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals."""
        return float(math.hypot(ind1.x - ind2.x, ind1.y - ind2.y))

    def transmission_step(self) -> int:
        """Apply one infection step.

        Each susceptible individual is infected with probability
        1 - prod(1 - p_k), where p_k = beta * w_k * max(0, 1 - d_k/D) is the
        contribution of every non-isolated infectious source k at distance
        d_k (w_k = 1 for I, latent_infectiousness for E, D the transmission
        distance). Infected susceptibles change state to "E".

        Returns:
            Number of new infections in this step.
        """
        sources = [ind for ind in self.individuals
                   if not ind.is_isolated and ind.state in ("I", "E")]
        susceptible = [ind for ind in self.individuals if ind.state == "S"]
        if not sources or not susceptible:
            return 0
        weights = np.array([1.0 if ind.state == "I"
                            else self.latent_infectiousness
                            for ind in sources], dtype=float)
        keep = weights > 0.0
        if not np.any(keep):
            return 0
        src_x = np.array([ind.x for ind in sources])[keep]
        src_y = np.array([ind.y for ind in sources])[keep]
        weights = weights[keep]
        sus_x = np.array([ind.x for ind in susceptible])
        sus_y = np.array([ind.y for ind in susceptible])

        log_escape = np.zeros(len(susceptible))
        chunk = 512  # limit memory of the pairwise distance matrix
        for start in range(0, len(susceptible), chunk):
            stop = start + chunk
            dx = sus_x[start:stop, None] - src_x[None, :]
            dy = sus_y[start:stop, None] - src_y[None, :]
            dist = np.hypot(dx, dy)
            kernel = np.clip(1.0 - dist / self.transmission_distance,
                             0.0, None)
            prob = np.minimum(self.beta * weights[None, :] * kernel,
                              1.0 - 1e-12)
            log_escape[start:stop] = np.log1p(-prob).sum(axis=1)

        p_infect = -np.expm1(log_escape)
        draws = np.random.random(len(susceptible)) < p_infect
        new_infections = 0
        for individual, infected in zip(susceptible, draws):
            if infected:
                individual.state = "E"
                new_infections += 1
        return new_infections

    def count_states(self) -> Dict[str, int]:
        """Count individuals per state and the number in isolation ("Q")."""
        counts = {state: 0 for state in VALID_STATES}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        counts["Q"] = isolated
        return counts

    def run_simulation(
            self,
            frame_callback: Optional[Callable[["SpatialBrownianModel", int],
                                              None]] = None) -> dict:
        """Run the spatial simulation.

        Each step: Brownian movement, infection, then state progression and
        isolation management.

        Args:
            frame_callback: optional function called as
                ``callback(model, step)`` for day 0 and after every step.

        Returns:
            dict of numpy arrays: "time", "S", "E", "I", "R", "Q" (isolated)
            and "new_infections" (per step; 0 at day 0).
        """
        steps = int(round(self.days / self.dt))
        history = {key: [] for key in
                   ("time", "S", "E", "I", "R", "Q", "new_infections")}

        def record(time_value: float, new: int) -> None:
            counts = self.count_states()
            history["time"].append(time_value)
            for state in VALID_STATES:
                history[state].append(counts[state])
            history["Q"].append(counts["Q"])
            history["new_infections"].append(new)

        self.time = 0.0
        record(0.0, 0)
        if frame_callback is not None:
            frame_callback(self, 0)

        for step in range(1, steps + 1):
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            new = self.transmission_step()
            for ind in self.individuals:
                ind.update_state(self.sigma_rate, self.gamma, self.v1,
                                 self.v2, self.isolation_duration, self.dt)
            self.time = step * self.dt
            record(self.time, new)
            if frame_callback is not None:
                frame_callback(self, step)

        return {key: np.asarray(values, dtype=float)
                for key, values in history.items()}
