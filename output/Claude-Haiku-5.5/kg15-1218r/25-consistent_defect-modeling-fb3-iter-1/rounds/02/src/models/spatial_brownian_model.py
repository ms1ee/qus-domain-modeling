"""Spatial SEIR model with Brownian motion on a 2D grid (PRD section 2.4).

Individuals perform Brownian motion on a grid_size x grid_size domain.
A susceptible individual can be infected by every infectious, non-isolated
individual within ``transmission_distance`` grid units. The per-contact
infection probability decays linearly with the distance between the two
individuals:
    p_ij = beta * (1 - d_ij / transmission_distance),   d_ij <= transmission_distance
Spatial buckets of side transmission_distance are used only to find
candidate neighbours quickly. Isolated individuals neither move nor take
part in transmission.
"""

import logging
import math

import numpy as np

from models.parameter_validator import ParameterValidator, is_real

logger = logging.getLogger(__name__)

VALID_STATES = ("S", "E", "I", "R")

DEFAULT_PARAMETERS = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,                 # Brownian motion intensity (grid units per step)
    "beta": 0.04,                 # per-contact transmission probability scale
    "transmission_distance": 4.0,  # transmission distance threshold (grid units)
    "sigma_rate": 0.2,            # E -> I rate (1/day)
    "gamma": 0.1,                 # I -> R rate (1/day)
    "v1": 1.0 / 5.0,              # isolation rate of exposed individuals (1/day)
    "v2": 1.0 / 3.0,              # isolation rate of infectious individuals (1/day)
    "isolation_duration": 14,     # days
    "days": 120,
    "dt": 1.0,
    "initial_infected": 10,
    "seed": None,
}

_rng = np.random.default_rng()


def set_random_seed(seed):
    """Re-seed the module random generator used by all individuals."""
    global _rng
    _rng = np.random.default_rng(seed)


def _reflect(coordinate, upper):
    """Reflect a coordinate back into [0, upper] at the domain boundary."""
    while coordinate < 0.0 or coordinate > upper:
        if coordinate < 0.0:
            coordinate = -coordinate
        if coordinate > upper:
            coordinate = 2.0 * upper - coordinate
    return coordinate


def _event_happens(rate, dt):
    """Bernoulli trial for a Poisson event of the given rate during dt."""
    if rate <= 0.0:
        return False
    return _rng.random() < 1.0 - math.exp(-rate * dt)


