"""Spatial SEIR-type model with Brownian motion, distance-based transmission and isolation.

Individuals move on a grid_size x grid_size square with independent Gaussian steps
(Brownian motion, standard deviation sigma per step) and reflecting boundaries.
Infection of a susceptible individual by an infectious one at distance d is possible
when d < transmission_distance, with probability beta * (1 - d / transmission_distance).
Isolated individuals neither move nor transmit/receive infection.
"""
import logging
import math

import numpy as np
from scipy.spatial.distance import cdist

from models.base_model import InfectiousDiseaseModel, merge_config
from validation import (
    check_non_negative,
    check_population,
    check_positive,
    check_range,
    check_time_parameters,
    is_real,
    raise_if_invalid,
)

logger = logging.getLogger(__name__)

STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,                 # Brownian motion intensity (std. dev. per step)
    "beta": 0.04,                 # transmission rate at zero distance
    "transmission_distance": 4.0, # grid units
    "sigma_rate": 0.2,            # E -> I rate per day (incubation 5 days)
    "gamma": 0.1,                 # I -> R rate per day
    "v1": 1.0 / 5.0,              # exposed isolation rate per day
    "v2": 1.0 / 3.0,              # infectious isolation rate per day
    "isolation_duration": 14,     # days
    "days": 100,
    "dt": 1.0,
    "initial_infected": 5,
    "frame_interval": 5,          # steps between saved animation snapshots
    "seed": None,
}


def _prob(rate, dt):
    """Probability of at least one event in a time step dt for a Poisson rate."""
    return 1.0 - math.exp(-rate * dt)


def _reflect(position, length):
    """Reflect a coordinate back into [0, length]."""
    while position < 0 or position > length:
        if position < 0:
            position = -position
        if position > length:
            position = 2.0 * length - position
    return position


class Grid:
    """Rectangular spatial grid."""

    def __init__(self, rows, columns):
        self.rows = int(rows)
        self.columns = int(columns)


