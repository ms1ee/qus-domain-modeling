"""Spatial SEIR-type model with Brownian motion on a 2-D grid.

Individuals move by independent Brownian steps (reflecting boundaries) on a
grid of ``grid_size`` x ``grid_size`` units. Infection is possible between a
susceptible and an infectious individual that are within
``transmission_distance`` grid units of each other. For each such contact the
infection probability is beta * (1 - d / transmission_distance), decreasing
with distance and vanishing at the threshold. Contacts from several infectious
neighbours combine independently.

Isolation: exposed individuals are isolated at rate v1 and infectious ones at
rate v2 (per day). Isolated individuals stop moving and take part in no
transmission. They are released after ``isolation_duration`` days.
"""

from collections import defaultdict

import numpy as np

from models._common import ConfigErrors, check_days, check_int, check_number

VALID_STATES = ("S", "E", "I", "R")

DEFAULT_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "sigma_rate": 1.0 / 5.2,
    "gamma": 0.1,
    "v1": 1.0 / 5.0,
    "v2": 1.0 / 3.0,
    "isolation_duration": 14,
    "days": 120,
    "dt": 1.0,
    "initial_infected": 10,
    "transmission_distance": 4.0,
}


def _event_occurs(rate, dt):
    """Return True with probability 1 - exp(-rate * dt) (a Poisson event in time dt)."""
    if rate <= 0:
        return False
    return np.random.random() < 1.0 - np.exp(-rate * dt)


def _reflect(coord, size):
    """Reflect a coordinate back into [0, size] (reflecting boundary)."""
    span = 2.0 * size
    folded = np.mod(coord, span)
    if folded > size:
        folded = span - folded
    return float(min(max(folded, 0.0), size - 1e-9))


class Individual:
    """One person with a position, an epidemiological state and an isolation status."""

    def __init__(self, x, y, state="S"):
        if state not in VALID_STATES:
            raise ValueError(f"Invalid state {state!r}; expected one of {VALID_STATES}")
        self.x = float(x)
        self.y = float(y)
        self.state = state
        self.is_isolated = False
        self.isolation_time = 0.0

    def move(self, sigma, grid_size):
        """One Brownian motion step (one day). Isolated individuals do not move."""
        if self.is_isolated:
            return
        self.x = _reflect(self.x + np.random.normal(0.0, sigma), grid_size)
        self.y = _reflect(self.y + np.random.normal(0.0, sigma), grid_size)

    def _isolate(self):
        self.is_isolated = True
        self.isolation_time = 0.0

    def update_state(self, sigma_rate, gamma, v1, v2, isolation_duration, dt):
        """One time step of disease progression and isolation.

        * E -> I at rate ``sigma_rate``; exposed individuals may enter isolation at rate v1.
        * I -> R at rate ``gamma``; infectious individuals may enter isolation at rate v2.
        * Isolation time grows by ``dt`` per call; isolation ends after ``isolation_duration``.
        """
        if self.is_isolated:
            self.isolation_time += dt
            if self.isolation_time >= isolation_duration:
                self.is_isolated = False
                self.isolation_time = 0.0

        if self.state == "E":
            if _event_occurs(sigma_rate, dt):
                self.state = "I"
            elif not self.is_isolated and _event_occurs(v1, dt):
                self._isolate()
        elif self.state == "I":
            if _event_occurs(gamma, dt):
                self.state = "R"
                self.is_isolated = False
                self.isolation_time = 0.0
            elif not self.is_isolated and _event_occurs(v2, dt):
                self._isolate()


