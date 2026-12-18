"""Seven-state SEIR model with isolation (Sq, Eq) and hospital treatment (H)."""

from __future__ import annotations

import numpy as np

from models.integrator import integrate_ode
from validation import check_model_parameters, raise_on_invalid

DEFAULT_CONFIG = {
    "N": 1000000,
    "beta": 0.35,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.01,
    "deltaH": 0.05,
    "alpha": 0.05,
    "E0": 200,
    "I0": 50,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 1.0,
}

RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI", "lambda_val", "deltaH", "alpha")
INITIAL_KEYS = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")


def isolation_rhs(y, t, beta, sigma, gamma, q, deltaI, gammaI, lam, deltaH, alpha, N):
    """Right-hand side of the seven-state isolation SEIR model.

    Transitions:
      S -> E   beta*S*I/N         (infection)
      E -> I   sigma*E            (onset of infectiousness)
      I -> R   gamma*I            (natural recovery)
      S -> Sq  q*S                (isolation of susceptibles)
      Sq -> S  lam*Sq             (release from isolation)
      E -> Eq  alpha*E            (isolation of exposed)
      Eq -> R  deltaH*Eq          (clearance of isolated exposed)
      I -> H   deltaI*I           (hospitalization)
      H -> R   gammaI*H           (recovery in hospital)
    """
    S, E, I, Sq, Eq, H, R = y
    infection = beta * S * I / N
    dS = -infection - q * S + lam * Sq
    dE = infection - sigma * E - alpha * E
    dI = sigma * E - gamma * I - deltaI * I
    dSq = q * S - lam * Sq
    dEq = alpha * E - deltaH * Eq
    dH = deltaI * I - gammaI * H
    dR = gamma * I + gammaI * H + deltaH * Eq
    return [dS, dE, dI, dSq, dEq, dH, dR]


def baseline_without_isolation(config) -> dict:
    """Return a copy of ``config`` with all isolation transitions disabled."""
    cfg = dict(config)
    cfg["q"] = 0.0
    cfg["alpha"] = 0.0
    cfg["lambda_val"] = 0.0
    cfg["deltaH"] = 0.0
    return cfg


class IsolationSEIRModel:
    """Seven-state SEIR model with isolation and hospitalization.

    Setting a rate to 0 disables the corresponding transition.
    """

    def __init__(self, config):
        user_cfg = dict(config) if config else {}
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(user_cfg)
        if "S0" not in user_cfg:
            try:
                cfg["S0"] = (
                    cfg["N"] - cfg["E0"] - cfg["I0"] - cfg["Sq0"]
                    - cfg["Eq0"] - cfg["H0"] - cfg["R0"]
                )
            except TypeError:
                pass  # validation below reports the non-numeric value

        problems = check_model_parameters(
            N=cfg["N"],
            rates={key: cfg[key] for key in RATE_KEYS},
            initial={key: cfg[key] for key in INITIAL_KEYS},
            days=cfg["days"],
            dt=cfg["dt"],
        )
        raise_on_invalid(problems)

        self.config = cfg
        self.N = cfg["N"]
        self.beta = float(cfg["beta"])
        self.sigma = float(cfg["sigma"])
        self.gamma = float(cfg["gamma"])
        self.q = float(cfg["q"])
        self.deltaI = float(cfg["deltaI"])
        self.gammaI = float(cfg["gammaI"])
        self.lambda_val = float(cfg["lambda_val"])
        self.deltaH = float(cfg["deltaH"])
        self.alpha = float(cfg["alpha"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.initial_state = [float(cfg[key]) for key in INITIAL_KEYS]

        self.time = None
        self.S = None
        self.E = None
        self.I = None
        self.Sq = None
        self.Eq = None
        self.H = None
        self.R = None

    def solve_ode(self):
        """Integrate the model and store the daily state arrays as attributes."""
        params = (
            self.beta,
            self.sigma,
            self.gamma,
            self.q,
            self.deltaI,
            self.gammaI,
            self.lambda_val,
            self.deltaH,
            self.alpha,
            float(self.N),
        )
        out = integrate_ode(isolation_rhs, self.initial_state, self.days, self.dt, args=params)
        self.time = np.arange(self.days + 1)
        self.S = out[:, 0]
        self.E = out[:, 1]
        self.I = out[:, 2]
        self.Sq = out[:, 3]
        self.Eq = out[:, 4]
        self.H = out[:, 5]
        self.R = out[:, 6]
