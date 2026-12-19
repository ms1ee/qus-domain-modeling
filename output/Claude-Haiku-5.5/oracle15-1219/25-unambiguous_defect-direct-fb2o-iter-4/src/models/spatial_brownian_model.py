"""Spatial SEIR model with Brownian motion, transmission by proximity and isolation."""

import math

import numpy as np

from ._validation import (
    merge_config,
    require_days,
    require_non_negative,
    require_number,
    require_positive,
    require_probability,
)

VALID_STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,             # Brownian motion intensity (grid units per day)
    "beta": 0.04,             # transmission probability per infectious contact
    "transmission_distance": 4.0,
    "sigma_rate": 0.2,        # E -> I rate (per day)
    "gamma": 0.1,             # I -> R rate (per day)
    "v1": 1.0 / 5.0,          # exposed isolation rate (per day)
    "v2": 1.0 / 3.0,          # infectious isolation rate (per day)
    "isolation_duration": 14, # days in isolation before release
    "days": 100,
    "dt": 1.0,
    "initial_infected": 10,
    "seed": None,
    "frame_interval": 5,
}


def _probability(rate, dt):
    """Probability of an event with the given per-day rate over ``dt`` days."""
    return min(1.0, max(0.0, rate * dt))


def _reflect(value, limit):
    """Reflect a coordinate back into [0, limit] (reflecting boundaries)."""
    if value < 0.0:
        value = -value
    if value > limit:
        value = 2.0 * limit - value
    return min(max(value, 0.0), limit)


