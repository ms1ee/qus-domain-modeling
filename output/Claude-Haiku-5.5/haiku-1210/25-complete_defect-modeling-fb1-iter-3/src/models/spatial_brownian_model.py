"""Spatial SEIR-type model with Brownian motion on a 2D grid.

Individuals live on a grid_size x grid_size square with reflecting
boundaries. Each step: (1) infectious individuals transmit to nearby
susceptibles with a distance-dependent probability, (2) disease progression
and isolation are updated, (3) every non-isolated individual performs a
Brownian motion step.
"""

import math

import numpy as np

from models.base import (steps_per_day, validate_days, validate_non_negative,
                         validate_positive)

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
    "kernel_scale": 2.0,
    "seed": None,
}


def _rate_to_probability(rate, dt):
    """Convert a per-day rate into the probability of an event within dt."""
    return 1.0 - math.exp(-rate * dt)


def _reflect(value, size):
    """Reflect a coordinate back into [0, size] at the grid boundaries."""
    period = 2.0 * size
    reduced = math.fmod(value, period)
    if reduced < 0:
        reduced += period
    if reduced > size:
        reduced = period - reduced
    return reduced


class Individual:
    """A single individual with position, disease state and isolation status."""

    def __init__(self, x, y, state="S"):
        if state not in VALID_STATES:
            raise ValueError(f"state must be one of {VALID_STATES}, got {state!r}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """Perform one Brownian motion step; isolated individuals do not move."""
        if sigma < 0:
            raise ValueError("sigma must be non-negative")
        if grid_size <= 0:
            raise ValueError("grid_size must be positive")
        if self.is_isolated or sigma == 0:
            return
        d_x, d_y = np.random.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + d_x, grid_size)
        self.y = _reflect(self.y + d_y, grid_size)

    def start_isolation(self):
        """Put the individual into isolation."""
        self.is_isolated = True
        self.isolation_time = 0.0

    def end_isolation(self):
        """Release the individual from isolation."""
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression and isolation.

        sigma_rate: E -> I rate; gamma: I -> R rate; v1 / v2: isolation
        rates of exposed / infectious individuals; isolation_duration: days
        in isolation before release; dt: step length in days.
        """
        if dt <= 0:
            raise ValueError("dt must be positive")
        # 1. Advance the isolation clock and release when the duration ends.
        released = False
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.end_isolation()
                released = True
        # 2. Disease progression.
        if self.state == "E":
            if np.random.random() < _rate_to_probability(sigma_rate, dt):
                self.state = "I"
        elif self.state == "I":
            if np.random.random() < _rate_to_probability(gamma, dt):
                self.state = "R"
                self.end_isolation()
        # 3. Isolation of exposed or infectious individuals. An individual
        #    released in this step is not isolated again within the same step.
        if not self.is_isolated and not released:
            if self.state == "E" and np.random.random() < _rate_to_probability(v1, dt):
                self.start_isolation()
            elif self.state == "I" and np.random.random() < _rate_to_probability(v2, dt):
                self.start_isolation()


class SpatialBrownianModel:
    """Spatial epidemic model with Brownian motion and isolation."""

    def __init__(self, config=None):
        user = dict(config or {})
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(user)
        self.grid_size = validate_positive("grid_size", cfg["grid_size"])
        num = int(cfg["num_individuals"])
        if num <= 0 or num != cfg["num_individuals"]:
            raise ValueError("num_individuals must be a positive integer")
        self.num_individuals = num
        if "initial_infected" not in user:
            # Default seed count cannot exceed the population size.
            cfg["initial_infected"] = min(DEFAULT_CONFIG["initial_infected"], num)
        self.initial_infected = int(cfg["initial_infected"])
        if not 0 <= self.initial_infected <= self.num_individuals:
            raise ValueError("initial_infected must be between 0 and num_individuals")
        self.sigma = validate_non_negative("sigma", cfg["sigma"])
        self.beta = validate_non_negative("beta", cfg["beta"])
        self.sigma_rate = validate_non_negative("sigma_rate", cfg["sigma_rate"])
        self.gamma = validate_non_negative("gamma", cfg["gamma"])
        self.v1 = validate_non_negative("v1", cfg["v1"])
        self.v2 = validate_non_negative("v2", cfg["v2"])
        self.isolation_duration = validate_positive("isolation_duration",
                                                    cfg["isolation_duration"])
        self.days = validate_days(cfg["days"])
        self.dt = float(cfg["dt"])
        steps_per_day(self.dt)  # validates dt
        self.kernel_scale = validate_positive("kernel_scale", cfg["kernel_scale"])
        self.seed = cfg["seed"]
        if self.seed is not None:
            np.random.seed(int(self.seed))
        self.individuals = self._create_population()

    def _create_population(self):
        """Place individuals uniformly at random; the first ones are infected."""
        positions = np.random.uniform(0.0, self.grid_size, size=(self.num_individuals, 2))
        individuals = []
        for idx in range(self.num_individuals):
            state = "I" if idx < self.initial_infected else "S"
            individuals.append(Individual(positions[idx, 0], positions[idx, 1], state))
        return individuals

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def transmission_step(self):
        """One infection step.

        Each non-isolated susceptible is infected with probability
        1 - prod_j(1 - beta * K(d_ij)) over non-isolated infectious j, where
        K(d) = exp(-d^2 / (2 * kernel_scale^2)). Infected susceptibles become "E".
        """
        sources = [idx for idx, ind in enumerate(self.individuals)
                   if ind.state == "I" and not ind.is_isolated]
        targets = [idx for idx, ind in enumerate(self.individuals)
                   if ind.state == "S" and not ind.is_isolated]
        if not sources or not targets:
            return
        src_x = np.array([self.individuals[i].x for i in sources])
        src_y = np.array([self.individuals[i].y for i in sources])
        tgt_x = np.array([self.individuals[i].x for i in targets])
        tgt_y = np.array([self.individuals[i].y for i in targets])
        d_sq = ((tgt_x[:, None] - src_x[None, :]) ** 2
                + (tgt_y[:, None] - src_y[None, :]) ** 2)
        kernel = np.exp(-d_sq / (2.0 * self.kernel_scale ** 2))
        per_contact = np.clip(self.beta * kernel, 0.0, 1.0)
        p_infect = 1.0 - np.prod(1.0 - per_contact, axis=1)
        draws = np.random.random(len(targets)) < p_infect
        for idx in np.asarray(targets)[draws]:
            self.individuals[int(idx)].state = "E"

    def state_counts(self):
        """Return counts of S, E, I, R and isolated individuals."""
        counts = {state: 0 for state in VALID_STATES}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        counts["isolated"] = isolated
        return counts

    def run_simulation(self, frame_callback=None):
        """Run the spatial simulation.

        frame_callback(day, individuals), if given, is called for day 0 and
        after every simulated day (used to draw animation frames).
        Returns a dict of numpy arrays: time, S, E, I, R, isolated (one value
        per day from day 0 to day `days`).
        """
        n_sub = steps_per_day(self.dt)
        h = 1.0 / n_sub
        history = {"time": [], "S": [], "E": [], "I": [], "R": [], "isolated": []}

        def record(day):
            counts = self.state_counts()
            history["time"].append(float(day))
            for key in ("S", "E", "I", "R", "isolated"):
                history[key].append(counts[key])
            if frame_callback is not None:
                frame_callback(day, self.individuals)

        record(0)
        total_steps = self.days * n_sub
        for step in range(1, total_steps + 1):
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                 self.isolation_duration, h)
            move_scale = self.sigma * math.sqrt(h)
            for ind in self.individuals:
                ind.move(move_scale, self.grid_size)
            if step % n_sub == 0:
                record(step // n_sub)
        return {key: np.asarray(values, dtype=float) for key, values in history.items()}
