"""Spatial SEIR-type model with Brownian motion and isolation strategies.

Individuals live on a square grid of side ``grid_size``.  Each day they perform
a two-dimensional Brownian step (Gaussian increments with standard deviation
``sigma``, reflected at the walls).  Infection spreads between infectious and
susceptible individuals that are within ``transmission_distance`` grid units:

    p(d) = beta * (1 - d / transmission_distance)   for d <= transmission_distance

Individuals can be placed in isolation: exposed individuals with rate v1 and
infectious individuals with rate v2.  Isolated individuals do not move, do not
transmit and cannot be infected, and they are released after
``isolation_duration`` days.
"""

import math

import numpy as np

from validation import (
    check_nonnegative,
    check_positive,
    check_range,
    check_timing,
    is_real,
    raise_if_errors,
)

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
    "days": 160,
    "dt": 1.0,
    "initial_infected": 5,
    "transmission_distance": 4.0,
    "isolation_enabled": True,
    "seed": None,
    "frame_interval": 5,
}


def _probability(rate, dt):
    """Probability of at least one Poisson event in a step of length dt."""
    return 1.0 - math.exp(-rate * dt)


def _reflect(value, length):
    """Reflect a coordinate back into [0, length] (reflecting walls)."""
    if length <= 0:
        return 0.0
    period = 2.0 * length
    value = math.fmod(value, period)
    if value < 0:
        value += period
    if value > length:
        value = period - value
    return value


