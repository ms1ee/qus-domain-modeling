"""Spatial SEIR model with Brownian motion, distance-based transmission and isolation.

Individuals move on a square domain of side ``grid_size`` using independent
Brownian increments (standard deviation ``sigma`` per day) reflected at the
boundary.

Transmission: a susceptible and an infectious individual that are both
not isolated can interact if their Euclidean distance ``d`` does not exceed
``distance_threshold``. The infection probability is

    p(d) = beta * dt * (1 - d / distance_threshold)   for d <= distance_threshold
    p(d) = 0                                           otherwise

Grid buckets of side ``distance_threshold`` are used only to find candidate
neighbours quickly; they do not restrict which pairs can interact.

Isolation: exposed individuals are isolated with hazard ``v1`` and infectious
individuals with hazard ``v2``. Isolated individuals do not move, do not
transmit and do not receive infection. Isolation lasts ``isolation_duration``
days.
"""

import math
from dataclasses import dataclass

import numpy as np

from models.base import EpidemicModel, build_config, raise_on_invalid
from parameter_validator import ParameterValidator

VALID_STATES = ("S", "E", "I", "R")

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


def _hazard(rate, dt):
    """Probability of an event with constant hazard ``rate`` during ``dt``."""
    if rate <= 0:
        return 0.0
    return 1.0 - math.exp(-rate * dt)


def _reflect(position, size):
    """Reflect a coordinate back into the interval [0, size]."""
    if position < 0.0:
        position = -position
    if position > size:
        position = 2.0 * size - position
    return min(max(position, 0.0), size)


@dataclass
class IsolationStrategy:
    """Isolation policy: exposed/infectious isolation rates and isolation duration."""

    exposed_isolation_rate: float = 1.0 / 5.0
    infectious_isolation_rate: float = 1.0 / 3.0
    isolation_duration_days: int = 14

    def __post_init__(self):
        if self.exposed_isolation_rate < 0 or self.infectious_isolation_rate < 0:
            raise ValueError("isolation rates must be non-negative")
        if self.isolation_duration_days < 0:
            raise ValueError("isolation duration must be non-negative")


