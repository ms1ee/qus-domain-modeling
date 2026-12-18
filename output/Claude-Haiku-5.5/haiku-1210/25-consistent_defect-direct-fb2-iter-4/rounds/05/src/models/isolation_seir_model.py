"""Improved SEIR model with isolation of susceptibles (Sq), exposed (Eq) and hospitalisation (H).

Seven-state model with state vector [S, E, I, Sq, Eq, H, R] and the transitions:

    S  -> E   beta*S*I/N      (infection)
    S  -> Sq  q*S             (susceptible isolation)
    Sq -> S   lambda_val*Sq   (release of isolated susceptibles)
    E  -> I   sigma*E         (progression to infectiousness)
    E  -> Eq  alpha*E         (isolation of exposed)
    Eq -> E   deltaH*Eq       (release of isolated exposed)
    I  -> H   deltaI*I        (hospitalisation)
    I  -> R   gamma*I         (recovery)
    H  -> R   gammaI*H        (hospital recovery)

A rate of 0 disables the corresponding transition.
"""

import numpy as np

from models._common import (check_population, check_rates, check_time_parameters,
                            derive_susceptible, integrate_ode, merge_config,
                            raise_on_errors)

DEFAULT_CONFIG = {
    "N": 1000000,
    "beta": 0.3,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.05,
    "alpha": 0.1,
    "S0": None,       # derived as N minus the other initial compartments
    "E0": 0,
    "I0": 100,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 1.0,
}

RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI",
             "lambda_val", "deltaH", "alpha")
INITIAL_KEYS = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")


def validate_isolation_config(cfg):
    """Raise ValueError describing every invalid parameter of the isolation model."""
    errors = []
    check_rates({key: cfg.get(key) for key in RATE_KEYS}, errors)
    check_time_parameters(cfg.get("days"), cfg.get("dt"), errors)
    check_population(cfg.get("N"), {
        "S": cfg.get("S0"), "E": cfg.get("E0"), "I": cfg.get("I0"),
        "Sq": cfg.get("Sq0"), "Eq": cfg.get("Eq0"), "H": cfg.get("H0"),
        "R": cfg.get("R0"),
    }, errors)
    raise_on_errors("isolation SEIR", errors)


def _isolation_rhs(y, t, N, beta, sigma, gamma, q, delta_i, gamma_i,
                   lam, delta_h, alpha):
    """Right-hand side of the seven-state isolation model."""
    S, E, I, Sq, Eq, H, R = y
    new_infections = beta * S * I / N
    dS = -new_infections - q * S + lam * Sq
    dE = new_infections - sigma * E - alpha * E + delta_h * Eq
    dI = sigma * E - gamma * I - delta_i * I
    dSq = q * S - lam * Sq
    dEq = alpha * E - delta_h * Eq
    dH = delta_i * I - gamma_i * H
    dR = gamma * I + gamma_i * H
    return [dS, dE, dI, dSq, dEq, dH, dR]


class IsolationSEIRModel:
    """Seven-state SEIR model with isolation measures."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        derive_susceptible(cfg, ["E0", "I0", "Sq0", "Eq0", "H0", "R0"])
        validate_isolation_config(cfg)
        for key, value in cfg.items():
            setattr(self, key, value)
        self.time = None

    def _current_config(self):
        return {key: getattr(self, key) for key in DEFAULT_CONFIG}

    def solve_ode(self):
        """Integrate the model. Sets attributes S, E, I, Sq, Eq, H, R and time (one value per day)."""
        cfg = self._current_config()
        validate_isolation_config(cfg)
        y0 = [cfg["S0"], cfg["E0"], cfg["I0"], cfg["Sq0"],
              cfg["Eq0"], cfg["H0"], cfg["R0"]]
        params = (float(cfg["N"]), float(cfg["beta"]), float(cfg["sigma"]),
                  float(cfg["gamma"]), float(cfg["q"]), float(cfg["deltaI"]),
                  float(cfg["gammaI"]), float(cfg["lambda_val"]),
                  float(cfg["deltaH"]), float(cfg["alpha"]))
        sol = integrate_ode(_isolation_rhs, y0, cfg["days"], cfg["dt"], args=params)
        self.S = np.asarray(sol[:, 0])
        self.E = np.asarray(sol[:, 1])
        self.I = np.asarray(sol[:, 2])
        self.Sq = np.asarray(sol[:, 3])
        self.Eq = np.asarray(sol[:, 4])
        self.H = np.asarray(sol[:, 5])
        self.R = np.asarray(sol[:, 6])
        self.time = np.arange(sol.shape[0], dtype=float)
