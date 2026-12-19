"""Seven-compartment SEIR model with isolation measures.

Compartments: S (susceptible), E (exposed), I (infectious), Sq (susceptible in
isolation), Eq (exposed in isolation), H (hospitalised), R (removed).

Transition flows (rate constants in per-day units):
    1. S  -> E  : beta * S * I / N        infection by infectious individuals only
    2. S  -> Sq : q * S                   susceptible isolation
    3. Sq -> S  : lambda_val * Sq         release from susceptible isolation
    4. E  -> I  : sigma * E               onset of infectiousness
    5. E  -> Eq : alpha * E               exposed isolation
    6. Eq -> I  : deltaH * Eq             isolated exposed individuals are confirmed
    7. I  -> H  : deltaI * I              hospitalisation
    8. I  -> R  : gamma * I               natural recovery
    9. H  -> R  : gammaI * H              recovery in hospital
A rate of 0 disables the corresponding flow (e.g. lambda_val, alpha, q = 0).
"""

import numpy as np

from numerics import normalize_time_settings, require_number, rk4_integrate

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.5,
    "sigma": 0.1,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.05,
    "alpha": 0.1,
    "S0": 9990,
    "E0": 0,
    "I0": 10,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}


class IsolationSEIRModel:
    """SEIR model extended with susceptible/exposed isolation and hospital treatment."""

    def __init__(self, config=None):
        """Create the model.

        Args:
            config: dict with the keys listed in ``DEFAULT_CONFIG``. Missing keys take
                default values.

        Raises:
            ValueError: if a parameter is invalid or the initial counts do not sum to N.
        """
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
        self.N = require_number("N", cfg["N"], minimum=0, strict=True)
        self.beta = require_number("beta", cfg["beta"], minimum=0)
        self.sigma = require_number("sigma", cfg["sigma"], minimum=0)
        self.gamma = require_number("gamma", cfg["gamma"], minimum=0)
        self.q = require_number("q", cfg["q"], minimum=0)
        self.deltaI = require_number("deltaI", cfg["deltaI"], minimum=0)
        self.gammaI = require_number("gammaI", cfg["gammaI"], minimum=0)
        self.lambda_val = require_number("lambda_val", cfg["lambda_val"], minimum=0)
        self.deltaH = require_number("deltaH", cfg["deltaH"], minimum=0)
        self.alpha = require_number("alpha", cfg["alpha"], minimum=0)
        self.initial_state = np.array([
            require_number("S0", cfg["S0"], minimum=0),
            require_number("E0", cfg["E0"], minimum=0),
            require_number("I0", cfg["I0"], minimum=0),
            require_number("Sq0", cfg["Sq0"], minimum=0),
            require_number("Eq0", cfg["Eq0"], minimum=0),
            require_number("H0", cfg["H0"], minimum=0),
            require_number("R0", cfg["R0"], minimum=0),
        ], dtype=float)
        self.days, self.steps_per_day = normalize_time_settings(cfg["days"], cfg["dt"])
        self.dt = float(cfg["dt"])
        if abs(self.initial_state.sum() - self.N) > 1e-6 * self.N:
            raise ValueError("initial state counts must sum to N")

        # Trajectories set by solve_ode().
        self.time = None
        self.S = None
        self.E = None
        self.I = None
        self.Sq = None
        self.Eq = None
        self.H = None
        self.R = None

    def _derivative(self, y):
        """Right-hand side of the seven-compartment system."""
        s, e, i, sq, eq, h, r = y
        infection = self.beta * s * i / self.N
        susceptible_isolation = self.q * s
        susceptible_release = self.lambda_val * sq
        progression = self.sigma * e
        exposed_isolation = self.alpha * e
        exposed_confirmation = self.deltaH * eq
        hospitalisation = self.deltaI * i
        natural_recovery = self.gamma * i
        hospital_recovery = self.gammaI * h

        ds = -infection - susceptible_isolation + susceptible_release
        de = infection - progression - exposed_isolation
        di = progression + exposed_confirmation - hospitalisation - natural_recovery
        dsq = susceptible_isolation - susceptible_release
        deq = exposed_isolation - exposed_confirmation
        dh = hospitalisation - hospital_recovery
        dr = natural_recovery + hospital_recovery
        return np.array([ds, de, di, dsq, deq, dh, dr])

    def solve_ode(self):
        """Integrate the model and store the daily trajectories as attributes.

        Sets the attributes S, E, I, Sq, Eq, H, R (numpy arrays, one value per day)
        and ``time`` (day indices).
        """
        trajectory = rk4_integrate(self._derivative, self.initial_state,
                                   self.days, self.dt)
        self.time = np.arange(self.days + 1)
        self.S = trajectory[:, 0]
        self.E = trajectory[:, 1]
        self.I = trajectory[:, 2]
        self.Sq = trajectory[:, 3]
        self.Eq = trajectory[:, 4]
        self.H = trajectory[:, 5]
        self.R = trajectory[:, 6]
