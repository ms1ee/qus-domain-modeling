"""Spatial SEIR-type model with Brownian motion on a 2-D grid.

Individuals perform independent Brownian motion on a ``grid_size`` x
``grid_size`` square with reflecting boundaries. Infection is possible when an
infectious (non-isolated) individual is within ``transmission_distance`` of a
susceptible individual; the per-contact probability decreases linearly with
distance. Exposed and infectious individuals may be placed in isolation
(rates v1 and v2) for ``isolation_duration`` days, during which they stop moving
and do not transmit.
"""

import math

import numpy as np

from models.numerics import steps_per_day
from validation import (
    MAX_RATE,
    check_non_negative,
    check_positive,
    check_time_parameters,
    is_real_number,
    merge_config,
)

VALID_STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "transmission_distance": 4.0,
    "beta": 0.04,
    "sigma_rate": 0.2,
    "gamma": 0.1,
    "v1": 1.0 / 5.0,
    "v2": 1.0 / 3.0,
    "isolation_duration": 14.0,
    "days": 100,
    "dt": 1.0,
    "initial_infected": 10,
    "frame_interval": 5,
    "seed": 2024,
}


def _probability(rate, dt):
    """Probability of at least one event of a Poisson process in time dt."""
    return 1.0 - math.exp(-rate * dt)


def _reflect(value, length):
    """Reflect a coordinate back into the interval [0, length]."""
    if length <= 0:
        return 0.0
    period = 2.0 * length
    v = value % period
    if v > length:
        v = period - v
    return v


