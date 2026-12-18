"""Spatial SEIR-type model with Brownian motion on a 2-D grid.

Each individual performs a Brownian random walk on a ``grid_size`` x
``grid_size`` square with reflecting boundaries. Susceptible individuals
near infectious individuals (within ``transmission_distance``) become
exposed with probability ``1 - (1 - beta) ** k`` where ``k`` is the number
of infectious neighbours. Isolated individuals neither move nor transmit
nor receive infection.

One call of ``step()`` corresponds to one simulated day.
"""

import math

import numpy as np

from .base import (
    check_days,
    check_non_negative,
    check_positive,
    check_time_step,
    merge_config,
)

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
    "initial_infected": 5,
    "transmission_distance": 4.0,
    "seed": None,
}


def _reflect(value, upper):
    """Reflect a coordinate back into the interval [0, upper]."""
    while value < 0.0 or value > upper:
        if value < 0.0:
            value = -value
        if value > upper:
            value = 2.0 * upper - value
    return value


def _event_occurs(rate, dt):
    """Return True with probability 1 - exp(-rate * dt)."""
    if rate <= 0.0:
        return False
    probability = 1.0 - math.exp(-rate * dt)
    return np.random.random() < probability


class Individual:
    """A single population member on the spatial grid."""

    def __init__(self, x, y, state):
        if state not in VALID_STATES:
            raise ValueError(
                f"state must be one of {VALID_STATES}, got {state!r}"
            )
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """One Brownian motion step (one day). Isolated individuals stay."""
        if self.is_isolated:
            return
        step_x, step_y = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + step_x, float(grid_size))
        self.y = _reflect(self.y + step_y, float(grid_size))

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration,
                     dt):
        """One time step of disease progression and isolation management.

        Disease progression and isolation decisions are sampled
        independently, so the isolation probability per step equals
        ``1 - exp(-v * dt)`` with v = v1 for exposed and v = v2 for
        infectious individuals.

        Parameters
        ----------
        sigma_rate : float
            Rate E -> I (per day).
        gamma : float
            Recovery rate I -> R (per day).
        v1 : float
            Isolation rate of exposed individuals (per day).
        v2 : float
            Isolation rate of infectious individuals (per day).
        isolation_duration : float
            Days an individual stays isolated before release.
        dt : float
            Time step in days; isolation_time grows by dt while isolated.
        """
        previous = self.state
        was_isolated = self.is_isolated

        # Disease progression.
        if previous == "E" and _event_occurs(sigma_rate, dt):
            self.state = "I"
        elif previous == "I" and _event_occurs(gamma, dt):
            self.state = "R"

        if was_isolated:
            # Isolation timer; release after the isolation duration.
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0
        elif previous in ("E", "I") and self.state != "R":
            rate = v1 if previous == "E" else v2
            if _event_occurs(rate, dt):
                self._isolate()

    def _isolate(self):
        """Put the individual into isolation (timer starts at zero)."""
        self.is_isolated = True
        self.isolation_time = 0.0


