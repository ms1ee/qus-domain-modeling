"""Spatial SEIR-type model in which individuals perform Brownian motion on a 2-D grid.

Infection happens between nearby individuals (distance within a threshold); isolated
individuals neither move nor take part in contacts.
"""

import math

import numpy as np

from models.common import merge_config, to_float, to_int, validate_time

_RNG = np.random.default_rng()
VALID_STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "distance_threshold": 4.0,
    "sigma_rate": 0.1,
    "gamma": 0.1,
    "v1": 1.0 / 5.0,
    "v2": 1.0 / 3.0,
    "isolation_duration": 14,
    "days": 160,
    "dt": 1.0,
    "initial_infected": 5,
    "isolation_enabled": True,
    "seed": None,
}


def set_random_seed(seed):
    """Reset the module random generator so that simulations are reproducible."""
    global _RNG
    _RNG = np.random.default_rng(seed)


def _reflect(coordinate, size):
    """Reflect a coordinate back into [0, size] at the boundaries."""
    value = abs(coordinate)
    if value > size:
        value = 2.0 * size - value
    return min(max(value, 0.0), size)


def _probability(rate, dt):
    """Probability of an event with the given per-day rate during a step of length dt."""
    return min(1.0, max(0.0, rate * dt))


class Grid:
    """Rectangular 2-D grid of size width x height."""

    def __init__(self, width, height):
        self.width = to_int("width", width, minimum=1)
        self.height = to_int("height", height, minimum=1)

    def contains(self, x, y):
        return 0.0 <= x <= self.width and 0.0 <= y <= self.height

    def random_position(self):
        return float(_RNG.uniform(0.0, self.width)), float(_RNG.uniform(0.0, self.height))


