"""Seven-compartment SEIR model with isolation and hospital treatment.

Compartments: S, E, I, Sq (isolated susceptible), Eq (isolated exposed),
H (hospitalised) and R.

Transitions (rates per day):
    S  -> E   beta * S * I / N        (infection)
    S  -> Sq  q * S                   (isolation of susceptibles)
    Sq -> S   lambda_val * Sq         (release from isolation)
    E  -> I   sigma * E               (progression)
    E  -> Eq  alpha * E               (isolation of exposed)
    Eq -> I   sigma * Eq              (progression of isolated exposed)
    Eq -> R   deltaH * Eq             (quarantine clearance)
    I  -> R   gamma * I               (natural recovery)
    I  -> H   deltaI * I              (hospitalisation)
    H  -> R   gammaI * H              (hospital recovery)

A rate equal to zero disables the corresponding transition.
"""

import numpy as np

from config import get_model_config
from models.integrators import rk4_integrate, to_result
from validation import (
    check_population_sum,
    check_result_arrays,
    require_days,
    require_non_negative,
    require_positive,
    require_time_step,
)

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")
INITIAL_KEYS = {
    "S": "S0",
    "E": "E0",
    "I": "I0",
    "Sq": "Sq0",
    "Eq": "Eq0",
    "H": "H0",
    "R": "R0",
}
RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI",
             "lambda_val", "deltaH", "alpha")


class IsolationSEIRModel:
    """SEIR model extended with isolation and hospitalisation compartments."""

    def __init__(self, config=None):
        cfg = get_model_config("isolation_seir", config)
        self.N = require_positive("N", cfg["N"])
        for key in RATE_KEYS:
            setattr(self, key, require_non_negative(key, cfg[key]))
        self.lambda_val = require_non_negative("lambda_val", cfg["lambda_val"])
        self.initial_values = {}
        for name in STATE_NAMES:
            self.initial_values[name] = require_non_negative(
                INITIAL_KEYS[name], cfg[INITIAL_KEYS[name]]
            )
        check_population_sum(self.N, self.initial_values)
        self.initial_state = np.array(
            [self.initial_values[name] for name in STATE_NAMES], dtype=float
        )
        self.days = require_days(cfg["days"])
        self.dt = require_time_step(cfg["dt"])

        # Populated by solve_ode()
        self.time = None
        self.S = None
        self.E = None
        self.I = None
        self.Sq = None
        self.Eq = None
        self.H = None
        self.R = None

    def _derivative(self):
        """Return the right-hand side function of the ODE system."""
        N = self.N
        beta, sigma, gamma = self.beta, self.sigma, self.gamma
        q, delta_i, gamma_i = self.q, self.deltaI, self.gammaI
        lam, delta_h, alpha = self.lambda_val, self.deltaH, self.alpha

        def deriv(y):
            s, e, i, sq, eq, h, r = y
            infection = beta * s * i / N
            isolate_s = q * s
            release_s = lam * sq
            isolate_e = alpha * e
            d_s = -infection - isolate_s + release_s
            d_e = infection - sigma * e - isolate_e
            d_i = sigma * e + sigma * eq - (gamma + delta_i) * i
            d_sq = isolate_s - release_s
            d_eq = isolate_e - sigma * eq - delta_h * eq
            d_h = delta_i * i - gamma_i * h
            d_r = gamma * i + gamma_i * h + delta_h * eq
            return np.array([d_s, d_e, d_i, d_sq, d_eq, d_h, d_r])

        return deriv

    def solve_ode(self):
        """Integrate the system and set the attributes S, E, I, Sq, Eq, H, R, time.

        Returns the same data as a dict for convenience.
        """
        out = rk4_integrate(self._derivative(), self.initial_state, self.days, self.dt)
        result = to_result(out, list(STATE_NAMES))
        check_result_arrays(result, STATE_NAMES, self.N)
        self.time = result["time"]
        self.S = result["S"]
        self.E = result["E"]
        self.I = result["I"]
        self.Sq = result["Sq"]
        self.Eq = result["Eq"]
        self.H = result["H"]
        self.R = result["R"]
        return result
