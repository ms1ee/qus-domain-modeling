"""Spatial SEIR-type model on a 2-D grid with Brownian motion of individuals.

Each individual performs a Brownian random walk on a grid_size x grid_size square
(reflecting boundaries). Susceptible individuals become exposed with a probability
determined by the proximity of non-isolated infectious (and optionally exposed)
individuals within ``transmission_distance`` grid units. Exposed individuals become
infectious at ``sigma_rate``; infectious individuals recover at ``gamma``. Exposed and
infectious individuals can be placed in isolation (rates v1 and v2) for
``isolation_duration`` days, during which they do not move and do not transmit.
"""

import logging
import math
import random
from typing import Dict, List, Optional, Tuple

import numpy as np

from config import SPATIAL_DEFAULTS
from validation import (
    check_days,
    check_integer,
    check_non_negative,
    check_positive,
    check_probability,
    check_time_step,
)

logger = logging.getLogger(__name__)

VALID_STATES = ("S", "E", "I", "R")
_RNG = random.Random()
_TRANSMISSION_CHUNK = 512


def set_random_seed(seed: Optional[int]) -> None:
    """Seed the module-level random generator used by all stochastic steps."""
    _RNG.seed(seed)


def _event_occurs(rate: float, dt: float) -> bool:
    """Bernoulli trial for a Poisson event of the given rate during time ``dt``."""
    if rate <= 0:
        return False
    return _RNG.random() < -math.expm1(-rate * dt)


def _reflect(value: float, upper: float) -> float:
    """Reflect a coordinate back into the interval [0, upper]."""
    period = 2.0 * upper
    v = math.fmod(value, period)
    if v < 0:
        v += period
    if v > upper:
        v = period - v
    return min(max(v, 0.0), upper)