class SpatialBrownianModel:
    """Spatial epidemic model with Brownian motion and isolation.

    Config keys: grid_size, num_individuals, sigma, beta, sigma_rate, gamma,
    v1, v2, isolation_duration, days, dt, initial_infected,
    transmission_distance, seed. Unknown extra keys are stored as attributes.
    """

    def __init__(self, config=None):
        user_cfg = merge_config({}, config)
        cfg = merge_config(DEFAULT_CONFIG, user_cfg)

        self.grid_size = check_days(cfg["grid_size"], "grid_size")
        self.num_individuals = check_days(
            cfg["num_individuals"], "num_individuals"
        )
        self.sigma = check_non_negative("sigma", cfg["sigma"])
        self.beta = check_non_negative("beta", cfg["beta"])
        if self.beta > 1.0:
            raise ValueError(
                f"beta is a per-contact probability and must be <= 1, "
                f"got {cfg['beta']!r}"
            )
        self.sigma_rate = check_non_negative("sigma_rate", cfg["sigma_rate"])
        self.gamma = check_non_negative("gamma", cfg["gamma"])
        self.v1 = check_non_negative("v1", cfg["v1"])
        self.v2 = check_non_negative("v2", cfg["v2"])
        self.isolation_duration = check_non_negative(
            "isolation_duration", cfg["isolation_duration"]
        )
        self.days = check_days(cfg["days"])
        self.dt = check_time_step(cfg["dt"])
        initial = check_non_negative("initial_infected",
                                     cfg["initial_infected"])
        self.initial_infected = int(round(initial))
        if self.initial_infected > self.num_individuals:
            raise ValueError(
                "initial_infected cannot exceed num_individuals"
            )
        self.transmission_distance = check_positive(
            "transmission_distance", cfg["transmission_distance"]
        )

        for key, value in cfg.items():
            if key not in self.__dict__:
                setattr(self, key, value)

        if cfg["seed"] is not None:
            np.random.seed(int(cfg["seed"]))

        self.individuals = []
        self._initialize_population()

    def _initialize_population(self):
        """Place individuals uniformly at random; seed initial infections."""
        n_people = self.num_individuals
        xs = np.random.uniform(0.0, self.grid_size, n_people)
        ys = np.random.uniform(0.0, self.grid_size, n_people)
        infected = set(
            np.random.choice(
                n_people, size=self.initial_infected, replace=False
            ).tolist()
        )
        self.individuals = [
            Individual(xs[i], ys[i], "I" if i in infected else "S")
            for i in range(n_people)
        ]

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals on the grid."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step: infected susceptibles become exposed.

        Only non-isolated susceptibles and non-isolated infectious
        individuals take part. The infection decisions are made from the
        state at the start of the step.
        """
        susceptible = [
            ind for ind in self.individuals
            if ind.state == "S" and not ind.is_isolated
        ]
        infectious = [
            ind for ind in self.individuals
            if ind.state == "I" and not ind.is_isolated
        ]
        if not susceptible or not infectious or self.beta == 0.0:
            return
        sx = np.array([ind.x for ind in susceptible])
        sy = np.array([ind.y for ind in susceptible])
        ix = np.array([ind.x for ind in infectious])
        iy = np.array([ind.y for ind in infectious])
        distances = np.hypot(sx[:, None] - ix[None, :],
                             sy[:, None] - iy[None, :])
        contacts = (distances <= self.transmission_distance).sum(axis=1)
        probabilities = 1.0 - (1.0 - self.beta) ** contacts
        infected_flags = np.random.random(len(susceptible)) < probabilities
        for ind, flag in zip(susceptible, infected_flags):
            if flag:
                ind.state = "E"

    def step(self):
        """Advance the population by one day."""
        for ind in self.individuals:
            ind.move(self.sigma, self.grid_size)
        self.transmission_step()
        for ind in self.individuals:
            ind.update_state(
                self.sigma_rate, self.gamma, self.v1, self.v2,
                self.isolation_duration, self.dt,
            )

    def state_counts(self):
        """Return counts of S, E, I, R and isolated individuals."""
        counts = {state: 0 for state in VALID_STATES}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        counts["isolated"] = isolated
        return counts

    def _record(self, day, history, snapshots, record_frames):
        """Store counts (and optionally a position snapshot) for ``day``."""
        counts = self.state_counts()
        for key in ("S", "E", "I", "R", "isolated"):
            history[key].append(counts[key])
        if record_frames:
            snapshots.append({
                "day": day,
                "x": np.array([ind.x for ind in self.individuals]),
                "y": np.array([ind.y for ind in self.individuals]),
                "state": [ind.state for ind in self.individuals],
                "isolated": np.array(
                    [ind.is_isolated for ind in self.individuals],
                    dtype=bool,
                ),
            })

    def run_simulation(self, record_frames=False):
        """Run the simulation for ``days`` days.

        Parameters
        ----------
        record_frames : bool
            If True, store a position snapshot for every day in the
            ``"snapshots"`` list of the result.

        Returns
        -------
        dict
            ``"time"``, ``"S"``, ``"E"``, ``"I"``, ``"R"``, ``"isolated"``
            numpy arrays (one value per day, day 0 included) and
            ``"snapshots"`` (list of dicts; empty unless requested).
        """
        history = {key: [] for key in ("S", "E", "I", "R", "isolated")}
        snapshots = []
        self._record(0, history, snapshots, record_frames)
        for day in range(1, self.days + 1):
            self.step()
            self._record(day, history, snapshots, record_frames)
        result = {
            "time": np.arange(self.days + 1, dtype=float),
            "snapshots": snapshots,
        }
        for key, values in history.items():
            result[key] = np.array(values, dtype=float)
        return result