class Individual:
    """A single person with a 2-D position, health state and isolation status."""

    def __init__(self, x, y, state):
        """Create an individual. ``state`` must be one of S, E, I, R."""
        if state not in VALID_STATES:
            raise ValueError(f"invalid health state {state!r}; expected one of {VALID_STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """Apply one Brownian motion step (one day). Isolated people stay still."""
        if self.is_isolated:
            return
        self.x = _reflect(self.x + np.random.normal(0.0, sigma), grid_size)
        self.y = _reflect(self.y + np.random.normal(0.0, sigma), grid_size)

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """Advance health state and isolation status by one time step.

        Parameters
        ----------
        sigma_rate : float
            E -> I rate (per day).
        gamma : float
            I -> R recovery rate (per day).
        v1 : float
            Isolation hazard for exposed individuals (per day).
        v2 : float
            Isolation hazard for infectious individuals (per day).
        isolation_duration : float
            Days of isolation before release.
        dt : float
            Time step in days; ``isolation_time`` grows by ``dt`` while isolated.
        """
        if self.state == "E":
            if not self.is_isolated and np.random.random() < _hazard(v1, dt):
                self._isolate()
            if np.random.random() < _hazard(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if not self.is_isolated and np.random.random() < _hazard(v2, dt):
                self._isolate()
            if np.random.random() < _hazard(gamma, dt):
                self.state = "R"
                self._release()

        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release()

    def _isolate(self):
        """Start an isolation period."""
        self.is_isolated = True
        self.isolation_time = 0.0

    def _release(self):
        """End the isolation period."""
        self.is_isolated = False
        self.isolation_time = 0.0


class SpatialBrownianModel(EpidemicModel):
    """Agent-based spatial SEIR model with Brownian movement and isolation."""

    def __init__(self, config=None):
        """Create the model. Every configuration value is stored under the same
        attribute name; ``strategy`` holds the isolation policy and
        ``individuals`` the population.
        """
        cfg = build_config(DEFAULT_CONFIG, config)
        validator = ParameterValidator()
        validator.validate_spatial(cfg)
        raise_on_invalid(validator)

        super().__init__("Spatial SEIR (Brownian motion)", cfg["days"], cfg["dt"])
        for key, value in cfg.items():
            setattr(self, key, value)
        self.grid_size = float(self.grid_size)
        self.num_individuals = int(self.num_individuals)
        self.initial_infected = int(self.initial_infected)
        self.isolation_duration = int(self.isolation_duration)
        self.strategy = IsolationStrategy(
            exposed_isolation_rate=float(self.v1),
            infectious_isolation_rate=float(self.v2),
            isolation_duration_days=self.isolation_duration,
        )
        if self.seed is not None:
            np.random.seed(int(self.seed))
        self.individuals = self._create_population()
        self.history = None

    def _create_population(self):
        """Place individuals uniformly at random; the first ones are infected."""
        xs = np.random.uniform(0.0, self.grid_size, self.num_individuals)
        ys = np.random.uniform(0.0, self.grid_size, self.num_individuals)
        individuals = []
        for index in range(self.num_individuals):
            state = "I" if index < self.initial_infected else "S"
            individuals.append(Individual(xs[index], ys[index], state))
        return individuals

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals (grid units)."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_probability(self, distance):
        """Infection probability for a susceptible-infectious pair at ``distance``.

        The probability decreases linearly from ``beta * dt`` at distance 0 to
        zero at ``distance_threshold``, and is zero beyond the threshold.
        """
        threshold = float(self.distance_threshold)
        if distance > threshold:
            return 0.0
        return float(self.beta) * float(self.dt) * (1.0 - distance / threshold)

    def _bucket_of(self, individual):
        """Return the neighbour-search bucket of an individual.

        Buckets have side ``distance_threshold``, so every pair within the
        threshold lies in the same or an adjacent bucket.
        """
        size = float(self.distance_threshold)
        return (int(math.floor(individual.x / size)), int(math.floor(individual.y / size)))

    def transmission_step(self):
        """Apply one infection step; susceptibles become exposed ("E").

        Only non-isolated susceptibles and infectious individuals within the
        distance threshold can interact. Returns the number of new infections.
        """
        infectious_by_bucket = {}
        for individual in self.individuals:
            if individual.state == "I" and not individual.is_isolated:
                infectious_by_bucket.setdefault(self._bucket_of(individual), []).append(individual)

        newly_exposed = []
        for individual in self.individuals:
            if individual.state != "S" or individual.is_isolated:
                continue
            bucket_x, bucket_y = self._bucket_of(individual)
            infected = False
            for offset_x in (-1, 0, 1):
                for offset_y in (-1, 0, 1):
                    candidates = infectious_by_bucket.get(
                        (bucket_x + offset_x, bucket_y + offset_y), []
                    )
                    for source in candidates:
                        distance = self.calculate_distance(individual, source)
                        probability = self.transmission_probability(distance)
                        if probability <= 0:
                            continue
                        if np.random.random() < probability:
                            infected = True
                            break
                    if infected:
                        break
                if infected:
                    break
            if infected:
                newly_exposed.append(individual)
        for individual in newly_exposed:
            individual.state = "E"
        return len(newly_exposed)

    def _record(self, history, day):
        """Append the state counts of the current day to ``history``."""
        counts = {state: 0 for state in VALID_STATES}
        isolated = 0
        for individual in self.individuals:
            counts[individual.state] += 1
            if individual.is_isolated:
                isolated += 1
        history["time"].append(day)
        for state in VALID_STATES:
            history[state].append(counts[state])
        history["isolated"].append(isolated)

    def run_simulation(self, frame_callback=None, frame_interval=10):
        """Run the day-by-day simulation.

        Parameters
        ----------
        frame_callback : callable or None
            Called as ``frame_callback(day, individuals)`` on day 0 and every
            ``frame_interval`` days, for visualisation.
        frame_interval : int
            Days between frame callbacks.

        Returns
        -------
        dict
            Keys ``time``, ``S``, ``E``, ``I``, ``R``, ``isolated``: numpy arrays.
        """
        days = int(self.simulation_days)
        history = {"time": [], "S": [], "E": [], "I": [], "R": [], "isolated": []}
        self._record(history, 0)
        if frame_callback is not None:
            frame_callback(0, self.individuals)

        for day in range(1, days + 1):
            for individual in self.individuals:
                individual.move(self.sigma, self.grid_size)
            self.transmission_step()
            for individual in self.individuals:
                individual.update_state(
                    self.sigma_rate,
                    self.gamma,
                    self.strategy.exposed_isolation_rate,
                    self.strategy.infectious_isolation_rate,
                    self.strategy.isolation_duration_days,
                    self.dt,
                )
            self._record(history, day)
            if frame_callback is not None and frame_interval and day % frame_interval == 0:
                frame_callback(day, self.individuals)

        self.history = {key: np.asarray(values, dtype=float) for key, values in history.items()}
        return self.history