class Individual:
    """A single person located on the grid with an epidemiological state."""

    def __init__(self, x, y, state="S", id=None):
        if state not in VALID_STATES:
            raise ValueError(f"invalid state {state!r}; expected one of {VALID_STATES}")
        self.id = id
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """One Brownian motion step; isolated individuals stay in place."""
        if self.is_isolated or sigma <= 0.0:
            return
        dx, dy = _rng.normal(0.0, sigma, size=2)
        self.x = _reflect(self.x + float(dx), float(grid_size))
        self.y = _reflect(self.y + float(dy), float(grid_size))

    def _release(self):
        self.is_isolated = False
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression and isolation management.

        sigma_rate: E -> I rate; gamma: I -> R rate;
        v1 / v2: isolation rates of exposed / infectious individuals;
        isolation_duration: days in isolation before release;
        dt: step length in days (isolation_time grows by dt while isolated).
        """
        # Disease progression
        if self.state == "E" and _event_happens(sigma_rate, dt):
            self.state = "I"
        elif self.state == "I" and _event_happens(gamma, dt):
            self.state = "R"

        # Isolation management
        if self.state == "R":
            self._release()
            return
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self._release()
            return
        rate = v1 if self.state == "E" else (v2 if self.state == "I" else 0.0)
        if _event_happens(rate, dt):
            self.is_isolated = True
            self.isolation_time = 0.0


class SpatialBrownianModel:
    """Spatial SEIR simulation with Brownian motion and isolation strategies."""

    def __init__(self, config=None):
        params = dict(DEFAULT_PARAMETERS)
        params.update(dict(config or {}))
        for key, value in params.items():
            setattr(self, key, value)
        self.individuals = []
        self.snapshots = []
        self.peak_infected = 0
        self.final_size = 0
        self._step_fraction = 1.0
        self._validate()
        if self.seed is not None:
            set_random_seed(int(self.seed))
        self.individuals = self._create_individuals()

    # ------------------------------------------------------------------
    # Validation and setup
    # ------------------------------------------------------------------
    def _validate(self):
        """Raise ValueError for invalid spatial configuration."""
        if not (is_real(self.grid_size) and self.grid_size > 0):
            raise ValueError("Invalid Spatial model parameters: grid_size must be a positive number")
        if not (is_real(self.transmission_distance) and self.transmission_distance > 0):
            raise ValueError("Invalid Spatial model parameters: transmission_distance must be positive")
        n = self.num_individuals
        i0 = self.initial_infected
        if is_real(n) and is_real(i0):
            initial = {"S": n - i0, "I": i0}
        else:
            initial = {"S": 0, "I": 0}
        errors = ParameterValidator().validate(
            "Spatial", n,
            {"sigma": self.sigma, "beta": self.beta, "sigma_rate": self.sigma_rate,
             "gamma": self.gamma, "v1": self.v1, "v2": self.v2,
             "isolation_duration": self.isolation_duration},
            initial, self.days, self.dt)
        ParameterValidator.raise_if_invalid("Spatial", errors)

    def _create_individuals(self):
        """Place individuals uniformly at random; mark initial_infected of them as I."""
        n = int(self.num_individuals)
        coords = _rng.uniform(0.0, float(self.grid_size), size=(n, 2))
        chosen = _rng.choice(n, size=int(self.initial_infected), replace=False)
        infected = set(int(i) for i in chosen)
        people = []
        for idx in range(n):
            state = "I" if idx in infected else "S"
            people.append(Individual(coords[idx, 0], coords[idx, 1], state, id=idx))
        return people

    # ------------------------------------------------------------------
    # Model mechanics
    # ------------------------------------------------------------------
    def calculate_distance(self, ind1, ind2):
        """Euclidean distance between two individuals in grid units."""
        return math.hypot(ind1.x - ind2.x, ind1.y - ind2.y)

    def _cell_index(self, ind):
        """Spatial bucket (side = transmission_distance) containing an individual."""
        cell = float(self.transmission_distance)
        return int(ind.x // cell), int(ind.y // cell)

    def transmission_step(self):
        """One infection step: susceptibles within transmission_distance of an
        infectious, non-isolated individual may become E.

        Positions and other states are not modified. Returns the number of
        new exposures.
        """
        cell = float(self.transmission_distance)
        buckets = {}
        for ind in self.individuals:
            if ind.state == "I" and not ind.is_isolated:
                buckets.setdefault(self._cell_index(ind), []).append(ind)
        if not buckets:
            return 0

        newly_exposed = []
        for susceptible in self.individuals:
            if susceptible.state != "S" or susceptible.is_isolated:
                continue
            cx, cy = self._cell_index(susceptible)
            escape = 1.0
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for source in buckets.get((cx + dx, cy + dy), ()):
                        dist = self.calculate_distance(susceptible, source)
                        if dist > cell:
                            continue
                        p = self.beta * (1.0 - dist / cell) * self._step_fraction
                        p = min(max(p, 0.0), 1.0)
                        escape *= 1.0 - p
            if escape < 1.0 and _rng.random() < 1.0 - escape:
                newly_exposed.append(susceptible)

        for ind in newly_exposed:
            ind.state = "E"
        return len(newly_exposed)

    # ------------------------------------------------------------------
    # Simulation
    # ------------------------------------------------------------------
    def _record(self, history):
        counts = {state: 0 for state in VALID_STATES}
        isolated = 0
        for ind in self.individuals:
            counts[ind.state] += 1
            if ind.is_isolated:
                isolated += 1
        for state in VALID_STATES:
            history[state].append(counts[state])
        history["isolated"].append(isolated)

    def _snapshot(self, day):
        """Positions and states of all individuals at a given day."""
        return {
            "day": day,
            "x": np.array([ind.x for ind in self.individuals], dtype=float),
            "y": np.array([ind.y for ind in self.individuals], dtype=float),
            "states": np.array([ind.state for ind in self.individuals], dtype="<U1"),
            "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
        }

    def run_simulation(self, record_snapshots=True):
        """Run the stochastic spatial simulation.

        Each step performs transmission, Brownian movement and state update.
        Steps are grouped into days (1 / dt steps per day).

        Returns
        -------
        dict with numpy arrays "S", "E", "I", "R", "isolated" (one value per day)
        and "time" (day index). Frame snapshots are stored in self.snapshots.
        """
        self._validate()
        if self.seed is not None:
            set_random_seed(int(self.seed))
        self.individuals = self._create_individuals()

        steps_per_day = max(1, int(round(1.0 / float(self.dt))))
        dt_step = 1.0 / steps_per_day
        self._step_fraction = dt_step
        sigma_step = float(self.sigma) * math.sqrt(dt_step)
        total_steps = int(self.days) * steps_per_day

        history = {"S": [], "E": [], "I": [], "R": [], "isolated": []}
        self.snapshots = []
        self._record(history)
        if record_snapshots:
            self.snapshots.append(self._snapshot(0))

        for step in range(1, total_steps + 1):
            self.transmission_step()
            for ind in self.individuals:
                ind.move(sigma_step, self.grid_size)
            for ind in self.individuals:
                ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                 self.isolation_duration, dt_step)
            if step % steps_per_day == 0:
                day = step // steps_per_day
                self._record(history)
                if record_snapshots:
                    self.snapshots.append(self._snapshot(day))

        results = {key: np.asarray(values, dtype=int) for key, values in history.items()}
        results["time"] = np.arange(int(self.days) + 1)
        self._step_fraction = 1.0
        self.peak_infected = int(results["I"].max())
        self.final_size = int(len(self.individuals) - results["S"][-1])
        return results
