"""Spatial SEIR-type model with Brownian motion on a 2D grid.

Individuals perform reflected Brownian motion on a square grid. The infection
probability of a susceptible from one non-isolated infectious individual is an
exponential function of their spatial distance d:
    p_ij = beta * exp(-d_ij / sigma)
(sigma, the Brownian motion intensity, sets the characteristic interaction length).
Exposed (E) and infectious (I) individuals can be placed in isolation with rates
v1 (exposed) and v2 (infectious); isolation lasts ``isolation_duration`` days.
"""

import logging
import math

import numpy as np

from numerics import normalize_time_settings, require_number

logger = logging.getLogger(__name__)

VALID_STATES = ("S", "E", "I", "R")
STATE_CODES = {"S": 0, "E": 1, "I": 2, "R": 3}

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
    "dt": 1.0,
    "initial_infected": 10,
    "seed": 42,
}

ISOLATION_STRATEGIES = {
    "no_isolation": {"v1": 0.0, "v2": 0.0},
    "exposed_isolation": {"v1": 1 / 5, "v2": 0.0},
    "infectious_isolation": {"v1": 0.0, "v2": 1 / 3},
    "full_isolation": {"v1": 1 / 5, "v2": 1 / 3},
}


def _probability(rate, dt):
    """Probability of at least one event in a time step dt for a Poisson rate."""
    if rate <= 0:
        return 0.0
    return 1.0 - math.exp(-rate * dt)


def _reflect(position, size):
    """Reflect a coordinate back into [0, size] (reflecting boundaries)."""
    while position < 0.0 or position > size:
        if position < 0.0:
            position = -position
        else:
            position = 2.0 * size - position
    return position


