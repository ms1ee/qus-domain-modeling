"""Spatial SEIR model with Brownian motion of individuals and isolation strategies.

Individuals move on a square grid following independent Brownian motions.
Infection probability depends on the distance between an infectious and a
susceptible individual through the Gaussian kernel
    p = beta * exp(-d^2 / (2 * kernel_scale^2)).
Isolated individuals do not move and isolated infectious individuals do not
transmit the infection.
"""

import math
import random

import numpy as np

from models._common import (
    check_days,
    check_non_negative,
    check_positive,
    merge_config,
)
from models._integrator import check_time_step

STATES = ("S", "E", "I", "R")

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
    "initial_infected": 5,
    "kernel_scale": 1.0,
    "seed": 2024,
    "frame_interval": 5,
}


def _reflect(value, size):
    """Reflect a coordinate back into the interval [0, size]."""
    if value < 0:
        value = -value
    if value > size:
        value = 2.0 * size - value
    return min(max(value, 0.0), size)


class Individual:
    """A single person located on the grid with an epidemiological state."""

    def __init__(self, x, y, state, rng=None):
        if state not in STATES:
            raise ValueError(f"state must be one of {STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0
        self.rng = rng  # random.Random instance, or None to use the random module

    def _generator(self):
        """Return the random generator used by this individual."""
        return self.rng if self.rng is not None else random

    def move(self, sigma, grid_size):
        """Perform one Brownian motion step; isolated individuals stay still."""
        if self.is_isolated or sigma <= 0:
            return
        gen = self._generator()
        self.x = _reflect(self.x + gen.gauss(0.0, sigma), grid_size)
        self.y = _reflect(self.y + gen.gauss(0.0, sigma), grid_size)

    def _start_isolation(self):
        """Put the individual into isolation."""
        self.is_isolated = True
        self.isolation_time = 0.0

    def _release(self):
        """End isolation."""
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of state progression (E->I, I->R) and isolation management.

        sigma_rate: E -> I rate; gamma: I -> R rate;
        v1: exposed isolation rate; v2: infectious isolation rate;
        isolation_duration: days of isolation before release.
        """
        gen = self._generator()

        # State progression
        if self.state == "E" and gen.random() < min(sigma_rate * dt, 1.0):
            self.state = "I"
        elif self.state == "I" and gen.random() < min(gamma * dt, 1.0):
            self.state = "R"

        # Isolation of newly symptomatic / exposed individuals
        if not self.is_isolated:
            if self.state == "E" and v1 > 0 and gen.random() < min(v1 * dt, 1.0):
                self._start_isolation()
            elif self.state == "I" and v2 > 0 and gen.random() < min(v2 * dt, 1.0):
                self._start_isolation()
        else:
            if self.state == "R":
                self._release()
            else:
                self.isolation_time += dt
                if self.isolation_time >= isolation_duration:
                    self._release()


class SpatialBrownianModel:
    """Agent-based spatial SEIR model driven by Brownian motion."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.grid_size = check_positive("grid_size", cfg["grid_size"])
        self.num_individuals = int(check_positive("num_individuals", cfg["num_individuals"]))
        self.sigma = check_non_negative("sigma", cfg["sigma"])
        self.beta = check_non_negative("beta", cfg["beta"])
        if self.beta > 1:
            raise ValueError("beta is a probability and must not exceed 1")
        self.sigma_rate = check_non_negative("sigma_rate", cfg["sigma_rate"])
        self.gamma = check_non_negative("gamma", cfg["gamma"])
        self.v1 = check_non_negative("v1", cfg["v1"])
        self.v2 = check_non_negative("v2", cfg["v2"])
        self.isolation_duration = check_non_negative(
            "isolation_duration", cfg["isolation_duration"]
        )
        self.days = check_days(cfg["days"])
        self.dt = check_time_step(cfg["dt"])
        self.initial_infected = int(
            check_non_negative("initial_infected", cfg["initial_infected"])
        )
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.kernel_scale = check_positive("kernel_scale", cfg["kernel_scale"])
        self.seed = int(cfg["seed"])
        self.frame_interval = max(1, int(cfg["frame_interval"]))

        self.rng = random.Random(self.seed)
        self.np_rng = np.random.default_rng(self.seed)
        self.individuals = self._create_population()

    def _create_population(self):
        """Place individuals uniformly at random; the first ones are infectious."""
        people = []
        for index in range(self.num_individuals):
            x = self.rng.uniform(0.0, self.grid_size)
            y = self.rng.uniform(0.0, self.grid_size)
            state = "I" if index < self.initial_infected else "S"
            people.append(Individual(x, y, state, rng=self.rng))
        return people

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step: susceptibles near infectious people may become exposed.

        Returns the number of new exposures. Only non-isolated infectious
        individuals transmit. No movement or other state changes happen here.
        """
        infected = [p for p in self.individuals if p.state == "I" and not p.is_isolated]
        susceptible = [p for p in self.individuals if p.state == "S"]
        if not infected or not susceptible or self.beta == 0:
            return 0

        sx = np.array([p.x for p in susceptible])
        sy = np.array([p.y for p in susceptible])
        log_escape = np.zeros(len(susceptible))
        two_k2 = 2.0 * self.kernel_scale ** 2
        chunk = 256
        for start in range(0, len(infected), chunk):
            block = infected[start:start + chunk]
            ix = np.array([p.x for p in block])
            iy = np.array([p.y for p in block])
            d2 = (ix[:, None] - sx[None, :]) ** 2 + (iy[:, None] - sy[None, :]) ** 2
            prob = np.clip(self.beta * np.exp(-d2 / two_k2), 0.0, 1.0 - 1e-12)
            log_escape += np.log1p(-prob).sum(axis=0)

        infection_prob = -np.expm1(log_escape)
        hits = self.np_rng.random(len(susceptible)) < infection_prob
        for person, hit in zip(susceptible, hits):
            if hit:
                person.state = "E"
        return int(hits.sum())

    def _counts(self):
        """Return state counts and the number of isolated individuals."""
        counts = {state: 0 for state in STATES}
        isolated = 0
        for person in self.individuals:
            counts[person.state] += 1
            if person.is_isolated:
                isolated += 1
        return counts, isolated

    def _snapshot(self, time_value):
        """Capture positions and states for animation frames."""
        return {
            "time": float(time_value),
            "x": np.array([p.x for p in self.individuals]),
            "y": np.array([p.y for p in self.individuals]),
            "state": np.array([p.state for p in self.individuals]),
            "isolated": np.array([p.is_isolated for p in self.individuals], dtype=bool),
        }

    def run_simulation(self):
        """Run the simulation.

        Returns a dictionary with:
            time: day values; S, E, I, R: counts per time step;
            isolated: number of isolated individuals per time step;
            snapshots: list of frame snapshots every frame_interval steps.
        """
        n_steps = int(round(self.days / self.dt))
        if n_steps < 1:
            raise ValueError("simulation must contain at least one step")
        time = np.arange(n_steps + 1) * self.dt
        history = {state: np.zeros(n_steps + 1) for state in STATES}
        isolated_history = np.zeros(n_steps + 1)
        snapshots = []

        def record(step):
            counts, isolated = self._counts()
            for state in STATES:
                history[state][step] = counts[state]
            isolated_history[step] = isolated
            if step % self.frame_interval == 0:
                snapshots.append(self._snapshot(step * self.dt))

        record(0)
        step_sigma = self.sigma * math.sqrt(self.dt)
        for step in range(1, n_steps + 1):
            for person in self.individuals:
                person.move(step_sigma, self.grid_size)
            self.transmission_step()
            for person in self.individuals:
                person.update_state(
                    self.sigma_rate,
                    self.gamma,
                    self.v1,
                    self.v2,
                    self.isolation_duration,
                    self.dt,
                )
            record(step)

        return {
            "time": time,
            "S": history["S"],
            "E": history["E"],
            "I": history["I"],
            "R": history["R"],
            "isolated": isolated_history,
            "snapshots": snapshots,
        }
