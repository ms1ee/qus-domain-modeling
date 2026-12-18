"""Individual-based SEIR model on a 2-D grid with Brownian motion and isolation."""

import math

import numpy as np
from scipy.spatial.distance import cdist

from models.numerics import (
    require_non_negative,
    require_positive_finite,
    require_positive_int,
    steps_per_day,
)

VALID_STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "transmission_distance": 4.0,
    "sigma_rate": 0.2,
    "gamma": 0.1,
    "v1": 1.0 / 5.0,
    "v2": 1.0 / 3.0,
    "isolation_duration": 14,
    "days": 60,
    "dt": 1.0,
    "initial_infected": 10,
    "isolation_enabled": True,
    "seed": None,
}

_RNG = np.random.default_rng()


def set_random_seed(seed):
    """Reseed the random generator shared by all individuals."""
    global _RNG
    _RNG = np.random.default_rng(seed)


def _reflect(coordinate, upper):
    """Reflect a coordinate back into [0, upper] at the grid boundary."""
    if coordinate < 0.0:
        coordinate = -coordinate
    if coordinate > upper:
        coordinate = 2.0 * upper - coordinate
    return min(max(coordinate, 0.0), upper)


def _event_probability(rate, dt):
    """Probability of at least one event of a Poisson process of given rate in dt."""
    if rate <= 0.0:
        return 0.0
    return -math.expm1(-rate * dt)


