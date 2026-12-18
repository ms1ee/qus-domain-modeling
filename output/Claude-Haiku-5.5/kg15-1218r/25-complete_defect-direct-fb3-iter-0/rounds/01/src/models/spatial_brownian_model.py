"""Spatial SEIR-type model with Brownian motion on a 2D grid.

Individuals move on a square grid by independent Gaussian (Brownian) steps.
Infection spreads from infectious to susceptible individuals with a
distance-dependent probability. Exposed and infectious individuals may be
placed in isolation, during which they neither move nor transmit disease.
"""

import math

import numpy as np

from models.common import get_count, get_number, merge_config

VALID_STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,            # Brownian motion intensity (std of step per time step)
    "beta": 0.04,            # transmission rate at zero distance
    "sigma_rate": 0.2,       # E -> I rate
    "gamma": 0.1,            # I -> R rate
    "v1": 1.0 / 5.0,         # exposed isolation rate
    "v2": 1.0 / 3.0,         # infectious isolation rate
    "isolation_duration": 14,
    "days": 120,
    "dt": 1.0,
    "initial_infected": 10,
    # Length scale of the transmission kernel; None -> use sigma.
    "kernel_width": None,
    "isolation_enabled": True,
    "seed": None,
}


def _reflect(value, lower, upper):
    """Reflect a coordinate back into [lower, upper] at the domain boundary."""
    span = upper - lower
    if span <= 0:
        return lower
    folded = (value - lower) % (2.0 * span)
    if folded > span:
        folded = 2.0 * span - folded
    return lower + folded


