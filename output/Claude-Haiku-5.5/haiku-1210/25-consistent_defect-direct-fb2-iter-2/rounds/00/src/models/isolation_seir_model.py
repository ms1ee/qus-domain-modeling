"""Seven-state SEIR model with susceptible isolation, exposed isolation and hospitalization."""

import logging

import numpy as np

from models.numerics import integrate
from models.validation import check_model_config

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "N": 10000, "beta": 0.4, "sigma": 0.2, "gamma": 0.1, "q": 1e-6,
    "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.05, "deltaH": 0.05,
    "alpha": 0.1, "S0": 9999, "E0": 0, "I0": 1, "Sq0": 0, "Eq0": 0,
    "H0": 0, "R0": 0, "days": 70, "dt": 0.1,
}

RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI",
             "lambda_val", "deltaH", "alpha")
INIT_KEYS = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")


class IsolationSEIRModel:
    """
    Seven-state model with states S, E, I, R, Sq (isolated susceptible),
    Eq (isolated exposed) and H (hospitalized).

    Transitions (rates per day; a rate of 0 disables the transition):
      S  -> E   beta*S*I/N           (infection)
      S  -> Sq  q*S*I                (isolation of susceptibles tracing infected contacts)
      Sq -> S   lambda_val*Sq        (release of isolated susceptibles)
      E  -> I   sigma*E              (symptom onset / progression)
      E  -> Eq  alpha*E              (exposed isolation)
      Eq -> E   lambda_val*Eq        (release of isolated exposed)
      Eq -> I   sigma*Eq             (progression of isolated exposed)
      Eq -> R   gamma*Eq             (recovery of isolated exposed)
      I  -> H   deltaI*I             (hospitalization)
      I  -> R   gammaI*I             (recovery of infectious)
      H  -> R   deltaH*H             (discharge after hospital treatment)
    Isolated susceptibles and exposed individuals do not transmit the disease.
    """

    STATE_NAMES = ("S", "E", "I", "R", "Sq", "Eq", "H")

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        errors = check_model_config(cfg, RATE_KEYS, INIT_KEYS)
        if errors:
            raise ValueError("Invalid isolation SEIR parameters: " + "; ".join(errors))
        for key in cfg:
            if key in DEFAULT_CONFIG:
                setattr(self, key, cfg[key])
        self.N = float(cfg["N"])
        for key in DEFAULT_CONFIG:
            value = cfg[key]
            setattr(self, key, float(value) if key not in ("days",) else int(value))
        self.dt = float(cfg["dt"])
        self.S = self.E = self.I = self.R = None
        self.Sq = self.Eq = self.H = None
        self.time = None

    def _rhs(self, y):
        """Right-hand side of the seven-state system."""
        s, e, i, r, sq, eq, h = y
        n = self.N
        infection = self.beta * s * i / n
        isolate_s = self.q * s * i
        lam = self.lambda_val
        dS = -infection - isolate_s + lam * sq
        dE = infection - (self.sigma + self.alpha) * e + lam * eq
        dI = self.sigma * (e + eq) - (self.deltaI + self.gammaI) * i
        dR = self.gammaI * i + self.deltaH * h + self.gamma * eq
        dSq = isolate_s - lam * sq
        dEq = self.alpha * e - (self.sigma + self.gamma + lam) * eq
        dH = self.deltaI * i - self.deltaH * h
        return np.array([dS, dE, dI, dR, dSq, dEq, dH])

    def solve_ode(self):
        """Integrate the system and set attributes S, E, I, Sq, Eq, H, R (daily arrays)."""
        y0 = [self.S0, self.E0, self.I0, self.R0, self.Sq0, self.Eq0, self.H0]
        result = integrate(self._rhs, y0, self.days, self.dt)
        self.S = result[:, 0]
        self.E = result[:, 1]
        self.I = result[:, 2]
        self.R = result[:, 3]
        self.Sq = result[:, 4]
        self.Eq = result[:, 5]
        self.H = result[:, 6]
        self.time = np.arange(self.days + 1)
        logger.info("Isolation SEIR solved: %d days, final infectious=%.2f",
                    self.days, self.I[-1])
