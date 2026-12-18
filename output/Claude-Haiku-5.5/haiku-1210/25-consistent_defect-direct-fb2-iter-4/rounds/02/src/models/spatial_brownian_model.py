"""Spatial SEIR-type model in which individuals perform Brownian motion on a 2-D grid.

Interpretation notes:
  * Transmission happens only between a susceptible and an infectious individual that
    occupy the same grid cell (unit cells of the 50x50 grid) and whose Euclidean
    distance does not exceed the transmission distance threshold (4 grid units).
  * The per-contact infection probability is beta*dt.
  * Isolated individuals neither infect nor become infected, and they do not move.
  * Brownian motion uses a Gaussian step with standard deviation sigma per day, with
    reflecting boundaries.
"""

import logging
import math

import numpy as np

from models._common import (check_rates, check_time_parameters, is_real_number,
                            merge_config, raise_on_errors)

logger = logging.getLogger(__name__)

STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "sigma_rate": 0.1,
    "gamma": 0.1,
    "v1": 1.0 / 5.0,
    "v2": 1.0 / 3.0,
    "isolation_duration": 14,
    "days": 100,
    "dt": 1.0,
    "initial_infected": 10,
    "distance_threshold": 4.0,
}


def _reflect(coord, upper):
    """Reflect a coordinate back into [0, upper] at the domain boundaries."""
    if coord < 0.0:
        coord = -coord
    if coord > upper:
        coord = 2.0 * upper - coord
    return min(max(coord, 0.0), upper)


def _event_happens(rate, dt):
    """Bernoulli trial for an event with exponential waiting time of the given rate."""
    if rate <= 0.0:
        return False
    probability = 1.0 - math.exp(-rate * dt)
    return np.random.random() < probability