class Individual:
    """A person located on the grid with a disease state and isolation status."""

    def __init__(self, x, y, state):
        if state not in VALID_STATES:
            raise ValueError(f"state must be one of {VALID_STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """Perform one Brownian motion step; isolated individuals stay put."""
        if self.is_isolated or sigma <= 0.0:
            return
        dx, dy = _RNG.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + dx, grid_size)
        self.y = _reflect(self.y + dy, grid_size)

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of isolation management and disease progression.

        sigma_rate: E -> I rate; gamma: I -> R rate; v1 / v2: isolation rates for
        exposed / infectious individuals; isolation_duration: days of isolation.
        isolation_time grows by dt per call while the individual is isolated.
        """
        if self.state == "R":
            self._end_isolation()
            return

        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._end_isolation()
        elif self.state == "E" and _RNG.random() < _event_probability(v1, dt):
            self._begin_isolation()
        elif self.state == "I" and _RNG.random() < _event_probability(v2, dt):
            self._begin_isolation()

        if self.state == "E":
            if _RNG.random() < _event_probability(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if _RNG.random() < _event_probability(gamma, dt):
                self.state = "R"
                self._end_isolation()

    def _begin_isolation(self):
        self.is_isolated = True
        self.isolation_time = 0.0

    def _end_isolation(self):
        self.is_isolated = False
        self.isolation_time = 0.0


class SpatialBrownianModel:
    """Spatial SEIR model where individuals perform Brownian motion on a grid.

    Transmission probability between a susceptible and an infectious individual
    at distance d is beta * dt * max(0, 1 - d / transmission_distance); the
    probabilities from all infectious neighbours are combined independently.
    Isolated infectious individuals do not transmit.
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
        self.grid_size = require_positive_finite("grid_size", cfg["grid_size"])
        self.num_individuals = require_positive_int("num_individuals", cfg["num_individuals"])
        self.sigma = require_non_negative("sigma", cfg["sigma"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.transmission_distance = require_positive_finite(
            "transmission_distance", cfg["transmission_distance"]
        )
        self.sigma_rate = require_non_negative("sigma_rate", cfg["sigma_rate"])
        self.gamma = require_non_negative("gamma", cfg["gamma"])
        self.v1 = require_non_negative("v1", cfg["v1"])
        self.v2 = require_non_negative("v2", cfg["v2"])
        self.isolation_duration = require_positive_finite(
            "isolation_duration", cfg["isolation_duration"]
        )
        self.days = require_positive_int("days", cfg["days"])
        # dt is stored as the effective time step (1 / number of steps per day).
        self.dt = 1.0 / steps_per_day(cfg["dt"])
        self.initial_infected = int(require_non_negative("initial_infected", cfg["initial_infected"]))
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.isolation_enabled = bool(cfg["isolation_enabled"])
        self.seed = cfg["seed"]
        if self.seed is not None:
            set_random_seed(int(self.seed))
        self.individuals = self._create_population()

    def _create_population(self):
        """Place individuals uniformly at random; the first ones are infected."""
        positions = _RNG.uniform(0.0, self.grid_size, size=(self.num_individuals, 2))
        individuals = []
        for index, (x, y) in enumerate(positions):
            state = "I" if index < self.initial_infected else "S"
            individuals.append(Individual(x, y, state))
        return individuals

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals in grid units."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step: infected susceptibles become exposed ('E').

        Returns the number of new exposures. No movement or other state
        changes happen in this method.
        """
        susceptible = [ind for ind in self.individuals if ind.state == "S"]
        sources = [ind for ind in self.individuals
                   if ind.state == "I" and not ind.is_isolated]
        if not susceptible or not sources or self.beta <= 0.0:
            return 0
        s_xy = np.array([[ind.x, ind.y] for ind in susceptible])
        i_xy = np.array([[ind.x, ind.y] for ind in sources])
        distances = cdist(s_xy, i_xy)
        kernel = np.clip(1.0 - distances / self.transmission_distance, 0.0, None)
        p_pair = np.clip(self.beta * self.dt * kernel, 0.0, 1.0 - 1e-12)
        log_escape = np.log1p(-p_pair).sum(axis=1)
        p_infect = -np.expm1(log_escape)
        hits = _RNG.random(len(susceptible)) < p_infect
        for individual, hit in zip(susceptible, hits):
            if hit:
                individual.state = "E"
        return int(hits.sum())

    def _snapshot(self):
        """Return state counts and the number of isolated individuals."""
        counts = {state: 0 for state in VALID_STATES}
        isolated = 0
        for individual in self.individuals:
            counts[individual.state] += 1
            isolated += int(individual.is_isolated)
        return counts, isolated

    def run_simulation(self, frame_callback=None, frame_interval=5):
        """Run the spatial simulation for ``days`` days.

        frame_callback(day, individuals) is called on day 0, every
        ``frame_interval`` days and on the last day, which is used to draw
        animation frames.

        Returns a dict with arrays "day", "S", "E", "I", "R", "isolated" and
        "new_infections" (one value per day), plus "peak_infected" (float),
        "peak_day" (int) and "attack_rate" (float, share ever infected).
        """
        steps = steps_per_day(self.dt) if self.dt < 1.0 else 1
        if self.dt < 1.0:
            steps = int(round(1.0 / self.dt))
        v1, v2 = (self.v1, self.v2) if self.isolation_enabled else (0.0, 0.0)
        brownian_sigma = self.sigma * math.sqrt(self.dt)

        days, s_hist, e_hist, i_hist, r_hist, iso_hist, new_hist = ([] for _ in range(7))

        def record(day, new_inf):
            counts, isolated = self._snapshot()
            days.append(day)
            s_hist.append(counts["S"])
            e_hist.append(counts["E"])
            i_hist.append(counts["I"])
            r_hist.append(counts["R"])
            iso_hist.append(isolated)
            new_hist.append(new_inf)

        record(0, 0)
        if frame_callback is not None:
            frame_callback(0, self.individuals)

        for day in range(1, self.days + 1):
            new_infections = 0
            for _ in range(steps):
                for individual in self.individuals:
                    individual.move(brownian_sigma, self.grid_size)
                new_infections += self.transmission_step()
                for individual in self.individuals:
                    individual.update_state(
                        self.sigma_rate, self.gamma, v1, v2,
                        self.isolation_duration, self.dt,
                    )
            record(day, new_infections)
            if frame_callback is not None and (
                day % max(1, int(frame_interval)) == 0 or day == self.days
            ):
                frame_callback(day, self.individuals)

        infected = np.array(i_hist, dtype=float)
        exposed_or_removed = np.array(e_hist, dtype=float) + infected + np.array(r_hist, dtype=float)
        return {
            "day": np.array(days, dtype=float),
            "S": np.array(s_hist, dtype=float),
            "E": np.array(e_hist, dtype=float),
            "I": infected,
            "R": np.array(r_hist, dtype=float),
            "isolated": np.array(iso_hist, dtype=float),
            "new_infections": np.array(new_hist, dtype=float),
            "peak_infected": float(infected.max()),
            "peak_day": int(np.argmax(infected)),
            "attack_rate": float(exposed_or_removed[-1] / self.num_individuals),
        }
