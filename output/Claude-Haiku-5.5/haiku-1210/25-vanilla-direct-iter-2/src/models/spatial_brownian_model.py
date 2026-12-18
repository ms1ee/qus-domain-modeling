"""Spatial epidemic model with Brownian motion on a 2-D grid.

Individuals perform independent Brownian motion (one step per day) on a
grid_size x grid_size domain with reflecting boundaries. A susceptible
individual is infected by an infectious individual with probability
beta * max(0, 1 - d / transmission_distance) per source, combined over all
sources. Infected individuals progress E -> I -> R. Exposed and infectious
individuals may be placed in isolation with daily probabilities v1 (exposed)
and v2 (infectious); isolated individuals stay for isolation_duration days,
do not move and do not take part in transmission.
"""

import logging
import math

import numpy as np

from models.validation import check_time_parameters, require_nonnegative, require_number, require_rate

logger = logging.getLogger(__name__)

STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,                 # Brownian motion intensity (std. dev. per day)
    "beta": 0.04,                 # transmission rate at zero distance
    "transmission_distance": 4.0,  # grid units
    "sigma_rate": 0.1,            # E -> I rate
    "gamma": 0.1,                 # I -> R rate
    "v1": 1.0 / 5.0,              # exposed isolation rate per day
    "v2": 1.0 / 3.0,              # infectious isolation rate per day
    "isolation_duration": 14,     # days
    "days": 100,
    "dt": 1.0,
    "initial_infected": 10,
    "latent_infectious": False,   # whether E individuals can transmit
    "frame_interval": 5,          # days between animation snapshots
}


def _reflect(value, limit):
    """Reflect a coordinate back into [0, limit]."""
    value = abs(value)
    if value > limit:
        value = 2.0 * limit - value
    return min(max(value, 0.0), limit)


def _positive_number(name, value):
    number = require_number(name, value)
    if number <= 0:
        raise ValueError(f"invalid parameter value: {name} must be positive, got {number}")
    return number


def _positive_int(name, value):
    number = require_number(name, value)
    if number <= 0 or not number.is_integer():
        raise ValueError(f"invalid parameter value: {name} must be a positive integer, got {value}")
    return int(number)


