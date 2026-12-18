"""Spatial SEIR-type model with Brownian motion on a 2D grid.

* Individuals move with independent Gaussian (Brownian) steps of standard
  deviation ``sigma`` per day, reflected at the grid boundary.
* Transmission only happens between susceptible and infectious individuals
  that share the same grid cell.  The per-pair probability is
  ``beta * max(0, 1 - d / distance_threshold)`` where ``d`` is the Euclidean
  distance between the two individuals.
* Isolated individuals neither move nor transmit or receive infection.
  Exposed individuals are isolated with probability v1 per day, infectious
  ones with probability v2 per day; isolation lasts ``isolation_duration``
  days.
"""

import math

import numpy as np

from models._validation import check_population, check_rate, check_time, is_real_number, raise_if_errors

_RNG = np.random.default_rng(42)
STATE_CODES = {"S": 0, "E": 1, "I": 2, "R": 3}
VALID_STATES = tuple(STATE_CODES)


def set_random_seed(seed):
    """Re-seed the module-level random generator used by all individuals."""
    global _RNG
    _RNG = np.random.default_rng(seed)


def _reflect(position, upper):
    """Reflect a coordinate back into the interval [0, upper]."""
    if position < 0.0:
        position = -position
    if position > upper:
        position = 2.0 * upper - position
    return min(max(position, 0.0), upper)


