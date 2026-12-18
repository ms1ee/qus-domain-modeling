"""Spatial SEIR model with Brownian motion of individuals on a 2-D grid.

Each individual performs an independent Brownian motion on a square grid
(reflecting boundaries). Infection is transmitted between an infectious and a
susceptible individual with a probability that decays with their distance:
    p = 1 - prod_k (1 - beta * exp(-d_k^2 / (2 * scale^2)))
over all non-isolated infectious individuals k.
Exposed and infectious individuals may be placed into isolation according to
the isolation strategy (rates v1 for exposed, v2 for infectious individuals;
isolation lasts ``isolation_duration`` days).
"""

import math
from collections import Counter

import numpy as np

from models.base import Model
from validation import check_dt, check_number, to_positive_int

STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "sigma_rate": 0.2,
    "gamma": 0.1,
    "v1": 0.2,
    "v2": 1.0 / 3.0,
    "isolation_duration": 14,
    "days": 100,
    "dt": 1.0,
    "initial_infected": 10,
    "transmission_distance_scale": 1.0,
    "seed": None,
}


def _hit(rate, dt):
    """Return True with probability 1 - exp(-rate * dt)."""
    if rate <= 0.0:
        return False
    return np.random.random() < -math.expm1(-rate * dt)


def _reflect(value, upper):
    """Reflect a coordinate back into [0, upper]."""
    if value < 0.0:
        value = -value
    if value > upper:
        value = 2.0 * upper - value
    return min(max(value, 0.0), upper)


class Individual:
    """A single individual on the spatial grid."""

    def __init__(self, x, y, state):
        if state not in STATES:
            raise ValueError(f"invalid state {state!r}; expected one of {STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """Perform one Brownian motion step. Isolated individuals stay put."""
        if self.is_isolated:
            return
        dx, dy = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + float(dx), grid_size)
        self.y = _reflect(self.y + float(dy), grid_size)

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of isolation management and disease progression.

        Args:
            sigma_rate: E -> I progression rate (per day).
            gamma: I -> R recovery rate (per day).
            v1: exposed isolation rate (per day).
            v2: infectious isolation rate (per day).
            isolation_duration: days an individual stays isolated.
            dt: time step in days.
        """
        # 1. Advance the isolation timer and release expired isolations.
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0

        # 2. New isolations for exposed and infectious individuals.
        if not self.is_isolated:
            if self.state == "E" and _hit(v1, dt):
                self.is_isolated = True
                self.isolation_time = 0.0
            elif self.state == "I" and _hit(v2, dt):
                self.is_isolated = True
                self.isolation_time = 0.0

        # 3. Disease progression.
        if self.state == "E" and _hit(sigma_rate, dt):
            self.state = "I"
        if self.state == "I" and _hit(gamma, dt):
            self.state = "R"
            self.is_isolated = False
            self.isolation_time = 0.0


class SpatialBrownianModel(Model):
    """Spatial SEIR-type model driven by Brownian motion of individuals."""

    def __init__(self, config):
        cfg = {**DEFAULT_CONFIG, **(config or {})}
        for key, value in cfg.items():
            setattr(self, key, value)
        days = to_positive_int(cfg["days"], "days")
        super().__init__("SpatialBrownianSEIR", days, cfg["dt"])

        self.grid_size = check_number("grid_size", cfg["grid_size"], 0.0, strict_minimum=True)
        self.num_individuals = to_positive_int(cfg["num_individuals"], "num_individuals")
        self.initial_infected = int(check_number("initial_infected", cfg["initial_infected"], 0))
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.sigma = check_number("sigma", cfg["sigma"], 0.0)
        self.beta = check_number("beta", cfg["beta"], 0.0, 1.0)
        self.sigma_rate = check_number("sigma_rate", cfg["sigma_rate"], 0.0)
        self.gamma = check_number("gamma", cfg["gamma"], 0.0)
        self.v1 = check_number("v1", cfg["v1"], 0.0, 1.0)
        self.v2 = check_number("v2", cfg["v2"], 0.0, 1.0)
        self.isolation_duration = check_number(
            "isolation_duration", cfg["isolation_duration"], 0.0, strict_minimum=True
        )
        self.transmission_distance_scale = check_number(
            "transmission_distance_scale", cfg["transmission_distance_scale"], 0.0,
            strict_minimum=True,
        )
        self.dt = check_dt(cfg["dt"])
        self.steps_per_day = max(1, int(round(1.0 / self.dt)))
        self.effective_dt = 1.0 / self.steps_per_day

        if cfg["seed"] is not None:
            np.random.seed(int(cfg["seed"]))

        positions = np.random.uniform(0.0, self.grid_size, size=(self.num_individuals, 2))
        self.individuals = [
            Individual(x, y, "I" if k < self.initial_infected else "S")
            for k, (x, y) in enumerate(positions)
        ]
        self.snapshots = []
        self.history = {}

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step: infected susceptibles become exposed ("E").

        Only non-isolated infectious individuals transmit and only
        non-isolated susceptible individuals can be infected. Probabilities
        are computed from the states at the beginning of the step.
        """
        infectious = [i for i in self.individuals if i.state == "I" and not i.is_isolated]
        susceptible = [i for i in self.individuals if i.state == "S" and not i.is_isolated]
        if not infectious or not susceptible:
            return
        src = np.array([[i.x, i.y] for i in infectious])
        scale2 = 2.0 * self.transmission_distance_scale ** 2
        chunk = 500
        infected_flags = np.zeros(len(susceptible), dtype=bool)
        for start in range(0, len(susceptible), chunk):
            block = susceptible[start:start + chunk]
            tgt = np.array([[i.x, i.y] for i in block])
            diff = tgt[:, None, :] - src[None, :, :]
            d2 = np.einsum("ijk,ijk->ij", diff, diff)
            kernel = self.beta * np.exp(-d2 / scale2)
            log_escape = np.log(np.clip(1.0 - kernel, 1e-12, None)).sum(axis=1)
            p_infection = -np.expm1(log_escape)
            infected_flags[start:start + len(block)] = (
                np.random.random(len(block)) < p_infection
            )
        for ind, hit in zip(susceptible, infected_flags):
            if hit:
                ind.state = "E"

    def _record(self, day):
        """Store counts and a spatial snapshot for the given day."""
        counts = Counter(i.state for i in self.individuals)
        self.history["time"].append(day)
        for state in STATES:
            self.history[state].append(counts.get(state, 0))
        self.history["isolated"].append(sum(1 for i in self.individuals if i.is_isolated))
        self.snapshots.append(
            {
                "day": day,
                "x": np.array([i.x for i in self.individuals]),
                "y": np.array([i.y for i in self.individuals]),
                "state": np.array([i.state for i in self.individuals]),
                "isolated": np.array([i.is_isolated for i in self.individuals], dtype=bool),
            }
        )

    def run_simulation(self):
        """Run the spatial simulation.

        Returns:
            dict with arrays "time", "S", "E", "I", "R", "isolated" (one value
            per day from day 0 to days).
        """
        self.history = {"time": [], "S": [], "E": [], "I": [], "R": [], "isolated": []}
        self.snapshots = []
        self._record(0)
        total_steps = self.simulationDays * self.steps_per_day
        for step in range(1, total_steps + 1):
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(
                    self.sigma_rate,
                    self.gamma,
                    self.v1,
                    self.v2,
                    self.isolation_duration,
                    self.effective_dt,
                )
            if step % self.steps_per_day == 0:
                self._record(step // self.steps_per_day)
        result = {key: np.asarray(values) for key, values in self.history.items()}
        result["time"] = result["time"].astype(int)
        return result