class Individual:
    """A single individual with a position, health state and isolation status."""

    def __init__(self, x, y, state):
        if state not in STATES:
            raise ValueError(f"invalid health state {state!r}; expected one of {STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0
        self.has_completed_isolation = False

    def move(self, sigma, grid_size):
        """One Brownian motion step (one day). Isolated individuals do not move."""
        if self.is_isolated:
            return
        step_x, step_y = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + float(step_x), grid_size)
        self.y = _reflect(self.y + float(step_y), grid_size)

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression and isolation management.

        * E -> I with probability 1 - exp(-sigma_rate * dt)
        * I -> R with probability 1 - exp(-gamma * dt); recovery ends isolation
        * E (resp. I) individuals not yet isolated enter isolation with rate v1 (resp. v2)
        * isolation_time grows by dt per call while isolated; isolation ends after
          isolation_duration days. Each individual is isolated at most once.
        """
        if self.is_isolated:
            self.isolation_time += dt

        if self.state == "E" and np.random.rand() < _prob(sigma_rate, dt):
            self.state = "I"
        elif self.state == "I" and np.random.rand() < _prob(gamma, dt):
            self.state = "R"

        if not self.is_isolated and not self.has_completed_isolation:
            if self.state == "E":
                rate = v1
            elif self.state == "I":
                rate = v2
            else:
                rate = 0.0
            if rate > 0 and np.random.rand() < _prob(rate, dt):
                self.is_isolated = True
                self.isolation_time = 0.0

        if self.is_isolated and (self.state == "R" or self.isolation_time >= isolation_duration):
            self.is_isolated = False
            self.has_completed_isolation = True
            self.isolation_time = 0.0


def validate_spatial_config(cfg):
    """Return a list of validation error messages for the spatial model configuration."""
    errors = []
    check_positive("grid_size", cfg["grid_size"], errors)
    check_population(cfg["num_individuals"], errors)
    check_non_negative("sigma", cfg["sigma"], errors)
    check_range("beta", cfg["beta"], 0.0, 1.0, errors)
    check_non_negative("sigma_rate", cfg["sigma_rate"], errors)
    check_non_negative("gamma", cfg["gamma"], errors)
    check_range("v1", cfg["v1"], 0.0, 1.0, errors)
    check_range("v2", cfg["v2"], 0.0, 1.0, errors)
    check_non_negative("isolation_duration", cfg["isolation_duration"], errors)
    check_positive("transmission_distance", cfg["transmission_distance"], errors)
    if is_real(cfg["num_individuals"]):
        check_range("initial_infected", cfg["initial_infected"], 0,
                    cfg["num_individuals"], errors)
    else:
        check_non_negative("initial_infected", cfg["initial_infected"], errors)
    check_time_parameters(cfg["days"], cfg["dt"], errors)
    return errors


class SpatialBrownianModel(InfectiousDiseaseModel):
    """Agent-based spatial epidemic model on a 2D grid with Brownian motion."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        raise_if_invalid(validate_spatial_config(cfg), "spatial Brownian model")
        super().__init__("SpatialBrownian", int(cfg["num_individuals"]), int(cfg["days"]))
        for key, value in cfg.items():
            setattr(self, key, value)
        self.days = int(cfg["days"])
        self.simulation_days = self.days
        self.num_individuals = int(cfg["num_individuals"])
        self.initial_infected = int(cfg["initial_infected"])
        self.frame_interval = max(1, int(cfg["frame_interval"]))
        self.grid = Grid(cfg["grid_size"], cfg["grid_size"])
        self.config = cfg
        if cfg["seed"] is not None:
            np.random.seed(int(cfg["seed"]))
        self.individuals = self._create_individuals()

    def _create_individuals(self):
        """Place individuals uniformly at random; the first initial_infected are infectious."""
        n = self.num_individuals
        xs = np.random.uniform(0.0, self.grid_size, n)
        ys = np.random.uniform(0.0, self.grid_size, n)
        individuals = []
        for k in range(n):
            state = "I" if k < self.initial_infected else "S"
            individuals.append(Individual(xs[k], ys[k], state))
        return individuals

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals in grid units."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step: infectious non-isolated individuals may infect nearby
        susceptible non-isolated individuals. Infected susceptibles become "E".
        Positions and other states are not changed here.
        """
        infectious = [i for i in self.individuals if i.state == "I" and not i.is_isolated]
        susceptible = [i for i in self.individuals if i.state == "S" and not i.is_isolated]
        if not infectious or not susceptible or self.beta == 0:
            return
        inf_xy = np.array([[i.x, i.y] for i in infectious])
        sus_xy = np.array([[i.x, i.y] for i in susceptible])
        distances = cdist(sus_xy, inf_xy)
        weights = np.clip(1.0 - distances / self.transmission_distance, 0.0, None)
        escape = np.prod(1.0 - self.beta * weights, axis=1)
        p_infection = 1.0 - escape
        hits = np.random.rand(len(susceptible)) < p_infection
        for individual, hit in zip(susceptible, hits):
            if hit:
                individual.state = "E"

    def move_all(self):
        """Apply one Brownian step to every individual."""
        for individual in self.individuals:
            individual.move(self.sigma, self.grid_size)

    def update_all(self):
        """Apply one progression/isolation step to every individual."""
        for individual in self.individuals:
            individual.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                    self.isolation_duration, self.dt)

    def count_states(self):
        """Return counts of each health state and of isolated individuals."""
        counts = {state: 0 for state in STATES}
        isolated = 0
        for individual in self.individuals:
            counts[individual.state] += 1
            if individual.is_isolated:
                isolated += 1
        counts["isolated"] = isolated
        return counts

    def _snapshot(self, step):
        """Capture positions and states for animation frames."""
        return {
            "step": step,
            "time": step * self.dt,
            "x": np.array([i.x for i in self.individuals]),
            "y": np.array([i.y for i in self.individuals]),
            "state": np.array([i.state for i in self.individuals]),
            "isolated": np.array([i.is_isolated for i in self.individuals], dtype=bool),
        }

    def run_simulation(self, record_snapshots=False):
        """Run the agent-based simulation.

        Returns a dictionary with arrays "time", "S", "E", "I", "R", "isolated" (one value per
        step, including step 0) and "snapshots" (list of frame dictionaries when requested).
        """
        n_steps = int(round(self.days / self.dt))
        series = {key: [] for key in ("time", "S", "E", "I", "R", "isolated")}
        snapshots = []

        def record(step):
            counts = self.count_states()
            series["time"].append(step * self.dt)
            for key in ("S", "E", "I", "R", "isolated"):
                series[key].append(counts[key])
            if record_snapshots and step % self.frame_interval == 0:
                snapshots.append(self._snapshot(step))

        record(0)
        for step in range(1, n_steps + 1):
            self.move_all()
            self.transmission_step()
            self.update_all()
            record(step)
        result = {key: np.asarray(values, dtype=float) for key, values in series.items()}
        result["snapshots"] = snapshots
        logger.debug("spatial simulation finished after %d steps", n_steps)
        return result
