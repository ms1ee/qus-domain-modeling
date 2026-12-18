"""Spatial SEIR model with Brownian motion on a 2-D grid.

Individuals perform Brownian motion on a square grid with reflecting
boundaries. Infection passes from an infectious individual (and, optionally,
from exposed individuals scaled by ``exposed_infectiousness``) to a
susceptible one with probability

    p = 1 - prod_j (1 - beta * w_j * exp(-d_j^2 / (2 * CONTACT_SCALE^2)))

where d_j is the distance to source j and w_j its infectiousness weight.
Isolated individuals neither move nor transmit or receive infection.
"""

import math
from dataclasses import dataclass

import numpy as np

from models._ode import merge_config, steps_per_day
from validation import (check_non_negative, check_positive, check_positive_int,
                        check_time_step)

CONTACT_SCALE = 1.0
VALID_STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "sigma_rate": 0.2,
    "gamma": 0.1,
    "v1": 1.0 / 5.0,
    "v2": 1.0 / 3.0,
    "isolation_duration": 14,
    "days": 100,
    "dt": 1.0,
    "initial_infected": 10,
    "exposed_infectiousness": 0.0,
    "seed": 42,
}


@dataclass(frozen=True)
class IsolationStrategy:
    """A named isolation policy (rates of isolating exposed and infectious people)."""

    name: str
    exposed_isolation_rate: float
    infectious_isolation_rate: float
    isolation_duration_days: int

    def __post_init__(self):
        """Validate the strategy parameters.

        Raises:
            ValueError: If a rate is negative or the duration is not positive.
        """
        check_non_negative("exposed_isolation_rate", self.exposed_isolation_rate)
        check_non_negative("infectious_isolation_rate", self.infectious_isolation_rate)
        check_positive_int("isolation_duration_days", self.isolation_duration_days)

    def apply_to(self, config):
        """Return a copy of a spatial configuration with this strategy applied."""
        updated = dict(config)
        updated["v1"] = self.exposed_isolation_rate
        updated["v2"] = self.infectious_isolation_rate
        updated["isolation_duration"] = self.isolation_duration_days
        return updated


STANDARD_STRATEGIES = (
    IsolationStrategy("no_isolation", 0.0, 0.0, 14),
    IsolationStrategy("exposed_isolation", 1.0 / 5.0, 0.0, 14),
    IsolationStrategy("infectious_isolation", 0.0, 1.0 / 3.0, 14),
    IsolationStrategy("combined_isolation", 1.0 / 5.0, 1.0 / 3.0, 14),
)


def _reflect(position, size):
    """Reflect a coordinate back into [0, size] (reflecting boundary)."""
    period = 2.0 * size
    position = math.fmod(position, period)
    if position < 0.0:
        position += period
    if position > size:
        position = period - position
    return min(max(position, 0.0), size)


def _probability(rate, dt):
    """Convert a per-day rate into a per-step probability."""
    return min(1.0, max(0.0, rate * dt))


