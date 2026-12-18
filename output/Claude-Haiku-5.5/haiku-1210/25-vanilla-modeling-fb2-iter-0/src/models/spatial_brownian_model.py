"""Spatial SEIR-type model with Brownian motion on a 2D grid.

Individuals perform Brownian motion on a grid_size x grid_size domain with
reflecting boundaries. Infection probability depends on the distance to
infectious individuals: a contact at distance d within the threshold carries
probability beta * (1 - d / threshold). Exposed individuals become infectious
at rate sigma_rate and recover at rate gamma. Exposed and infectious
individuals may be placed in isolation (rates v1 and v2); isolated individuals
do not move, neither infect nor get infected, and are released after
isolation_duration days.
"""

import math

import numpy as np

from .base import Model
from .validation import ParameterValidator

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
    "days": 100,
    "dt": 1.0,
    "initial_infected": 10,
    "distance_threshold": 4.0,
    "seed": 42,
}


def _happens(rate, dt):
    """Return True with the probability of an exponential event in time dt."""
    if rate <= 0.0:
        return False
    return np.random.random() < 1.0 - math.exp(-rate * dt)


def _reflect(coord, size):
    """Fold a coordinate back into [0, size] (reflecting boundaries)."""
    period = 2.0 * size
    folded = math.fmod(coord, period)
    if folded < 0.0:
        folded += period
    if folded > size:
        folded = period - folded
    return folded


