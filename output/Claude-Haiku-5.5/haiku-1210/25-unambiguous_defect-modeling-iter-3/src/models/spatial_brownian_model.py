"""Spatial SEIR model on a 2-D grid where individuals perform Brownian motion.

Infection: each susceptible, non-isolated individual is exposed to every infectious,
non-isolated individual within `transmission_distance`; each such contact infects with
probability `beta`. Isolation: exposed and infectious individuals are isolated at rates
v1 and v2 for `isolation_duration` days; isolated individuals do not move and neither
infect nor get infected.
"""

import math

import numpy as np

from ._ode_utils import validate_time_settings

STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,                  # Brownian motion intensity (std. dev. per day)
    "beta": 0.04,                  # per-contact infection probability
    "sigma_rate": 0.1,             # E -> I rate
    "gamma": 0.1,                  # I -> R rate
    "v1": 1.0 / 5.0,               # exposed isolation rate
    "v2": 1.0 / 3.0,               # infectious isolation rate
    "isolation_duration": 14,      # days
    "days": 120,
    "dt": 1.0,
    "initial_infected": 10,
    "transmission_distance": 4.0,  # grid units
    "seed": None,
}


def _reflect(value, upper):
    """Reflect a coordinate back into [0, upper] at the grid boundary."""
    if value < 0.0:
        value = -value
    if value > upper:
        value = 2.0 * upper - value
    return min(max(value, 0.0), upper)


class Individual:
    """A person on the grid with an infection state and isolation status."""

    def __init__(self, x, y, state="S"):
        if state not in STATES:
            raise ValueError(f"state must be one of {STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """One Brownian motion step; isolated individuals stay in place."""
        if self.is_isolated:
            return
        self.x = _reflect(self.x + np.random.normal(0.0, sigma), grid_size)
        self.y = _reflect(self.y + np.random.normal(0.0, sigma), grid_size)

    def _isolate(self):
        self.is_isolated = True
        self.isolation_time = 0.0

    def _release(self):
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression and isolation (probabilities = rate*dt)."""
        if self.state == "E":
            if np.random.random() < min(1.0, sigma_rate * dt):
                self.state = "I"
            elif not self.is_isolated and np.random.random() < min(1.0, v1 * dt):
                self._isolate()
        elif self.state == "I":
            if np.random.random() < min(1.0, gamma * dt):
                self.state = "R"
                self._release()
            elif not self.is_isolated and np.random.random() < min(1.0, v2 * dt):
                self._isolate()
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release()


class SpatialBrownianModel:
    """Spatial SEIR simulation with Brownian movement and isolation strategies."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        for key, value in cfg.items():          # every config value under the same name
            setattr(self, key, value)
        self.name = "SpatialSEIR"
        self.grid_size = float(self.grid_size)
        self.num_individuals = int(self.num_individuals)
        self.initial_infected = int(self.initial_infected)
        self.sigma = float(self.sigma)
        self.beta = float(self.beta)
        self.sigma_rate = float(self.sigma_rate)
        self.gamma = float(self.gamma)
        self.v1 = float(self.v1)
        self.v2 = float(self.v2)
        self.isolation_duration = float(self.isolation_duration)
        self.days = int(self.days)
        self.dt = float(self.dt)
        self.transmission_distance = float(self.transmission_distance)
        self._validate()
        if self.seed is not None:
            np.random.seed(int(self.seed))
        self.individuals = self._create_population()

    def _validate(self):
        """Check parameter ranges before any individual is created."""
        if self.grid_size <= 0:
            raise ValueError("grid_size must be positive")
        if self.num_individuals < 1:
            raise ValueError("num_individuals must be at least 1")
        if not 0 <= self.initial_infected <= self.num_individuals:
            raise ValueError("initial_infected must lie between 0 and num_individuals")
        if self.sigma < 0:
            raise ValueError("Brownian intensity sigma must be non-negative")
        if not 0.0 <= self.beta <= 1.0:
            raise ValueError("beta is a per-contact probability and must lie in [0, 1]")
        if min(self.sigma_rate, self.gamma, self.v1, self.v2) < 0:
            raise ValueError("rates sigma_rate, gamma, v1 and v2 must be non-negative")
        if self.isolation_duration < 0:
            raise ValueError("isolation_duration must be non-negative")
        if self.transmission_distance <= 0:
            raise ValueError("transmission_distance must be positive")
        validate_time_settings(self.days, self.dt)

    def _create_population(self):
        """Place individuals uniformly at random; mark initial_infected as infectious."""
        n = self.num_individuals
        xs = np.random.uniform(0.0, self.grid_size, n)
        ys = np.random.uniform(0.0, self.grid_size, n)
        individuals = [Individual(xs[i], ys[i], "S") for i in range(n)]
        for idx in np.random.choice(n, size=self.initial_infected, replace=False):
            individuals[int(idx)].state = "I"
        return individuals

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals in grid units."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step: infected susceptibles become exposed. Returns new infections."""
        susceptible = [ind for ind in self.individuals
                       if ind.state == "S" and not ind.is_isolated]
        infectious = [ind for ind in self.individuals
                      if ind.state == "I" and not ind.is_isolated]
        if not susceptible or not infectious:
            return 0
        s_xy = np.array([(ind.x, ind.y) for ind in susceptible])
        i_xy = np.array([(ind.x, ind.y) for ind in infectious])
        diff = s_xy[:, None, :] - i_xy[None, :, :]
        dist = np.sqrt(np.sum(diff ** 2, axis=2))
        contact_prob = np.where(dist <= self.transmission_distance, self.beta, 0.0)
        p_infect = 1.0 - np.prod(1.0 - contact_prob, axis=1)
        infected_mask = np.random.random(len(susceptible)) < p_infect
        for ind, flag in zip(susceptible, infected_mask):
            if flag:
                ind.state = "E"
        return int(infected_mask.sum())

    def _record(self, history):
        """Append current state counts to the history dictionary."""
        counts = {state: 0 for state in STATES}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        for state in STATES:
            history[state].append(counts[state])
        history["isolated"].append(isolated)

    def run_simulation(self, frame_callback=None):
        """Run the simulation for `days` days.

        frame_callback(day, individuals), if given, is called at day 0 and after each day.
        Returns arrays S, E, I, R, isolated and time (days + 1 values each).
        """
        steps_per_day = max(1, int(round(1.0 / self.dt)))
        h = 1.0 / steps_per_day
        history = {key: [] for key in (*STATES, "isolated")}
        self._record(history)
        if frame_callback is not None:
            frame_callback(0, self.individuals)
        for day in range(1, self.days + 1):
            for _ in range(steps_per_day):
                self.transmission_step()
                for ind in self.individuals:
                    ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                     self.isolation_duration, h)
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            self._record(history)
            if frame_callback is not None:
                frame_callback(day, self.individuals)
        result = {key: np.asarray(history[key], dtype=float) for key in history}
        result["time"] = np.arange(self.days + 1, dtype=float)
        return result