class Individual:
    """A single agent with a 2-D position, an epidemiological state and isolation status."""

    def __init__(self, x, y, state):
        if state not in STATES:
            raise ValueError(f"invalid state {state!r}; expected one of {STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """Perform one Brownian motion step; isolated individuals stay put."""
        if self.is_isolated:
            return
        if sigma < 0:
            raise ValueError(f"Brownian motion intensity sigma must be non-negative, got {sigma}")
        self.x = _reflect(self.x + np.random.normal(0.0, sigma), grid_size)
        self.y = _reflect(self.y + np.random.normal(0.0, sigma), grid_size)

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of isolation bookkeeping and disease progression.

        1. An isolated individual's isolation_time grows by dt; isolation ends
           once isolation_duration days have elapsed.
        2. E -> I with probability 1 - exp(-sigma_rate*dt); I -> R with
           probability 1 - exp(-gamma*dt).
        3. E and I individuals not in isolation enter isolation with
           probability 1 - exp(-v1*dt) (E) or 1 - exp(-v2*dt) (I).
        """
        if self.state == "R":
            self.is_isolated = False
            self.isolation_time = 0.0
            return

        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0

        if self.state == "E":
            if np.random.random() < 1.0 - math.exp(-sigma_rate * dt):
                self.state = "I"
        elif self.state == "I":
            if np.random.random() < 1.0 - math.exp(-gamma * dt):
                self.state = "R"
                self.is_isolated = False
                self.isolation_time = 0.0
                return

        if not self.is_isolated and self.state in ("E", "I"):
            rate = v1 if self.state == "E" else v2
            if rate > 0 and np.random.random() < 1.0 - math.exp(-rate * dt):
                self.is_isolated = True
                self.isolation_time = 0.0


class SpatialBrownianModel:
    """Agent-based SEIR-type model with Brownian motion and isolation."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.config = cfg
        # Expose every config value under the same attribute name.
        for key, value in cfg.items():
            setattr(self, key, value)

        self.grid_size = _positive_number("grid_size", cfg["grid_size"])
        self.num_individuals = _positive_int("num_individuals", cfg["num_individuals"])
        self.sigma = require_nonnegative("Brownian motion intensity sigma", cfg["sigma"])
        self.beta = require_rate("transmission rate beta", cfg["beta"], 1.0)
        if self.beta >= 1.0:
            raise ValueError(f"out-of-range parameter: beta must be < 1, got {self.beta}")
        self.transmission_distance = _positive_number("transmission_distance", cfg["transmission_distance"])
        self.sigma_rate = require_nonnegative("E->I rate sigma_rate", cfg["sigma_rate"])
        self.gamma = require_nonnegative("recovery rate gamma", cfg["gamma"])
        self.v1 = require_rate("exposed isolation rate v1", cfg["v1"], 1.0)
        self.v2 = require_rate("infectious isolation rate v2", cfg["v2"], 1.0)
        self.isolation_duration = require_nonnegative("isolation duration", cfg["isolation_duration"])
        self.days, self.dt = check_time_parameters(cfg["days"], cfg["dt"])
        self.initial_infected = _positive_int("initial_infected", cfg["initial_infected"]) \
            if require_number("initial_infected", cfg["initial_infected"]) > 0 else 0
        if self.initial_infected > self.num_individuals:
            raise ValueError("abnormal initial condition: initial_infected exceeds num_individuals")
        self.latent_infectious = bool(cfg["latent_infectious"])
        self.frame_interval = _positive_int("frame_interval", cfg["frame_interval"])

        self.individuals = self._initialize_population()
        self.history = None
        self.snapshots = []

    # ------------------------------------------------------------------ setup
    def _initialize_population(self):
        """Place individuals uniformly at random; the first ones are infected."""
        positions = np.random.uniform(0.0, self.grid_size, size=(self.num_individuals, 2))
        individuals = []
        for index in range(self.num_individuals):
            state = "I" if index < self.initial_infected else "S"
            individuals.append(Individual(positions[index, 0], positions[index, 1], state))
        return individuals

    # ---------------------------------------------------------- core methods
    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step using self.beta; returns the number of new infections.

        Susceptible, non-isolated individuals become "E" with probability
        1 - prod_i (1 - p_i), where p_i = beta * max(0, 1 - d_i / D) for each
        infectious non-isolated source i at distance d_i and D is the
        transmission distance. No movement or other state changes occur.
        """
        susceptible = [ind for ind in self.individuals if ind.state == "S" and not ind.is_isolated]
        infectious = [
            ind for ind in self.individuals
            if not ind.is_isolated and (ind.state == "I" or (ind.state == "E" and self.latent_infectious))
        ]
        if not susceptible or not infectious or self.beta == 0:
            return 0

        sources = np.array([[ind.x, ind.y] for ind in infectious], dtype=float)
        newly_infected = []
        chunk = 512  # bounds the size of the distance matrix
        for start in range(0, len(susceptible), chunk):
            block = susceptible[start:start + chunk]
            points = np.array([[ind.x, ind.y] for ind in block], dtype=float)
            diff = points[:, None, :] - sources[None, :, :]
            distance = np.sqrt(np.sum(diff ** 2, axis=2))
            p = self.beta * np.clip(1.0 - distance / self.transmission_distance, 0.0, 1.0)
            log_escape = np.sum(np.log1p(-p), axis=1)
            infect_prob = 1.0 - np.exp(log_escape)
            draws = np.random.random(len(block)) < infect_prob
            newly_infected.extend(ind for ind, flag in zip(block, draws) if flag)

        for ind in newly_infected:
            ind.state = "E"
        return len(newly_infected)

    # ------------------------------------------------------------ simulation
    def _state_counts(self):
        counts = {state: 0 for state in STATES}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            isolated += int(ind.is_isolated)
        return counts, isolated

    def _record(self, records, day, new_infections):
        counts, isolated = self._state_counts()
        records["time"].append(day)
        for state in STATES:
            records[state].append(counts[state])
        records["isolated"].append(isolated)
        records["new_infections"].append(new_infections)

    def _take_snapshot(self, day):
        if day % self.frame_interval != 0:
            return
        self.snapshots.append({
            "day": day,
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "state": np.array([ind.state for ind in self.individuals]),
            "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
        })

    def run_simulation(self):
        """Simulate ``days`` days.

        Each day: Brownian movement, infection step, then state/isolation update.

        Returns
        -------
        dict
            Arrays "time", "S", "E", "I", "R", "isolated", "new_infections".
        """
        self.individuals = self._initialize_population()
        self.snapshots = []
        records = {key: [] for key in ("time", "S", "E", "I", "R", "isolated", "new_infections")}
        self._record(records, 0, 0)
        self._take_snapshot(0)
        for day in range(1, self.days + 1):
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            new_infections = self.transmission_step()
            for ind in self.individuals:
                ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                 self.isolation_duration, self.dt)
            self._record(records, day, new_infections)
            self._take_snapshot(day)
        self.history = {key: np.asarray(values) for key, values in records.items()}
        return self.history


ISOLATION_STRATEGIES = {
    "no_isolation": {"v1": 0.0, "v2": 0.0},
    "exposed_isolation_only": {"v1": 1.0 / 5.0, "v2": 0.0},
    "infectious_isolation_only": {"v1": 0.0, "v2": 1.0 / 3.0},
    "combined_isolation": {"v1": 1.0 / 5.0, "v2": 1.0 / 3.0},
}


def compare_isolation_strategies(base_config=None, seed=42):
    """Run the spatial model under several isolation strategies.

    Returns
    -------
    dict
        Strategy name -> summary metrics (peak infected, peak day, total
        infected, final recovered, mean number isolated).
    """
    summary = {}
    for name, params in ISOLATION_STRATEGIES.items():
        cfg = dict(base_config or {})
        cfg.update(params)
        np.random.seed(seed)
        model = SpatialBrownianModel(cfg)
        history = model.run_simulation()
        peak_index = int(np.argmax(history["I"]))
        summary[name] = {
            "v1": params["v1"],
            "v2": params["v2"],
            "peak_infected": float(history["I"][peak_index]),
            "peak_day": int(history["time"][peak_index]),
            "total_infected": float(model.num_individuals - history["S"][-1]),
            "final_recovered": float(history["R"][-1]),
            "mean_isolated": float(np.mean(history["isolated"])),
        }
        logger.info("isolation strategy %s: peak=%.1f total=%.1f",
                    name, summary[name]["peak_infected"], summary[name]["total_infected"])
    return summary
