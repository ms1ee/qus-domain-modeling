"""Improved SEIR model with isolation mechanisms (seven-state model).

States: S (susceptible), E (exposed), I (infectious), Sq (susceptible in
isolation), Eq (exposed in isolation), H (hospitalised), R (removed).

Transitions:
    S  -> E   beta*S*I/N          (infection)
    S  -> Sq  q*S                 (susceptible isolation)
    Sq -> S   alpha*Sq            (release from isolation)
    E  -> I   sigma*E             (onset of infectiousness)
    E  -> Eq  lambda_val*E        (exposed isolation)
    Eq -> R   gamma*Eq            (recovery of isolated exposed)
    I  -> H   deltaI*I            (hospitalisation)
    I  -> R   gammaI*I            (recovery)
    H  -> R   deltaH*H            (recovery in hospital)

A rate of 0 disables the corresponding transition.
"""

import numpy as np

from models.numerics import rk4_integrate
from validation import (
    MAX_RATE,
    check_initial_conditions,
    check_non_negative,
    check_population,
    check_time_parameters,
    merge_config,
)

DEFAULT_CONFIG = {
    "N": 58_500_000,
    "beta": 0.4,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.05,
    "alpha": 0.07,
    "S0": 58_499_459,
    "E0": 500,
    "I0": 41,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}

RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI", "lambda_val", "deltaH", "alpha")
COMPARTMENT_KEYS = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")


def isolation_derivatives(y, beta, sigma, gamma, q, delta_i, gamma_i, lambda_val, delta_h, alpha, N):
    """Right-hand side of the seven-state isolation SEIR model."""
    S, E, I, Sq, Eq, H, R = (y[k] for k in range(7))
    infection = beta * S * I / N
    dS = -infection - q * S + alpha * Sq
    dE = infection - sigma * E - lambda_val * E
    dI = sigma * E - delta_i * I - gamma_i * I
    dSq = q * S - alpha * Sq
    dEq = lambda_val * E - gamma * Eq
    dH = delta_i * I - delta_h * H
    dR = gamma_i * I + delta_h * H + gamma * Eq
    return np.array([dS, dE, dI, dSq, dEq, dH, dR])


def validate_isolation_config(config):
    """Validate the isolation-model configuration and return normalised values."""
    cfg = merge_config(DEFAULT_CONFIG, config)
    N = check_population(cfg["N"])
    rates = {key: check_non_negative(key, cfg[key], upper=MAX_RATE) for key in RATE_KEYS}
    compartments = {key: check_non_negative(key, cfg[key]) for key in COMPARTMENT_KEYS}
    check_initial_conditions(N, compartments)
    days, dt = check_time_parameters(cfg["days"], cfg["dt"])
    params = {"N": N, "days": days, "dt": dt}
    params.update(rates)
    params.update(compartments)
    return params


class IsolationSEIRModel:
    """Seven-state SEIR model with isolation; call ``solve_ode()`` to compute."""

    def __init__(self, config=None):
        params = validate_isolation_config(config)
        for key, value in params.items():
            setattr(self, key, value)
        self.time = None
        self.S = None
        self.E = None
        self.I = None
        self.Sq = None
        self.Eq = None
        self.H = None
        self.R = None

    def solve_ode(self):
        """Integrate the model and set the state attributes (one value per day)."""
        y0 = [self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0]
        traj = rk4_integrate(
            lambda y: isolation_derivatives(
                y,
                self.beta,
                self.sigma,
                self.gamma,
                self.q,
                self.deltaI,
                self.gammaI,
                self.lambda_val,
                self.deltaH,
                self.alpha,
                self.N,
            ),
            y0,
            self.days,
            self.dt,
        )
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = traj[:, 0].copy()
        self.E = traj[:, 1].copy()
        self.I = traj[:, 2].copy()
        self.Sq = traj[:, 3].copy()
        self.Eq = traj[:, 4].copy()
        self.H = traj[:, 5].copy()
        self.R = traj[:, 6].copy()
