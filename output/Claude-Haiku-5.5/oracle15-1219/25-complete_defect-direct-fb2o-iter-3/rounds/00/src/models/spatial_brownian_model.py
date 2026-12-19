"""Spatial SEIR-type agent model on a 2D grid with Brownian motion and isolation."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Mapping, Optional

import numpy as np

from models.common import check_integer, check_number, check_time_settings, merge_config

VALID_STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG: Dict[str, Any] = {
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
}


def _reflect(position: float, size: float) -> float:
    """Reflect a coordinate back into [0, size] at the grid boundary."""
    span = 2.0 * size
    folded = position % span
    if folded > size:
        folded = span - folded
    return folded


def _event_occurs(rate: float, dt: float) -> bool:
    """Return True with probability 1 - exp(-rate*dt) (a Poisson event in dt)."""
    if rate <= 0.0:
        return False
    probability = 1.0 - math.exp(-rate * dt)
    return bool(np.random.random() < probability)


class Individual:
    """A single agent with a 2D position, an epidemiological state and isolation status."""

    def __init__(self, x: float, y: float, state: str = "S") -> None:
        """Create an individual.

        Raises:
            ValueError: if ``state`` is not one of S, E, I, R.
        """
        if state not in VALID_STATES:
            raise ValueError(f"state must be one of {VALID_STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma: float, grid_size: float) -> None:
        """Perform one Brownian motion step; isolated individuals stay still.

        Args:
            sigma: standard deviation of the Gaussian step in each coordinate.
            grid_size: side length of the square domain [0, grid_size]^2.

        Raises:
            ValueError: if sigma is negative or grid_size is not positive.
        """
        if sigma < 0:
            raise ValueError("sigma must be non-negative")
        if grid_size <= 0:
            raise ValueError("grid_size must be positive")
        if self.is_isolated:
            return
        dx, dy = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + float(dx), grid_size)
        self.y = _reflect(self.y + float(dy), grid_size)

    def update_state(self, sigma_rate: float, gamma: float, v1: float, v2: float,
                     isolation_duration: float, dt: float) -> None:
        """Advance the individual by one time step of length dt (days).

        Order of events: isolation timer, progression (E->I, I->R), then new
        isolation entries (exposed at rate v1, infectious at rate v2).
        Recovered individuals leave isolation.

        Args:
            sigma_rate: E -> I rate per day.
            gamma: I -> R rate per day.
            v1: exposed isolation rate per day.
            v2: infectious isolation rate per day.
            isolation_duration: length of an isolation episode in days.
            dt: time step in days.
        """
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release()

        if self.state == "E" and _event_occurs(sigma_rate, dt):
            self.state = "I"
        elif self.state == "I" and _event_occurs(gamma, dt):
            self.state = "R"
            self._release()

        if not self.is_isolated:
            if self.state == "E" and _event_occurs(v1, dt):
                self._isolate()
            elif self.state == "I" and _event_occurs(v2, dt):
                self._isolate()

    def _isolate(self) -> None:
        """Start an isolation episode."""
        self.is_isolated = True
        self.isolation_time = 0.0

    def _release(self) -> None:
        """End the current isolation episode."""
        self.is_isolated = False
        self.isolation_time = 0.0


class SpatialBrownianModel:
    """Agent-based SEIR model on a square grid with Brownian movement.

    Infection pressure on a susceptible individual is
    beta * sum_j exp(-d_ij^2 / (2 sigma^2)) over non-isolated infectious j.
    Isolated individuals neither transmit nor become infected.
    """

    def __init__(self, config: Optional[Mapping[str, Any]] = None) -> None:
        """Create the population and validate all parameters.

        Raises:
            ValueError: on invalid parameters.
        """
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.grid_size = check_number("grid_size", cfg["grid_size"], minimum=0, strict=True)
        self.num_individuals = check_integer("num_individuals", cfg["num_individuals"], 1)
        self.sigma = check_number("sigma", cfg["sigma"], minimum=0)
        self.beta = check_number("beta", cfg["beta"], minimum=0)
        self.sigma_rate = check_number("sigma_rate", cfg["sigma_rate"], minimum=0)
        self.gamma = check_number("gamma", cfg["gamma"], minimum=0)
        self.v1 = check_number("v1", cfg["v1"], minimum=0)
        self.v2 = check_number("v2", cfg["v2"], minimum=0)
        self.isolation_duration = check_number("isolation_duration", cfg["isolation_duration"], minimum=0)
        self.days, self.dt = check_time_settings(cfg["days"], cfg["dt"])
        self.initial_infected = check_integer("initial_infected", cfg["initial_infected"], 0)
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self._steps_per_day()

        for key, value in cfg.items():
            if not hasattr(self, key):
                setattr(self, key, value)

        self.individuals: List[Individual] = self._create_population()
        self.snapshots: List[Dict[str, Any]] = []
        self.time_series: Optional[Dict[str, np.ndarray]] = None

    def _steps_per_day(self) -> int:
        """Number of integration sub-steps per simulated day.

        Raises:
            ValueError: if 1/dt is not a positive integer.
        """
        steps = 1.0 / self.dt
        n_steps = int(round(steps))
        if n_steps < 1 or abs(steps - n_steps) > 1e-9:
            raise ValueError("dt must divide one day (1/dt must be a positive integer)")
        return n_steps

    def _create_population(self) -> List[Individual]:
        """Place individuals uniformly at random and seed initial infections."""
        xs = np.random.uniform(0.0, self.grid_size, self.num_individuals)
        ys = np.random.uniform(0.0, self.grid_size, self.num_individuals)
        people = [Individual(xs[k], ys[k], "S") for k in range(self.num_individuals)]
        if self.initial_infected > 0:
            chosen = np.random.choice(self.num_individuals, self.initial_infected, replace=False)
            for idx in chosen:
                people[int(idx)].state = "I"
        return people

    def calculate_distance(self, ind1: Individual, ind2: Individual) -> float:
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self) -> int:
        """Infect susceptible individuals using distance-dependent probabilities.

        Only non-isolated susceptibles can be infected by non-isolated
        infectious individuals. Newly infected individuals become "E".

        Returns:
            Number of new infections in this step.
        """
        if self.beta == 0:
            return 0
        susceptible = [p for p in self.individuals if p.state == "S" and not p.is_isolated]
        infectious = [p for p in self.individuals if p.state == "I" and not p.is_isolated]
        if not susceptible or not infectious:
            return 0
        s_pos = np.array([[p.x, p.y] for p in susceptible])
        i_pos = np.array([[p.x, p.y] for p in infectious])
        dist2 = np.sum((s_pos[:, None, :] - i_pos[None, :, :]) ** 2, axis=2)
        width = self.sigma if self.sigma > 0 else 1.0
        kernel = np.exp(-dist2 / (2.0 * width ** 2))
        rate = self.beta * kernel.sum(axis=1)
        probability = 1.0 - np.exp(-rate * self.dt)
        infected_mask = np.random.random(len(susceptible)) < probability
        for person, flag in zip(susceptible, infected_mask):
            if flag:
                person.state = "E"
        return int(infected_mask.sum())

    def _record(self, day: int, series: Dict[str, List[int]],
                frame_interval: Optional[int]) -> None:
        """Store state counts for ``day`` and optionally a snapshot for animation."""
        counts = {state: 0 for state in VALID_STATES}
        isolated = 0
        for person in self.individuals:
            counts[person.state] += 1
            if person.is_isolated:
                isolated += 1
        for state in VALID_STATES:
            series[state].append(counts[state])
        series["isolated"].append(isolated)
        if frame_interval and day % frame_interval == 0:
            self.snapshots.append({
                "day": day,
                "x": np.array([p.x for p in self.individuals]),
                "y": np.array([p.y for p in self.individuals]),
                "state": np.array([p.state for p in self.individuals]),
                "isolated": np.array([p.is_isolated for p in self.individuals], dtype=bool),
            })

    def run_simulation(self, frame_interval: Optional[int] = None) -> Dict[str, np.ndarray]:
        """Run the stochastic simulation from day 0 to ``days``.

        Args:
            frame_interval: if given, store a snapshot every this many days in
                ``self.snapshots`` (used for animation frames).

        Returns:
            Dict with arrays "time", "S", "E", "I", "R" and "isolated" (number
            of isolated individuals), one value per day.

        Raises:
            ValueError: if frame_interval is not a positive integer.
        """
        if frame_interval is not None and frame_interval < 1:
            raise ValueError("frame_interval must be a positive integer")
        steps_per_day = self._steps_per_day()
        self.individuals = self._create_population()
        self.snapshots = []
        series: Dict[str, List[int]] = {k: [] for k in (*VALID_STATES, "isolated")}
        self._record(0, series, frame_interval)
        step_sigma = self.sigma * math.sqrt(self.dt)
        for day in range(1, self.days + 1):
            for _ in range(steps_per_day):
                for person in self.individuals:
                    person.move(step_sigma, self.grid_size)
                self.transmission_step()
                for person in self.individuals:
                    person.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                        self.isolation_duration, self.dt)
            self._record(day, series, frame_interval)
        result = {
            "time": np.arange(self.days + 1, dtype=float),
            **{k: np.array(v, dtype=float) for k, v in series.items()},
        }
        self.time_series = result
        return result
