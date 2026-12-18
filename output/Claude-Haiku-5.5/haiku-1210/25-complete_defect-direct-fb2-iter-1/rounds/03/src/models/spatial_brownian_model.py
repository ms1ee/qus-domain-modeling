"""Spatial SEIR model with Brownian motion and isolation (PRD section 2.4)."""

import math

import numpy as np

from validation import (check_nonnegative, check_positive,
                        check_time_params, merge_config)

STATES = ("S", "E", "I", "R")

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
    "initial_infected": 5,
    "seed": None,
    "snapshot_interval": 10,
}


def _happens(rate, dt):
    """Return True with probability rate*dt (clipped to [0, 1])."""
    probability = min(1.0, max(0.0, rate * dt))
    return np.random.random() < probability


def _reflect(value, length):
    """Reflect a coordinate back into the interval [0, length]."""
    period = 2.0 * length
    folded = math.fmod(value, period)
    if folded < 0:
        folded += period
    if folded > length:
        folded = period - folded
    return folded


def _minimum_image(delta, length):
    """Map a coordinate difference onto the periodic interval [-L/2, L/2)."""
    return (delta + 0.5 * length) % length - 0.5 * length


def _coordinates(item):
    """Return (x, y) from an Individual-like object or a coordinate pair."""
    if hasattr(item, "x") and hasattr(item, "y"):
        return float(item.x), float(item.y)
    x, y = item
    return float(x), float(y)