class Individual:
    """A single person with a position, an epidemiological state and isolation status."""

    def __init__(self, x, y, state):
        """Create an individual.

        Args:
            x: x-coordinate on the grid.
            y: y-coordinate on the grid.
            state: One of "S", "E", "I", "R".

        Raises:
            ValueError: If the state is not valid.
        """
        if state not in VALID_STATES:
            raise ValueError(f"invalid state {state!r}; expected one of {VALID_STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """Perform one Brownian motion step (one day).

        Isolated individuals do not move.

        Args:
            sigma: Standard deviation of each coordinate increment.
            grid_size: Side length of the square domain.
        """
        if self.is_isolated:
            return
        step_x, step_y = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + step_x, grid_size)
        self.y = _reflect(self.y + step_y, grid_size)

    def start_isolation(self):
        """Place the individual in isolation and reset the isolation timer."""
        self.is_isolated = True
        self.isolation_time = 0.0

    def end_isolation(self):
        """Release the individual from isolation."""
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """Advance the individual's state and isolation by one time step.

        Args:
            sigma_rate: Rate of progression E -> I (per day).
            gamma: Recovery rate I -> R (per day).
            v1: Isolation rate for exposed individuals (per day).
            v2: Isolation rate for infectious individuals (per day).
            isolation_duration: Isolation length in days.
            dt: Time step in days; the isolation timer grows by dt per call.
        """
        if self.state == "S":
            return
        if self.state == "R":
            if self.is_isolated:
                self.end_isolation()
            return

        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.end_isolation()
        else:
            isolation_rate = v1 if self.state == "E" else v2
            if np.random.random() < _probability(isolation_rate, dt):
                self.start_isolation()

        if self.state == "E":
            if np.random.random() < _probability(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if np.random.random() < _probability(gamma, dt):
                self.state = "R"
                self.end_isolation()


class SpatialBrownianModel:
    """Agent-based SEIR model with spatial Brownian motion and isolation."""

    def __init__(self, config=None):
        """Create the model and place the individuals.

        Args:
            config: Optional dictionary with keys grid_size, num_individuals,
                sigma, beta, sigma_rate, gamma, v1, v2, isolation_duration,
                days, dt, initial_infected. Optional extra keys:
                exposed_infectiousness (default 0) and seed (default 42,
                ``None`` disables seeding).

        Raises:
            ValueError: If a parameter is invalid.
        """
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.grid_size = check_positive("grid_size", cfg["grid_size"])
        self.num_individuals = check_positive_int("num_individuals", cfg["num_individuals"])
        self.sigma = check_non_negative("sigma", cfg["sigma"])
        self.beta = check_non_negative("beta", cfg["beta"])
        self.sigma_rate = check_non_negative("sigma_rate", cfg["sigma_rate"])
        self.gamma = check_non_negative("gamma", cfg["gamma"])
        self.v1 = check_non_negative("v1", cfg["v1"])
        self.v2 = check_non_negative("v2", cfg["v2"])
        self.isolation_duration = check_non_negative(
            "isolation_duration", cfg["isolation_duration"])
        self.days = check_positive_int("days", cfg["days"])
        self.dt = check_time_step(cfg["dt"])
        self.initial_infected = int(
            check_non_negative("initial_infected", cfg["initial_infected"]))
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.exposed_infectiousness = check_non_negative(
            "exposed_infectiousness", cfg["exposed_infectiousness"])
        self.seed = None if cfg["seed"] is None else int(cfg["seed"])
        steps_per_day(self.dt)
        if self.seed is not None:
            np.random.seed(self.seed)
        self.individuals = self._initialize_individuals()

    def _initialize_individuals(self):
        """Place individuals uniformly at random and infect a random subset."""
        count = self.num_individuals
        positions = np.random.uniform(0.0, self.grid_size, size=(count, 2))
        infected = set(np.random.choice(count, size=self.initial_infected,
                                        replace=False).tolist())
        return [
            Individual(positions[i, 0], positions[i, 1], "I" if i in infected else "S")
            for i in range(count)
        ]

    def calculate_distance(self, ind1, ind2):
        """Return the Euclidean distance between two individuals."""
        return float(math.hypot(ind1.x - ind2.x, ind1.y - ind2.y))

    def transmission_step(self):
        """Run one infection step over the population.

        Susceptible, non-isolated individuals become "E" with a probability
        determined by the distances to infectious (and optionally exposed)
        non-isolated individuals. No movement or other state changes occur.

        Returns:
            int: Number of new exposures in this step.
        """
        sources = []
        weights = []
        for ind in self.individuals:
            if ind.is_isolated:
                continue
            if ind.state == "I":
                sources.append(ind)
                weights.append(1.0)
            elif ind.state == "E" and self.exposed_infectiousness > 0.0:
                sources.append(ind)
                weights.append(self.exposed_infectiousness)
        targets = [ind for ind in self.individuals
                   if ind.state == "S" and not ind.is_isolated]
        if not sources or not targets:
            return 0

        source_xy = np.array([[s.x, s.y] for s in sources])
        source_weight = np.array(weights)
        new_exposures = 0
        for target in targets:
            distance = np.hypot(source_xy[:, 0] - target.x, source_xy[:, 1] - target.y)
            per_source = np.clip(
                self.beta * source_weight
                * np.exp(-distance ** 2 / (2.0 * CONTACT_SCALE ** 2)),
                0.0, 1.0)
            p_infection = 1.0 - float(np.prod(1.0 - per_source))
            if np.random.random() < p_infection:
                target.state = "E"
                new_exposures += 1
        return new_exposures

    def update_states(self):
        """Advance every individual's state and isolation by one time step."""
        for ind in self.individuals:
            ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                             self.isolation_duration, self.dt)

    def move_all(self):
        """Apply one Brownian motion step to every individual."""
        for ind in self.individuals:
            ind.move(self.sigma, self.grid_size)

    def _record(self, day, positions, states, isolated, counts):
        """Store positions, states and counts for one day."""
        for k, ind in enumerate(self.individuals):
            positions[day, k, 0] = ind.x
            positions[day, k, 1] = ind.y
            states[day, k] = ind.state
            isolated[day, k] = ind.is_isolated
        for state in VALID_STATES:
            counts[state][day] = np.count_nonzero(states[day] == state)

    def run_simulation(self):
        """Run the spatial simulation for ``days`` days.

        Returns:
            dict: Keys "time", "S", "E", "I", "R" and "isolated" (daily counts,
            numpy arrays), "ever_infected" (n - S), "positions" (array of
            shape (days+1, n, 2)), "states" (array of shape (days+1, n) with
            state letters) and "isolated_mask" (boolean array (days+1, n)).
        """
        total = self.days + 1
        n = self.num_individuals
        positions = np.zeros((total, n, 2))
        states = np.empty((total, n), dtype="<U1")
        isolated = np.zeros((total, n), dtype=bool)
        counts = {state: np.zeros(total) for state in VALID_STATES}
        steps = steps_per_day(self.dt)

        self._record(0, positions, states, isolated, counts)
        for day in range(1, total):
            for _ in range(steps):
                self.transmission_step()
                self.update_states()
            self.move_all()
            self._record(day, positions, states, isolated, counts)

        result = {
            "time": np.arange(total, dtype=float),
            "S": counts["S"],
            "E": counts["E"],
            "I": counts["I"],
            "R": counts["R"],
            "isolated": isolated.sum(axis=1).astype(float),
            "positions": positions,
            "states": states,
            "isolated_mask": isolated,
        }
        result["ever_infected"] = float(n) - result["S"]
        return result
