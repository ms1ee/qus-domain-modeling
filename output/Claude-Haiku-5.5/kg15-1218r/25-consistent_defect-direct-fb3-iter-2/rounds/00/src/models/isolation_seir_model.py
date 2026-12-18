"""Seven-state SEIR model with isolation (Sq, Eq), hospital treatment (H) and recovery.

States: S, E, I, Sq, Eq, H, R.

Transitions (rates are per day):
  S  -> E   : beta*S*I/N           (infection)
  S  -> Sq  : q*S*I                (isolation of susceptibles driven by infectious contacts)
  Sq -> S   : lambda_val*Sq        (release from isolation)
  E  -> I   : sigma*E              (incubation ends)
  E  -> Eq  : q*E*I                (isolation of exposed individuals)
  Eq -> E   : alpha*Eq             (release of isolated exposed)
  Eq -> H   : deltaH*Eq            (isolated exposed cases transferred to hospital)
  I  -> H   : deltaI*I             (hospitalisation)
  I  -> R   : gammaI*I             (recovery of infectious cases)
  H  -> R   : gamma*H              (hospital recovery)
A rate of 0 disables the corresponding transition.
"""

import numpy as np

from models.base import (
    check_non_negative,
    check_population,
    check_time_parameters,
    derive_susceptible,
    merge_config,
    raise_if_errors,
    rk4_integrate,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.4,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.01,
    "deltaH": 0.02,
    "alpha": 0.05,
    "S0": 9990,
    "E0": 5,
    "I0": 5,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 1,
}

RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI", "lambda_val", "deltaH", "alpha")
COMPARTMENT_KEYS = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")


def validate_isolation_config(cfg):
    """Return a list of parameter error messages (empty when valid)."""
    errors = []
    for key in RATE_KEYS:
        check_non_negative(key, cfg[key], errors)
    check_population(cfg["N"], {key: cfg[key] for key in COMPARTMENT_KEYS}, errors)
    check_time_parameters(cfg["days"], cfg["dt"], errors)
    return errors


class IsolationSEIRModel:
    """SEIR model extended with isolation and hospital treatment."""

    def __init__(self, config):
        user = config if config is not None else {}
        cfg = merge_config(DEFAULT_CONFIG, user)
        cfg = derive_susceptible(cfg, user, ["E0", "I0", "Sq0", "Eq0", "H0", "R0"])
        raise_if_errors(validate_isolation_config(cfg), "IsolationSEIR")
        for key in RATE_KEYS + COMPARTMENT_KEYS + ("N",):
            setattr(self, key, cfg[key])
        self.days = int(cfg["days"])
        self.dt = cfg["dt"]
        self.time = None
        self.S = self.E = self.I = None
        self.Sq = self.Eq = self.H = self.R = None
        self.population_error = None

    def _deriv(self, y):
        """Right-hand side of the seven-state system."""
        s, e, i, sq, eq, h, r = y
        n = self.N
        infection = self.beta * s * i / n
        isolate_s = self.q * s * i
        isolate_e = self.q * e * i
        release_sq = self.lambda_val * sq
        release_eq = self.alpha * eq
        hospital_eq = self.deltaH * eq
        d_s = -infection - isolate_s + release_sq
        d_e = infection - self.sigma * e - isolate_e + release_eq
        d_sq = isolate_s - release_sq
        d_eq = isolate_e - release_eq - hospital_eq
        d_i = self.sigma * e - self.deltaI * i - self.gammaI * i
        d_h = self.deltaI * i + hospital_eq - self.gamma * h
        d_r = self.gammaI * i + self.gamma * h
        return np.array([d_s, d_e, d_i, d_sq, d_eq, d_h, d_r])

    def solve_ode(self):
        """Integrate the system; sets attributes S, E, I, Sq, Eq, H, R and time."""
        y0 = [self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0]
        traj = rk4_integrate(self._deriv, y0, self.days, self.dt)
        self.time = np.arange(self.days + 1)
        self.S = traj[:, 0]
        self.E = traj[:, 1]
        self.I = traj[:, 2]
        self.Sq = traj[:, 3]
        self.Eq = traj[:, 4]
        self.H = traj[:, 5]
        self.R = traj[:, 6]
        total = traj.sum(axis=1)
        self.population_error = float(np.max(np.abs(total - self.N)))
