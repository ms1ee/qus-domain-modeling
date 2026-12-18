"""Spatial SEIR-type transmission model driven by Brownian motion.

Individuals live on a square domain of ``grid_size`` x ``grid_size`` units and
perform independent Brownian motion (Gaussian steps with standard deviation
``sigma``) with reflecting boundaries. Infection can only pass between
susceptible and infectious individuals that share a transmission cell and lie
within the transmission distance threshold. The transmission cell is a block of
side length equal to the threshold, which keeps contact numbers meaningful for
a population of 2,500 people on a 50 x 50 domain.

Isolation: exposed individuals are isolated with daily rate v1 and infectious
individuals with rate v2. Isolated individuals do not move, do not transmit and
are not infected. They are released after ``isolation_duration`` days or when
they recover.
"""

import logging
import math
from collections import defaultdict

import numpy as np

from config import SPATIAL_PARAMS
from models.validation import ParameterValidator

logger = logging.getLogger(__name__)

VALID_STATES = ("S", "E", "I", "R")


def _probability(rate, dt):
    """Convert a per-day rate into a probability for a step of length dt."""
    return min(1.0, max(0.0, float(rate) * float(dt)))


def _reflect(position, length):
    """Reflect a coordinate back into [0, length] (reflecting boundary)."""
    period = 2.0 * length
    position = math.fmod(position, period)
    if position < 0:
        position += period
    if position > length:
        position = period - position
    return min(max(position, 0.0), length - 1e-9)


class Individual:
    """A single agent with a 2D position, a health state and isolation status."""

    def __init__(self, x, y, state):
        if state not in VALID_STATES:
            raise ValueError(f"Invalid health state {state!r}; expected one of {VALID_STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def grid_cell(self, grid_size):
        """Return the (row, column) of the unit grid cell containing this individual."""
        row = min(max(int(self.y), 0), grid_size - 1)
        column = min(max(int(self.x), 0), grid_size - 1)
        return row, column

    def move(self, sigma, grid_size):
        """Perform one Brownian motion step; isolated individuals stay put."""
        if self.is_isolated:
            return
        dx, dy = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + dx, grid_size)
        self.y = _reflect(self.y + dy, grid_size)

    def isolate(self):
        """Place the individual in isolation."""
        self.is_isolated = True
        self.isolation_time = 0.0

    def release(self):
        """Release the individual from isolation."""
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """Advance disease progression and isolation management by one time step.

        Parameters
        ----------
        sigma_rate : float
            E -> I rate (per day).
        gamma : float
            I -> R rate (per day).
        v1 : float
            Exposed isolation rate (per day).
        v2 : float
            Infectious isolation rate (per day).
        isolation_duration : float
            Isolation length in days.
        dt : float
            Time step length in days.
        """
        # Disease progression
        if self.state == "E" and np.random.random() < _probability(sigma_rate, dt):
            self.state = "I"
        elif self.state == "I" and np.random.random() < _probability(gamma, dt):
            self.state = "R"

        # Isolation management
        if self.is_isolated:
            self.isolation_time += dt
            if self.state == "R" or self.isolation_time >= isolation_duration:
                self.release()
        elif self.state == "E" and np.random.random() < _probability(v1, dt):
            self.isolate()
        elif self.state == "I" and np.random.random() < _probability(v2, dt):
            self.isolate()