class Individual:
    """A single person on the grid."""

    def __init__(self, x, y, state="S"):
        if state not in VALID_STATES:
            raise ValueError(f"invalid state {state!r}; expected one of {VALID_STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0  # days spent in the current isolation

    def move(self, sigma, grid_size):
        """Apply one Brownian motion step; isolated individuals stay put."""
        if self.is_isolated:
            return
        dx, dy = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + dx, 0.0, grid_size)
        self.y = _reflect(self.y + dy, 0.0, grid_size)

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression and isolation management.

        - E -> I with probability sigma_rate*dt
        - I -> R with probability gamma*dt
        - Exposed individuals enter isolation with probability v1*dt,
          infectious individuals with probability v2*dt
        - Isolation lasts ``isolation_duration`` days or ends on recovery
        """
        if self.state == "E":
            if np.random.random() < sigma_rate * dt:
                self.state = "I"
        elif self.state == "I":
            if np.random.random() < gamma * dt:
                self.state = "R"

        if self.is_isolated:
            self.isolation_time += dt
            if self.state == "R" or self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0
        elif self.state in ("E", "I"):
            rate = v1 if self.state == "E" else v2
            if np.random.random() < rate * dt:
                self.is_isolated = True
                self.isolation_time = 0.0


class SpatialBrownianModel:
    """Agent-based spatial epidemic model driven by Brownian motion."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.grid_size = get_number(cfg, "grid_size", positive=True)
        self.num_individuals = get_count(cfg, "num_individuals", minimum=1)
        self.sigma = get_number(cfg, "sigma")
        self.beta = get_number(cfg, "beta")
        self.sigma_rate = get_number(cfg, "sigma_rate")
        self.gamma = get_number(cfg, "gamma")
        self.v1 = get_number(cfg, "v1")
        self.v2 = get_number(cfg, "v2")
        self.isolation_duration = get_number(cfg, "isolation_duration")
        self.days = get_number(cfg, "days", positive=True)
        self.dt = get_number(cfg, "dt", positive=True)
        self.initial_infected = get_count(cfg, "initial_infected")
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        if cfg["kernel_width"] is None:
            self.kernel_width = self.sigma
        else:
            self.kernel_width = get_number(cfg, "kernel_width", nonnegative=True)
        self.isolation_enabled = bool(cfg["isolation_enabled"])
        self.seed = cfg["seed"]

        if self.seed is not None:
            np.random.seed(int(self.seed))
        self.individuals = self._create_population()
        self.snapshots = []
        self.history = {}

    def _create_population(self):
        """Place individuals uniformly at random and seed initial infections."""
        n = self.num_individuals
        xs = np.random.uniform(0.0, self.grid_size, n)
        ys = np.random.uniform(0.0, self.grid_size, n)
        infected = set(np.random.choice(n, self.initial_infected, replace=False).tolist())
        return [Individual(xs[k], ys[k], "I" if k in infected else "S") for k in range(n)]

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_probability(self, distance):
        """Per-contact infection probability at a given distance.

        p(d) = beta * exp(-d^2 / (2 * kernel_width^2)); beta at zero distance.
        """
        width = max(float(self.kernel_width), 1e-9)
        return float(self.beta * math.exp(-(distance ** 2) / (2.0 * width ** 2)))

    def transmission_step(self):
        """One infection step.

        Each non-isolated susceptible becomes exposed with probability
        1 - prod_j(1 - p_ij), where p_ij is the transmission probability for the
        distance to each non-isolated infectious individual j.
        Returns the number of new exposures. No movement or other state changes.
        """
        infected = [ind for ind in self.individuals
                    if ind.state == "I" and not ind.is_isolated]
        susceptible = [ind for ind in self.individuals
                       if ind.state == "S" and not ind.is_isolated]
        if not infected or not susceptible:
            return 0

        xs_i = np.array([ind.x for ind in infected])
        ys_i = np.array([ind.y for ind in infected])
        xs_s = np.array([ind.x for ind in susceptible])
        ys_s = np.array([ind.y for ind in susceptible])

        dx = xs_s[:, None] - xs_i[None, :]
        dy = ys_s[:, None] - ys_i[None, :]
        d2 = dx * dx + dy * dy
        width = max(float(self.kernel_width), 1e-9)
        hazard = self.beta * np.exp(-d2 / (2.0 * width ** 2))
        hazard = np.clip(hazard, 0.0, 1.0 - 1e-12)
        log_escape = np.log1p(-hazard).sum(axis=1)
        p_infect = -np.expm1(log_escape)

        draws = np.random.random(len(susceptible)) < p_infect
        new_exposures = 0
        for ind, flag in zip(susceptible, draws):
            if flag:
                ind.state = "E"
                new_exposures += 1
        return new_exposures

    def _record(self, history, time_value, record_frames):
        """Append population counts (and optionally a snapshot) to the history."""
        states = np.array([ind.state for ind in self.individuals])
        isolated = np.array([ind.is_isolated for ind in self.individuals])
        history["time"].append(time_value)
        for state in VALID_STATES:
            history[state].append(int(np.sum(states == state)))
        history["isolated"].append(int(np.sum(isolated)))
        if record_frames:
            self.snapshots.append({
                "time": time_value,
                "x": np.array([ind.x for ind in self.individuals]),
                "y": np.array([ind.y for ind in self.individuals]),
                "states": states,
                "isolated": isolated,
            })

    def run_simulation(self, record_frames=False):
        """Simulate the spatial epidemic.

        Each step performs: Brownian motion of all individuals, one infection
        step, then state progression and isolation updates with step length dt.
        Returns a dict with arrays "time", "S", "E", "I", "R", "isolated".
        """
        v1 = self.v1 if self.isolation_enabled else 0.0
        v2 = self.v2 if self.isolation_enabled else 0.0
        steps = int(round(self.days / self.dt))

        history = {"time": [], "S": [], "E": [], "I": [], "R": [], "isolated": []}
        self.snapshots = []
        self._record(history, 0.0, record_frames)
        for step in range(1, steps + 1):
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(self.sigma_rate, self.gamma, v1, v2,
                                 self.isolation_duration, self.dt)
            self._record(history, step * self.dt, record_frames)

        self.history = {key: np.asarray(values) for key, values in history.items()}
        return dict(self.history)
