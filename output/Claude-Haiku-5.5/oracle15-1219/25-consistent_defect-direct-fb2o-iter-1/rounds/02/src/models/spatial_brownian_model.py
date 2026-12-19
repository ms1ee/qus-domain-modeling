"""Spatial SEIR-type model on a 2-D grid with Brownian motion and isolation.

* Individuals perform Brownian motion on a grid_size x grid_size domain
  (reflecting boundaries). Isolated individuals do not move.
* Transmission depends on spatial distance: a susceptible individual can be
  infected by any non-isolated infectious individual within
  ``distance_threshold`` grid units. Per-source probability is
  ``beta * exp(-d^2 / (2 * threshold^2))``; multiple sources combine as
  ``1 - prod(1 - p_i)``.
* Isolation: exposed individuals are isolated with rate v1, infectious ones
  with rate v2; isolation lasts ``isolation_duration`` days. Isolated
  individuals neither transmit nor receive infection.
"""

import math

import numpy as np

from .common import check_days, check_dt, check_nonnegative, check_positive, steps_per_day

STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,               # Brownian motion intensity (grid units per sqrt(day))
    "beta": 0.04,               # transmission rate (per contact)
    "sigma_rate": 0.1,          # E -> I rate (per day)
    "gamma": 0.1,               # I -> R recovery rate (per day)
    "v1": 1.0 / 5.0,            # exposed isolation rate (per day)
    "v2": 1.0 / 3.0,            # infectious isolation rate (per day)
    "isolation_duration": 14,   # days
    "days": 100,
    "dt": 1.0,
    "initial_infected": 10,
    "distance_threshold": 4.0,  # grid units
    "seed": None,
}


def _check_int(name, value, minimum):
    """Validate an integer parameter with a lower bound."""
    if isinstance(value, bool):
        raise ValueError(f"{name} must be an integer >= {minimum}, got {value!r}")
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be an integer >= {minimum}, got {value!r}") from None
    if not number.is_integer() or number < minimum:
        raise ValueError(f"{name} must be an integer >= {minimum}, got {value}")
    return int(number)


def _reflect(position, size):
    """Reflect a coordinate back into the interval [0, size]."""
    period = 2.0 * size
    folded = position % period
    if folded > size:
        folded = period - folded
    return folded


