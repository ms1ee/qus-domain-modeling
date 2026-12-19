"""Spatial SEIR-type model with Brownian motion and isolation strategies.

Individuals live on a square grid of side ``grid_size``. Each day they perform
a Brownian motion step (Gaussian increments with standard deviation ``sigma``)
with reflecting boundaries. Infection spreads between individuals that are
close in space, with a transmission probability that decays with distance.
Exposed and infectious individuals can be placed in isolation with rates
``v1`` (exposed) and ``v2`` (infectious) and remain isolated for
``isolation_duration`` days; isolated individuals do not move, do not
transmit and cannot be infected.
"""

import math

import numpy as np

from models.ode_utils import check_positive, merge_config, steps_per_day, to_days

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
    "kernel_scale": 1.0,
    "seed": None,
}


def _reflect(position, size):
    """Reflect a coordinate back into the interval ``[0, size]``."""
    period = 2.0 * size
    p = position % period
    if p > size:
        p = period - p
    return p


def _event_happens(rate, dt):
    """Return True if an event with per-day ``rate`` occurs in time ``dt``."""
    if rate <= 0:
        return False
    probability = 1.0 - math.exp(-rate * dt)
    return np.random.random() < probability


class Individual:
    """A single agent with a position, epidemiological state and isolation status.

    Attributes
    ----------
    x, y : float
        Coordinates on the grid.
    state : str
        One of ``"S"``, ``"E"``, ``"I"``, ``"R"``.
    is_isolated : bool
        Whether the individual is currently in isolation.
    isolation_time : float
        Days spent in the current isolation episode (the entry day counts).
    """

    def __init__(self, x, y, state):
        if state not in VALID_STATES:
            raise ValueError(f"invalid state {state!r}; expected one of {VALID_STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """Perform one Brownian motion step; isolated individuals stay put."""
        if self.is_isolated or sigma <= 0:
            return
        dx, dy = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + dx, grid_size)
        self.y = _reflect(self.y + dy, grid_size)

    def _enter_isolation(self, dt, isolation_duration):
        """Put the individual into isolation; the entry interval counts as time spent."""
        self.is_isolated = True
        self.isolation_time = dt
        if self.isolation_time >= isolation_duration:
            self._release_isolation()

    def _release_isolation(self):
        """Leave isolation and reset the isolation clock."""
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """Advance the epidemiological state and isolation status by ``dt`` days.

        Parameters
        ----------
        sigma_rate : float
            Rate of progression from E to I (per day).
        gamma : float
            Recovery rate from I to R (per day).
        v1 : float
            Isolation rate for exposed individuals (per day).
        v2 : float
            Isolation rate for infectious individuals (per day).
        isolation_duration : float
            Length of an isolation episode in days.
        dt : float
            Time step in days.
        """
        # Epidemiological progression.
        if self.state == "E" and _event_happens(sigma_rate, dt):
            self.state = "I"

        # Isolation bookkeeping.
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release_isolation()
        elif self.state == "E" and _event_happens(v1, dt):
            self._enter_isolation(dt, isolation_duration)
        elif self.state == "I" and _event_happens(v2, dt):
            self._enter_isolation(dt, isolation_duration)

        # Recovery.
        if self.state == "I" and _event_happens(gamma, dt):
            self.state = "R"
            self._release_isolation()


class SpatialBrownianModel:
    """Agent-based spatial epidemic model driven by Brownian motion.

    Every config value is also stored as an attribute with the same name.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        for key, value in cfg.items():
            setattr(self, key, value)
        self.days = to_days(self.days)
        self._validate()
        self.num_individuals = int(self.num_individuals)
        self.initial_infected = int(self.initial_infected)
        if self.seed is not None:
            np.random.seed(int(self.seed))
        self.individuals = self._initialize_population()

    def _validate(self):
        """Check parameter validity and raise ValueError on problems."""
        check_positive("grid_size", self.grid_size)
        check_positive("sigma", self.sigma, allow_zero=True)
        check_positive("beta", self.beta, allow_zero=True)
        if self.beta > 1:
            raise ValueError("beta is a probability and must lie in [0, 1]")
        check_positive("sigma_rate", self.sigma_rate, allow_zero=True)
        check_positive("gamma", self.gamma, allow_zero=True)
        check_positive("v1", self.v1, allow_zero=True)
        check_positive("v2", self.v2, allow_zero=True)
        check_positive("isolation_duration", self.isolation_duration, allow_zero=True)
        check_positive("kernel_scale", self.kernel_scale)
        if not float(self.num_individuals).is_integer() or self.num_individuals < 1:
            raise ValueError("num_individuals must be a positive integer")
        if not float(self.initial_infected).is_integer() or not (
            0 <= self.initial_infected <= self.num_individuals
        ):
            raise ValueError("initial_infected must be an integer in [0, num_individuals]")
        steps_per_day(self.dt)

    def _initialize_population(self):
        """Create individuals at uniform random positions with random infections."""
        n = self.num_individuals
        positions = np.random.uniform(0.0, self.grid_size, size=(n, 2))
        infected = set(
            np.random.choice(n, size=self.initial_infected, replace=False).tolist()
        )
        return [
            Individual(positions[k, 0], positions[k, 1], "I" if k in infected else "S")
            for k in range(n)
        ]

    def calculate_distance(self, ind1, ind2):
        """Return the Euclidean distance between two individuals."""
        return float(math.hypot(ind1.x - ind2.x, ind1.y - ind2.y))

    def transmission_step(self):
        """Perform one infection step using ``self.beta``.

        Each non-isolated susceptible individual is exposed to every non-isolated
        infectious individual with probability ``beta * exp(-d^2 / (2 k^2))``,
        where ``d`` is their distance and ``k = kernel_scale``. Infected
        susceptibles become ``"E"``. No movement or other state changes occur.
        """
        susceptible = [
            ind for ind in self.individuals if ind.state == "S" and not ind.is_isolated
        ]
        infectious = [
            ind for ind in self.individuals if ind.state == "I" and not ind.is_isolated
        ]
        if not susceptible or not infectious:
            return

        sx = np.array([ind.x for ind in susceptible])
        sy = np.array([ind.y for ind in susceptible])
        ix = np.array([ind.x for ind in infectious])
        iy = np.array([ind.y for ind in infectious])

        dx = sx[:, None] - ix[None, :]
        dy = sy[:, None] - iy[None, :]
        d2 = dx * dx + dy * dy
        kernel = np.exp(-d2 / (2.0 * self.kernel_scale ** 2))
        p_pair = np.clip(self.beta * kernel, 0.0, 1.0 - 1e-12)

        # Probability of escaping infection from all infectious individuals.
        log_escape = np.sum(np.log1p(-p_pair), axis=1)
        p_infect = -np.expm1(log_escape)

        draws = np.random.random(len(susceptible)) < p_infect
        for ind, hit in zip(susceptible, draws):
            if hit:
                ind.state = "E"

    def _record(self, day, records, snapshots):
        """Store population counts and a spatial snapshot for ``day``."""
        states = [ind.state for ind in self.individuals]
        for state in VALID_STATES:
            records[state][day] = states.count(state)
        isolated = np.array([ind.is_isolated for ind in self.individuals], dtype=bool)
        records["isolated"][day] = int(isolated.sum())
        snapshots.append(
            {
                "day": day,
                "x": np.array([ind.x for ind in self.individuals]),
                "y": np.array([ind.y for ind in self.individuals]),
                "state": np.array(states),
                "isolated": isolated,
            }
        )

    def run_simulation(self):
        """Run the agent-based simulation for ``days`` days.

        Returns
        -------
        dict
            ``"time"``, ``"S"``, ``"E"``, ``"I"``, ``"R"``, ``"isolated"`` integer
            arrays (day 0 to ``days``) and ``"snapshots"``, a list with one dict
            per day holding positions, states and isolation flags.
        """
        steps = steps_per_day(self.dt)
        sub_dt = 1.0 / steps
        records = {
            key: np.zeros(self.days + 1, dtype=int)
            for key in ("S", "E", "I", "R", "isolated")
        }
        snapshots = []
        self._record(0, records, snapshots)

        for day in range(1, self.days + 1):
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            self.transmission_step()
            for _ in range(steps):
                for ind in self.individuals:
                    ind.update_state(
                        self.sigma_rate,
                        self.gamma,
                        self.v1,
                        self.v2,
                        self.isolation_duration,
                        sub_dt,
                    )
            self._record(day, records, snapshots)

        return {
            "time": np.arange(self.days + 1),
            "S": records["S"],
            "E": records["E"],
            "I": records["I"],
            "R": records["R"],
            "isolated": records["isolated"],
            "snapshots": snapshots,
        }