class Individual:
    """A single agent with a position, a disease state and an isolation status."""

    def __init__(self, x, y, state):
        """Create an individual.

        Args:
            x, y: float coordinates on the grid.
            state: one of "S", "E", "I", "R".

        Raises:
            ValueError: if the state is invalid.
        """
        if state not in VALID_STATES:
            raise ValueError(f"state must be one of {VALID_STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """Perform one Brownian motion step (one day). Isolated individuals stay still."""
        if self.is_isolated:
            return
        dx, dy = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + dx, grid_size)
        self.y = _reflect(self.y + dy, grid_size)

    def _isolate(self):
        """Put the individual into isolation and reset the isolation clock."""
        self.is_isolated = True
        self.isolation_time = 0.0

    def _release(self):
        """End isolation."""
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """Advance the state by one time step dt.

        Args:
            sigma_rate: E -> I rate (per day).
            gamma: I -> R recovery rate (per day).
            v1: exposed isolation rate (per day) for E individuals.
            v2: infectious isolation rate (per day) for I individuals.
            isolation_duration: isolation length in days.
            dt: time step in days; ``isolation_time`` grows by dt per call while isolated.
        """
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release()

        if self.state == "E":
            if not self.is_isolated and np.random.random() < _probability(v1, dt):
                self._isolate()
            if np.random.random() < _probability(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if np.random.random() < _probability(gamma, dt):
                self.state = "R"
                self._release()
            elif not self.is_isolated and np.random.random() < _probability(v2, dt):
                self._isolate()


class SpatialBrownianModel:
    """Agent-based spatial epidemic model driven by Brownian motion."""

    def __init__(self, config=None):
        """Create the model.

        Args:
            config: optional dict; keys are listed in ``DEFAULT_CONFIG``. Extra keys
                are stored as attributes as well. If ``initial_infected`` exceeds
                ``num_individuals`` it is capped at ``num_individuals``.

        Raises:
            ValueError: if a parameter is invalid.
        """
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
        for key, value in cfg.items():
            setattr(self, key, value)

        self.grid_size = require_number("grid_size", cfg["grid_size"], minimum=0, strict=True)
        self.num_individuals = int(require_number("num_individuals", cfg["num_individuals"],
                                                  minimum=0, strict=True))
        self.sigma = require_number("sigma", cfg["sigma"], minimum=0)
        self.beta = require_number("beta", cfg["beta"], minimum=0)
        self.sigma_rate = require_number("sigma_rate", cfg["sigma_rate"], minimum=0)
        self.gamma = require_number("gamma", cfg["gamma"], minimum=0)
        self.v1 = require_number("v1", cfg["v1"], minimum=0)
        self.v2 = require_number("v2", cfg["v2"], minimum=0)
        self.isolation_duration = require_number("isolation_duration",
                                                 cfg["isolation_duration"], minimum=0,
                                                 strict=True)
        requested_infected = int(require_number("initial_infected",
                                                cfg["initial_infected"], minimum=0))
        if requested_infected > self.num_individuals:
            logger.warning("initial_infected (%d) capped at num_individuals (%d)",
                           requested_infected, self.num_individuals)
        self.initial_infected = min(requested_infected, self.num_individuals)
        self.days, self.steps_per_day = normalize_time_settings(cfg["days"], cfg["dt"])
        self.dt = 1.0 / self.steps_per_day
        self.seed = cfg.get("seed")

        if self.seed is not None:
            np.random.seed(int(self.seed))
        self.individuals = []
        self._initialize_individuals()

    def _initialize_individuals(self):
        """Place individuals uniformly at random; choose initially infected ones."""
        n = self.num_individuals
        xs = np.random.uniform(0.0, self.grid_size, n)
        ys = np.random.uniform(0.0, self.grid_size, n)
        states = ["S"] * n
        if self.initial_infected > 0:
            for index in np.random.choice(n, self.initial_infected, replace=False):
                states[index] = "I"
        self.individuals = [Individual(xs[k], ys[k], states[k]) for k in range(n)]

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals.

        Returns:
            float: sqrt((x1 - x2)^2 + (y1 - y2)^2).
        """
        return float(math.sqrt((ind1.x - ind2.x) ** 2 + (ind1.y - ind2.y) ** 2))

    def transmission_step(self):
        """One infection step: susceptibles become exposed with distance-based probability.

        For each susceptible the infection probability is combined over all
        non-isolated infectious individuals as 1 - prod(1 - p_ij), with
        p_ij = beta * exp(-d_ij / sigma). No movement or other state changes happen
        in this method.
        """
        susceptible = [ind for ind in self.individuals if ind.state == "S"]
        infectious = [ind for ind in self.individuals
                      if ind.state == "I" and not ind.is_isolated]
        if not susceptible or not infectious:
            return

        sx = np.array([ind.x for ind in susceptible])
        sy = np.array([ind.y for ind in susceptible])
        ix = np.array([ind.x for ind in infectious])
        iy = np.array([ind.y for ind in infectious])
        distance = np.sqrt((sx[:, None] - ix[None, :]) ** 2 + (sy[:, None] - iy[None, :]) ** 2)
        if self.sigma > 0:
            kernel = np.exp(-distance / self.sigma)
        else:
            kernel = (distance == 0.0).astype(float)
        prob = np.clip(self.beta * kernel, 0.0, 1.0 - 1e-12)
        # Probability that a susceptible escapes infection from every infectious neighbour.
        log_escape = np.log1p(-prob).sum(axis=1)
        infection_prob = -np.expm1(log_escape)

        draws = np.random.random(len(susceptible))
        for individual, p_inf, draw in zip(susceptible, infection_prob, draws):
            if draw < p_inf:
                individual.state = "E"

    def state_counts(self):
        """Return the current counts of S, E, I, R and isolated individuals."""
        counts = {state: 0 for state in VALID_STATES}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        counts["isolated"] = isolated
        return counts

    def _snapshot(self):
        """Capture positions, state codes and isolation flags of all individuals."""
        return {
            "x": np.array([ind.x for ind in self.individuals]),
            "y": np.array([ind.y for ind in self.individuals]),
            "codes": np.array([STATE_CODES[ind.state] for ind in self.individuals]),
            "isolated": np.array([ind.is_isolated for ind in self.individuals]),
        }

    def run_simulation(self):
        """Run the spatial simulation.

        Each day: every individual moves once, one infection step is applied, and the
        state progression is updated in ``steps_per_day`` sub-steps of length dt.

        Returns:
            dict: "time", "S", "E", "I", "R", "isolated" numpy arrays (one value per day,
            day 0 included) and "snapshots" (list of per-day position/state dicts).
        """
        history = {key: [] for key in ("S", "E", "I", "R", "isolated")}
        snapshots = []

        def record():
            counts = self.state_counts()
            for key in history:
                history[key].append(counts[key])
            snapshots.append(self._snapshot())

        record()
        for _day in range(self.days):
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            self.transmission_step()
            for _ in range(self.steps_per_day):
                for ind in self.individuals:
                    ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                     self.isolation_duration, self.dt)
            record()

        result = {"time": np.arange(self.days + 1), "snapshots": snapshots}
        for key in history:
            result[key] = np.array(history[key])
        return result


def run_isolation_strategies(base_config, strategies=None):
    """Run the spatial model for several isolation strategies with identical seeds.

    Args:
        base_config: spatial configuration dict.
        strategies: optional mapping name -> {"v1": ..., "v2": ...}; defaults to
            ``ISOLATION_STRATEGIES``.

    Returns:
        dict: strategy name -> simulation result dict.
    """
    strategies = strategies or ISOLATION_STRATEGIES
    results = {}
    for name, overrides in strategies.items():
        cfg = dict(base_config)
        cfg.update(overrides)
        logger.info("Running spatial strategy '%s'", name)
        results[name] = SpatialBrownianModel(cfg).run_simulation()
    return results


def summarize_spatial_result(result, population):
    """Summarise a spatial result: peak infections, peak day and total ever infected."""
    infected = np.asarray(result["I"], dtype=float)
    peak_index = int(np.argmax(infected))
    total_infected = float(population - result["S"][-1])
    return {
        "peak_I": float(infected[peak_index]),
        "peak_day": peak_index,
        "total_infected": total_infected,
        "final_R": float(result["R"][-1]),
    }
