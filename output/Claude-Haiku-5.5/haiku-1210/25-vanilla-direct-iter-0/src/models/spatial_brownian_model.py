"""Spatial SEIR-type model with Brownian motion of individuals on a grid."""

import math
import random
from collections import Counter

import numpy as np

from validation import raise_if_invalid, validate_params

STATE_CODES = {"S": 0, "E": 1, "I": 2, "R": 3}


def _reflect(position, upper):
    """Map a coordinate into [0, upper] with reflecting boundaries."""
    period = 2.0 * upper
    p = position % period
    if p > upper:
        p = period - p
    return min(max(p, 0.0), upper)


def _probability(rate, dt):
    """Probability of a Poisson event with the given rate within time dt."""
    if rate <= 0:
        return 0.0
    return 1.0 - math.exp(-rate * dt)


class Individual:
    """A single agent located on the grid with an epidemiological state."""

    VALID_STATES = ("S", "E", "I", "R")

    def __init__(self, x, y, state):
        if state not in self.VALID_STATES:
            raise ValueError(f"invalid state {state!r}; expected one of S, E, I, R")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """One Brownian motion step; isolated individuals stay in place."""
        if self.is_isolated or sigma <= 0:
            return
        self.x = _reflect(self.x + random.gauss(0.0, sigma), grid_size)
        self.y = _reflect(self.y + random.gauss(0.0, sigma), grid_size)

    def _release_isolation(self):
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of isolation management and disease progression.

        * Exposed individuals enter isolation at rate v1, infectious at rate v2.
        * E -> I occurs at rate sigma_rate; I -> R occurs at rate gamma.
        * isolation_time grows by dt per call while isolated; isolation ends
          after isolation_duration days or upon recovery.
        """
        if self.state == "R":
            self._release_isolation()
            return

        if self.is_isolated:
            self.isolation_time += dt
        else:
            isolation_rate = v1 if self.state == "E" else (v2 if self.state == "I" else 0.0)
            if random.random() < _probability(isolation_rate, dt):
                self.is_isolated = True
                self.isolation_time = 0.0

        if self.state == "E":
            if random.random() < _probability(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if random.random() < _probability(gamma, dt):
                self.state = "R"
                self._release_isolation()
                return

        if self.is_isolated and self.isolation_time >= isolation_duration:
            self._release_isolation()


class SpatialBrownianModel:
    """Agent-based SEIR model with Brownian movement and distance-based infection.

    Infection probability of a susceptible from one infectious individual at
    distance d < transmission_distance is beta * (1 - d / transmission_distance);
    contributions from all infectious individuals combine independently.
    """

    DEFAULT_CONFIG = {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
        "sigma_rate": 0.2, "gamma": 0.1, "v1": 1.0 / 5.0, "v2": 1.0 / 3.0,
        "isolation_duration": 14, "days": 100, "dt": 1.0, "initial_infected": 10,
        "transmission_distance": 4.0, "seed": 42,
    }

    def __init__(self, config=None):
        cfg = dict(self.DEFAULT_CONFIG)
        cfg.update(dict(config or {}))
        errors = validate_params(
            "Spatial Brownian", cfg,
            nonneg_keys=("sigma", "beta", "sigma_rate", "gamma", "v1", "v2",
                         "isolation_duration", "initial_infected"),
            positive_keys=("grid_size", "num_individuals", "transmission_distance"),
            prob_keys=("beta",),
            population_key=None,
        )
        if not errors and int(cfg["initial_infected"]) > int(cfg["num_individuals"]):
            errors.append("[Spatial Brownian] initial_infected cannot exceed num_individuals")
        raise_if_invalid("Spatial Brownian", errors)

        for key, value in cfg.items():
            setattr(self, key, value)
        self.grid_size = float(cfg["grid_size"])
        self.num_individuals = int(cfg["num_individuals"])
        self.initial_infected = int(cfg["initial_infected"])
        self.days = int(round(cfg["days"]))
        self.dt = float(cfg["dt"])
        self.transmission_distance = float(cfg["transmission_distance"])
        self.config = cfg

        if cfg.get("seed") is not None:
            random.seed(cfg["seed"])
        self.rng = np.random.default_rng(cfg.get("seed"))
        self.individuals = []
        self.history = []
        self.results = None
        self.reset()

    def reset(self):
        """Place individuals uniformly at random and seed the initial infections."""
        n_ind = self.num_individuals
        xs = self.rng.uniform(0.0, self.grid_size, n_ind)
        ys = self.rng.uniform(0.0, self.grid_size, n_ind)
        infected = set(self.rng.choice(n_ind, size=self.initial_infected,
                                       replace=False).tolist())
        self.individuals = [
            Individual(xs[i], ys[i], "I" if i in infected else "S") for i in range(n_ind)
        ]
        self.history = []

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals in grid units."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step: infectious (non-isolated) contacts may infect susceptibles.

        Newly infected individuals change state to "E". Returns the number of
        new infections. Movement and other state changes are not performed here.
        """
        s_inds = [ind for ind in self.individuals if ind.state == "S"]
        i_inds = [ind for ind in self.individuals if ind.state == "I" and not ind.is_isolated]
        if not s_inds or not i_inds:
            return 0

        sx = np.fromiter((ind.x for ind in s_inds), float, len(s_inds))
        sy = np.fromiter((ind.y for ind in s_inds), float, len(s_inds))
        ix = np.fromiter((ind.x for ind in i_inds), float, len(i_inds))
        iy = np.fromiter((ind.y for ind in i_inds), float, len(i_inds))

        dist = np.hypot(sx[:, None] - ix[None, :], sy[:, None] - iy[None, :])
        threshold = self.transmission_distance
        p_pair = self.beta * np.clip(1.0 - dist / threshold, 0.0, 1.0)
        p_pair = np.clip(p_pair, 0.0, 1.0 - 1e-12)
        log_survive = np.log1p(-p_pair).sum(axis=1)
        p_infect = -np.expm1(log_survive)

        draws = self.rng.random(len(s_inds)) < p_infect
        new_cases = 0
        for idx in np.flatnonzero(draws):
            s_inds[idx].state = "E"
            new_cases += 1
        return new_cases

    def state_counts(self):
        """Return a dict with the number of individuals in each state."""
        counts = Counter(ind.state for ind in self.individuals)
        return {state: int(counts.get(state, 0)) for state in STATE_CODES}

    def _record(self, time_value, series, times):
        counts = self.state_counts()
        for state in STATE_CODES:
            series[state].append(counts[state])
        series["isolated"].append(sum(1 for ind in self.individuals if ind.is_isolated))
        times.append(time_value)
        self.history.append({
            "time": time_value,
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "state": np.array([ind.state for ind in self.individuals]),
            "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
        })

    def run_simulation(self):
        """Run the spatial simulation and return time series as numpy arrays.

        Keys: "time", "S", "E", "I", "R", "isolated". Snapshots of every step are
        kept in ``self.history`` for animation frames.
        """
        self.reset()
        n_steps = max(1, int(round(self.days / self.dt)))
        move_sigma = self.sigma * math.sqrt(self.dt)
        series = {"S": [], "E": [], "I": [], "R": [], "isolated": []}
        times = []
        self._record(0.0, series, times)
        for step in range(1, n_steps + 1):
            for ind in self.individuals:
                ind.move(move_sigma, self.grid_size)
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                 self.isolation_duration, self.dt)
            self._record(step * self.dt, series, times)
        result = {"time": np.array(times, dtype=float)}
        result.update({key: np.array(vals, dtype=float) for key, vals in series.items()})
        self.results = result
        return result
