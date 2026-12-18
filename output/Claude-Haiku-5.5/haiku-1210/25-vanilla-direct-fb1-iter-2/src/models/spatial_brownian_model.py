"""Spatial agent-based SEIR model with Brownian motion and isolation.

Individuals live on a square grid ``[0, grid_size] x [0, grid_size]``.  Each step:
1. every non-isolated individual performs a Brownian motion move (reflecting walls);
2. susceptible individuals may be infected by nearby infectious individuals, with a
   probability that decreases linearly with distance up to ``transmission_distance``;
3. every individual progresses through E -> I -> R, and exposed/infectious
   individuals may be placed into isolation for ``isolation_duration`` days.

One step corresponds to ``dt`` days.  The Brownian displacement per step is
N(0, sigma^2) in each coordinate.
"""

import math

import numpy as np

from validation import (
    require_finite_number,
    require_non_negative,
    require_positive,
    require_probability,
    require_rate,
    validate_time_parameters,
)

STATES = ("S", "E", "I", "R")

DEFAULT_SPATIAL_CONFIG = {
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
    "days": 100,
    "dt": 1.0,
    "initial_infected": 10,
    "seed": 42,
}


def _reflect(position, upper):
    """Reflect a coordinate back into [0, upper] at the grid boundary."""
    while position < 0.0 or position > upper:
        if position < 0.0:
            position = -position
        if position > upper:
            position = 2.0 * upper - position
    return position


def _event(rate, dt):
    """Return True with probability rate*dt (clipped to 1)."""
    if rate <= 0.0:
        return False
    return np.random.random() < min(1.0, rate * dt)


