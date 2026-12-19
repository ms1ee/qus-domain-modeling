"""Spatial SEIR-type model with Brownian motion and isolation strategies.

Individuals live on a square grid ``[0, grid_size] x [0, grid_size]``. Each
day they perform a Brownian motion step (reflecting at the boundaries) unless
isolated. Infection spreads from infectious, non-isolated individuals to
susceptible individuals with a distance-dependent probability.
"""

import math

import numpy as np

from models._utils import check_days, check_positive

VALID_STATES = ("S", "E", "I", "R")

_rng = np.random.default_rng()


def set_random_seed(seed):
    """Re-seed the module-level random generator used by the spatial model."""
    global _rng
    _rng = np.random.default_rng(seed)


def _reflect(value, length):
    """Reflect a coordinate back into ``[0, length]``."""
    period = 2.0 * length
    value = value % period
    if value > length:
        value = period - value
    return float(value)


class Individual:
    """A single person with a position, an epidemiological state and isolation status."""

    def __init__(self, x, y, state="S"):
        if state not in VALID_STATES:
            raise ValueError(f"state must be one of {VALID_STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """Perform one Brownian motion step; isolated individuals stay still."""
        if self.is_isolated or sigma <= 0:
            return
        dx, dy = _rng.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + dx, grid_size)
        self.y = _reflect(self.y + dy, grid_size)

    def _release(self):
        """End isolation for this individual."""
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """Advance the epidemiological state and isolation status by one step.

        Args:
            sigma_rate: E -> I rate (per day).
            gamma: I -> R rate (per day).
            v1: Isolation rate for exposed individuals (per day).
            v2: Isolation rate for infectious individuals (per day).
            isolation_duration: Length of isolation in days.
            dt: Time step in days.
        """
        if self.state == "E":
            if _rng.random() < 1.0 - math.exp(-sigma_rate * dt):
                self.state = "I"
        elif self.state == "I":
            if _rng.random() < 1.0 - math.exp(-gamma * dt):
                self.state = "R"

        if self.state == "R":
            self._release()
            return

        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release()
        elif self.state in ("E", "I"):
            rate = v1 if self.state == "E" else v2
            if rate > 0 and _rng.random() < 1.0 - math.exp(-rate * dt):
                self.is_isolated = True
                self.isolation_time = 0.0


class SpatialBrownianModel:
    """Agent-based spatial epidemic model driven by Brownian motion."""

    DEFAULTS = {
        "grid_size": 50,
        "num_individuals": 2500,
        "sigma": 2.0,
        "beta": 0.04,
        "sigma_rate": 0.2,
        "gamma": 0.1,
        "v1": 0.2,
        "v2": 1.0 / 3.0,
        "isolation_duration": 14,
        "days": 120,
        "dt": 1.0,
        "initial_infected": 5,
        "contact_scale": 1.0,
        "latent_infectious": False,
        "record_history": True,
        "seed": None,
    }

    def __init__(self, config=None):
        cfg = dict(self.DEFAULTS)
        cfg.update(config or {})
        self.config = cfg
        for key, value in cfg.items():
            setattr(self, key, value)
        self._validate()
        if self.seed is not None:
            set_random_seed(int(self.seed))
        self.individuals = self._create_individuals()
        self.history = []
        self.time_series = None

    def _validate(self):
        """Check parameter ranges and convert types; raises ValueError on problems."""
        self.grid_size = check_positive("grid_size", self.grid_size)
        try:
            self.num_individuals = int(self.num_individuals)
        except (TypeError, ValueError) as exc:
            raise ValueError("num_individuals must be an integer") from exc
        if self.num_individuals < 1:
            raise ValueError("num_individuals must be at least 1")
        self.sigma = check_positive("sigma", self.sigma, allow_zero=True)
        self.beta = check_positive("beta", self.beta, allow_zero=True)
        if self.beta > 1.0:
            raise ValueError("beta is a probability scale and must not exceed 1")
        self.sigma_rate = check_positive("sigma_rate", self.sigma_rate)
        self.gamma = check_positive("gamma", self.gamma, allow_zero=True)
        self.v1 = check_positive("v1", self.v1, allow_zero=True)
        self.v2 = check_positive("v2", self.v2, allow_zero=True)
        self.isolation_duration = check_positive("isolation_duration",
                                                 self.isolation_duration)
        self.days = check_days(self.days)
        self.dt = check_positive("dt", self.dt)
        if round(self.days / self.dt) < 1:
            raise ValueError("days/dt must give at least one time step")
        self.initial_infected = int(self.initial_infected)
        if not 0 <= self.initial_infected <= self.num_individuals:
            raise ValueError("initial_infected must lie between 0 and num_individuals")
        self.contact_scale = check_positive("contact_scale", self.contact_scale)
        self.latent_infectious = bool(self.latent_infectious)
        self.record_history = bool(self.record_history)

    def _create_individuals(self):
        """Place individuals uniformly at random and seed the initial infections."""
        n = self.num_individuals
        coords = _rng.uniform(0.0, self.grid_size, size=(n, 2))
        individuals = [Individual(coords[i, 0], coords[i, 1], "S") for i in range(n)]
        for index in _rng.choice(n, size=self.initial_infected, replace=False):
            individuals[int(index)].state = "I"
        return individuals

    def calculate_distance(self, ind1, ind2):
        """Return the Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def _is_source(self, ind):
        """Return True if ``ind`` can transmit the infection."""
        if ind.is_isolated:
            return False
        if ind.state == "I":
            return True
        return ind.state == "E" and self.latent_infectious

    def transmission_step(self):
        """Apply one infection step; returns the number of new exposures.

        Each susceptible individual is infected with probability
        ``1 - prod_j (1 - beta * exp(-d_j^2 / (2 * contact_scale^2)))`` over all
        transmitting individuals j at distance d_j. Newly infected individuals
        become "E". Positions and other states are not changed.
        """
        sources = [ind for ind in self.individuals if self._is_source(ind)]
        susceptibles = [ind for ind in self.individuals if ind.state == "S"]
        if not sources or not susceptibles:
            return 0

        src = np.array([[s.x, s.y] for s in sources], dtype=float)
        two_s2 = 2.0 * self.contact_scale ** 2
        new_exposed = []
        chunk = 512
        for start in range(0, len(susceptibles), chunk):
            block = susceptibles[start:start + chunk]
            pos = np.array([[p.x, p.y] for p in block], dtype=float)
            d2 = ((pos[:, None, :] - src[None, :, :]) ** 2).sum(axis=2)
            prob = self.beta * np.exp(-d2 / two_s2)
            p_infect = 1.0 - np.prod(1.0 - prob, axis=1)
            draws = _rng.random(len(block)) < p_infect
            new_exposed.extend(ind for ind, hit in zip(block, draws) if hit)

        for ind in new_exposed:
            ind.state = "E"
        return len(new_exposed)

    def _record(self, step, counts, isolated):
        """Store state counts (and optionally a snapshot) for the given step."""
        tally = {state: 0 for state in VALID_STATES}
        iso_count = 0
        for ind in self.individuals:
            tally[ind.state] += 1
            if ind.is_isolated:
                iso_count += 1
        for state in VALID_STATES:
            counts[state].append(tally[state])
        isolated.append(iso_count)
        if self.record_history:
            self.history.append({
                "day": step * self.dt,
                "x": np.array([ind.x for ind in self.individuals]),
                "y": np.array([ind.y for ind in self.individuals]),
                "state": np.array([ind.state for ind in self.individuals]),
                "isolated": np.array([ind.is_isolated for ind in self.individuals],
                                     dtype=bool),
            })

    def run_simulation(self):
        """Run the spatial simulation.

        Returns:
            dict with numpy arrays "time", "S", "E", "I", "R" (counts per step)
            and "isolated" (number of isolated individuals per step).
        """
        steps = int(round(self.days / self.dt))
        counts = {state: [] for state in VALID_STATES}
        isolated = []
        self.history = []
        self._record(0, counts, isolated)
        for step in range(1, steps + 1):
            self.transmission_step()
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            for ind in self.individuals:
                ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                 self.isolation_duration, self.dt)
            self._record(step, counts, isolated)

        result = {"time": np.arange(steps + 1, dtype=float) * self.dt}
        for state in VALID_STATES:
            result[state] = np.array(counts[state], dtype=float)
        result["isolated"] = np.array(isolated, dtype=float)
        self.time_series = result
        return result
