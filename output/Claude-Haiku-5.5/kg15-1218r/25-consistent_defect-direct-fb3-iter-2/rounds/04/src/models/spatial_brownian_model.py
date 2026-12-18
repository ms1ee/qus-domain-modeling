"""Spatial SEIR model with Brownian motion on a 2D grid and isolation strategies."""

import math

import numpy as np

from models.base import (
    check_non_negative,
    check_time_parameters,
    check_upper_bound,
    is_number,
    is_positive_integer,
    merge_config,
    raise_if_errors,
)

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "sigma_rate": 0.2,
    "gamma": 0.1,
    "v1": 1 / 5,
    "v2": 1 / 3,
    "isolation_duration": 14,
    "days": 100,
    "dt": 1,
    "initial_infected": 20,
    "transmission_distance": 4.0,
    "seed": 42,
}

VALID_STATES = ("S", "E", "I", "R")


def _prob(rate, dt):
    """Probability of an event with the given per-day rate during a step of length dt."""
    return 1.0 - math.exp(-rate * dt)


def _clip_probability(p):
    """Clamp a value into the valid probability range [0, 1]."""
    return min(max(p, 0.0), 1.0)


def _reflect(position, size):
    """Reflect a coordinate back into [0, size) at the boundaries."""
    period = 2.0 * size
    pos = position % period
    if pos > size:
        pos = period - pos
    return min(max(pos, 0.0), size - 1e-9)


