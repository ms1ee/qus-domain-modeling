"""Improved SEIR model with isolation mechanisms (seven-state model).

States: S (susceptible), E (exposed), I (infectious), Sq (isolated
susceptible), Eq (isolated exposed), H (hospitalised), R (removed).

Transitions and rates:
    S  -> E   beta*S*I/N           infection
    S  -> Sq  q_eff*S*I            isolation of susceptibles (contact based)
    Sq -> S   alpha*Sq             release from isolation
    E  -> I   sigma*E              onset of infectiousness
    E  -> Eq  lambda_val*E         isolation of exposed individuals
    Eq -> R   gamma*Eq             recovery of isolated exposed individuals
    I  -> H   deltaI*I             hospitalisation
    I  -> R   gammaI*I             recovery of infectious individuals
    H  -> R   deltaH*H             discharge from hospital

where q_eff = q * REFERENCE_N / N. The isolation rate q is defined for a
reference population of 1,000,000 so that the same q gives a comparable
isolation effect for other population sizes (identical when N = 1,000,000).

Only I transmits infection; Sq, Eq and H do not transmit.
"""
import numpy as np

from models import validation
from models.integrator import rk4_integrate

REFERENCE_N = 1000000.0

DEFAULT_CONFIG = {
    "N": 1000000,
    "beta": 0.3,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.1,
    "alpha": 0.1,
    "S0": None,
    "E0": 50,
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


class IsolationSEIRModel:
    """Seven-state SEIR model with susceptible and exposed isolation."""

    def __init__(self, config):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.config = cfg
        for key in ("N", "beta", "sigma", "gamma", "q", "deltaI", "gammaI",
                    "lambda_val", "deltaH", "alpha", "E0", "I0", "Sq0", "Eq0",
                    "H0", "R0", "days", "dt"):
            setattr(self, key, cfg[key])
        self.S0 = validation.resolve_susceptible(
            self.N, cfg["S0"], self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0)
        self.time = None
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None
        self._validate()
        self.days = int(self.days)

    def _validate(self):
        """Raise ValueError describing every invalid parameter."""
        errors = []
        for key in RATE_KEYS:
            validation.check_nonnegative(errors, key, getattr(self, key))
        validation.check_time_parameters(errors, self.days, self.dt)
        validation.check_population(errors, self.N, {
            "S0": self.S0, "E0": self.E0, "I0": self.I0, "Sq0": self.Sq0,
            "Eq0": self.Eq0, "H0": self.H0, "R0": self.R0})
        validation.raise_if_errors(errors)

    def _rhs_factory(self):
        """Return the derivative function of the seven-state system."""
        N = float(self.N)
        beta, sigma, gamma = float(self.beta), float(self.sigma), float(self.gamma)
        q_eff = float(self.q) * REFERENCE_N / N
        deltaI, gammaI = float(self.deltaI), float(self.gammaI)
        lam, deltaH, alpha = float(self.lambda_val), float(self.deltaH), float(self.alpha)

        def rhs(y):
            S, E, I, Sq, Eq, H, R = y
            infection = beta * S * I / N
            to_sq = q_eff * S * I
            from_sq = alpha * Sq
            onset = sigma * E
            to_eq = lam * E
            from_eq = gamma * Eq
            to_h = deltaI * I
            rec_i = gammaI * I
            disch = deltaH * H
            dS = -infection - to_sq + from_sq
            dE = infection - onset - to_eq
            dI = onset - to_h - rec_i
            dSq = to_sq - from_sq
            dEq = to_eq - from_eq
            dH = to_h - disch
            dR = rec_i + disch + from_eq
            return np.array([dS, dE, dI, dSq, dEq, dH, dR])

        return rhs

    def solve_ode(self):
        """Integrate the system and set the attributes S, E, I, Sq, Eq, H, R, time.

        Returns the dictionary of the same arrays.
        """
        y0 = [self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0]
        traj = rk4_integrate(self._rhs_factory(), y0, self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = traj[:, 0]
        self.E = traj[:, 1]
        self.I = traj[:, 2]
        self.Sq = traj[:, 3]
        self.Eq = traj[:, 4]
        self.H = traj[:, 5]
        self.R = traj[:, 6]
        return {"time": self.time, "S": self.S, "E": self.E, "I": self.I,
                "Sq": self.Sq, "Eq": self.Eq, "H": self.H, "R": self.R}