class Individual:
    """A person on the grid with a health state and isolation status."""

    def __init__(self, x, y, state):
        if state not in VALID_STATES:
            raise ValueError(f"invalid health state {state!r}; expected one of {VALID_STATES}")
        self.id = None
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0
        self.has_been_isolated = False  # each individual enters isolation at most once

    def move(self, sigma, grid_size):
        """One Brownian motion step; isolated individuals stay in place."""
        if self.is_isolated:
            return
        dx, dy = _RNG.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + dx, grid_size)
        self.y = _reflect(self.y + dy, grid_size)

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression and isolation.

        E -> I with probability sigma_rate*dt; I -> R with probability gamma*dt.
        Exposed individuals are isolated with probability v1*dt, infectious ones with v2*dt.
        Isolation lasts ``isolation_duration`` days; isolation_time grows by dt per call.
        """
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0

        if self.state == "E" and _RNG.random() < _probability(sigma_rate, dt):
            self.state = "I"
        elif self.state == "I" and _RNG.random() < _probability(gamma, dt):
            self.state = "R"

        if self.is_isolated or self.has_been_isolated or self.state not in ("E", "I"):
            return
        rate = v1 if self.state == "E" else v2
        if rate > 0 and _RNG.random() < _probability(rate, dt):
            self.is_isolated = True
            self.isolation_time = 0.0
            self.has_been_isolated = True


class SpatialBrownianModel:
    """Spatial stochastic SEIR-type model with Brownian movement and isolation."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.grid_size = to_int("grid_size", cfg["grid_size"], minimum=1)
        self.num_individuals = to_int("num_individuals", cfg["num_individuals"], minimum=1)
        self.sigma = to_float("sigma", cfg["sigma"], minimum=0.0)
        self.beta = to_float("beta", cfg["beta"], minimum=0.0, maximum=1.0)
        self.distance_threshold = to_float("distance_threshold", cfg["distance_threshold"],
                                           minimum=0.0)
        if self.distance_threshold == 0:
            raise ValueError("distance_threshold must be > 0")
        self.sigma_rate = to_float("sigma_rate", cfg["sigma_rate"], minimum=0.0)
        self.gamma = to_float("gamma", cfg["gamma"], minimum=0.0)
        self.v1 = to_float("v1", cfg["v1"], minimum=0.0)
        self.v2 = to_float("v2", cfg["v2"], minimum=0.0)
        self.isolation_duration = to_float("isolation_duration", cfg["isolation_duration"],
                                           minimum=0.0)
        self.days, self.dt = validate_time(cfg["days"], cfg["dt"])
        self.initial_infected = to_int("initial_infected", cfg["initial_infected"], minimum=0)
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.isolation_enabled = bool(cfg["isolation_enabled"])
        self.seed = cfg["seed"]
        self.grid = Grid(self.grid_size, self.grid_size)
        if self.seed is not None:
            set_random_seed(int(self.seed))
        self.individuals = self._create_population()

    def _create_population(self):
        """Place individuals uniformly at random; the first ones are initially infectious."""
        population = []
        for index in range(self.num_individuals):
            x, y = self.grid.random_position()
            state = "I" if index < self.initial_infected else "S"
            individual = Individual(x, y, state)
            individual.id = index
            population.append(individual)
        return population

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals on the grid."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step: susceptible, non-isolated individuals may become exposed.

        Per-contact probability is beta*(1 - d/threshold) for distance d below the threshold.
        Returns the number of new infections. Positions and other states are not changed.
        """
        susceptible = [ind for ind in self.individuals if ind.state == "S" and not ind.is_isolated]
        infectious = [ind for ind in self.individuals if ind.state == "I" and not ind.is_isolated]
        if not susceptible or not infectious or self.beta == 0:
            return 0
        sx = np.array([ind.x for ind in susceptible])
        sy = np.array([ind.y for ind in susceptible])
        ix = np.array([ind.x for ind in infectious])
        iy = np.array([ind.y for ind in infectious])
        distance = np.hypot(sx[:, None] - ix[None, :], sy[:, None] - iy[None, :])
        per_contact = self.beta * np.clip(1.0 - distance / self.distance_threshold, 0.0, None)
        p_infect = 1.0 - np.prod(1.0 - per_contact, axis=1)
        hits = _RNG.random(len(susceptible)) < p_infect
        new_cases = 0
        for individual, hit in zip(susceptible, hits):
            if hit:
                individual.state = "E"
                new_cases += 1
        return new_cases

    def step(self):
        """Advance the model by one time step: movement, transmission, then progression."""
        move_sigma = self.sigma * math.sqrt(self.dt)
        for individual in self.individuals:
            individual.move(move_sigma, self.grid_size)
        self.transmission_step()
        v1 = self.v1 if self.isolation_enabled else 0.0
        v2 = self.v2 if self.isolation_enabled else 0.0
        for individual in self.individuals:
            individual.update_state(self.sigma_rate, self.gamma, v1, v2,
                                    self.isolation_duration, self.dt)

    def _record(self, day, counts, snapshots):
        """Store compartment counts and a positional snapshot for the given day."""
        states = [ind.state for ind in self.individuals]
        counts["S"][day] = states.count("S")
        counts["E"][day] = states.count("E")
        counts["I"][day] = states.count("I")
        counts["R"][day] = states.count("R")
        counts["isolated"][day] = sum(1 for ind in self.individuals if ind.is_isolated)
        snapshots.append({
            "positions": np.array([[ind.x, ind.y] for ind in self.individuals], dtype=float),
            "states": np.array(states),
            "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
        })

    def run_simulation(self):
        """Run the model from a freshly created population.

        Returns arrays "time", "S", "E", "I", "R", "isolated" (one value per day from 0 to
        ``days``) and the list "snapshots" with per-day positions, states and isolation flags.
        """
        self.individuals = self._create_population()
        days = self.days
        counts = {key: np.zeros(days + 1) for key in ("S", "E", "I", "R", "isolated")}
        snapshots = []
        self._record(0, counts, snapshots)
        for day in range(1, days + 1):
            self.step()
            self._record(day, counts, snapshots)
        return {
            "time": np.arange(days + 1, dtype=float),
            "S": counts["S"], "E": counts["E"], "I": counts["I"],
            "R": counts["R"], "isolated": counts["isolated"],
            "snapshots": snapshots,
        }
