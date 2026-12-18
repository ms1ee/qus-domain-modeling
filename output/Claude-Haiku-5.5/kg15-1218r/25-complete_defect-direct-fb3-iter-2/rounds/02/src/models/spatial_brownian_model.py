"""Spatial SEIR model with Brownian motion and isolation strategies.

Individuals live on a square grid of side ``grid_size``. Each day they move
by an isotropic Brownian step (standard deviation ``sigma`` per day, reflected
at the boundaries). Infection of a susceptible individual by an infectious,
non-isolated individual occurs with per-contact probability
``beta * exp(-d / sigma)``, where d is their distance. Exposed and infectious
individuals may be placed in isolation (rates v1 and v2 per day), during which
they stop moving and stop transmitting for ``isolation_duration`` days.
"""

import math

import numpy as np

from models.common import check_rates, check_time, get_float, merge_config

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
    "seed": None,
}


def _reflect(value, upper):
    """Reflect a coordinate back into the interval [0, upper]."""
    period = 2.0 * upper
    value = math.fmod(value, period)
    if value < 0.0:
        value += period
    if value > upper:
        value = period - value
    return value


class Individual:
    """A single person on the spatial grid."""

    def __init__(self, x, y, state="S"):
        if state not in VALID_STATES:
            raise ValueError(f"Invalid state {state!r}; expected one of {VALID_STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """Perform one Brownian motion step. Isolated individuals do not move."""
        if self.is_isolated or sigma <= 0.0:
            return
        step_x, step_y = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + step_x, grid_size)
        self.y = _reflect(self.y + step_y, grid_size)

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """Advance isolation status and disease progression by one time step.

        Args:
            sigma_rate: E -> I rate (per day).
            gamma: I -> R recovery rate (per day).
            v1: exposed isolation rate (per day).
            v2: infectious isolation rate (per day).
            isolation_duration: days an individual stays in isolation.
            dt: time step in days.
        """
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release()

        if self.state == "E":
            if not self.is_isolated and np.random.random() < v1 * dt:
                self._isolate()
            if np.random.random() < sigma_rate * dt:
                self.state = "I"
        elif self.state == "I":
            if not self.is_isolated and np.random.random() < v2 * dt:
                self._isolate()
            if np.random.random() < gamma * dt:
                self.state = "R"
                self._release()

    def _isolate(self):
        self.is_isolated = True
        self.isolation_time = 0.0

    def _release(self):
        self.is_isolated = False
        self.isolation_time = 0.0


class SpatialBrownianModel:
    """Agent-based spatial SEIR model driven by Brownian motion."""

    def __init__(self, config=None):
        self.config = merge_config(DEFAULT_CONFIG, config)
        cfg = self.config
        self.grid_size = get_float(cfg, "grid_size")
        self.num_individuals = int(get_float(cfg, "num_individuals"))
        self.sigma = get_float(cfg, "sigma")
        self.beta = get_float(cfg, "beta")
        self.sigma_rate = get_float(cfg, "sigma_rate")
        self.gamma = get_float(cfg, "gamma")
        self.v1 = get_float(cfg, "v1")
        self.v2 = get_float(cfg, "v2")
        self.isolation_duration = get_float(cfg, "isolation_duration")
        self.dt = get_float(cfg, "dt")
        self.days = check_time(get_float(cfg, "days"), self.dt)
        # The default number of initial infections must not exceed the population
        # size; an explicitly configured value is validated strictly.
        if config is None or "initial_infected" not in config:
            default_infected = int(get_float(cfg, "initial_infected"))
            self.initial_infected = min(default_infected, self.num_individuals)
        else:
            self.initial_infected = int(get_float(cfg, "initial_infected"))
        self.seed = cfg.get("seed")
        self._validate()
        if self.seed is not None:
            np.random.seed(int(self.seed))
        self.time = 0.0
        self.individuals = self._create_population()

    def _validate(self):
        """Check geometry, population and rate parameters."""
        if self.grid_size <= 0:
            raise ValueError("grid_size must be positive")
        if self.num_individuals <= 0:
            raise ValueError("num_individuals must be positive")
        if not 0 <= self.initial_infected <= self.num_individuals:
            raise ValueError("initial_infected must lie between 0 and num_individuals")
        if self.sigma <= 0:
            raise ValueError("sigma (Brownian intensity) must be positive")
        check_rates({"sigma": self.sigma, "beta": self.beta, "sigma_rate": self.sigma_rate,
                     "gamma": self.gamma, "v1": self.v1, "v2": self.v2,
                     "isolation_duration": self.isolation_duration})
        for name in ("beta", "sigma_rate", "gamma", "v1", "v2"):
            if getattr(self, name) > 1.0:
                raise ValueError(f"{name} is a per-step probability and must not exceed 1")

    def _create_population(self):
        """Place individuals uniformly at random and infect a random subset."""
        n = self.num_individuals
        positions = np.random.uniform(0.0, self.grid_size, size=(n, 2))
        infected_ids = set(np.random.choice(n, size=self.initial_infected,
                                            replace=False).tolist())
        return [
            Individual(positions[i, 0], positions[i, 1], "I" if i in infected_ids else "S")
            for i in range(n)
        ]

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """Infect susceptible individuals exposed to infectious, non-isolated individuals.

        Per-contact probability is beta * exp(-d / sigma). A susceptible
        individual is infected with probability 1 - prod(1 - p_contact) over all
        infectious contacts. Newly infected individuals move to state "E".

        Returns:
            int: number of new infections in this step.
        """
        infectious = [ind for ind in self.individuals
                      if ind.state == "I" and not ind.is_isolated]
        susceptible = [ind for ind in self.individuals if ind.state == "S"]
        if not infectious or not susceptible or self.beta == 0.0:
            return 0

        src = np.array([[ind.x, ind.y] for ind in infectious], dtype=float)
        tgt = np.array([[ind.x, ind.y] for ind in susceptible], dtype=float)
        infected_mask = np.zeros(len(susceptible), dtype=bool)
        chunk = 512  # process susceptibles in blocks to bound memory use
        for start in range(0, len(susceptible), chunk):
            block = tgt[start:start + chunk]
            dx = block[:, 0][:, None] - src[:, 0][None, :]
            dy = block[:, 1][:, None] - src[:, 1][None, :]
            distance = np.sqrt(dx * dx + dy * dy)
            contact = np.clip(self.beta * np.exp(-distance / self.sigma), 0.0, 1.0)
            p_infection = 1.0 - np.prod(1.0 - contact, axis=1)
            infected_mask[start:start + chunk] = (
                np.random.random(block.shape[0]) < p_infection)

        new_ids = np.flatnonzero(infected_mask)
        for idx in new_ids:
            susceptible[idx].state = "E"
        return int(new_ids.size)

    def step(self):
        """Advance the system by one time step: infection, movement, progression."""
        new_infections = self.transmission_step()
        move_sigma = self.sigma * math.sqrt(self.dt)
        for ind in self.individuals:
            ind.move(move_sigma, self.grid_size)
        for ind in self.individuals:
            ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                             self.isolation_duration, self.dt)
        self.time += self.dt
        return new_infections

    def _append_record(self, history, new_infections):
        """Record state counts for the current time."""
        counts = dict.fromkeys(VALID_STATES, 0)
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        history["time"].append(self.time)
        for state in VALID_STATES:
            history[state].append(counts[state])
        history["isolated"].append(isolated)
        history["new_infections"].append(new_infections)

    def run_simulation(self, callback=None):
        """Run the spatial simulation.

        Args:
            callback: optional callable ``callback(time, model)`` invoked
                before the first step and after every step (used for frames).

        Returns:
            dict of numpy arrays: "time", "S", "E", "I", "R", "isolated"
            (number of isolated individuals) and "new_infections".
        """
        n_steps = int(round(self.days / self.dt))
        history = {key: [] for key in ("time", "S", "E", "I", "R",
                                       "isolated", "new_infections")}
        self._append_record(history, 0)
        if callback is not None:
            callback(self.time, self)
        for _ in range(n_steps):
            new_infections = self.step()
            self._append_record(history, new_infections)
            if callback is not None:
                callback(self.time, self)
        return {key: np.asarray(values, dtype=float) for key, values in history.items()}