class Individual:
    """A single agent with a position, a disease state and an isolation status."""

    def __init__(self, x, y, state="S"):
        if state not in STATES:
            raise ValueError(f"invalid individual state {state!r}; expected one of {STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """One Brownian motion step; isolated individuals do not move."""
        if self.is_isolated:
            return
        step = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + step[0], grid_size)
        self.y = _reflect(self.y + step[1], grid_size)

    def _start_isolation(self):
        """Put the individual into isolation."""
        self.is_isolated = True
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression and isolation management.

        * E -> I with probability sigma_rate*dt.
        * I -> R with probability gamma*dt (recovered individuals leave isolation).
        * Exposed individuals are isolated with probability v1*dt.
        * Infectious individuals are isolated with probability v2*dt.
        * While isolated, isolation_time grows by dt; release happens after
          isolation_duration days.
        """
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0

        if self.state == "E":
            if not self.is_isolated and _event(v1, dt):
                self._start_isolation()
            if _event(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if not self.is_isolated and _event(v2, dt):
                self._start_isolation()
            if _event(gamma, dt):
                self.state = "R"
                self.is_isolated = False
                self.isolation_time = 0.0


class SpatialBrownianModel:
    """Agent-based spatial SEIR model driven by Brownian motion."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_SPATIAL_CONFIG)
        if config:
            cfg.update(config)
        self.config = cfg
        for key, value in cfg.items():
            setattr(self, key, value)
        self._validate()
        if self.seed is not None:
            np.random.seed(int(self.seed))
        self.individuals = self._create_population()
        self.results = None

    def _validate(self):
        """Validate configuration values; raises ValueError describing the first problem."""
        self.grid_size = require_positive("grid_size", self.grid_size)
        count = require_finite_number("num_individuals", self.num_individuals)
        if count < 1 or count != int(count):
            raise ValueError(f"num_individuals must be a positive integer, got {self.num_individuals}")
        self.num_individuals = int(count)
        self.sigma = require_non_negative("Brownian motion intensity sigma", self.sigma)
        self.beta = require_probability("transmission rate beta", self.beta)
        self.transmission_distance = require_positive(
            "transmission distance threshold", self.transmission_distance
        )
        self.sigma_rate = require_rate("E->I rate sigma_rate", self.sigma_rate)
        self.gamma = require_rate("recovery rate gamma", self.gamma)
        self.v1 = require_rate("exposed isolation rate v1", self.v1)
        self.v2 = require_rate("infectious isolation rate v2", self.v2)
        self.isolation_duration = require_non_negative(
            "isolation duration", self.isolation_duration
        )
        self.days, self.dt = validate_time_parameters(self.days, self.dt)
        infected = require_finite_number("initial_infected", self.initial_infected)
        if infected < 0 or infected > self.num_individuals or infected != int(infected):
            raise ValueError(
                "initial_infected must be an integer between 0 and num_individuals, "
                f"got {self.initial_infected}"
            )
        self.initial_infected = int(infected)

    def _create_population(self):
        """Place individuals uniformly at random; the first random picks are infectious."""
        n = self.num_individuals
        xs = np.random.uniform(0.0, float(self.grid_size), n)
        ys = np.random.uniform(0.0, float(self.grid_size), n)
        infected = set(
            np.random.choice(n, self.initial_infected, replace=False).tolist()
        )
        return [
            Individual(xs[i], ys[i], "I" if i in infected else "S") for i in range(n)
        ]

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals on the grid."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step: infected susceptibles become exposed ("E").

        For each susceptible individual the probability of infection is
        ``1 - prod_j(1 - p_j)`` where ``p_j = beta * max(0, 1 - d_j / threshold)``
        over all non-isolated infectious individuals j at distance d_j.
        Isolated individuals neither transmit nor receive infection.

        Returns the number of new exposures.
        """
        susceptible = [i for i in self.individuals if i.state == "S" and not i.is_isolated]
        infectious = [i for i in self.individuals if i.state == "I" and not i.is_isolated]
        if not susceptible or not infectious:
            return 0
        s_pos = np.array([[i.x, i.y] for i in susceptible], dtype=float)
        i_pos = np.array([[i.x, i.y] for i in infectious], dtype=float)
        dx = s_pos[:, 0:1] - i_pos[:, 0][None, :]
        dy = s_pos[:, 1:2] - i_pos[:, 1][None, :]
        dist = np.hypot(dx, dy)
        contact = np.clip(1.0 - dist / self.transmission_distance, 0.0, None)
        p_pair = self.beta * contact
        p_infection = 1.0 - np.prod(1.0 - p_pair, axis=1)
        draws = np.random.random(len(susceptible)) < p_infection
        new_exposed = 0
        for individual, infected in zip(susceptible, draws):
            if infected:
                individual.state = "E"
                new_exposed += 1
        return new_exposed

    def step(self):
        """Advance the system by one time step (movement, infection, state update)."""
        for individual in self.individuals:
            individual.move(self.sigma, self.grid_size)
        self.transmission_step()
        for individual in self.individuals:
            individual.update_state(
                self.sigma_rate, self.gamma, self.v1, self.v2, self.isolation_duration, self.dt
            )

    def state_counts(self):
        """Return counts of S, E, I, R and isolated individuals."""
        states = [i.state for i in self.individuals]
        return {
            "S": states.count("S"),
            "E": states.count("E"),
            "I": states.count("I"),
            "R": states.count("R"),
            "isolated": sum(1 for i in self.individuals if i.is_isolated),
        }

    def _snapshot(self, step):
        """Return positions and states of all individuals at a given step."""
        return {
            "step": step,
            "time": step * self.dt,
            "x": np.array([i.x for i in self.individuals]),
            "y": np.array([i.y for i in self.individuals]),
            "state": np.array([i.state for i in self.individuals]),
            "isolated": np.array([i.is_isolated for i in self.individuals], dtype=bool),
        }

    def run_simulation(self, snapshot_interval=0):
        """Run the simulation for ``days`` days.

        Returns a dictionary with arrays ``time``, ``S``, ``E``, ``I``, ``R``,
        ``isolated`` (one value per step, including step 0) and ``snapshots``
        (a list of snapshot dictionaries taken every ``snapshot_interval`` steps).
        """
        self._validate()
        n_steps = int(round(self.days / self.dt))
        history = {"S": [], "E": [], "I": [], "R": [], "isolated": []}
        times = []
        snapshots = []

        def record(step):
            counts = self.state_counts()
            for key in history:
                history[key].append(counts[key])
            times.append(step * self.dt)
            if snapshot_interval > 0 and step % snapshot_interval == 0:
                snapshots.append(self._snapshot(step))

        record(0)
        for step in range(1, n_steps + 1):
            self.step()
            record(step)

        self.results = {
            "time": np.array(times, dtype=float),
            "S": np.array(history["S"], dtype=float),
            "E": np.array(history["E"], dtype=float),
            "I": np.array(history["I"], dtype=float),
            "R": np.array(history["R"], dtype=float),
            "isolated": np.array(history["isolated"], dtype=float),
            "snapshots": snapshots,
        }
        return self.results