class Individual:
    """A single agent with a position, a disease state and an isolation status."""

    def __init__(self, x, y, state):
        if state not in STATES:
            raise ValueError("invalid state %r; expected one of %s" % (state, STATES))
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """One Brownian motion step. Isolated individuals stay in place."""
        if self.is_isolated:
            return
        self.x = _reflect(self.x + np.random.normal(0.0, sigma), float(grid_size))
        self.y = _reflect(self.y + np.random.normal(0.0, sigma), float(grid_size))

    def _start_isolation(self):
        self.is_isolated = True
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of isolation management and disease progression.

        * Isolated individuals accumulate ``isolation_time`` by dt per call and are released
          when it reaches ``isolation_duration``.
        * Exposed individuals are isolated at rate v1, infectious ones at rate v2.
        * Progression: E -> I at rate sigma_rate, I -> R at rate gamma. Recovered
          individuals leave isolation.
        """
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0
        elif self.state == "E" and _event_happens(v1, dt):
            self._start_isolation()
        elif self.state == "I" and _event_happens(v2, dt):
            self._start_isolation()

        if self.state == "E" and _event_happens(sigma_rate, dt):
            self.state = "I"
        elif self.state == "I" and _event_happens(gamma, dt):
            self.state = "R"
            self.is_isolated = False
            self.isolation_time = 0.0


def validate_spatial_config(cfg):
    """Raise ValueError describing every invalid spatial-model parameter."""
    errors = []
    check_rates({key: cfg.get(key) for key in (
        "grid_size", "sigma", "beta", "sigma_rate", "gamma", "v1", "v2",
        "isolation_duration", "distance_threshold")}, errors)
    check_time_parameters(cfg.get("days"), cfg.get("dt"), errors)

    if is_real_number(cfg.get("grid_size")) and cfg["grid_size"] <= 0:
        errors.append("out-of-range: grid_size must be positive")
    if is_real_number(cfg.get("distance_threshold")) and cfg["distance_threshold"] <= 0:
        errors.append("out-of-range: distance_threshold must be positive")

    n = cfg.get("num_individuals")
    n_valid = is_real_number(n) and float(n) >= 1 and float(n).is_integer()
    if not n_valid:
        errors.append("abnormal population: num_individuals must be a positive integer, got %r"
                      % (n,))

    k0 = cfg.get("initial_infected")
    k0_valid = (is_real_number(k0) and float(k0).is_integer() and k0 >= 0
                and (not n_valid or k0 <= n))
    if not k0_valid:
        errors.append("abnormal initial conditions: initial_infected must be an integer in "
                      "[0, num_individuals], got %r" % (k0,))
    raise_on_errors("spatial Brownian", errors)


class SpatialBrownianModel:
    """Agent-based spatial epidemic model with Brownian movement and isolation."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        validate_spatial_config(cfg)
        for key, value in cfg.items():
            setattr(self, key, value)
        self.num_individuals = int(self.num_individuals)
        self.initial_infected = int(self.initial_infected)
        self.individuals = self._create_individuals()

    def _create_individuals(self):
        positions = np.random.uniform(0.0, float(self.grid_size),
                                      size=(self.num_individuals, 2))
        individuals = []
        for index, (x, y) in enumerate(positions):
            state = "I" if index < self.initial_infected else "S"
            individuals.append(Individual(x, y, state))
        return individuals

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals (grid units)."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def _grid_cell(self, ind):
        """Unit grid cell (50x50 grid) containing the individual."""
        return (int(math.floor(ind.x)), int(math.floor(ind.y)))

    def transmission_step(self):
        """One infection step: infected susceptibles become 'E'. No movement or other changes.

        Each susceptible individual is exposed to every non-isolated infectious individual
        in the same grid cell that lies within the distance threshold. Each such contact
        transmits independently with probability beta*dt.
        """
        threshold = float(self.distance_threshold)
        susceptible = [ind for ind in self.individuals
                       if ind.state == "S" and not ind.is_isolated]
        infectious = [ind for ind in self.individuals
                      if ind.state == "I" and not ind.is_isolated]
        if not susceptible or not infectious:
            return

        cells = {}
        for ind in infectious:
            cells.setdefault(self._grid_cell(ind), []).append(ind)

        contact_probability = min(float(self.beta) * float(self.dt), 1.0)
        new_infections = []
        for ind in susceptible:
            contacts = cells.get(self._grid_cell(ind))
            if not contacts:
                continue
            log_escape = 0.0
            for other in contacts:
                if self.calculate_distance(ind, other) > threshold:
                    continue
                if contact_probability >= 1.0:
                    new_infections.append(ind)
                    break
                log_escape += math.log1p(-contact_probability)
            else:
                if log_escape != 0.0 and np.random.random() < 1.0 - math.exp(log_escape):
                    new_infections.append(ind)

        for ind in new_infections:
            ind.state = "E"

    def state_counts(self):
        """Return counts of S, E, I, R individuals and the number currently isolated."""
        counts = {state: 0 for state in STATES}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        counts["isolated"] = isolated
        return counts

    def snapshot(self, day):
        """Return the positions, states and isolation flags of all individuals."""
        return {
            "day": day,
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "state": np.array([ind.state for ind in self.individuals]),
            "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
        }

    def run_simulation(self, snapshot_interval=None):
        """Run the simulation.

        Returns a dict with arrays "time", "S", "E", "I", "R", "isolated" (one value per day
        from day 0 to days). If ``snapshot_interval`` is given, "snapshots" maps day numbers
        (multiples of the interval and the final day) to snapshot dictionaries.
        """
        validate_spatial_config({key: getattr(self, key) for key in DEFAULT_CONFIG})
        days = int(round(float(self.days)))
        steps = int(round(1.0 / float(self.dt)))
        move_sigma = float(self.sigma) * math.sqrt(float(self.dt))

        history = {key: [] for key in ("S", "E", "I", "R", "isolated")}
        snapshots = {}

        def record():
            counts = self.state_counts()
            for key in history:
                history[key].append(counts[key])

        record()
        if snapshot_interval:
            snapshots[0] = self.snapshot(0)

        for day in range(1, days + 1):
            for _ in range(steps):
                self.transmission_step()
                for ind in self.individuals:
                    ind.update_state(float(self.sigma_rate), float(self.gamma),
                                     float(self.v1), float(self.v2),
                                     float(self.isolation_duration), float(self.dt))
                for ind in self.individuals:
                    ind.move(move_sigma, self.grid_size)
            record()
            if snapshot_interval and (day % int(snapshot_interval) == 0 or day == days):
                snapshots[day] = self.snapshot(day)

        result = {"time": np.arange(days + 1, dtype=float)}
        for key, values in history.items():
            result[key] = np.array(values)
        if snapshot_interval:
            result["snapshots"] = snapshots
        return result
