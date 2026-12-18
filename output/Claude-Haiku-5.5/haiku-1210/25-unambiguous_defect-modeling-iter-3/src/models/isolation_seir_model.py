"""Seven-state SEIR model with isolation and hospital treatment.

States: S, E, I, Sq (isolated susceptible), Eq (isolated exposed), H (hospitalised), R.

Transitions (rate form):
    S  -> E   beta * S * I / N        infection
    S  -> Sq  q * S * I               isolation of contacts of infectious people
    Sq -> S   lambda_val * Sq         release of isolated susceptibles
    E  -> I   sigma * E               onset of infectiousness
    E  -> Eq  alpha * E               isolation of exposed individuals
    Eq -> H   deltaH * Eq             hospitalisation of isolated exposed cases
    I  -> H   deltaI * I              hospitalisation of infectious cases
    I  -> R   gamma * I               natural recovery
    H  -> R   gammaI * H              recovery in hospital
A rate of zero disables the corresponding transition.
"""

import numpy as np

from ._ode_utils import integrate_ode, validate_time_settings

RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI",
             "lambda_val", "deltaH", "alpha")

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.4,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.02,
    "deltaH": 0.05,
    "alpha": 0.1,
    "S0": None,       # None -> N minus the other initial states
    "E0": 0,
    "I0": 10,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 1.0,
}

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")


class IsolationSEIRModel:
    """SEIR model extended with isolation (Sq, Eq) and hospital (H) compartments."""

    def __init__(self, config):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.name = "IsolationSEIR"
        self.N = int(cfg["N"])
        for key in RATE_KEYS:
            setattr(self, key, float(cfg[key]))
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.time_step = self.dt
        other = {"E": float(cfg["E0"]), "I": float(cfg["I0"]), "Sq": float(cfg["Sq0"]),
                 "Eq": float(cfg["Eq0"]), "H": float(cfg["H0"]), "R": float(cfg["R0"])}
        s0 = (self.N - sum(other.values())) if cfg["S0"] is None else float(cfg["S0"])
        self.initial_states = [s0, other["E"], other["I"], other["Sq"],
                               other["Eq"], other["H"], other["R"]]
        # Solution arrays, filled by solve_ode().
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None
        self.time = None
        self._validate()

    def _validate(self):
        """Reject negative rates or states and an initial total different from N."""
        if self.N <= 0:
            raise ValueError("total population N must be positive")
        for key in RATE_KEYS:
            if getattr(self, key) < 0:
                raise ValueError(f"rate {key} must be non-negative")
        if any(value < 0 for value in self.initial_states):
            raise ValueError("initial states must be non-negative")
        if abs(sum(self.initial_states) - self.N) > 1e-6 * self.N:
            raise ValueError("initial states must sum to N")
        validate_time_settings(self.days, self.dt)

    def _rhs(self):
        """Return the right-hand side of the seven-state ODE system."""
        n = self.N
        beta, sigma, gamma = self.beta, self.sigma, self.gamma
        q, delta_i, gamma_i = self.q, self.deltaI, self.gammaI
        lam, delta_h, alpha = self.lambda_val, self.deltaH, self.alpha

        def rhs(_t, y):
            s, e, i, sq, eq, h, _r = np.maximum(y, 0.0)
            f_se = beta * s * i / n
            f_sq = q * s * i
            f_qs = lam * sq
            f_ei = sigma * e
            f_eq = alpha * e
            f_qh = delta_h * eq
            f_ih = delta_i * i
            f_ir = gamma * i
            f_hr = gamma_i * h
            return [
                -f_se - f_sq + f_qs,          # S
                f_se - f_ei - f_eq,           # E
                f_ei - f_ih - f_ir,           # I
                f_sq - f_qs,                  # Sq
                f_eq - f_qh,                  # Eq
                f_ih + f_qh - f_hr,           # H
                f_ir + f_hr,                  # R
            ]
        return rhs

    def solve_ode(self):
        """Integrate the model and set the attributes S, E, I, Sq, Eq, H, R and time."""
        y = integrate_ode(self._rhs(), self.initial_states, self.days, self.time_step,
                          method="LSODA")
        (self.S, self.E, self.I, self.Sq,
         self.Eq, self.H, self.R) = [np.clip(row, 0.0, None) for row in y]
        self.time = np.arange(self.days + 1, dtype=float)