class Individual:
    """A single person on the grid."""

    VALID_STATES = ("S", "E", "I", "R")

    def __init__(self, x, y, state):
        if state not in self.VALID_STATES:
            raise ValueError(f"invalid individual state {state!r}; expected S, E, I or R")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """One Brownian motion step (one day). Isolated individuals stay put."""
        if self.is_isolated:
            return
        step_x, step_y = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + step_x, grid_size)
        self.y = _reflect(self.y + step_y, grid_size)

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression and isolation management.

        Parameters
        ----------
        sigma_rate : float   E -> I rate.
        gamma : float        I -> R rate.
        v1 : float           isolation rate for exposed individuals.
        v2 : float           isolation rate for infectious individuals.
        isolation_duration : float  days an isolation lasts.
        dt : float           time step.
        """
        # 1) Advance the timer of individuals already in isolation.
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0

        # 2) Disease progression (E -> I, I -> R).
        if self.state == "E":
            if np.random.random() < _probability(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if np.random.random() < _probability(gamma, dt):
                self.state = "R"
                self.is_isolated = False
                self.isolation_time = 0.0

        # 3) New isolation for exposed / infectious individuals.
        if not self.is_isolated and self.state in ("E", "I"):
            rate = v1 if self.state == "E" else v2
            if rate > 0 and np.random.random() < _probability(rate, dt):
                self.is_isolated = True
                self.isolation_time = 0.0


def validate_spatial_config(cfg):
    """Return a list of parameter errors for the spatial model configuration."""
    errors = check_positive("grid_size", cfg["grid_size"])

    n = cfg["num_individuals"]
    if not is_real(n) or n < 1 or int(n) != n:
        errors.append(f"invalid num_individuals: {n!r} (must be a positive integer)")

    init = cfg["initial_infected"]
    if not is_real(init) or init < 0 or int(init) != init:
        errors.append(f"invalid initial_infected: {init!r} (must be a non-negative integer)")
    elif is_real(n) and init > n:
        errors.append(f"invalid initial_infected: {init} exceeds num_individuals={n}")

    for name in ("sigma", "sigma_rate", "gamma", "v1", "v2",
                 "isolation_duration", "transmission_distance"):
        errors += check_nonnegative(name, cfg[name])

    beta_errors = check_nonnegative("beta", cfg["beta"])
    errors += beta_errors or check_range("beta", cfg["beta"], 0.0, 1.0)

    errors += check_timing(cfg["days"], cfg["dt"])
    return errors


class SpatialBrownianModel:
    """Agent-based spatial transmission model driven by Brownian motion."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        raise_if_errors(validate_spatial_config(cfg), "spatial")
        for key, value in cfg.items():
            setattr(self, key, value)
        self.grid_size = float(cfg["grid_size"])
        self.num_individuals = int(cfg["num_individuals"])
        self.initial_infected = int(cfg["initial_infected"])
        self.days = int(round(cfg["days"]))
        if self.seed is not None:
            np.random.seed(int(self.seed))
        self.individuals = self._create_individuals()
        self.history = None
        self.snapshots = []

    def _create_individuals(self):
        """Place individuals uniformly at random; a random subset is infectious."""
        n = self.num_individuals
        xs = np.random.uniform(0.0, self.grid_size, n)
        ys = np.random.uniform(0.0, self.grid_size, n)
        infected = set(
            np.random.choice(n, size=self.initial_infected, replace=False).tolist()
        )
        return [
            Individual(xs[i], ys[i], "I" if i in infected else "S") for i in range(n)
        ]

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals (grid units)."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step: infected susceptibles become exposed ("E").

        Only non-isolated infectious individuals transmit and only non-isolated
        susceptibles can be infected.  All infection decisions are made from the
        state at the start of the step, then applied simultaneously.
        """
        radius = float(self.transmission_distance)
        if self.beta <= 0 or radius <= 0:
            return
        susceptible = [i for i in self.individuals if i.state == "S" and not i.is_isolated]
        infectious = [i for i in self.individuals if i.state == "I" and not i.is_isolated]
        if not susceptible or not infectious:
            return

        sx = np.array([i.x for i in susceptible])
        sy = np.array([i.y for i in susceptible])
        ix = np.array([i.x for i in infectious])
        iy = np.array([i.y for i in infectious])
        dist = np.hypot(sx[:, None] - ix[None, :], sy[:, None] - iy[None, :])
        prob = np.where(dist <= radius, self.beta * (1.0 - dist / radius), 0.0)
        escape = np.prod(1.0 - np.clip(prob, 0.0, 1.0), axis=1)
        infected = np.random.random(len(susceptible)) < (1.0 - escape)
        for ind, hit in zip(susceptible, infected):
            if hit:
                ind.state = "E"

    def _counts(self):
        """Current compartment counts and number of isolated individuals."""
        counts = {"S": 0, "E": 0, "I": 0, "R": 0, "isolated": 0}
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                counts["isolated"] += 1
        return counts

    def _snapshot(self, day):
        """Store positions and states for animation frames."""
        return {
            "day": day,
            "x": np.array([i.x for i in self.individuals]),
            "y": np.array([i.y for i in self.individuals]),
            "state": np.array([i.state for i in self.individuals]),
            "isolated": np.array([i.is_isolated for i in self.individuals], dtype=bool),
        }

    def run_simulation(self):
        """Simulate ``days`` days.

        Each day: transmission, disease progression and isolation management,
        then Brownian movement.

        Returns
        -------
        dict
            "time", "S", "E", "I", "R", "isolated" arrays (index = day).
        """
        v1 = self.v1 if self.isolation_enabled else 0.0
        v2 = self.v2 if self.isolation_enabled else 0.0
        rows = {k: [] for k in ("time", "S", "E", "I", "R", "isolated")}
        self.snapshots = []

        def record(day):
            counts = self._counts()
            rows["time"].append(day)
            for key in ("S", "E", "I", "R", "isolated"):
                rows[key].append(counts[key])
            self.snapshots.append(self._snapshot(day))

        record(0)
        for day in range(1, self.days + 1):
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(
                    self.sigma_rate, self.gamma, v1, v2, self.isolation_duration, self.dt
                )
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            record(day)

        self.history = {k: np.asarray(v) for k, v in rows.items()}
        return self.history
