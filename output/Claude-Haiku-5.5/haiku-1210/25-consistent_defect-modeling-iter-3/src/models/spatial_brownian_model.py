"""Spatial SEIR model on a 2D grid with Brownian motion of individuals.

Individuals move by independent Gaussian steps (Brownian motion) inside a
square grid of side ``grid_size``. Infection can only spread between
susceptible and infectious individuals that are close together: a contact
exists when their distance is at most ``distance_threshold`` grid units, and
the infection probability of a contact is ``beta * (1 - d / threshold)``.
Isolated individuals neither move nor take part in transmission.

Isolation: exposed individuals are isolated with rate v1 and infectious
individuals with rate v2 (per time step). An isolated individual is released
after ``isolation_duration`` days, or when it recovers. Setting v1 = v2 = 0
disables isolation.
"""

import math
import random

import numpy as np

from .validation import ParameterValidator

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
    "distance_threshold": 4.0,
    "seed": 42,
}

VALID_STATES = ("S", "E", "I", "R")


def _probability(rate, dt):
    """Probability of an event with the given per-time rate in one step."""
    return min(1.0, max(0.0, rate * dt))


def _reflect(position, upper):
    """Reflect a coordinate back into [0, upper] at the boundaries."""
    if position < 0.0:
        position = -position
    if position > upper:
        position = 2.0 * upper - position
    return min(max(position, 0.0), upper)


