"""Improved SEIR model with isolation (quarantine) and hospital treatment.

Compartments (seven states):
    S   susceptible
    E   exposed (latent, not yet symptomatic)
    I   infectious
    Sq  susceptible in isolation
    Eq  exposed in isolation
    H   hospitalised
    R   recovered

Flows:
    S  -> E    beta * S * I / N         (infection)
    E  -> I    sigma * E                (onset of infectiousness)
    S  -> Sq   q * S                    (susceptible isolation)
    Sq -> S    alpha * Sq               (release from isolation)
    E  -> Eq   lambda_val * E           (exposed isolation)
    Eq -> H    gamma * Eq               (isolated exposed who become ill)
    I  -> H    deltaI * I               (hospitalisation)
    I  -> R    gammaI * I               (recovery without hospital)
    H  -> R    deltaH * H               (hospital discharge)

lambda_val, deltaH and alpha are optional: a rate of 0 disables that flow.
"""

import numpy as np

from numerics import simulate_daily
from validation import check_nonnegative, check_population, check_timing, is_real, raise_if_errors

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.1,
    "alpha": 0.01,
    "S0": None,
    "E0": 0,
    "I0": 1,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 1.0,
}

RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI", "lambda_val", "deltaH", "alpha")
INITIAL_KEYS = ("E0", "I0", "Sq0", "Eq0", "H0", "R0")
COMPARTMENTS = ("S", "E", "I", "Sq", "Eq", "H", "R")


def validate_isolation_config(cfg):
    """Return a list of parameter errors for the isolation SEIR configuration."""
    errors = check_population(
        cfg["N"], dict({"S0": cfg["S0"]}, **{k: cfg[k] for k in INITIAL_KEYS})
    )
    for key in RATE_KEYS:
        errors += check_nonnegative(key, cfg[key])
    errors += check_timing(cfg["days"], cfg["dt"])
    return errors


class IsolationSEIRModel:
    """Seven-compartment SEIR model with isolation and hospital treatment."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        if cfg["S0"] is None and all(is_real(cfg[k]) for k in ("N",) + INITIAL_KEYS):
            cfg["S0"] = cfg["N"] - sum(cfg[k] for k in INITIAL_KEYS)
        raise_if_errors(validate_isolation_config(cfg), "isolation SEIR")
        for key in RATE_KEYS + ("N", "S0") + INITIAL_KEYS:
            setattr(self, key, float(cfg[key]))
        self.days = int(round(cfg["days"]))
        self.dt = float(cfg["dt"])
        # Filled by solve_ode()
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None
        self.time = None

    def _rhs(self, y):
        """Right-hand side of the seven-state system."""
        S, E, I, Sq, Eq, H, R = y
        force = self.beta * S * I / self.N
        dS = -force - self.q * S + self.alpha * Sq
        dE = force - (self.sigma + self.lambda_val) * E
        dI = self.sigma * E - (self.deltaI + self.gammaI) * I
        dSq = self.q * S - self.alpha * Sq
        dEq = self.lambda_val * E - self.gamma * Eq
        dH = self.deltaI * I + self.gamma * Eq - self.deltaH * H
        dR = self.gammaI * I + self.deltaH * H
        return np.array([dS, dE, dI, dSq, dEq, dH, dR])

    def solve_ode(self):
        """Integrate the model and store one value per day in the state attributes."""
        y0 = [self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0]
        daily = simulate_daily(self._rhs, y0, self.days, self.dt)
        for idx, name in enumerate(COMPARTMENTS):
            setattr(self, name, daily[:, idx].copy())
        self.time = np.arange(self.days + 1)

    def cumulative_infected(self):
        """Number of individuals ever infected (E + I + Eq + H + R) per day."""
        if self.S is None:
            raise RuntimeError("call solve_ode() before reading results")
        return self.E + self.I + self.Eq + self.H + self.R