class Individual:
    """A single individual performing Brownian motion and disease progression.

    An individual is isolated at most once; after the isolation ends it is released
    and can no longer be isolated, so the isolation duration is respected.
    """

    def __init__(self, x, y, state, rng=None):
        if state not in VALID_STATES:
            raise ValueError(f"invalid state {state!r}; expected one of {VALID_STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0
        self.ever_isolated = False
        self.rng = rng if rng is not None else np.random.default_rng()

    def move(self, sigma, grid_size):
        """One Brownian motion step; isolated individuals stay in place."""
        if self.is_isolated or sigma <= 0:
            return
        dx, dy = self.rng.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + dx, grid_size)
        self.y = _reflect(self.y + dy, grid_size)

    def _release(self):
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression and isolation management.

        E -> I with rate sigma_rate; I -> R with rate gamma.
        Exposed individuals are isolated with rate v1, infectious ones with rate v2.
        isolation_time grows by dt per call while isolated.
        """
        rng = self.rng
        if self.state == "E" and rng.random() < _prob(sigma_rate, dt):
            self.state = "I"
        elif self.state == "I" and rng.random() < _prob(gamma, dt):
            self.state = "R"
            self._release()

        if self.state in ("E", "I") and not self.is_isolated and not self.ever_isolated:
            rate = v1 if self.state == "E" else v2
            if rate > 0 and rng.random() < _prob(rate, dt):
                self.is_isolated = True
                self.ever_isolated = True
                self.isolation_time = 0.0

        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release()


def validate_spatial_config(cfg=None):
    """Return a list of parameter error messages (empty when valid).

    Accepts a partial configuration: missing keys take the default values.
    """
    full = merge_config(DEFAULT_CONFIG, cfg)
    errors = []
    if not is_number(full["grid_size"]) or full["grid_size"] <= 0:
        errors.append(f"out-of-range parameter: grid_size={full['grid_size']!r} must be positive")
    if not is_positive_integer(full["num_individuals"]):
        errors.append(
            f"invalid value: num_individuals={full['num_individuals']!r} must be a positive integer"
        )
    for name in ("sigma", "beta", "sigma_rate", "gamma", "v1", "v2",
                 "isolation_duration", "transmission_distance"):
        check_non_negative(name, full[name], errors)
    check_upper_bound("beta", full["beta"], 1.0, errors)
    if is_number(full["transmission_distance"]) and full["transmission_distance"] <= 0:
        errors.append("out-of-range parameter: transmission_distance must be positive")
    init = full["initial_infected"]
    if is_positive_integer(full["num_individuals"]):
        if not (is_number(init) and float(init).is_integer()
                and 0 <= init <= full["num_individuals"]):
            errors.append(
                f"invalid value: initial_infected={init!r} must be an integer in "
                f"[0, {full['num_individuals']}]"
            )
    check_time_parameters(full["days"], full["dt"], errors)
    return errors


class SpatialBrownianModel:
    """Individual-based SEIR model on a 2D grid with Brownian movement.

    Transmission happens only between individuals in the same grid cell; the
    infection probability decreases linearly with distance and vanishes at
    transmission_distance. Isolated infectious individuals do not transmit and
    isolated individuals do not move or get infected.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        raise_if_errors(validate_spatial_config(config), "SpatialBrownian")
        for key, value in cfg.items():
            setattr(self, key, value)
        self.num_individuals = int(cfg["num_individuals"])
        self.initial_infected = int(cfg["initial_infected"])
        self.days = int(cfg["days"])
        self.grid_size = float(cfg["grid_size"])
        self.rng = np.random.default_rng(cfg["seed"])
        self.individuals = self._create_population()
        self.snapshots = []

    def _create_population(self):
        """Place individuals uniformly at random and infect a random subset."""
        n = self.num_individuals
        positions = self.rng.uniform(0.0, self.grid_size, size=(n, 2))
        infected = set(self.rng.choice(n, size=self.initial_infected, replace=False).tolist())
        return [
            Individual(positions[i, 0], positions[i, 1], "I" if i in infected else "S", rng=self.rng)
            for i in range(n)
        ]

    @staticmethod
    def calculate_distance(ind1, ind2):
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    @staticmethod
    def _cell(ind):
        return (int(math.floor(ind.x)), int(math.floor(ind.y)))

    def transmission_step(self):
        """One infection step: infected susceptibles in the same cell become exposed."""
        sources = {}
        for ind in self.individuals:
            if ind.state == "I" and not ind.is_isolated:
                sources.setdefault(self._cell(ind), []).append(ind)
        if not sources:
            return
        newly_exposed = []
        for ind in self.individuals:
            if ind.state != "S" or ind.is_isolated:
                continue
            p_none = 1.0
            for src in sources.get(self._cell(ind), ()):
                dist = self.calculate_distance(ind, src)
                if dist < self.transmission_distance:
                    p = _clip_probability(self.beta * (1.0 - dist / self.transmission_distance))
                    p_none *= 1.0 - p
            p_inf = _clip_probability(1.0 - p_none)
            if p_inf > 0 and self.rng.random() < p_inf:
                newly_exposed.append(ind)
        for ind in newly_exposed:
            ind.state = "E"

    def _counts(self):
        counts = {"S": 0, "E": 0, "I": 0, "R": 0, "isolated": 0}
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                counts["isolated"] += 1
        return counts

    def _snapshot(self, day):
        return {
            "day": float(day),
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "states": np.array([ind.state for ind in self.individuals]),
            "isolated": np.array([ind.is_isolated for ind in self.individuals]),
        }

    def run_simulation(self, snapshot_interval=5):
        """Run the simulation; returns arrays per time step and stores snapshots.

        Keys: time, S, E, I, R, isolated (counts per step, index 0 is the start).
        Snapshots of positions and states are kept in self.snapshots every
        snapshot_interval days.
        """
        n_steps = int(round(self.days / self.dt))
        snap_every = max(1, int(round(snapshot_interval / self.dt)))
        move_sigma = self.sigma * math.sqrt(self.dt)
        keys = ("S", "E", "I", "R", "isolated")
        records = {key: np.zeros(n_steps + 1) for key in keys}
        self.snapshots = [self._snapshot(0.0)]

        counts = self._counts()
        for key in keys:
            records[key][0] = counts[key]

        for step in range(1, n_steps + 1):
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                 self.isolation_duration, self.dt)
            for ind in self.individuals:
                ind.move(move_sigma, self.grid_size)
            counts = self._counts()
            for key in keys:
                records[key][step] = counts[key]
            if step % snap_every == 0:
                self.snapshots.append(self._snapshot(step * self.dt))

        result = {"time": np.arange(n_steps + 1) * self.dt}
        result.update(records)
        return result