class Individual:
    """A single agent with a position, epidemiological state and isolation status."""

    def __init__(self, x, y, state):
        """Create an individual at (x, y) in the given state ("S", "E", "I" or "R")."""
        if state not in STATES:
            raise ValueError(f"state must be one of {STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """Perform one Brownian motion step; isolated individuals stay put."""
        if self.is_isolated or sigma <= 0:
            return
        dx = np.random.normal(0.0, sigma)
        dy = np.random.normal(0.0, sigma)
        self.x = _reflect(self.x + dx, grid_size)
        self.y = _reflect(self.y + dy, grid_size)

    def _isolate(self):
        """Put the individual into isolation and reset the isolation clock."""
        self.is_isolated = True
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of isolation management and state progression.

        Parameters
        ----------
        sigma_rate : float
            E -> I progression rate (per day).
        gamma : float
            I -> R recovery rate (per day).
        v1, v2 : float
            Isolation rates for exposed and infectious individuals (per day).
            A value of 0 disables isolation for that state.
        isolation_duration : float
            Length of isolation in days.
        dt : float
            Time step in days.
        """
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0

        if self.state == "E":
            if not self.is_isolated and v1 > 0 and np.random.random() < min(v1 * dt, 1.0):
                self._isolate()
            if np.random.random() < min(sigma_rate * dt, 1.0):
                self.state = "I"
        elif self.state == "I":
            if not self.is_isolated and v2 > 0 and np.random.random() < min(v2 * dt, 1.0):
                self._isolate()
            if np.random.random() < min(gamma * dt, 1.0):
                self.state = "R"
                self.is_isolated = False
                self.isolation_time = 0.0


class SpatialBrownianModel:
    """Agent-based spatial epidemic model driven by Brownian motion."""

    def __init__(self, config=None):
        """Create the model, validating every parameter.

        Raises
        ------
        ValueError
            For invalid grid, population, rate, time or threshold parameters.
        """
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
        self.config = cfg

        self.grid_size = _check_int("grid_size", cfg["grid_size"], 1)
        self.num_individuals = _check_int("num_individuals", cfg["num_individuals"], 1)
        self.initial_infected = _check_int("initial_infected", cfg["initial_infected"], 0)
        if self.initial_infected > self.num_individuals:
            raise ValueError(
                f"initial_infected ({self.initial_infected}) exceeds num_individuals "
                f"({self.num_individuals})"
            )
        self.sigma = check_nonnegative("sigma", cfg["sigma"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        if self.beta > 1:
            raise ValueError(f"beta is a per-contact probability scale and must be <= 1, got {self.beta}")
        self.sigma_rate = check_nonnegative("sigma_rate", cfg["sigma_rate"])
        self.gamma = check_nonnegative("gamma", cfg["gamma"])
        self.v1 = check_nonnegative("v1", cfg["v1"])
        self.v2 = check_nonnegative("v2", cfg["v2"])
        self.isolation_duration = check_nonnegative("isolation_duration", cfg["isolation_duration"])
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])
        self.distance_threshold = check_positive("distance_threshold", cfg["distance_threshold"])
        self.seed = cfg["seed"]

        if self.seed is not None:
            np.random.seed(int(self.seed))

        self.individuals = []
        self.history = {}
        self.snapshots = {}
        self._initialise_population()

    def _initialise_population(self):
        """Place individuals uniformly at random and seed the initial infections."""
        positions = np.random.uniform(0.0, self.grid_size, size=(self.num_individuals, 2))
        states = ["S"] * self.num_individuals
        if self.initial_infected > 0:
            seeds = np.random.choice(self.num_individuals, size=self.initial_infected, replace=False)
            for idx in seeds:
                states[int(idx)] = "I"
        self.individuals = [
            Individual(positions[idx, 0], positions[idx, 1], states[idx])
            for idx in range(self.num_individuals)
        ]

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals on the grid."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step over ``self.individuals``.

        Every susceptible, non-isolated individual is exposed to every infectious,
        non-isolated individual within ``distance_threshold``. The per-source
        probability is ``beta * exp(-d^2 / (2 * threshold^2))``; the infection
        probability combines all sources as ``1 - prod(1 - p_i)``. Newly infected
        individuals become "E" after all probabilities are evaluated, so infections
        do not chain within a single step. Returns the number of new exposures.
        """
        susceptible = [i for i in self.individuals if i.state == "S" and not i.is_isolated]
        infectious = [i for i in self.individuals if i.state == "I" and not i.is_isolated]
        if not susceptible or not infectious:
            return 0

        sx = np.array([i.x for i in susceptible])
        sy = np.array([i.y for i in susceptible])
        ix = np.array([i.x for i in infectious])
        iy = np.array([i.y for i in infectious])

        dx = sx[:, None] - ix[None, :]
        dy = sy[:, None] - iy[None, :]
        distance = np.hypot(dx, dy)
        threshold = self.distance_threshold
        pair_prob = self.beta * np.exp(-(distance ** 2) / (2.0 * threshold ** 2))
        pair_prob[distance > threshold] = 0.0
        infection_prob = 1.0 - np.prod(1.0 - pair_prob, axis=1)

        draws = np.random.random(len(susceptible))
        new_exposed = [susceptible[k] for k in np.nonzero(draws < infection_prob)[0]]
        for ind in new_exposed:
            ind.state = "E"
        return len(new_exposed)

    def _record(self, day):
        """Store counts and a position snapshot for the given day."""
        counts = {state: 0 for state in STATES}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        self.history.setdefault("time", []).append(day)
        for state in STATES:
            self.history.setdefault(state, []).append(counts[state])
        self.history.setdefault("isolated", []).append(isolated)

        codes = np.array([STATES.index(ind.state) for ind in self.individuals], dtype=np.int8)
        xs = np.array([ind.x for ind in self.individuals])
        ys = np.array([ind.y for ind in self.individuals])
        iso = np.array([ind.is_isolated for ind in self.individuals], dtype=bool)
        self.snapshots[day] = (xs, ys, codes, iso)

    def run_simulation(self):
        """Run the spatial simulation day by day.

        Each day: one transmission step, then ``steps_per_day(dt)`` sub-steps of
        state/isolation updates and Brownian movement.

        Returns
        -------
        dict
            ``"time"``, ``"S"``, ``"E"``, ``"I"``, ``"R"``, ``"isolated"`` numpy arrays.
        """
        self.history = {}
        self.snapshots = {}
        self._record(0)
        substeps = steps_per_day(self.dt)
        step_sigma = self.sigma * math.sqrt(self.dt)
        for day in range(1, self.days + 1):
            self.transmission_step()
            for _ in range(substeps):
                for ind in self.individuals:
                    ind.update_state(
                        self.sigma_rate, self.gamma, self.v1, self.v2,
                        self.isolation_duration, self.dt,
                    )
                for ind in self.individuals:
                    ind.move(step_sigma, self.grid_size)
            self._record(day)
        return {key: np.array(values) for key, values in self.history.items()}