class SpatialBrownianModel:
    """Agent-based spatial epidemic model driven by Brownian motion."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.config = cfg
        errors = ConfigErrors()

        def num(name, minimum=0.0, strict=False, maximum=None):
            return errors.run(lambda: check_number(
                name, cfg[name], minimum=minimum, maximum=maximum, strict_min=strict))

        self.grid_size = num("grid_size", 0.0, True)
        self.num_individuals = errors.run(
            lambda: check_int("num_individuals", cfg["num_individuals"], minimum=1))
        self.sigma = num("sigma")
        self.beta = num("beta", maximum=1.0)
        self.sigma_rate = num("sigma_rate")
        self.gamma = num("gamma")
        self.v1 = num("v1")
        self.v2 = num("v2")
        self.isolation_duration = num("isolation_duration", 0.0, True)
        self.transmission_distance = num("transmission_distance", 0.0, True)
        self.days = errors.run(lambda: check_days(cfg["days"]))
        self.dt = num("dt", 0.0, True, 1.0)
        self.initial_infected = errors.run(
            lambda: check_int("initial_infected", cfg["initial_infected"], minimum=0))
        if None not in (self.num_individuals, self.initial_infected) \
                and self.initial_infected > self.num_individuals:
            errors.messages.append(
                f"initial_infected ({self.initial_infected}) exceeds num_individuals "
                f"({self.num_individuals})")
        errors.raise_if_any("Invalid spatial model configuration")

        self.individuals = []
        self._create_population()
        self.history = None
        self.snapshots = []

    def _create_population(self):
        """Place individuals uniformly at random; choose the initial infected at random."""
        n = self.num_individuals
        positions = np.random.uniform(0.0, self.grid_size, size=(n, 2))
        infected = set(np.random.choice(n, size=self.initial_infected, replace=False).tolist())
        self.individuals = [
            Individual(positions[k, 0], positions[k, 1], "I" if k in infected else "S")
            for k in range(n)
        ]

    @staticmethod
    def calculate_distance(ind1, ind2):
        """Euclidean distance between two individuals (grid units)."""
        return float(np.hypot(ind1.x - ind2.x, ind1.y - ind2.y))

    def _bin_of(self, ind):
        """Spatial bin of an individual; bins have side ``transmission_distance``.

        Any two individuals within the threshold distance lie in the same or in
        adjacent bins, so checking the 3x3 neighbourhood finds every contact.
        """
        size = self.transmission_distance
        return (int(np.floor(ind.x / size)), int(np.floor(ind.y / size)))

    def transmission_step(self):
        """One infection step: infected susceptibles become exposed ('E').

        Only non-isolated individuals take part. For each susceptible and
        infectious pair within ``transmission_distance`` the infection
        probability is beta * (1 - d / transmission_distance). The probabilities
        of all infectious contacts combine independently. States are updated
        only after all probabilities are computed, so the step is simultaneous.
        """
        bins = defaultdict(lambda: {"S": [], "I": []})
        for ind in self.individuals:
            if ind.is_isolated or ind.state not in ("S", "I"):
                continue
            bins[self._bin_of(ind)][ind.state].append(ind)

        newly_exposed = []
        for (bx, by), group in bins.items():
            if not group["S"]:
                continue
            neighbour_infectious = []
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    neighbour_infectious.extend(bins.get((bx + dx, by + dy), {"I": []})["I"])
            if not neighbour_infectious:
                continue
            for susceptible in group["S"]:
                escape = 1.0
                for infector in neighbour_infectious:
                    d = self.calculate_distance(susceptible, infector)
                    if d <= self.transmission_distance:
                        p = self.beta * (1.0 - d / self.transmission_distance)
                        escape *= 1.0 - min(max(p, 0.0), 1.0)
                if np.random.random() < 1.0 - escape:
                    newly_exposed.append(susceptible)
        for ind in newly_exposed:
            ind.state = "E"

    def run_simulation(self, snapshot_interval=None):
        """Simulate ``days`` days.

        Each day: move all individuals, apply transmission, then update states.
        Returns arrays 'time', 'S', 'E', 'I', 'R', 'isolated' (one value per day
        from 0 to days) and 'snapshots' (list of dicts saved every
        ``snapshot_interval`` days, for animation frames).
        """
        history = {"time": [], "S": [], "E": [], "I": [], "R": [], "isolated": []}
        snapshots = []

        def record(day):
            counts = {state: 0 for state in VALID_STATES}
            isolated = 0
            for ind in self.individuals:
                counts[ind.state] += 1
                isolated += int(ind.is_isolated)
            for state in VALID_STATES:
                history[state].append(counts[state])
            history["time"].append(day)
            history["isolated"].append(isolated)
            if snapshot_interval and day % snapshot_interval == 0:
                snapshots.append({
                    "day": day,
                    "x": np.array([ind.x for ind in self.individuals]),
                    "y": np.array([ind.y for ind in self.individuals]),
                    "state": [ind.state for ind in self.individuals],
                    "isolated": np.array([ind.is_isolated for ind in self.individuals], dtype=bool),
                })

        record(0)
        for day in range(1, self.days + 1):
            for ind in self.individuals:
                ind.move(self.sigma, self.grid_size)
            self.transmission_step()
            for ind in self.individuals:
                ind.update_state(self.sigma_rate, self.gamma, self.v1, self.v2,
                                 self.isolation_duration, self.dt)
            record(day)

        self.history = {key: np.asarray(values) for key, values in history.items()}
        self.snapshots = snapshots
        result = dict(self.history)
        result["snapshots"] = snapshots
        return result
