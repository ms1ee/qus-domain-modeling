"""Spatial SEIR-type model with Brownian motion of individuals on a grid."""

import logging
import math
import random

import numpy as np

from validation import (
    check_nonnegative,
    check_positive,
    check_positive_int,
    check_probability,
)

logger = logging.getLogger(__name__)

STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,            # Brownian step standard deviation (grid units/day)
    "beta": 0.04,            # maximal transmission probability per contact
    "sigma_rate": 0.1,       # E -> I rate (per day)
    "gamma": 0.1,            # I -> R rate (per day)
    "v1": 1.0 / 5.0,         # exposed isolation rate (per day)
    "v2": 1.0 / 3.0,         # infectious isolation rate (per day)
    "isolation_duration": 14,
    "days": 100,
    "dt": 1.0,
    "initial_infected": 10,
    "transmission_distance": 4.0,
    "latent_infectious": False,  # True: exposed individuals also transmit
    "seed": 42,
}


def _reflect(position, size):
    """Reflect a coordinate back into the interval [0, size]."""
    if size <= 0:
        return 0.0
    period = 2.0 * size
    wrapped = math.fmod(position, period)
    if wrapped < 0:
        wrapped += period
    if wrapped > size:
        wrapped = period - wrapped
    return wrapped


class Individual:
    """One person located on the grid with an epidemiological state."""

    def __init__(self, x, y, state):
        """Create an individual.

        Args:
            x, y: float coordinates.
            state: one of "S", "E", "I", "R".

        Raises:
            ValueError: if the state is unknown.
        """
        if state not in STATES:
            raise ValueError(f"state must be one of {STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """Perform one Brownian motion step; isolated individuals stay put."""
        if self.is_isolated:
            return
        self.x = _reflect(self.x + random.gauss(0.0, sigma), grid_size)
        self.y = _reflect(self.y + random.gauss(0.0, sigma), grid_size)

    def _release(self):
        """End the current isolation episode."""
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """Apply one time step of state progression and isolation.

        Args:
            sigma_rate: E -> I transition rate.
            gamma: I -> R recovery rate.
            v1: isolation rate for exposed individuals.
            v2: isolation rate for infectious individuals.
            isolation_duration: days an isolation episode lasts.
            dt: time step in days.
        """
        if self.state == "E" and random.random() < min(1.0, sigma_rate * dt):
            self.state = "I"
        if self.state == "I" and random.random() < min(1.0, gamma * dt):
            self.state = "R"
            self._release()
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release()
        elif self.state in ("E", "I"):
            rate = v1 if self.state == "E" else v2
            if random.random() < min(1.0, rate * dt):
                self.is_isolated = True
                self.isolation_time = 0.0


class SpatialBrownianModel:
    """Agent-based spatial epidemic model on a 2-D grid."""

    def __init__(self, config=None):
        """Create the model and its individuals.

        Raises:
            ValueError: for invalid parameter values.
        """
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
        self.grid_size = check_positive("grid_size", cfg["grid_size"])
        self.num_individuals = check_positive_int(
            "num_individuals", cfg["num_individuals"]
        )
        self.sigma = check_nonnegative("sigma", cfg["sigma"])
        self.beta = check_probability("beta", cfg["beta"])
        self.sigma_rate = check_nonnegative("sigma_rate", cfg["sigma_rate"])
        self.gamma = check_nonnegative("gamma", cfg["gamma"])
        self.v1 = check_nonnegative("v1", cfg["v1"])
        self.v2 = check_nonnegative("v2", cfg["v2"])
        self.isolation_duration = check_nonnegative(
            "isolation_duration", cfg["isolation_duration"]
        )
        self.days = check_positive_int("days", cfg["days"])
        self.dt = check_positive("dt", cfg["dt"])
        self.initial_infected = int(
            check_nonnegative("initial_infected", cfg["initial_infected"])
        )
        if self.initial_infected > self.num_individuals:
            raise ValueError("initial_infected cannot exceed num_individuals")
        self.transmission_distance = check_positive(
            "transmission_distance", cfg["transmission_distance"]
        )
        self.latent_infectious = bool(cfg["latent_infectious"])
        self.seed = cfg["seed"]

        if self.seed is not None:
            random.seed(int(self.seed))
        self.individuals = self._create_individuals()
        logger.debug("spatial model created with %d individuals", len(self.individuals))

    def _create_individuals(self):
        """Place individuals uniformly at random; the first ones are infected."""
        individuals = []
        for index in range(self.num_individuals):
            x = random.uniform(0.0, self.grid_size)
            y = random.uniform(0.0, self.grid_size)
            state = "I" if index < self.initial_infected else "S"
            individuals.append(Individual(x, y, state))
        return individuals

    def calculate_distance(self, ind1, ind2):
        """Return the Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """Infect susceptible individuals near infectious ones.

        Each susceptible receives the contact probability
        ``beta * max(0, 1 - d / transmission_distance)`` from every infectious
        (non-isolated) source; the combined probability is
        ``1 - prod(1 - p_ij)``. Infected susceptibles become "E".
        """
        sources = [
            ind for ind in self.individuals
            if (ind.state == "I" or (self.latent_infectious and ind.state == "E"))
            and not ind.is_isolated
        ]
        targets = [ind for ind in self.individuals if ind.state == "S"]
        if not sources or not targets or self.beta == 0.0:
            return

        src_x = np.array([s.x for s in sources], dtype=float)
        src_y = np.array([s.y for s in sources], dtype=float)
        tgt_x = np.array([t.x for t in targets], dtype=float)
        tgt_y = np.array([t.y for t in targets], dtype=float)
        dist = np.hypot(
            tgt_x[:, None] - src_x[None, :], tgt_y[:, None] - src_y[None, :]
        )
        contact_prob = self.beta * np.clip(
            1.0 - dist / self.transmission_distance, 0.0, 1.0
        )
        infection_prob = 1.0 - np.prod(1.0 - contact_prob, axis=1)
        draws = np.array([random.random() for _ in targets])
        for target, prob, draw in zip(targets, infection_prob, draws):
            if draw < prob:
                target.state = "E"

    def state_counts(self):
        """Return (counts per state, number of isolated individuals)."""
        counts = {state: 0 for state in STATES}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        return counts, isolated

    def _record(self, history, day):
        """Append the current counts for ``day`` to ``history``."""
        counts, isolated = self.state_counts()
        history["time"].append(day)
        for state in STATES:
            history[state].append(counts[state])
        history["isolated"].append(isolated)

    def run_simulation(self, frame_callback=None):
        """Run the simulation day by day.

        Args:
            frame_callback: optional callable(day, model) invoked after each
                recorded day (used to render animation frames).

        Returns:
            dict of numpy arrays: "time", "S", "E", "I", "R", "isolated".
        """
        history = {key: [] for key in ("time", "S", "E", "I", "R", "isolated")}
        self._record(history, 0)
        if frame_callback is not None:
            frame_callback(0, self)
        for day in range(1, self.days + 1):
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(
                    self.sigma_rate, self.gamma, self.v1, self.v2,
                    self.isolation_duration, self.dt,
                )
            self._record(history, day)
            if frame_callback is not None:
                frame_callback(day, self)
        return {key: np.asarray(values, dtype=float) for key, values in history.items()}