class Individual:
    """A single agent on the grid."""

    def __init__(self, x, y, state="S"):
        if state not in STATES:
            raise ValueError(f"invalid health state {state!r}; expected one of {STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """Perform one Brownian motion step; isolated individuals stay put."""
        if self.is_isolated or sigma <= 0.0:
            return
        dx, dy = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + dx, grid_size)
        self.y = _reflect(self.y + dy, grid_size)

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression and isolation management."""
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0
        if self.state == "E" and _happens(sigma_rate, dt):
            self.state = "I"
        elif self.state == "I" and _happens(gamma, dt):
            self.state = "R"
        if not self.is_isolated:
            rate = 0.0
            if self.state == "E":
                rate = v1
            elif self.state == "I":
                rate = v2
            if _happens(rate, dt):
                self.is_isolated = True
                self.isolation_time = 0.0


class SpatialBrownianModel(Model):
    """Agent-based spatial epidemic model driven by Brownian motion."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
        validator = ParameterValidator(cfg, "SpatialBrownian")
        validator.positive("grid_size")
        validator.integer("grid_size")
        validator.positive("num_individuals")
        validator.integer("num_individuals")
        validator.time_parameters("days", "dt")
        validator.nonnegative(["sigma", "sigma_rate", "gamma", "v1", "v2", "initial_infected"])
        validator.positive("isolation_duration")
        validator.positive("distance_threshold")
        validator.rate_range(["beta"], upper=1.0)
        validator.nonnegative(["beta"])
        n_individuals = validator.value("num_individuals")
        n_infected = validator.value("initial_infected")
        if n_individuals is not None and n_infected is not None:
            if n_infected > n_individuals:
                validator.add("initial_infected", "abnormal_initial_condition",
                              f"initial_infected ({n_infected:g}) exceeds "
                              f"num_individuals ({n_individuals:g})")
            if n_infected != math.floor(n_infected):
                validator.add("initial_infected", "out_of_range",
                              "initial_infected must be a whole number")
        validator.raise_if_invalid()

        super().__init__("SpatialBrownian", cfg["days"], cfg["dt"])
        self.grid_size = int(cfg["grid_size"])
        self.num_individuals = int(cfg["num_individuals"])
        self.sigma = float(cfg["sigma"])
        self.beta = float(cfg["beta"])
        self.sigma_rate = float(cfg["sigma_rate"])
        self.gamma = float(cfg["gamma"])
        self.v1 = float(cfg["v1"])
        self.v2 = float(cfg["v2"])
        self.isolation_duration = float(cfg["isolation_duration"])
        self.initial_infected = int(cfg["initial_infected"])
        self.distance_threshold = float(cfg["distance_threshold"])
        self.seed = cfg.get("seed")
        self.days = self.simulation_days
        self.dt = self.time_step
        self.time = 0.0
        self.history = []

        if self.seed is not None:
            np.random.seed(int(self.seed))
        self.individuals = self._create_population()

    def _create_population(self):
        """Place individuals uniformly at random and seed the initial infections."""
        positions = np.random.uniform(0.0, self.grid_size, size=(self.num_individuals, 2))
        individuals = [Individual(x, y, "S") for x, y in positions]
        seeds = np.random.choice(self.num_individuals, size=self.initial_infected, replace=False)
        for index in seeds:
            individuals[index].state = "I"
        return individuals

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals in grid units."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step: susceptible individuals may become exposed.

        Returns:
            Number of individuals newly exposed in this step.
        """
        infectious = [ind for ind in self.individuals
                      if ind.state == "I" and not ind.is_isolated]
        susceptible = [ind for ind in self.individuals
                       if ind.state == "S" and not ind.is_isolated]
        if not infectious or not susceptible:
            return 0
        sus_xy = np.array([[ind.x, ind.y] for ind in susceptible])
        inf_xy = np.array([[ind.x, ind.y] for ind in infectious])
        dx = sus_xy[:, 0][:, None] - inf_xy[:, 0][None, :]
        dy = sus_xy[:, 1][:, None] - inf_xy[:, 1][None, :]
        distance = np.hypot(dx, dy)
        contact = np.clip(1.0 - distance / self.distance_threshold, 0.0, None) * self.beta
        escape = np.prod(1.0 - contact, axis=1)
        infection_probability = 1.0 - escape
        draws = np.random.random(len(susceptible)) < infection_probability
        newly_exposed = 0
        for individual, infected in zip(susceptible, draws):
            if infected:
                individual.state = "E"
                newly_exposed += 1
        return newly_exposed

    def move_agents(self):
        """Brownian motion for every individual over one time step."""
        step_sigma = self.sigma * math.sqrt(self.dt)
        for individual in self.individuals:
            individual.move(step_sigma, self.grid_size)

    def update_states(self):
        """Disease progression and isolation management for every individual."""
        for individual in self.individuals:
            individual.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                    self.isolation_duration, self.dt)

    def counts(self):
        """Return the number of individuals in each state and in isolation."""
        result = {state: 0 for state in STATES}
        result["isolated"] = 0
        for individual in self.individuals:
            result[individual.state] += 1
            if individual.is_isolated:
                result["isolated"] += 1
        return result

    def step(self):
        """Advance the model by one time step dt."""
        self.move_agents()
        self.transmission_step()
        self.update_states()
        self.time += self.dt

    def run_simulation(self, frame_callback=None):
        """Run the simulation for `days` days.

        Args:
            frame_callback: optional callable(day, model) invoked after each day
                (including day 0), e.g. to save animation frames.

        Returns:
            dict with arrays "time", "S", "E", "I", "R", "isolated" (one value per day).
        """
        self.history = []
        self.time = 0.0
        self._record(0, frame_callback)
        for day in range(1, self.simulation_days + 1):
            for _ in range(self.steps_per_day):
                self.step()
            self._record(day, frame_callback)
        return self._history_arrays()

    def _record(self, day, frame_callback):
        """Store the current counts and invoke the optional callback."""
        self.history.append(self.counts())
        if frame_callback is not None:
            frame_callback(day, self)

    def _history_arrays(self):
        """Convert the recorded history into numpy arrays."""
        result = {"time": np.arange(len(self.history), dtype=float)}
        for key in ("S", "E", "I", "R", "isolated"):
            result[key] = np.array([entry[key] for entry in self.history], dtype=float)
        return result
