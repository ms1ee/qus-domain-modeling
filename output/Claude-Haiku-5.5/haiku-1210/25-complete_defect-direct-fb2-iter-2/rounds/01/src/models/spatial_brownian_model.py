"""Spatial SEIR-type agent model with Brownian motion and isolation strategies."""

from __future__ import annotations

import math
from collections import Counter

import numpy as np

from config import DEFAULT_SPATIAL_CONFIG, merge_config
from validation import (
    check_days,
    check_non_negative,
    check_positive,
    check_positive_int,
    check_probability,
)

STATES = ("S", "E", "I", "R")
_CHUNK = 500


def _rate_to_probability(rate: float, dt: float) -> float:
    """Convert a per-day rate over a step of length dt into an event probability."""
    return 1.0 - math.exp(-max(float(rate), 0.0) * float(dt))


def _reflect(position: float, length: float) -> float:
    """Reflect a coordinate back into [0, length] (reflecting boundaries)."""
    period = 2.0 * length
    position = math.fmod(position, period)
    if position < 0.0:
        position += period
    if position > length:
        position = period - position
    return position


class Individual:
    """A single agent located on the 2-D grid."""

    def __init__(self, x: float, y: float, state: str):
        if state not in STATES:
            raise ValueError(f"state must be one of {STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0
        self.isolation_done = False  # an individual completes at most one isolation episode

    def move(self, sigma: float, grid_size: float) -> None:
        """One Brownian motion step with per-coordinate standard deviation ``sigma``.

        Isolated individuals do not move. Positions reflect at the grid boundary.
        """
        if self.is_isolated:
            return
        step_x, step_y = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + float(step_x), grid_size)
        self.y = _reflect(self.y + float(step_y), grid_size)

    def _start_isolation(self) -> None:
        self.is_isolated = True
        self.isolation_time = 0.0

    def _end_isolation(self) -> None:
        if self.is_isolated:
            self.isolation_done = True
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
        """One time step of disease progression and isolation.

        Parameters
        ----------
        sigma_rate : float
            Rate of E -> I progression per day.
        gamma : float
            Recovery rate of I -> R per day.
        v1 : float
            Isolation rate for exposed individuals per day.
        v2 : float
            Isolation rate for infectious individuals per day.
        isolation_duration : float
            Days an individual stays isolated before release.
        dt : float
            Length of the time step in days.
        """
        if self.state == "R":
            self._end_isolation()
            return

        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._end_isolation()

        if self.state == "E":
            if np.random.random() < _rate_to_probability(sigma_rate, dt):
                self.state = "I"
            elif (
                not self.is_isolated
                and not self.isolation_done
                and np.random.random() < _rate_to_probability(v1, dt)
            ):
                self._start_isolation()
        elif self.state == "I":
            if np.random.random() < _rate_to_probability(gamma, dt):
                self.state = "R"
                self._end_isolation()
            elif (
                not self.is_isolated
                and not self.isolation_done
                and np.random.random() < _rate_to_probability(v2, dt)
            ):
                self._start_isolation()