class Individual:
    """One person on the grid with a disease state and an isolation status."""

    def __init__(self, x, y, state):
        if state not in VALID_STATES:
            raise ValueError(f"Invalid state {state!r}; expected one of {VALID_STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """One Brownian motion step with standard deviation ``sigma``.

        Isolated individuals do not move.
        """
        if self.is_isolated or sigma <= 0:
            return
        dx, dy = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + dx, grid_size)
        self.y = _reflect(self.y + dy, grid_size)

    def isolate(self):
        """Place the individual in isolation."""
        self.is_isolated = True
        self.isolation_time = 0.0

    def release(self):
        """Release the individual from isolation."""
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression and isolation management.

        sigma_rate: E -> I rate; gamma: I -> R rate; v1: isolation rate of
        exposed; v2: isolation rate of infectious; isolation lasts
        ``isolation_duration`` days (``isolation_time`` grows by dt per call).
        """
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.release()

        if self.state == "E":
            if np.random.random() < _probability(sigma_rate, dt):
                self.state = "I"
            elif not self.is_isolated and np.random.random() < _probability(v1, dt):
                self.isolate()
        elif self.state == "I":
            if np.random.random() < _probability(gamma, dt):
                self.state = "R"
                self.release()
            elif not self.is_isolated and np.random.random() < _probability(v2, dt):
                self.isolate()


def validate_spatial_config(config):
    """Validate and normalise the spatial model configuration."""
    cfg = merge_config(DEFAULT_CONFIG, config)
    out = dict(cfg)
    out["grid_size"] = check_positive("grid_size", cfg["grid_size"])

    n = cfg["num_individuals"]
    if not is_real_number(n) or not float(n).is_integer() or float(n) < 1:
        raise ValueError(f"Parameter 'num_individuals' must be a positive integer, got {n!r}")
    out["num_individuals"] = int(n)

    out["sigma"] = check_non_negative("sigma", cfg["sigma"])
    out["transmission_distance"] = check_positive("transmission_distance", cfg["transmission_distance"])
    out["beta"] = check_non_negative("beta", cfg["beta"], upper=MAX_RATE)
    out["sigma_rate"] = check_non_negative("sigma_rate", cfg["sigma_rate"], upper=MAX_RATE)
    out["gamma"] = check_non_negative("gamma", cfg["gamma"], upper=MAX_RATE)
    out["v1"] = check_non_negative("v1", cfg["v1"], upper=MAX_RATE)
    out["v2"] = check_non_negative("v2", cfg["v2"], upper=MAX_RATE)
    out["isolation_duration"] = check_positive("isolation_duration", cfg["isolation_duration"])

    days, dt = check_time_parameters(cfg["days"], cfg["dt"])
    out["days"] = days
    out["dt"] = dt

    k = cfg["initial_infected"]
    if not is_real_number(k) or not float(k).is_integer() or float(k) < 0:
        raise ValueError(f"Parameter 'initial_infected' must be a non-negative integer, got {k!r}")
    if int(k) > out["num_individuals"]:
        raise ValueError(
            f"Parameter 'initial_infected'={int(k)} exceeds num_individuals={out['num_individuals']}"
        )
    out["initial_infected"] = int(k)

    fi = cfg["frame_interval"]
    if not is_real_number(fi) or not float(fi).is_integer() or float(fi) < 1:
        raise ValueError(f"Parameter 'frame_interval' must be a positive integer, got {fi!r}")
    out["frame_interval"] = int(fi)
    return out


class SpatialBrownianModel:
    """Spatial transmission model driven by Brownian motion of individuals."""

    def __init__(self, config=None):
        params = validate_spatial_config(config)
        for key, value in params.items():
            setattr(self, key, value)
        self.step_dt = 1.0 / steps_per_day(self.dt)
        if self.seed is not None:
            np.random.seed(int(self.seed))
        self.individuals = self._create_individuals()
        self.history = None
        self.frames = []

    def _create_individuals(self):
        """Place individuals uniformly at random; the first ones are infected."""
        positions = np.random.uniform(0.0, self.grid_size, size=(self.num_individuals, 2))
        individuals = []
        for idx, (x, y) in enumerate(positions):
            state = "I" if idx < self.initial_infected else "S"
            individuals.append(Individual(x, y, state))
        return individuals

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals on the grid."""
        return float(math.hypot(ind1.x - ind2.x, ind1.y - ind2.y))

    def transmission_step(self):
        """One infection step: infected susceptibles become exposed ("E").

        Each susceptible individual is exposed to every infectious,
        non-isolated individual within ``transmission_distance``. The contact
        probability is beta*dt*(1 - d/threshold); the combined probability is
        1 - prod(1 - p_ij). Returns the number of new exposures.
        """
        susceptible = [ind for ind in self.individuals if ind.state == "S"]
        infectious = [ind for ind in self.individuals if ind.state == "I" and not ind.is_isolated]
        if not susceptible or not infectious:
            return 0

        s_pos = np.array([[ind.x, ind.y] for ind in susceptible], dtype=float)
        i_pos = np.array([[ind.x, ind.y] for ind in infectious], dtype=float)
        threshold = self.transmission_distance
        log_escape = np.zeros(len(susceptible))
        chunk = 512
        for start in range(0, len(susceptible), chunk):
            block = s_pos[start:start + chunk]
            diff = block[:, None, :] - i_pos[None, :, :]
            dist = np.sqrt(np.sum(diff ** 2, axis=2))
            within = dist <= threshold
            prob = self.beta * self.step_dt * (1.0 - dist / threshold)
            prob = np.where(within, np.clip(prob, 0.0, 1.0 - 1e-12), 0.0)
            log_escape[start:start + chunk] = np.sum(np.log1p(-prob), axis=1)

        p_infect = 1.0 - np.exp(log_escape)
        draws = np.random.random(len(susceptible)) < p_infect
        new_exposed = 0
        for ind, flag in zip(susceptible, draws):
            if flag:
                ind.state = "E"
                new_exposed += 1
        return new_exposed

    def state_counts(self):
        """Return a dict with the number of individuals in each state."""
        counts = {state: 0 for state in VALID_STATES}
        for ind in self.individuals:
            counts[ind.state] += 1
        return counts

    def _store_frame(self, day):
        """Store a snapshot of positions, states and isolation for animation."""
        self.frames.append({
            "day": int(day),
            "x": np.array([ind.x for ind in self.individuals], dtype=float),
            "y": np.array([ind.y for ind in self.individuals], dtype=float),
            "states": np.array([ind.state for ind in self.individuals]),
            "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
        })

    def run_simulation(self):
        """Run the spatial simulation.

        Returns daily counts of S, E, I, R and isolated individuals plus summary
        statistics: peak infectious count/day and final number ever infected.
        """
        spd = steps_per_day(self.dt)
        total_steps = self.days * spd
        sigma_step = self.sigma * math.sqrt(self.step_dt)
        frame_steps = self.frame_interval * spd

        self.frames = []
        days, S, E, I, R, iso = [], [], [], [], [], []

        def record(day):
            counts = self.state_counts()
            isolated = sum(1 for ind in self.individuals if ind.is_isolated)
            days.append(day)
            S.append(counts["S"])
            E.append(counts["E"])
            I.append(counts["I"])
            R.append(counts["R"])
            iso.append(isolated)
            if day % self.frame_interval == 0:
                self._store_frame(day)

        record(0)
        for step in range(1, total_steps + 1):
            for ind in self.individuals:
                ind.move(sigma_step, self.grid_size)
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(
                    self.sigma_rate, self.gamma, self.v1, self.v2,
                    self.isolation_duration, self.step_dt,
                )
            if step % spd == 0:
                record(step // spd)

        self.history = {
            "time": np.array(days, dtype=float),
            "S": np.array(S, dtype=float),
            "E": np.array(E, dtype=float),
            "I": np.array(I, dtype=float),
            "R": np.array(R, dtype=float),
            "isolated": np.array(iso, dtype=float),
        }
        peak_idx = int(np.argmax(self.history["I"]))
        return {
            **self.history,
            "peak_infectious": float(self.history["I"][peak_idx]),
            "peak_day": float(self.history["time"][peak_idx]),
            "final_ever_infected": float(self.num_individuals - self.history["S"][-1]),
        }