class Individual:
    """A single agent that moves on the grid and carries an epidemiological state."""

    def __init__(self, x, y, state="S"):
        if state not in VALID_STATES:
            raise ValueError(f"state must be one of {VALID_STATES}, got {state!r}")
        self.x = float(require_number("x", x))
        self.y = float(require_number("y", y))
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """One Brownian motion step. Isolated individuals stay still."""
        if self.is_isolated:
            return
        sigma = require_non_negative("sigma", sigma)
        grid_size = require_positive("grid_size", grid_size)
        self.x = _reflect(self.x + np.random.normal(0.0, sigma), grid_size)
        self.y = _reflect(self.y + np.random.normal(0.0, sigma), grid_size)

    def _isolate(self):
        self.is_isolated = True
        self.isolation_time = 0.0

    def _release(self):
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression and isolation management.

        * E -> I with probability ``sigma_rate * dt``.
        * I -> R with probability ``gamma * dt``; recovered people leave isolation.
        * Exposed people enter isolation with probability ``v1 * dt``,
          infectious people with probability ``v2 * dt``.
        * Isolated people accumulate ``isolation_time`` by ``dt`` and are
          released after ``isolation_duration`` days.
        """
        if self.state == "E" and np.random.random() < _probability(sigma_rate, dt):
            self.state = "I"
        elif self.state == "I" and np.random.random() < _probability(gamma, dt):
            self.state = "R"

        if self.is_isolated:
            if self.state == "R":
                self._release()
            else:
                self.isolation_time += dt
                if self.isolation_time >= isolation_duration:
                    self._release()
        elif self.state == "E" and v1 > 0 and np.random.random() < _probability(v1, dt):
            self._isolate()
        elif self.state == "I" and v2 > 0 and np.random.random() < _probability(v2, dt):
            self._isolate()


class SpatialBrownianModel:
    """Agent-based SEIR-type model on a 2-D grid with Brownian motion."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.grid_size = require_positive("grid_size", cfg["grid_size"])
        self.num_individuals = require_days("num_individuals", cfg["num_individuals"])
        self.sigma = require_non_negative("sigma", cfg["sigma"])
        self.beta = require_probability("beta", cfg["beta"])
        self.sigma_rate = require_non_negative("sigma_rate", cfg["sigma_rate"])
        self.gamma = require_non_negative("gamma", cfg["gamma"])
        self.v1 = require_non_negative("v1", cfg["v1"])
        self.v2 = require_non_negative("v2", cfg["v2"])
        self.isolation_duration = require_non_negative(
            "isolation_duration", cfg["isolation_duration"]
        )
        self.days = require_days("days", cfg["days"])
        self.dt = require_positive("dt", cfg["dt"])
        self.initial_infected = int(
            require_non_negative("initial_infected", cfg["initial_infected"])
        )
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.transmission_distance = require_non_negative(
            "transmission_distance", cfg["transmission_distance"]
        )
        self.frame_interval = max(1, int(require_days("frame_interval", cfg["frame_interval"])))
        self.seed = cfg.get("seed")
        if self.seed is not None:
            np.random.seed(int(require_number("seed", self.seed)))

        self.individuals = self._create_population()
        self.frames = []

    # ------------------------------------------------------------------
    # Population setup and geometry
    # ------------------------------------------------------------------
    def _create_population(self):
        """Place individuals uniformly at random; the first ones are infected."""
        xs = np.random.uniform(0.0, self.grid_size, self.num_individuals)
        ys = np.random.uniform(0.0, self.grid_size, self.num_individuals)
        individuals = []
        for idx in range(self.num_individuals):
            state = "I" if idx < self.initial_infected else "S"
            individuals.append(Individual(xs[idx], ys[idx], state))
        return individuals

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step.

        Each susceptible, non-isolated individual is infected with probability
        ``1 - (1 - beta) ** k``, where ``k`` is the number of infectious,
        non-isolated individuals within ``transmission_distance``. Infected
        susceptibles become ``"E"``. No movement or other state change occurs.
        """
        susceptible = [
            ind for ind in self.individuals if ind.state == "S" and not ind.is_isolated
        ]
        infectious = [
            ind for ind in self.individuals if ind.state == "I" and not ind.is_isolated
        ]
        if not susceptible or not infectious or self.beta == 0.0:
            return

        sx = np.array([ind.x for ind in susceptible])
        sy = np.array([ind.y for ind in susceptible])
        ix = np.array([ind.x for ind in infectious])
        iy = np.array([ind.y for ind in infectious])

        dist = np.hypot(sx[:, None] - ix[None, :], sy[:, None] - iy[None, :])
        contacts = np.count_nonzero(dist <= self.transmission_distance, axis=1)
        prob = 1.0 - (1.0 - self.beta) ** contacts
        draws = np.random.random(len(susceptible))

        for ind, infected in zip(susceptible, draws < prob):
            if infected:
                ind.state = "E"

    # ------------------------------------------------------------------
    # Simulation
    # ------------------------------------------------------------------
    def _counts(self):
        """Return counts of each state and of isolated individuals."""
        counts = {state: 0 for state in VALID_STATES}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        counts["isolated"] = isolated
        return counts

    def _snapshot(self, day):
        """Capture positions and states for animation frames."""
        return {
            "day": day,
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "state": [ind.state for ind in self.individuals],
            "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
        }

    def run_simulation(self, record_frames=False):
        """Run the day-by-day simulation.

        Parameters
        ----------
        record_frames : bool
            If True, snapshots are stored in ``self.frames`` every
            ``frame_interval`` days (including day 0).

        Returns
        -------
        dict
            ``"time"``, ``"S"``, ``"E"``, ``"I"``, ``"R"`` and ``"isolated"``
            arrays with one value per day (day 0 .. days).
        """
        self.frames = []
        history = {key: [] for key in ("S", "E", "I", "R", "isolated")}

        def record(day):
            counts = self._counts()
            for key in history:
                history[key].append(counts[key])
            if record_frames and day % self.frame_interval == 0:
                self.frames.append(self._snapshot(day))

        record(0)
        for day in range(1, self.days + 1):
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(
                    self.sigma_rate,
                    self.gamma,
                    self.v1,
                    self.v2,
                    self.isolation_duration,
                    self.dt,
                )
            record(day)

        result = {key: np.asarray(values, dtype=float) for key, values in history.items()}
        result["time"] = np.arange(self.days + 1, dtype=float)
        return result
