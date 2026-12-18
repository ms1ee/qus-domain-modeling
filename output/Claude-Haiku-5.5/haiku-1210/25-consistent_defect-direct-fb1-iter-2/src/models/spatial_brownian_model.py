"""Spatial SEIR model with Brownian-motion population movement.

Individuals live on a continuous square domain [0, grid_size]^2 with reflecting
boundaries. Each step they perform an independent Brownian displacement.
Infection can only occur between a susceptible and an infectious individual that
lie in the same grid cell of the lattice (cell = (floor(x), floor(y))) and within
the transmission distance threshold; the infection probability is
``beta * (1 - d / threshold)``. Infected individuals progress E -> I -> R and may be
isolated (exposed at rate v1, infectious at rate v2) for ``isolation_duration`` days.
"""

import math

import numpy as np

from config import SPATIAL_CONFIG
from models.base import (
    check_nonnegative,
    check_population,
    check_rate,
    check_time_parameters,
    merge_config,
)

VALID_STATES = ("S", "E", "I", "R")
_CHUNK = 512  # number of susceptible rows processed at once to bound memory
CELL_SIZE = 1.0  # side length of one lattice cell of the grid


def _reflect(position, size):
    """Reflect a coordinate back into [0, size] (reflecting boundary)."""
    period = 2.0 * size
    folded = math.fmod(abs(position), period)
    if folded > size:
        folded = period - folded
    return folded


def _positive(name, value):
    """Validate a strictly positive parameter."""
    result = check_nonnegative(name, value)
    if result <= 0:
        raise ValueError(f"Invalid parameter '{name}': must be positive, got {result:g}")
    return result