class SpatialBrownianModel:
    """Agent-based SEIR model on a 2-D grid with Brownian movement.

    A susceptible individual becomes exposed with probability
        p = 1 - prod_j (1 - beta * k(d_ij))
    over non-isolated infectious individuals j, where the spatial kernel is the
    Gaussian k(d) = exp(-d^2 / (2 * sigma^2)) and sigma is the Brownian motion
    intensity. If sigma is 0, only co-located individuals (d = 0) transmit.
    """

    def __init__(self, config: dict | None = None):
        self.config = merge_config(DEFAULT_SPATIAL_CONFIG, config)
        for key, value in self.config.items():
            setattr(self, key, value)
        self._validate()
        if self.seed is not None:
            np.random.seed(int(self.seed))
        self.individuals = self._initialise_population()
        self.history = []
        self.time_series = None

    def _validate(self) -> None:
        """Check parameter validity; raises ValueError on problems."""
        self.grid_size = check_positive("grid_size", self.grid_size)
        self.num_individuals = check_positive_int("num_individuals", self.num_individuals)
        initial = check_non_negative("initial_infected", self.initial_infected)
        if int(initial) != initial:
            raise ValueError("initial_infected must be an integer")
        self.initial_infected = int(initial)
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.sigma = check_non_negative("sigma", self.sigma)
        self.beta = check_probability("beta", self.beta)
        self.sigma_rate = check_non_negative("sigma_rate", self.sigma_rate)
        self.gamma = check_non_negative("gamma", self.gamma)
        self.v1 = check_non_negative("v1", self.v1)
        self.v2 = check_non_negative("v2", self.v2)
        self.isolation_duration = check_non_negative("isolation_duration", self.isolation_duration)
        self.days = check_days(self.days)
        self.dt = check_positive("dt", self.dt)
        self.frame_interval = check_positive_int("frame_interval", self.frame_interval)
        self.isolation_enabled = bool(self.isolation_enabled)

    def _initialise_population(self) -> list:
        """Place individuals uniformly at random; the first infected are chosen at random."""
        n = self.num_individuals
        xs = np.random.uniform(0.0, self.grid_size, size=n)
        ys = np.random.uniform(0.0, self.grid_size, size=n)
        infected = set(
            int(i)
            for i in np.random.choice(n, size=self.initial_infected, replace=False)
        )
        return [
            Individual(xs[i], ys[i], "I" if i in infected else "S") for i in range(n)
        ]

    def _effective_isolation_rates(self) -> tuple[float, float]:
        """Return (v1, v2) after applying the isolation switch."""
        if not self.isolation_enabled:
            return 0.0, 0.0
        return float(self.v1), float(self.v2)

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals on the grid."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def _kernel(self, squared_distance):
        """Spatial transmission kernel based on the Brownian intensity sigma."""
        sigma = float(self.sigma)
        d2 = np.asarray(squared_distance, dtype=float)
        if sigma <= 0.0:
            return np.where(d2 == 0.0, 1.0, 0.0)
        return np.exp(-d2 / (2.0 * sigma * sigma))

    def _infection_probabilities(self, sus_xy: np.ndarray, inf_xy: np.ndarray) -> np.ndarray:
        """Probability of infection for each susceptible position given infectious positions."""
        if sus_xy.size == 0 or inf_xy.size == 0 or self.beta == 0.0:
            return np.zeros(sus_xy.shape[0], dtype=float)
        probabilities = np.empty(sus_xy.shape[0], dtype=float)
        for start in range(0, sus_xy.shape[0], _CHUNK):
            block = sus_xy[start:start + _CHUNK]
            diff = block[:, None, :] - inf_xy[None, :, :]
            d2 = np.sum(diff * diff, axis=2)
            contact = self.beta * self._kernel(d2)
            probabilities[start:start + len(block)] = 1.0 - np.prod(1.0 - contact, axis=1)
        return probabilities

    def calculate_transmission_probability(self, individual: Individual) -> float:
        """Infection probability of one individual from the current infectious population."""
        infectious = [
            ind for ind in self.individuals if ind.state == "I" and not ind.is_isolated
        ]
        if not infectious:
            return 0.0
        sus_xy = np.array([[individual.x, individual.y]], dtype=float)
        inf_xy = np.array([[ind.x, ind.y] for ind in infectious], dtype=float)
        return float(self._infection_probabilities(sus_xy, inf_xy)[0])

    def transmission_step(self) -> int:
        """Infect susceptibles according to spatial proximity to infectious individuals.

        Only non-isolated infectious individuals transmit. Newly infected individuals
        become "E". No movement or other state changes occur here.

        Returns
        -------
        int
            Number of new infections in this step.
        """
        susceptible = [ind for ind in self.individuals if ind.state == "S"]
        infectious = [
            ind for ind in self.individuals if ind.state == "I" and not ind.is_isolated
        ]
        if not susceptible or not infectious or self.beta == 0.0:
            return 0

        sus_xy = np.array([[ind.x, ind.y] for ind in susceptible], dtype=float)
        inf_xy = np.array([[ind.x, ind.y] for ind in infectious], dtype=float)
        probabilities = self._infection_probabilities(sus_xy, inf_xy)
        draws = np.random.random(len(susceptible))
        new_infected = [susceptible[int(k)] for k in np.nonzero(draws < probabilities)[0]]

        for individual in new_infected:
            individual.state = "E"
        return len(new_infected)

    def step(self) -> None:
        """Advance the population by one time step: move, infect, then update states."""
        v1, v2 = self._effective_isolation_rates()
        for individual in self.individuals:
            individual.move(self.sigma, self.grid_size)
        self.transmission_step()
        for individual in self.individuals:
            individual.update_state(
                self.sigma_rate, self.gamma, v1, v2, self.isolation_duration, self.dt
            )

    def _counts(self) -> Counter:
        return Counter(individual.state for individual in self.individuals)

    def _snapshot(self, step: int) -> dict:
        """Record positions, states and isolation flags for animation frames."""
        return {
            "time": step * self.dt,
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "state": np.array([ind.state for ind in self.individuals]),
            "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
        }

    def run_simulation(self, record_history: bool = False) -> dict:
        """Run the simulation for ``days`` (in steps of ``dt``).

        Returns
        -------
        dict
            Arrays "time", "S", "E", "I", "R" and "isolated" (number of isolated
            individuals), one value per time step including the initial state.
        """
        self._validate()
        steps = int(round(self.days / self.dt))
        if steps < 1:
            raise ValueError("days / dt must give at least one time step")

        series = {key: np.zeros(steps + 1, dtype=float) for key in
                  ("time", "S", "E", "I", "R", "isolated")}
        self.history = []

        def record(index: int) -> None:
            counts = self._counts()
            series["time"][index] = index * self.dt
            for state in STATES:
                series[state][index] = counts.get(state, 0)
            series["isolated"][index] = sum(ind.is_isolated for ind in self.individuals)
            if record_history:
                self.history.append(self._snapshot(index))

        record(0)
        for index in range(1, steps + 1):
            self.step()
            record(index)
        self.time_series = series
        return series
