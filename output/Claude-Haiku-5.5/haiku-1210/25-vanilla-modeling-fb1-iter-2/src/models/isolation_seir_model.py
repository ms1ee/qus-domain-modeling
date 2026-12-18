"""Seven-compartment SEIR model with isolation measures.

Compartments: S (susceptible), E (exposed), I (infectious), Sq (isolated susceptible),
Eq (isolated exposed), H (hospitalised), R (removed/recovered).

Transitions (rates per day):
    S  -> E   beta * S * I / N           infection
    S  -> Sq  q * S                      isolation of susceptibles
    Sq -> S   lambda_val * Sq            release from isolation
    E  -> I   sigma * E                  onset of infectiousness
    E  -> Eq  alpha * E                  isolation of exposed individuals
    Eq -> I   gamma * Eq                 progression of isolated exposed individuals
    I  -> H   deltaI * I                 hospitalisation
    I  -> R   gammaI * I                 recovery of infectious individuals
    H  -> R   deltaH * H                 discharge of hospitalised patients

A rate of 0 disables the corresponding transition (used for the "no isolation" case).
Isolated compartments (Sq, Eq) do not transmit infection.
"""
import numpy as np

from models.base_model import InfectiousDiseaseModel, merge_config
from numerics import rk4_integrate, sample_daily
from validation import (
    check_initial_conditions,
    check_non_negative,
    check_population,
    check_time_parameters,
    is_real,
    raise_if_invalid,
)

MAX_DAILY_RATE = 10.0
RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI", "lambda_val", "deltaH", "alpha")
INITIAL_KEYS = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")

DEFAULT_CONFIG = {
    "N": 58500000,
    "beta": 0.3,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.02,
    "deltaH": 0.05,
    "alpha": 0.2,
    "S0": None,          # None -> N minus all other initial compartments
    "E0": 200,
    "I0": 100,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}


def validate_isolation_config(cfg):
    """Return a list of validation error messages for the isolation SEIR configuration."""
    errors = []
    check_population(cfg["N"], errors)
    for key in RATE_KEYS:
        ok = check_non_negative(key, cfg[key], errors)
        if ok and cfg[key] > MAX_DAILY_RATE:
            errors.append(f"out-of-range parameter: {key}={cfg[key]} exceeds {MAX_DAILY_RATE}")
    check_initial_conditions(cfg["N"], {k: cfg[k] for k in INITIAL_KEYS}, errors)
    check_time_parameters(cfg["days"], cfg["dt"], errors)
    return errors


class IsolationSEIRModel(InfectiousDiseaseModel):
    """SEIR model extended with susceptible isolation, exposed isolation and hospitalisation."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        others = ("E0", "I0", "Sq0", "Eq0", "H0", "R0")
        if cfg["S0"] is None and all(is_real(cfg[k]) for k in ("N",) + others):
            cfg["S0"] = cfg["N"] - sum(cfg[k] for k in others)
        raise_if_invalid(validate_isolation_config(cfg), "isolation SEIR model")
        super().__init__("IsolationSEIR", int(cfg["N"]), int(cfg["days"]))
        for key in RATE_KEYS + ("dt",) + INITIAL_KEYS:
            setattr(self, key, float(cfg[key]))
        self.config = cfg
        self.time = None
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None

    def solve_ode(self):
        """Integrate the model and set the attributes S, E, I, Sq, Eq, H, R (one value per day).

        Returns a dictionary with the same arrays plus "time".
        """
        raise_if_invalid(validate_isolation_config(self.config), "isolation SEIR model")
        N = float(self.N)

        def rhs(_t, y):
            S, E, I, Sq, Eq, H, R = y
            infection = self.beta * S * I / N
            iso_susceptible = self.q * S
            release_susceptible = self.lambda_val * Sq
            iso_exposed = self.alpha * E
            return np.array([
                -infection - iso_susceptible + release_susceptible,               # S
                infection - self.sigma * E - iso_exposed,                          # E
                self.sigma * E + self.gamma * Eq - (self.deltaI + self.gammaI) * I,  # I
                iso_susceptible - release_susceptible,                             # Sq
                iso_exposed - self.gamma * Eq,                                     # Eq
                self.deltaI * I - self.deltaH * H,                                 # H
                self.gammaI * I + self.deltaH * H,                                 # R
            ])

        y0 = np.array([self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0])
        _, states = rk4_integrate(rhs, y0, self.simulation_days, self.dt)
        daily = sample_daily(states, self.dt, self.simulation_days)
        self.time = np.arange(self.simulation_days + 1, dtype=float)
        self.S, self.E, self.I, self.Sq, self.Eq, self.H, self.R = (daily[:, k] for k in range(7))
        return {
            "time": self.time,
            "S": self.S, "E": self.E, "I": self.I,
            "Sq": self.Sq, "Eq": self.Eq, "H": self.H, "R": self.R,
        }

    def run_simulation(self):
        """Alias of solve_ode for consistency with the other models."""
        return self.solve_ode()