class Individual:
    """One individual on the 2-D grid.

    Attributes:
        x, y: Coordinates.
        state: One of "S", "E", "I", "R".
        is_isolated: Whether the individual is currently isolated.
        isolation_time: Days spent in the current isolation episode.
    """

    VALID_STATES = STATES

    def __init__(self, x, y, state):
        if state not in self.VALID_STATES:
            raise ValueError(f"invalid state {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """Apply one Brownian motion step with reflecting boundaries.

        An isolated individual does not move.
        """
        if self.is_isolated:
            return
        self.x = _reflect(self.x + np.random.normal(0.0, sigma), grid_size)
        self.y = _reflect(self.y + np.random.normal(0.0, sigma), grid_size)

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """Advance the individual's disease state and isolation by one step.

        Args:
            sigma_rate: E -> I rate (per day).
            gamma: I -> R rate (per day).
            v1: Isolation rate for exposed individuals (per day).
            v2: Isolation rate for infectious individuals (per day).
            isolation_duration: Days of isolation before release.
            dt: Step length in days.
        """
        if self.state == "E":
            if _happens(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if _happens(gamma, dt):
                self.state = "R"
                self.is_isolated = False
                self.isolation_time = 0.0
                return

        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0
        elif self.state == "E" and _happens(v1, dt):
            self.is_isolated = True
            self.isolation_time = 0.0
        elif self.state == "I" and _happens(v2, dt):
            self.is_isolated = True
            self.isolation_time = 0.0


class SpatialBrownianModel:
    """Individual-based SEIR model on a 2-D periodic grid with Brownian movement.

    Distances are measured on the torus defined by the grid (minimum-image
    convention). The transmission probability between a susceptible and an
    infectious, non-isolated individual at distance d is
    ``beta * dt * exp(-d^2 / (2 sigma^2))``, combined over all infectious
    neighbours as ``1 - prod(1 - p)``.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.config = cfg
        for key, value in cfg.items():
            setattr(self, key, value)

        self.grid_size = check_positive("grid_size", self.grid_size)
        self.num_individuals = int(
            check_positive("num_individuals", self.num_individuals))
        self.sigma = check_positive("sigma", self.sigma)
        self.beta = check_nonnegative("beta", self.beta)
        self.sigma_rate = check_nonnegative("sigma_rate", self.sigma_rate)
        self.gamma = check_nonnegative("gamma", self.gamma)
        self.v1 = check_nonnegative("v1", self.v1)
        self.v2 = check_nonnegative("v2", self.v2)
        self.isolation_duration = check_nonnegative(
            "isolation_duration", self.isolation_duration)
        self.days_int, self.steps_per_day = check_time_params(self.days, self.dt)
        self.step_dt = 1.0 / self.steps_per_day
        requested = int(check_nonnegative("initial_infected",
                                          self.initial_infected))
        # A population smaller than the requested seed count is seeded with
        # every individual instead of failing.
        self.initial_infected = min(requested, self.num_individuals)
        self.snapshot_interval = int(
            check_nonnegative("snapshot_interval", self.snapshot_interval))

        if self.seed is not None:
            np.random.seed(int(self.seed))
        self.individuals = self._initialize_population()
        self.snapshots = []

    def _initialize_population(self):
        """Place individuals uniformly at random; seed initial infections."""
        count = self.num_individuals
        positions = np.random.uniform(0.0, self.grid_size, size=(count, 2))
        states = ["S"] * count
        if self.initial_infected > 0:
            chosen = np.random.choice(count, size=self.initial_infected,
                                      replace=False)
            for index in chosen:
                states[index] = "I"
        return [Individual(positions[k, 0], positions[k, 1], states[k])
                for k in range(count)]

    def calculate_distance(self, ind1, ind2):
        """Periodic (minimum-image) Euclidean distance between two individuals.

        Each argument may be an Individual or an (x, y) coordinate pair.

        Returns:
            float: The distance between the two points on the grid torus.
        """
        x1, y1 = _coordinates(ind1)
        x2, y2 = _coordinates(ind2)
        dx = _minimum_image(x1 - x2, float(self.grid_size))
        dy = _minimum_image(y1 - y2, float(self.grid_size))
        return float(math.hypot(dx, dy))

    def transmission_step(self):
        """One infection step: infected susceptibles become exposed.

        Only non-isolated infectious individuals transmit. Newly exposed
        individuals do not transmit within the same step.
        """
        susceptible = [ind for ind in self.individuals if ind.state == "S"]
        infectious = [ind for ind in self.individuals
                      if ind.state == "I" and not ind.is_isolated]
        if not susceptible or not infectious:
            return

        length = float(self.grid_size)
        sus_x = np.array([ind.x for ind in susceptible])
        sus_y = np.array([ind.y for ind in susceptible])
        inf_x = np.array([ind.x for ind in infectious])
        inf_y = np.array([ind.y for ind in infectious])

        escape = np.ones(len(susceptible))
        chunk = 512  # bounds the size of the pairwise distance matrix
        for start in range(0, len(susceptible), chunk):
            stop = start + chunk
            dx = _minimum_image(sus_x[start:stop, None] - inf_x[None, :], length)
            dy = _minimum_image(sus_y[start:stop, None] - inf_y[None, :], length)
            d2 = dx * dx + dy * dy
            prob = self.beta * self.step_dt * np.exp(-d2 / (2.0 * self.sigma ** 2))
            prob = np.clip(prob, 0.0, 1.0)
            escape[start:stop] = np.prod(1.0 - prob, axis=1)

        infect_prob = 1.0 - escape
        hits = np.random.random(len(susceptible)) < infect_prob
        for individual, hit in zip(susceptible, hits):
            if hit:
                individual.state = "E"

    def _counts(self):
        """Return state counts and the number of isolated individuals."""
        counts = {state: 0 for state in STATES}
        isolated = 0
        for individual in self.individuals:
            counts[individual.state] += 1
            if individual.is_isolated:
                isolated += 1
        return counts, isolated

    def _take_snapshot(self, day):
        """Store positions and states for animation frames if due."""
        if self.snapshot_interval <= 0 or day % self.snapshot_interval != 0:
            return
        self.snapshots.append({
            "day": day,
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "states": np.array([ind.state for ind in self.individuals]),
            "isolated": np.array([ind.is_isolated for ind in self.individuals]),
        })

    def run_simulation(self):
        """Run the individual-based simulation.

        Returns:
            dict: "time" (days), "S", "E", "I", "R" counts, "isolated" counts
            (one value per step), and "snapshots" (list of frame data taken
            every ``snapshot_interval`` days).
        """
        self.snapshots = []
        total_steps = self.days_int * self.steps_per_day
        counts, isolated = self._counts()
        history = {state: [counts[state]] for state in STATES}
        isolated_history = [isolated]
        self._take_snapshot(0)
        move_sigma = self.sigma * math.sqrt(self.step_dt)

        for step in range(1, total_steps + 1):
            self.transmission_step()
            for individual in self.individuals:
                individual.update_state(self.sigma_rate, self.gamma, self.v1,
                                        self.v2, self.isolation_duration,
                                        self.step_dt)
            for individual in self.individuals:
                individual.move(move_sigma, self.grid_size)

            counts, isolated = self._counts()
            for state in STATES:
                history[state].append(counts[state])
            isolated_history.append(isolated)
            if step % self.steps_per_day == 0:
                self._take_snapshot(step // self.steps_per_day)

        result = {
            "time": np.arange(total_steps + 1) * self.step_dt,
            "isolated": np.array(isolated_history, dtype=float),
            "snapshots": list(self.snapshots),
        }
        for state in STATES:
            result[state] = np.array(history[state], dtype=float)
        return result