class Individual:
    """A single individual with a position, a disease state and isolation status."""

    def __init__(self, x: float, y: float, state: str = "S"):
        if state not in VALID_STATES:
            raise ValueError(f"invalid state {state!r}; expected one of {VALID_STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma: float, grid_size: float) -> None:
        """One Brownian motion step (one day); isolated individuals stay in place."""
        if self.is_isolated:
            return
        self.x = _reflect(self.x + _RNG.gauss(0.0, sigma), grid_size)
        self.y = _reflect(self.y + _RNG.gauss(0.0, sigma), grid_size)

    def _release_isolation(self) -> None:
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(
        self,
        sigma_rate: float,
        gamma: float,
        v1: float,
        v2: float,
        isolation_duration: float,
        dt: float,
    ) -> None:
        """One time step of disease progression and isolation management.

        - E -> I with probability 1 - exp(-sigma_rate * dt)
        - I -> R with probability 1 - exp(-gamma * dt); recovered people leave isolation
        - Non-isolated E is isolated at rate v1, non-isolated I at rate v2
        - Isolated individuals accumulate ``isolation_time`` by dt and are released
          once it reaches ``isolation_duration``
        """
        if self.state == "E" and _event_occurs(sigma_rate, dt):
            self.state = "I"
        elif self.state == "I" and _event_occurs(gamma, dt):
            self.state = "R"
            self._release_isolation()
            return

        if not self.is_isolated:
            if self.state == "E":
                rate = v1
            elif self.state == "I":
                rate = v2
            else:
                rate = 0.0
            if _event_occurs(rate, dt):
                self.is_isolated = True
                self.isolation_time = 0.0
        else:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release_isolation()


class SpatialBrownianModel:
    """Agent-based spatial epidemic model with Brownian motion and isolation."""

    def __init__(self, config=None):
        params = dict(SPATIAL_DEFAULTS)
        if config is not None:
            params.update(config)
        for key, value in params.items():
            setattr(self, key, value)
        self._validate()
        if self.seed is not None:
            set_random_seed(int(self.seed))
        self.individuals: List[Individual] = self._initialise_individuals()
        self.snapshots: List[Dict] = []
        self.result: Optional[Dict[str, np.ndarray]] = None

    def _validate(self) -> None:
        """Validate every parameter and convert it to its canonical type."""
        self.grid_size = check_positive("grid_size", self.grid_size)
        self.num_individuals = check_integer("num_individuals", self.num_individuals, minimum=1)
        self.initial_infected = check_integer("initial_infected", self.initial_infected, minimum=0)
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.sigma = check_non_negative("sigma", self.sigma)
        self.beta = check_probability("beta", self.beta)
        self.sigma_rate = check_non_negative("sigma_rate", self.sigma_rate)
        self.gamma = check_non_negative("gamma", self.gamma)
        self.v1 = check_probability("v1", self.v1)
        self.v2 = check_probability("v2", self.v2)
        self.isolation_duration = check_non_negative("isolation_duration", self.isolation_duration)
        self.days = check_days(self.days)
        self.dt = check_time_step(self.dt)
        self.transmission_distance = check_positive("transmission_distance", self.transmission_distance)
        self.latent_infectiousness = check_probability("latent_infectiousness", self.latent_infectiousness)
        self.snapshot_interval = check_non_negative("snapshot_interval", self.snapshot_interval)

    def _initialise_individuals(self) -> List[Individual]:
        """Place individuals uniformly at random; the first ``initial_infected`` are infectious."""
        individuals = []
        for k in range(self.num_individuals):
            x = _RNG.uniform(0.0, self.grid_size)
            y = _RNG.uniform(0.0, self.grid_size)
            state = "I" if k < self.initial_infected else "S"
            individuals.append(Individual(x, y, state))
        return individuals

    @staticmethod
    def calculate_distance(ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals in grid units."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self) -> int:
        """One infection step.

        Each susceptible individual receives, from every non-isolated infectious individual
        (and optionally exposed individual, weighted by ``latent_infectiousness``) within
        ``transmission_distance``, a contact probability beta * (1 - d / d_max) * weight.
        The probability of infection is 1 - prod(1 - p_contact). Infections are computed
        from the state at the start of the step, so newly exposed individuals do not
        transmit in the same step. Returns the number of new exposures.
        """
        susceptible = [ind for ind in self.individuals if ind.state == "S"]
        if not susceptible:
            return 0
        sources, weights = [], []
        for ind in self.individuals:
            if ind.is_isolated:
                continue
            if ind.state == "I":
                sources.append(ind)
                weights.append(1.0)
            elif ind.state == "E" and self.latent_infectiousness > 0:
                sources.append(ind)
                weights.append(self.latent_infectiousness)
        if not sources:
            return 0

        src = np.array([[s.x, s.y] for s in sources], dtype=float)
        w = np.array(weights, dtype=float)
        sus = np.array([[s.x, s.y] for s in susceptible], dtype=float)
        d_max = self.transmission_distance

        log_survival = np.zeros(len(susceptible), dtype=float)
        for start in range(0, len(sus), _TRANSMISSION_CHUNK):
            block = sus[start:start + _TRANSMISSION_CHUNK]
            diff = block[:, None, :] - src[None, :, :]
            dist = np.sqrt(np.sum(diff * diff, axis=2))
            kernel = np.where(dist <= d_max, w[None, :] * (1.0 - dist / d_max), 0.0)
            p_contact = np.clip(self.beta * kernel, 0.0, 1.0 - 1e-12)
            log_survival[start:start + _TRANSMISSION_CHUNK] = np.sum(np.log1p(-p_contact), axis=1)

        p_infection = -np.expm1(log_survival)
        new_exposures = 0
        for ind, p in zip(susceptible, p_infection):
            if _RNG.random() < p:
                ind.state = "E"
                new_exposures += 1
        return new_exposures

    def state_counts(self) -> Tuple[Dict[str, int], int]:
        """Return (counts per state, number of isolated individuals)."""
        counts = {state: 0 for state in VALID_STATES}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        return counts, isolated

    def _snapshot(self, day: float) -> Dict:
        """Capture positions and states for animation frames."""
        return {
            "day": float(day),
            "x": np.array([ind.x for ind in self.individuals], dtype=float),
            "y": np.array([ind.y for ind in self.individuals], dtype=float),
            "states": np.array([ind.state for ind in self.individuals]),
            "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
        }

    def run_simulation(self) -> Dict[str, np.ndarray]:
        """Run the spatial simulation.

        Each time step: Brownian movement, infection step, then state update.
        Returns arrays "time", "S", "E", "I", "R" (counts per recorded step) and
        "isolated" (number of isolated individuals).
        """
        n_steps = int(round(self.days / self.dt))
        snap_every = int(round(self.snapshot_interval / self.dt)) if self.snapshot_interval > 0 else 0
        self.snapshots = []
        times: List[float] = []
        series: Dict[str, List[int]] = {state: [] for state in VALID_STATES}
        isolated_series: List[int] = []

        def record(step: int) -> None:
            counts, isolated = self.state_counts()
            times.append(step * self.dt)
            for state in VALID_STATES:
                series[state].append(counts[state])
            isolated_series.append(isolated)
            if snap_every and step % snap_every == 0:
                self.snapshots.append(self._snapshot(step * self.dt))

        record(0)
        for step in range(1, n_steps + 1):
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(
                    self.sigma_rate, self.gamma, self.v1, self.v2,
                    self.isolation_duration, self.dt,
                )
            record(step)

        self.result = {
            "time": np.array(times, dtype=float),
            "S": np.array(series["S"], dtype=float),
            "E": np.array(series["E"], dtype=float),
            "I": np.array(series["I"], dtype=float),
            "R": np.array(series["R"], dtype=float),
            "isolated": np.array(isolated_series, dtype=float),
        }
        return self.result