class Individual:
    """A single agent with a 2D position, an epidemiological state and isolation status."""

    def __init__(self, x, y, state):
        if state not in VALID_STATES:
            raise ValueError(f"Invalid state {state!r}; expected one of {VALID_STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """One Brownian motion step: each coordinate changes by N(0, sigma^2).

        Isolated individuals do not move.
        """
        if self.is_isolated:
            return
        upper = float(grid_size)
        self.x = _reflect(self.x + random.gauss(0.0, sigma), upper)
        self.y = _reflect(self.y + random.gauss(0.0, sigma), upper)

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of state progression and isolation management.

        ``sigma_rate`` is the E -> I rate, ``gamma`` the I -> R rate, ``v1``
        and ``v2`` the isolation rates of exposed and infectious individuals.
        While isolated, ``isolation_time`` grows by ``dt`` per call.
        """
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release()
        if self.state == "E":
            if random.random() < _probability(sigma_rate, dt):
                self.state = "I"
            elif not self.is_isolated and random.random() < _probability(v1, dt):
                self._isolate()
        elif self.state == "I":
            if random.random() < _probability(gamma, dt):
                self.state = "R"
                self._release()
            elif not self.is_isolated and random.random() < _probability(v2, dt):
                self._isolate()

    def _isolate(self):
        self.is_isolated = True
        self.isolation_time = 0.0

    def _release(self):
        self.is_isolated = False
        self.isolation_time = 0.0


class SpatialBrownianModel:
    """Spatial SEIR simulation with Brownian motion and isolation strategies."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.grid_size = cfg["grid_size"]
        self.num_individuals = cfg["num_individuals"]
        self.sigma = cfg["sigma"]
        self.beta = cfg["beta"]
        self.sigma_rate = cfg["sigma_rate"]
        self.gamma = cfg["gamma"]
        self.v1 = cfg["v1"]
        self.v2 = cfg["v2"]
        self.isolation_duration = cfg["isolation_duration"]
        self.days = cfg["days"]
        self.dt = cfg["dt"]
        self.initial_infected = cfg["initial_infected"]
        self.distance_threshold = cfg["distance_threshold"]
        self.seed = cfg["seed"]
        self._validate()
        if self.seed is not None:
            random.seed(self.seed)
            np.random.seed(self.seed)
        self.individuals = self._populate()

    def _validate(self):
        """Validate configuration values; raises ValueError on problems."""
        v = ParameterValidator()
        self.grid_size = v.positive_integer("grid_size", self.grid_size)
        self.num_individuals = v.positive_integer("num_individuals", self.num_individuals)
        self.sigma = v.non_negative("sigma", self.sigma)
        self.beta = v.rate_in_range("beta", self.beta, 1.0)
        self.sigma_rate = v.non_negative("sigma_rate", self.sigma_rate)
        self.gamma = v.non_negative("gamma", self.gamma)
        self.v1 = v.non_negative("v1", self.v1)
        self.v2 = v.non_negative("v2", self.v2)
        self.isolation_duration = v.non_negative("isolation_duration", self.isolation_duration)
        self.days, self.dt, self.steps_per_day = v.time_parameters(self.days, self.dt)
        self.initial_infected = v.non_negative_integer("initial_infected", self.initial_infected)
        if self.initial_infected > self.num_individuals:
            raise ValueError(
                f"Invalid parameter 'initial_infected': {self.initial_infected} exceeds "
                f"num_individuals={self.num_individuals}"
            )
        self.distance_threshold = v.positive("distance_threshold", self.distance_threshold)

    def _populate(self):
        """Create individuals uniformly placed on the grid; the first ones are infectious."""
        side = float(self.grid_size)
        people = []
        for index in range(self.num_individuals):
            x = random.uniform(0.0, side)
            y = random.uniform(0.0, side)
            state = "I" if index < self.initial_infected else "S"
            people.append(Individual(x, y, state))
        return people

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals in grid units."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step using ``self.beta``.

        Every susceptible, non-isolated individual is exposed to each infectious,
        non-isolated individual within the distance threshold. Infected
        susceptibles become "E". Returns the number of new exposures.
        No movement or other state changes happen here.
        """
        infectious = [p for p in self.individuals if p.state == "I" and not p.is_isolated]
        susceptible = [p for p in self.individuals if p.state == "S" and not p.is_isolated]
        if not infectious or not susceptible:
            return 0
        inf_xy = np.array([[p.x, p.y] for p in infectious], dtype=float)
        sus_xy = np.array([[p.x, p.y] for p in susceptible], dtype=float)
        dist = np.hypot(
            sus_xy[:, None, 0] - inf_xy[None, :, 0],
            sus_xy[:, None, 1] - inf_xy[None, :, 1],
        )
        prob = self.beta * np.clip(1.0 - dist / self.distance_threshold, 0.0, None)
        infection_prob = 1.0 - np.prod(1.0 - prob, axis=1)
        draws = np.random.random(len(susceptible)) < infection_prob
        new_exposures = 0
        for person, infected in zip(susceptible, draws):
            if infected:
                person.state = "E"
                new_exposures += 1
        return new_exposures

    def _counts(self):
        """Return counts of S, E, I, R and isolated individuals."""
        counts = {state: 0 for state in VALID_STATES}
        isolated = 0
        for person in self.individuals:
            counts[person.state] += 1
            if person.is_isolated:
                isolated += 1
        return counts, isolated

    def run_simulation(self, frame_callback=None):
        """Run the simulation for ``days`` days.

        Each time step performs transmission, Brownian movement and state
        updates. Results are recorded once per day. ``frame_callback(day,
        individuals)`` is invoked after each recorded day (day >= 1) if given.

        Returns a dict with numpy arrays "time", "S", "E", "I", "R", "isolated".
        """
        self._validate()
        size = self.days + 1
        hist = {key: np.zeros(size) for key in ("S", "E", "I", "R", "isolated")}

        def record(day):
            counts, isolated = self._counts()
            for state in VALID_STATES:
                hist[state][day] = counts[state]
            hist["isolated"][day] = isolated

        record(0)
        total_steps = self.days * self.steps_per_day
        for step in range(1, total_steps + 1):
            self.transmission_step()
            for person in self.individuals:
                person.move(self.sigma, self.grid_size)
                person.update_state(
                    self.sigma_rate, self.gamma, self.v1, self.v2,
                    self.isolation_duration, self.dt,
                )
            if step % self.steps_per_day == 0:
                day = step // self.steps_per_day
                record(day)
                if frame_callback is not None:
                    frame_callback(day, self.individuals)
        hist["time"] = np.arange(size)
        return hist