class Individual:
    """A single agent with position, epidemiological state and isolation status."""

    def __init__(self, x, y, state):
        if state not in STATE_CODES:
            raise ValueError(f"invalid state {state!r}; expected one of {VALID_STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """Perform one Brownian motion step; isolated individuals stay put."""
        if self.is_isolated:
            return
        dx, dy = _RNG.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + dx, grid_size)
        self.y = _reflect(self.y + dy, grid_size)

    def _start_isolation(self):
        self.is_isolated = True
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """Advance disease progression and isolation by one time step ``dt``.

        * E -> I with probability ``sigma_rate * dt``.
        * I -> R with probability ``gamma * dt``.
        * Isolated individuals accumulate ``isolation_time`` by ``dt`` and are
          released once it reaches ``isolation_duration``.
        * Non-isolated E individuals are isolated with probability ``v1 * dt``,
          non-isolated I individuals with probability ``v2 * dt``.
        """
        if self.state == "E":
            if _RNG.random() < min(1.0, sigma_rate * dt):
                self.state = "I"
        elif self.state == "I":
            if _RNG.random() < min(1.0, gamma * dt):
                self.state = "R"

        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0
        elif self.state == "E" and v1 > 0 and _RNG.random() < min(1.0, v1 * dt):
            self._start_isolation()
        elif self.state == "I" and v2 > 0 and _RNG.random() < min(1.0, v2 * dt):
            self._start_isolation()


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
    "distance_threshold": 4.0,
    "seed": 42,
    "record_frames": True,
}


class SpatialBrownianModel:
    """Agent-based spatial epidemic model driven by Brownian motion."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
        self.config = cfg
        for key, value in cfg.items():
            setattr(self, key, value)
        self.individuals = []
        self.frames = []
        self.history = {}
        self.validate()
        self.reset()

    def validate(self):
        """Raise ValueError if any parameter is invalid."""
        errors = []
        if not is_real_number(self.grid_size) or self.grid_size <= 0:
            errors.append(f"invalid parameter: grid_size must be positive, got {self.grid_size!r}")
        if not is_real_number(self.num_individuals) or self.num_individuals < 1 \
                or not float(self.num_individuals).is_integer():
            errors.append(
                f"abnormal population: num_individuals must be a positive integer, got {self.num_individuals!r}"
            )
        elif is_real_number(self.initial_infected) and not (
            0 <= self.initial_infected <= self.num_individuals
        ):
            errors.append(
                f"abnormal initial condition: initial_infected={self.initial_infected} "
                f"must lie in [0, {self.num_individuals}]"
            )
        for name in ("sigma", "beta", "sigma_rate", "gamma", "v1", "v2", "isolation_duration"):
            check_rate(name, getattr(self, name), errors)
        if not is_real_number(self.distance_threshold) or self.distance_threshold <= 0:
            errors.append(
                f"invalid parameter: distance_threshold must be positive, got {self.distance_threshold!r}"
            )
        check_time(self.days, self.dt, errors)
        check_population(self.num_individuals, [])  # shape check only; messages handled above
        raise_if_errors(errors, "SpatialBrownianModel")

    def reset(self):
        """Create the population with random positions and initial infections."""
        set_random_seed(self.seed)
        n = int(self.num_individuals)
        positions = _RNG.uniform(0.0, float(self.grid_size), size=(n, 2))
        infected = set(_RNG.choice(n, size=int(self.initial_infected), replace=False).tolist())
        self.individuals = [
            Individual(positions[i, 0], positions[i, 1], "I" if i in infected else "S")
            for i in range(n)
        ]
        self.frames = []
        self.history = {}

    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals in grid units."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def _cell(self, ind):
        """Integer grid cell (column, row) containing the individual."""
        g = int(self.grid_size)
        return (min(int(ind.x), g - 1), min(int(ind.y), g - 1))

    def transmission_step(self):
        """One infection step: susceptibles in the same cell may become exposed.

        Only non-isolated individuals take part.  Positions and other states
        are not changed here.
        """
        groups = {}
        for ind in self.individuals:
            if ind.is_isolated:
                continue
            groups.setdefault(self._cell(ind), []).append(ind)

        newly_exposed = []
        for members in groups.values():
            if len(members) < 2:
                continue
            infectious = [m for m in members if m.state == "I"]
            if not infectious:
                continue
            for susceptible in members:
                if susceptible.state != "S":
                    continue
                for source in infectious:
                    distance = self.calculate_distance(susceptible, source)
                    probability = self.beta * max(0.0, 1.0 - distance / self.distance_threshold)
                    if _RNG.random() < probability:
                        newly_exposed.append(susceptible)
                        break
        for ind in newly_exposed:
            ind.state = "E"

    def snapshot(self):
        """Return positions, state codes and isolation flags as numpy arrays."""
        return {
            "x": np.array([i.x for i in self.individuals], dtype=float),
            "y": np.array([i.y for i in self.individuals], dtype=float),
            "state": np.array([STATE_CODES[i.state] for i in self.individuals], dtype=int),
            "isolated": np.array([i.is_isolated for i in self.individuals], dtype=bool),
        }

    def _record(self, time_value, counts):
        """Append state counts (and optionally a frame snapshot) for this step."""
        states = [i.state for i in self.individuals]
        counts["time"].append(time_value)
        counts["S"].append(states.count("S"))
        counts["E"].append(states.count("E"))
        counts["I"].append(states.count("I"))
        counts["R"].append(states.count("R"))
        counts["isolated"].append(sum(1 for i in self.individuals if i.is_isolated))
        if self.record_frames:
            self.frames.append(self.snapshot())

    def run_simulation(self):
        """Run the agent-based simulation.

        Returns a dictionary with arrays ``time``, ``S``, ``E``, ``I``, ``R``
        and ``isolated`` (one value per time step, including the initial state).
        Individual snapshots are kept in ``self.frames`` when ``record_frames``.
        """
        self.validate()
        self.reset()
        steps = int(round(float(self.days) / float(self.dt)))
        counts = {"time": [], "S": [], "E": [], "I": [], "R": [], "isolated": []}
        sigma_eff = float(self.sigma) * math.sqrt(float(self.dt))
        for step in range(steps + 1):
            self._record(step * float(self.dt), counts)
            if step == steps:
                break
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(
                    self.sigma_rate, self.gamma, self.v1, self.v2,
                    self.isolation_duration, float(self.dt),
                )
            for ind in self.individuals:
                ind.move(sigma_eff, self.grid_size)
        self.history = {key: np.array(value, dtype=float) for key, value in counts.items()}
        return dict(self.history)