class SpatialBrownianModel:
    """Agent-based spatial epidemic model with Brownian motion and isolation."""

    def __init__(self, config=None):
        cfg = dict(SPATIAL_PARAMS)
        if config:
            cfg.update(config)
        for key, value in cfg.items():
            setattr(self, key, value)
        self.validate()

        if self.seed is not None:
            np.random.seed(int(self.seed))
        self.individuals = self._populate()
        self.frames = []
        self.history = None

    def validate(self):
        """Check parameters; raise ValueError on any anomaly."""
        validator = ParameterValidator()
        validator.check_population(self.num_individuals)
        validator.check_range("grid_size", self.grid_size, 1, 10000)
        if validator.check_non_negative("sigma", self.sigma):
            pass
        validator.check_range("beta", self.beta, 0.0, 1.0)
        validator.check_non_negative("sigma_rate", self.sigma_rate)
        validator.check_range("gamma", self.gamma, 0.0, 10.0)
        validator.check_range("v1", self.v1, 0.0, 1.0)
        validator.check_range("v2", self.v2, 0.0, 1.0)
        validator.check_non_negative("isolation_duration", self.isolation_duration)
        validator.check_range(
            "initial_infected", self.initial_infected, 0, self.num_individuals
        )
        validator.check_range(
            "transmission_distance_threshold",
            self.transmission_distance_threshold,
            1e-9,
            1e6,
        )
        validator.check_time(self.days, self.dt)
        validator.raise_if_invalid()

    def _populate(self):
        """Create the population uniformly in the domain with initial infections."""
        n = int(self.num_individuals)
        xs = np.random.uniform(0.0, self.grid_size, n)
        ys = np.random.uniform(0.0, self.grid_size, n)
        individuals = [Individual(xs[i], ys[i], "S") for i in range(n)]
        infected_idx = np.random.choice(n, size=int(self.initial_infected), replace=False)
        for idx in infected_idx:
            individuals[int(idx)].state = "I"
        return individuals

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def _transmission_cell(self, individual):
        """Index of the transmission cell (block of side threshold) containing an individual."""
        block = float(self.transmission_distance_threshold)
        return int(individual.y // block), int(individual.x // block)

    def transmission_step(self):
        """One infection step: susceptibles in contact with infectious individuals become E.

        Only non-isolated individuals in the same transmission cell and within the
        distance threshold can infect each other. The infection probability for a
        pair at distance d is beta * (1 - d / threshold).
        """
        groups = defaultdict(lambda: {"S": [], "I": []})
        for ind in self.individuals:
            if ind.is_isolated or ind.state not in ("S", "I"):
                continue
            groups[self._transmission_cell(ind)][ind.state].append(ind)

        newly_exposed = []
        threshold = float(self.transmission_distance_threshold)
        for group in groups.values():
            if not group["S"] or not group["I"]:
                continue
            for susceptible in group["S"]:
                for infectious in group["I"]:
                    distance = self.calculate_distance(susceptible, infectious)
                    if distance > threshold:
                        continue
                    probability = float(self.beta) * (1.0 - distance / threshold)
                    if np.random.random() < probability:
                        newly_exposed.append(susceptible)
                        break

        for ind in newly_exposed:
            ind.state = "E"

    def counts(self):
        """Current number of individuals per state and number isolated."""
        result = {state: 0 for state in VALID_STATES}
        isolated = 0
        for ind in self.individuals:
            result[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        result["isolated"] = isolated
        return result

    def step(self):
        """Advance the system by one time step dt."""
        self.transmission_step()
        sigma_step = float(self.sigma) * math.sqrt(float(self.dt))
        for ind in self.individuals:
            ind.move(sigma_step, self.grid_size)
            ind.update_state(
                self.sigma_rate,
                self.gamma,
                self.v1,
                self.v2,
                self.isolation_duration,
                self.dt,
            )

    def _snapshot(self, step):
        """Store positions and states for animation frames."""
        self.frames.append(
            {
                "step": step,
                "x": np.array([ind.x for ind in self.individuals]),
                "y": np.array([ind.y for ind in self.individuals]),
                "state": np.array([ind.state for ind in self.individuals]),
                "isolated": np.array([ind.is_isolated for ind in self.individuals]),
            }
        )

    def run_simulation(self, record_frames=False):
        """Run the spatial simulation.

        Parameters
        ----------
        record_frames : bool
            If True, store a snapshot of every individual at each step in ``self.frames``.

        Returns
        -------
        dict
            "time", "S", "E", "I", "R", "isolated": numpy arrays with one value per step
            (step 0 .. round(days / dt)); with dt = 1 this is one value per day.
        """
        self.validate()
        n_steps = int(round(float(self.days) / float(self.dt)))
        records = {key: [] for key in ("time", "S", "E", "I", "R", "isolated")}
        self.frames = []

        def record(step):
            counts = self.counts()
            records["time"].append(step * float(self.dt))
            for key in ("S", "E", "I", "R", "isolated"):
                records[key].append(counts[key])
            if record_frames:
                self._snapshot(step)

        record(0)
        for step in range(1, n_steps + 1):
            self.step()
            record(step)

        self.history = {key: np.asarray(values, dtype=float) for key, values in records.items()}
        return self.history
