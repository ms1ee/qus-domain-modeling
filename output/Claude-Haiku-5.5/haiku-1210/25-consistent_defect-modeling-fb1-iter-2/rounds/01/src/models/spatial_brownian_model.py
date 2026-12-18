"""Spatial SEIR model with Brownian motion, grid-restricted transmission and isolation."""

import logging
import math
from collections import defaultdict

import numpy as np

from config import DEFAULT_PARAMS, merge_config
from models._integrator import steps_per_day
from validation import ParameterValidator

logger = logging.getLogger(__name__)

VALID_STATES = ("S", "E", "I", "R")


def _probability(rate, dt):
    """Probability of an event with the given per-day rate during dt."""
    return min(1.0, max(0.0, rate * dt))


def _reflect(position, upper):
    """Reflect a coordinate back into [0, upper] at the boundaries."""
    if position < 0.0:
        position = -position
    if position > upper:
        position = 2.0 * upper - position
    return min(max(position, 0.0), upper)


class Individual:
    """A person on the spatial grid.

    Isolated individuals do not move and take part in neither transmission
    nor contact.  Each individual may be isolated at most once.
    """

    def __init__(self, x, y, state="S"):
        if state not in VALID_STATES:
            raise ValueError(
                f"invalid individual state '{state}'; expected one of {VALID_STATES}"
            )
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0
        self.isolation_completed = False

    def move(self, sigma, grid_size):
        """One Brownian motion step; isolated individuals stay in place."""
        if self.is_isolated:
            return
        self.x = _reflect(self.x + np.random.normal(0.0, sigma), grid_size)
        self.y = _reflect(self.y + np.random.normal(0.0, sigma), grid_size)

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """Advance disease progression and isolation by one time step.

        sigma_rate : E -> I rate
        gamma      : I -> R rate
        v1         : isolation rate of exposed individuals
        v2         : isolation rate of infectious individuals
        isolation_duration : isolation length in days
        dt         : time step in days
        """
        # Disease progression
        if self.state == "E" and np.random.random() < _probability(sigma_rate, dt):
            self.state = "I"
        elif self.state == "I" and np.random.random() < _probability(gamma, dt):
            self.state = "R"
            self._end_isolation()

        # Isolation management
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._end_isolation()
            return
        if self.isolation_completed or self.state not in ("E", "I"):
            return
        rate = v1 if self.state == "E" else v2
        if rate > 0 and np.random.random() < _probability(rate, dt):
            self.is_isolated = True
            self.isolation_time = 0.0

    def _end_isolation(self):
        self.is_isolated = False
        self.isolation_time = 0.0
        self.isolation_completed = True


class SpatialBrownianModel:
    """Agent-based SEIR model on a square grid with Brownian movement.

    Configuration keys (see config.DEFAULT_PARAMS["SPATIAL"]): grid_size,
    num_individuals, sigma, beta, distance_threshold, sigma_rate, gamma, v1,
    v2, isolation_duration, days, dt, initial_infected, and optional seed.
    """

    MODEL_TYPE = "SPATIAL"

    def __init__(self, config=None):
        self.config = merge_config(DEFAULT_PARAMS["SPATIAL"], config)
        ParameterValidator("spatial_rules").validate(self.config, self.MODEL_TYPE)
        c = self.config
        self.grid_size = int(c["grid_size"])
        self.num_individuals = int(c["num_individuals"])
        self.sigma = float(c["sigma"])
        self.beta = float(c["beta"])
        self.distance_threshold = float(c["distance_threshold"])
        self.sigma_rate = float(c["sigma_rate"])
        self.gamma = float(c["gamma"])
        self.v1 = float(c["v1"])
        self.v2 = float(c["v2"])
        self.isolation_duration = float(c["isolation_duration"])
        self.days = int(c["days"])
        self.dt = float(c["dt"])
        self.initial_infected = int(c["initial_infected"])
        if c.get("seed") is not None:
            np.random.seed(int(c["seed"]))
        self.individuals = self._initialize_population()

    def _initialize_population(self):
        n = self.num_individuals
        xs = np.random.uniform(0.0, self.grid_size, n)
        ys = np.random.uniform(0.0, self.grid_size, n)
        individuals = [Individual(xs[i], ys[i], "S") for i in range(n)]
        if self.initial_infected > 0:
            for idx in np.random.choice(n, self.initial_infected, replace=False):
                individuals[int(idx)].state = "I"
        return individuals

    @staticmethod
    def calculate_distance(ind1, ind2):
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def _cell_of(self, ind):
        cx = min(max(int(math.floor(ind.x)), 0), self.grid_size - 1)
        cy = min(max(int(math.floor(ind.y)), 0), self.grid_size - 1)
        return cx, cy

    def transmission_step(self):
        """One infection step.

        Only non-isolated individuals in the same grid cell interact.  A
        susceptible person is infected by an infectious neighbour at distance d
        (d <= distance_threshold) with probability beta * (1 - d / threshold).
        Newly infected individuals become "E".  Returns the number of new cases.
        """
        cells = defaultdict(list)
        for ind in self.individuals:
            if not ind.is_isolated:
                cells[self._cell_of(ind)].append(ind)

        newly_exposed = []
        for members in cells.values():
            infectious = [m for m in members if m.state == "I"]
            if not infectious:
                continue
            for person in members:
                if person.state != "S":
                    continue
                for source in infectious:
                    dist = self.calculate_distance(person, source)
                    if dist > self.distance_threshold:
                        continue
                    probability = self.beta * (1.0 - dist / self.distance_threshold)
                    if np.random.random() < probability:
                        newly_exposed.append(person)
                        break
        for person in newly_exposed:
            person.state = "E"
        return len(newly_exposed)

    def state_counts(self):
        """Return (counts per state, number of isolated individuals)."""
        counts = {state: 0 for state in VALID_STATES}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        return counts, isolated

    def snapshot(self, day):
        """Positions and states of all individuals, for frame rendering."""
        return {
            "day": day,
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "states": [ind.state for ind in self.individuals],
            "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
        }

    def run_simulation(self, record_frames=False):
        """Run the agent-based simulation.

        Each sub-step performs transmission, disease/isolation update and
        movement.  Daily records are stored at whole days.

        Returns a dict with "time", "S", "E", "I", "R", "isolated" arrays and,
        if record_frames is True, "snapshots" (a list of daily snapshots).
        """
        steps_per_unit = steps_per_day(self.dt)
        total_steps = int(round(self.days * steps_per_unit))
        history = {"time": [], "S": [], "E": [], "I": [], "R": [], "isolated": []}
        snapshots = []

        def record(day):
            counts, isolated = self.state_counts()
            history["time"].append(float(day))
            for state in VALID_STATES:
                history[state].append(counts[state])
            history["isolated"].append(isolated)
            if record_frames:
                snapshots.append(self.snapshot(day))

        record(0)
        for step in range(1, total_steps + 1):
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(
                    self.sigma_rate, self.gamma, self.v1, self.v2,
                    self.isolation_duration, self.dt,
                )
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            if step % steps_per_unit == 0:
                record(step // steps_per_unit)

        result = {key: np.asarray(value, dtype=float) for key, value in history.items()}
        if record_frames:
            result["snapshots"] = snapshots
        return result
