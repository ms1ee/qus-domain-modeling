"""Spatial SEIR-type model on a 2-D grid with Brownian motion and isolation."""

import logging
import math

import numpy as np

from validation import (check_nonnegative, check_positive,
                        check_positive_int, check_probability)

logger = logging.getLogger(__name__)

VALID_STATES = ("S", "E", "I", "R")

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
    "contact_radius": 3.0,
}

# Number of susceptible individuals processed per distance-matrix block.
_CHUNK = 512


def reflect(value, upper):
    """Reflect a coordinate back into [0, upper] at the domain boundary."""
    if value < 0.0:
        value = -value
    if value > upper:
        value = 2.0 * upper - value
    return min(max(value, 0.0), upper)


class Individual:
    """One person on the grid.

    Attributes:
        x, y: position coordinates.
        state: "S", "E", "I" or "R".
        is_isolated: True while the person is in isolation.
        isolation_time: days spent in the current isolation episode.
    """

    def __init__(self, x, y, state):
        if state not in VALID_STATES:
            raise ValueError(f"invalid state {state!r}, expected one of {VALID_STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """One Brownian motion step; isolated individuals stay still."""
        if self.is_isolated:
            return
        if sigma < 0:
            raise ValueError("sigma must be >= 0")
        dx, dy = np.random.normal(0.0, sigma, size=2)
        self.x = reflect(self.x + dx, grid_size)
        self.y = reflect(self.y + dy, grid_size)

    def _start_isolation(self):
        self.is_isolated = True
        self.isolation_time = 0.0

    def _end_isolation(self):
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression and isolation management.

        Args:
            sigma_rate: E -> I rate (per day).
            gamma: I -> R recovery rate (per day).
            v1: isolation rate for exposed individuals (per day).
            v2: isolation rate for infectious individuals (per day).
            isolation_duration: length of an isolation episode (days).
            dt: time step (days).

        An isolation episode lasts isolation_duration days regardless of the
        disease state; isolation_time grows by dt on every call while the
        individual is isolated.
        """
        # Disease progression.
        if self.state == "E" and np.random.random() < 1.0 - math.exp(-sigma_rate * dt):
            self.state = "I"
        elif self.state == "I" and np.random.random() < 1.0 - math.exp(-gamma * dt):
            self.state = "R"

        # Entering isolation (only people who are not yet isolated).
        if not self.is_isolated and self.state != "R":
            if self.state == "E" and np.random.random() < 1.0 - math.exp(-v1 * dt):
                self._start_isolation()
            elif self.state == "I" and np.random.random() < 1.0 - math.exp(-v2 * dt):
                self._start_isolation()

        # Progress and release from isolation.
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._end_isolation()


class SpatialBrownianModel:
    """Individuals perform Brownian motion on a square grid; infection
    spreads with a distance-dependent probability.

    Each time step: transmission -> disease/isolation update -> movement.
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.config = cfg
        self.grid_size = check_positive("grid_size", cfg["grid_size"])
        self.num_individuals = check_positive_int("num_individuals", cfg["num_individuals"])
        self.sigma = check_nonnegative("sigma", cfg["sigma"])
        self.beta = check_probability("beta", cfg["beta"])
        self.sigma_rate = check_nonnegative("sigma_rate", cfg["sigma_rate"])
        self.gamma = check_nonnegative("gamma", cfg["gamma"])
        self.v1 = check_nonnegative("v1", cfg["v1"])
        self.v2 = check_nonnegative("v2", cfg["v2"])
        self.isolation_duration = check_nonnegative(
            "isolation_duration", cfg["isolation_duration"])
        self.days = check_positive_int("days", cfg["days"])
        self.dt = check_positive("dt", cfg["dt"])
        if self.dt > 1.0:
            raise ValueError("dt must not exceed 1 day")
        self.initial_infected = int(check_nonnegative(
            "initial_infected", cfg["initial_infected"]))
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.contact_radius = check_positive("contact_radius", cfg["contact_radius"])
        self.time = 0.0
        self.individuals = self._create_population()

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
        """One infection step: infected susceptibles become exposed ("E").

        Each susceptible person may be infected by every non-isolated
        infectious person with probability
            beta * max(0, 1 - d / contact_radius)
        and the individual infection probabilities are combined as
        1 - prod(1 - p_i).

        Returns:
            Number of newly exposed individuals.
        """
        susceptible = [ind for ind in self.individuals if ind.state == "S"]
        infectious = [ind for ind in self.individuals
                      if ind.state == "I" and not ind.is_isolated]
        if not susceptible or not infectious:
            return 0
        ix = np.array([ind.x for ind in infectious])
        iy = np.array([ind.y for ind in infectious])
        new_exposed = 0
        for start in range(0, len(susceptible), _CHUNK):
            chunk = susceptible[start:start + _CHUNK]
            sx = np.array([ind.x for ind in chunk])
            sy = np.array([ind.y for ind in chunk])
            dist = np.hypot(sx[:, None] - ix[None, :], sy[:, None] - iy[None, :])
            prob = self.beta * np.clip(1.0 - dist / self.contact_radius, 0.0, 1.0)
            prob = np.clip(prob, 0.0, 1.0 - 1e-12)
            escape = np.exp(np.sum(np.log1p(-prob), axis=1))
            infected = np.random.random(len(chunk)) < (1.0 - escape)
            for ind, flag in zip(chunk, infected):
                if flag:
                    ind.state = "E"
                    new_exposed += 1
        return new_exposed

    def state_counts(self):
        """Counts of S, E, I, R and of isolated individuals."""
        counts = {state: 0 for state in VALID_STATES}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        counts["isolated"] = isolated
        return counts

    def step(self):
        """Advance the model by one time step of length dt.

        Returns:
            Number of new exposures in this step.
        """
        new_exposed = self.transmission_step()
        for ind in self.individuals:
            ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                             self.isolation_duration, self.dt)
        scaled_sigma = self.sigma * math.sqrt(self.dt)
        for ind in self.individuals:
            ind.move(scaled_sigma, self.grid_size)
        self.time += self.dt
        return new_exposed

    def run_simulation(self, on_step=None):
        """Run the simulation for `days` days.

        Args:
            on_step: optional callable(model, step_index) invoked after the
                initial state (index 0) and after every step. Used to render
                animation frames without coupling the model to matplotlib.

        Returns:
            dict of numpy arrays: "time", "S", "E", "I", "R", "isolated",
            "new_infections".
        """
        n_steps = int(round(self.days / self.dt))
        history = {k: [] for k in ("time", "S", "E", "I", "R",
                                   "isolated", "new_infections")}

        def record(new_count):
            counts = self.state_counts()
            history["time"].append(self.time)
            for key in ("S", "E", "I", "R", "isolated"):
                history[key].append(counts[key])
            history["new_infections"].append(new_count)

        record(0)
        if on_step is not None:
            on_step(self, 0)
        for step_index in range(1, n_steps + 1):
            new_count = self.step()
            record(new_count)
            if on_step is not None:
                on_step(self, step_index)
        return {k: np.asarray(v) for k, v in history.items()}