class Individual:
    """A single agent with position, epidemiological state and isolation status."""

    def __init__(self, x, y, state):
        if state not in VALID_STATES:
            raise ValueError(f"Invalid state {state!r}; expected one of {VALID_STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """One Brownian motion step; isolated individuals stay still."""
        if self.is_isolated or sigma == 0:
            return
        dx, dy = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + dx, grid_size)
        self.y = _reflect(self.y + dy, grid_size)

    def _start_isolation(self):
        self.is_isolated = True
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression and isolation management.

        E -> I occurs with probability sigma_rate*dt, I -> R with gamma*dt.
        Exposed individuals are isolated with probability v1*dt and infectious
        ones with probability v2*dt. An isolation lasts ``isolation_duration`` days
        (isolation_time grows by dt on every call while isolated).
        """
        if self.state == "E":
            if np.random.random() < min(1.0, sigma_rate * dt):
                self.state = "I"
        elif self.state == "I":
            if np.random.random() < min(1.0, gamma * dt):
                self.state = "R"

        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0
        elif self.state == "E" and v1 > 0 and np.random.random() < min(1.0, v1 * dt):
            self._start_isolation()
        elif self.state == "I" and v2 > 0 and np.random.random() < min(1.0, v2 * dt):
            self._start_isolation()


class SpatialBrownianModel:
    """Agent-based SEIR model on a 2D grid with Brownian movement and isolation."""

    def __init__(self, config=None):
        cfg = merge_config(SPATIAL_CONFIG, config)
        self.grid_size = _positive("grid_size", cfg["grid_size"])
        n_value = _positive("num_individuals", cfg["num_individuals"])
        if not float(n_value).is_integer():
            raise ValueError("Invalid parameter 'num_individuals': must be an integer")
        self.num_individuals = int(n_value)
        self.sigma = check_nonnegative("sigma", cfg["sigma"])
        self.beta = check_rate("beta", cfg["beta"], upper=1.0)
        self.sigma_rate = check_nonnegative("sigma_rate", cfg["sigma_rate"])
        self.gamma = check_rate("gamma", cfg["gamma"], upper=1.0)
        self.v1 = check_rate("v1", cfg["v1"], upper=1.0)
        self.v2 = check_rate("v2", cfg["v2"], upper=1.0)
        self.isolation_duration = check_nonnegative("isolation_duration", cfg["isolation_duration"])
        self.days, self.dt = check_time_parameters(cfg["days"], cfg["dt"])
        infected = check_nonnegative("initial_infected", cfg["initial_infected"])
        if infected > self.num_individuals:
            raise ValueError("Abnormal initial conditions: initial_infected exceeds num_individuals")
        self.initial_infected = int(infected)
        self.distance_threshold = _positive("distance_threshold", cfg["distance_threshold"])
        self.seed = cfg.get("seed")
        check_population(self.num_individuals)

        if self.seed is not None:
            np.random.seed(int(self.seed))
        self.individuals = self._initialize_individuals()

    def _initialize_individuals(self):
        """Place individuals uniformly at random and infect a random subset."""
        xs = np.random.uniform(0.0, self.grid_size, self.num_individuals)
        ys = np.random.uniform(0.0, self.grid_size, self.num_individuals)
        states = ["S"] * self.num_individuals
        for index in np.random.choice(self.num_individuals, size=self.initial_infected,
                                      replace=False):
            states[index] = "I"
        return [Individual(xs[i], ys[i], states[i]) for i in range(self.num_individuals)]

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """Infect susceptible individuals near infectious ones (vectorised).

        Infection requires the same lattice cell and a distance <= threshold; the
        probability is beta * (1 - d / threshold). Returns the number of new
        infections. Only non-isolated individuals take part.
        """
        susceptible = [ind for ind in self.individuals if ind.state == "S" and not ind.is_isolated]
        infectious = [ind for ind in self.individuals if ind.state == "I" and not ind.is_isolated]
        if not susceptible or not infectious:
            return 0

        sx = np.array([ind.x for ind in susceptible])
        sy = np.array([ind.y for ind in susceptible])
        ix = np.array([ind.x for ind in infectious])
        iy = np.array([ind.y for ind in infectious])
        thr = self.distance_threshold
        s_cell_x, s_cell_y = np.floor(sx / CELL_SIZE), np.floor(sy / CELL_SIZE)
        i_cell_x, i_cell_y = np.floor(ix / CELL_SIZE), np.floor(iy / CELL_SIZE)

        infect_prob = np.zeros(len(susceptible))
        for start in range(0, len(susceptible), _CHUNK):
            stop = min(start + _CHUNK, len(susceptible))
            dx = sx[start:stop, None] - ix[None, :]
            dy = sy[start:stop, None] - iy[None, :]
            dist = np.hypot(dx, dy)
            same_cell = ((s_cell_x[start:stop, None] == i_cell_x[None, :])
                         & (s_cell_y[start:stop, None] == i_cell_y[None, :]))
            within = same_cell & (dist <= thr)
            prob = np.where(within, self.beta * (1.0 - dist / thr), 0.0)
            prob = np.clip(prob, 0.0, 1.0 - 1e-12)
            escape = np.exp(np.log1p(-prob).sum(axis=1))
            infect_prob[start:stop] = 1.0 - escape

        draws = np.random.random(len(susceptible)) < infect_prob
        for individual, hit in zip(susceptible, draws):
            if hit:
                individual.state = "E"
        return int(draws.sum())

    def _record(self, history, time_value):
        """Append the current compartment counts to the history dictionary."""
        counts = {state: 0 for state in VALID_STATES}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        history["time"].append(time_value)
        for state in VALID_STATES:
            history[state].append(counts[state])
        history["isolated"].append(isolated)

    def run_simulation(self, frame_callback=None):
        """Run the agent-based simulation.

        ``frame_callback(step, model)`` is called before the first step (step 0)
        and after every step, allowing the caller to save animation frames.
        Returns a dict with numpy arrays: time, S, E, I, R, isolated.
        """
        n_steps = int(round(self.days / self.dt))
        history = {"time": [], "S": [], "E": [], "I": [], "R": [], "isolated": []}
        self._record(history, 0.0)
        if frame_callback is not None:
            frame_callback(0, self)
        for step in range(1, n_steps + 1):
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                 self.isolation_duration, self.dt)
            self._record(history, step * self.dt)
            if frame_callback is not None:
                frame_callback(step, self)
        return {key: np.asarray(values, dtype=float) for key, values in history.items()}
