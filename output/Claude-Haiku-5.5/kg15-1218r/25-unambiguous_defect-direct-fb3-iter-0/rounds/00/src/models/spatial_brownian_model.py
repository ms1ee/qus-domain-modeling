"""Spatial epidemic model on a 2-D grid with Brownian motion of individuals.

Each individual performs a Brownian motion on a square grid. Susceptible
individuals near infectious ones (within ``transmission_distance``) may
become exposed with a probability that decreases with distance. Exposed and
infectious individuals can be placed in isolation with rates v1 and v2; an
isolated individual neither moves nor transmits, and is released after
``isolation_duration`` days.
"""

import math

import numpy as np

from .common import check_days, check_number

STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "transmission_distance": 4.0,
    "sigma_rate": 0.1,
    "gamma": 0.1,
    "v1": 1.0 / 5.0,
    "v2": 1.0 / 3.0,
    "isolation_duration": 14.0,
    "days": 100,
    "dt": 1.0,
    "initial_infected": 5,
    "seed": 2024,
}


def _rate_to_probability(rate, dt):
    """Probability of an event with the given per-day rate during a step of length dt."""
    return 1.0 - math.exp(-rate * dt)


def _reflect(position, upper):
    """Reflect a coordinate back into [0, upper] (reflecting grid boundary)."""
    while position < 0.0 or position > upper:
        if position < 0.0:
            position = -position
        if position > upper:
            position = 2.0 * upper - position
    return position


class Individual:
    """A single agent with a position, an epidemiological state and isolation status."""

    def __init__(self, x, y, state):
        if state not in STATES:
            raise ValueError(f"invalid state {state!r}; expected one of {STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """Perform one Brownian motion step; isolated individuals stay still."""
        if self.is_isolated:
            return
        step_x, step_y = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + float(step_x), grid_size)
        self.y = _reflect(self.y + float(step_y), grid_size)

    def _isolate(self):
        self.is_isolated = True
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """Advance the individual by one time step of length ``dt``.

        - Isolated individuals accumulate isolation time and are released
          once it reaches ``isolation_duration``.
        - Exposed individuals are isolated with probability v1*dt and become
          infectious with rate ``sigma_rate``.
        - Infectious individuals are isolated with probability v2*dt and
          recover with rate ``gamma``.
        """
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0

        if self.state == "E":
            if not self.is_isolated and np.random.random() < _rate_to_probability(v1, dt):
                self._isolate()
            if np.random.random() < _rate_to_probability(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if not self.is_isolated and np.random.random() < _rate_to_probability(v2, dt):
                self._isolate()
            if np.random.random() < _rate_to_probability(gamma, dt):
                self.state = "R"
                self.is_isolated = False
                self.isolation_time = 0.0


class SpatialBrownianModel:
    """Agent-based spatial SEIR-type model driven by Brownian motion."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.config = cfg
        self.grid_size = check_number("grid_size", cfg["grid_size"], allow_zero=False)
        self.num_individuals = int(check_number(
            "num_individuals", cfg["num_individuals"], allow_zero=False))
        self.sigma = check_number("sigma", cfg["sigma"])
        self.beta = check_number("beta", cfg["beta"])
        if self.beta > 1.0:
            raise ValueError("beta must lie in [0, 1] (per-contact transmission probability)")
        self.transmission_distance = check_number(
            "transmission_distance", cfg["transmission_distance"], allow_zero=False)
        self.sigma_rate = check_number("sigma_rate", cfg["sigma_rate"])
        self.gamma = check_number("gamma", cfg["gamma"])
        self.v1 = check_number("v1", cfg["v1"])
        self.v2 = check_number("v2", cfg["v2"])
        self.isolation_duration = check_number("isolation_duration", cfg["isolation_duration"])
        self.days = check_days(cfg["days"])
        self.dt = check_number("dt", cfg["dt"], allow_zero=False)
        self.initial_infected = int(check_number("initial_infected", cfg["initial_infected"]))
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.seed = cfg.get("seed")
        if self.seed is not None:
            np.random.seed(int(self.seed))
        self.current_day = 0
        self.individuals = self._initialise_population()

    def _initialise_population(self):
        """Place individuals uniformly at random; the first ones are infectious."""
        positions = np.random.uniform(0.0, self.grid_size, size=(self.num_individuals, 2))
        individuals = []
        for index in range(self.num_individuals):
            state = "I" if index < self.initial_infected else "S"
            individuals.append(Individual(positions[index, 0], positions[index, 1], state))
        return individuals

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals on the grid."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """Infect susceptibles near infectious individuals; return the number of new exposures.

        For a susceptible i and infectious j at distance d_ij, the contact
        probability is beta * max(0, 1 - d_ij / transmission_distance). The
        infection probability combines all contacts independently. Isolated
        individuals neither infect nor get infected.
        """
        susceptible = [ind for ind in self.individuals if ind.state == "S" and not ind.is_isolated]
        infectious = [ind for ind in self.individuals if ind.state == "I" and not ind.is_isolated]
        if not susceptible or not infectious:
            return 0

        s_xy = np.array([[ind.x, ind.y] for ind in susceptible])
        i_xy = np.array([[ind.x, ind.y] for ind in infectious])
        diff = s_xy[:, None, :] - i_xy[None, :, :]
        distance = np.sqrt(np.sum(diff ** 2, axis=-1))
        contact = self.beta * np.clip(1.0 - distance / self.transmission_distance, 0.0, None)
        contact = np.clip(contact, 0.0, 0.999999)
        escape = np.sum(np.log1p(-contact), axis=1)
        infection_probability = -np.expm1(escape)

        draws = np.random.random(len(susceptible))
        new_exposed = 0
        for individual, probability, draw in zip(susceptible, infection_probability, draws):
            if draw < probability:
                individual.state = "E"
                new_exposed += 1
        return new_exposed

    def step(self):
        """Advance the simulation by one day: movement, infection, state update."""
        for individual in self.individuals:
            individual.move(self.sigma, self.grid_size)
        new_exposed = self.transmission_step()
        for individual in self.individuals:
            individual.update_state(
                self.sigma_rate, self.gamma, self.v1, self.v2,
                self.isolation_duration, self.dt,
            )
        self.current_day += 1
        return new_exposed

    def _record(self, day, history, isolated_history, snapshots):
        """Store state counts and a full snapshot of positions for the given day."""
        states = [ind.state for ind in self.individuals]
        for state in STATES:
            history[state][day] = states.count(state)
        isolated = np.array([ind.is_isolated for ind in self.individuals], dtype=bool)
        isolated_history[day] = float(isolated.sum())
        snapshots.append({
            "day": day,
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "state": np.array(states),
            "isolated": isolated,
        })

    def run_simulation(self):
        """Run ``days`` steps and return counts, isolation history and snapshots.

        Returns a dict with 'time', 'S', 'E', 'I', 'R', 'isolated' arrays
        (length days + 1) and 'snapshots', a list with one dict per day.
        """
        history = {state: np.zeros(self.days + 1) for state in STATES}
        isolated_history = np.zeros(self.days + 1)
        snapshots = []
        self._record(0, history, isolated_history, snapshots)
        for day in range(1, self.days + 1):
            self.step()
            self._record(day, history, isolated_history, snapshots)
        result = {"time": np.arange(self.days + 1, dtype=float)}
        result.update(history)
        result["isolated"] = isolated_history
        result["snapshots"] = snapshots
        return result
