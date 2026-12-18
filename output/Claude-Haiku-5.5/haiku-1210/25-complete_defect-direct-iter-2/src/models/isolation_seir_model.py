"""Seven-state SEIR model with isolation mechanisms.

States: S (susceptible), E (exposed), I (infectious), Sq (susceptible in
isolation), Eq (exposed in isolation), H (hospitalised), R (removed).

Transitions (per-day rates):
    S  -> E   beta * S * I / N      infection
    S  -> Sq  q * S                 isolation of susceptibles
    Sq -> S   lambda_val * Sq       release from isolation
    E  -> I   sigma * E             onset of infectiousness
    E  -> Eq  alpha * E             isolation of exposed individuals
    Eq -> E   deltaH * Eq           release of isolated exposed individuals
    I  -> H   deltaI * I            hospitalisation
    I  -> R   gamma * I             recovery
    H  -> R   gammaI * H            recovery of hospitalised patients
Isolated states do not transmit the disease. A rate of 0 disables a transition.
"""

import numpy as np

from models.common import (
    check_dt,
    check_int,
    check_non_negative,
    check_population_balance,
    check_positive,
    merge_config,
    rk4_integrate,
)
from settings import ISOLATION_SEIR_DEFAULTS

ISOLATION_INIT_KEYS = ("E0", "I0", "Sq0", "Eq0", "H0", "R0")
STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")
_RATE_NAMES = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI", "lambda_val", "deltaH", "alpha")


class IsolationSEIRModel:
    """SEIR model extended with susceptible and exposed isolation and hospitalisation."""

    def __init__(self, config=None):
        """Create the model.

        Args:
            config: dict with keys N, beta, sigma, gamma, q, deltaI, gammaI,
                lambda_val, deltaH, alpha, S0, E0, I0, Sq0, Eq0, H0, R0, days, dt.
                None selects the PRD defaults.

        Raises:
            ValueError: if a rate is negative or the compartments do not sum to N.
        """
        cfg = merge_config(
            ISOLATION_SEIR_DEFAULTS, config, s_key="S0", init_keys=ISOLATION_INIT_KEYS
        )
        self.config = cfg
        self.N = check_positive("N", cfg["N"])
        for name in _RATE_NAMES:
            setattr(self, name, check_non_negative(name, cfg[name]))
        self.days = check_int("days", cfg["days"], 1)
        self.dt = check_dt(cfg["dt"])
        initial = [
            check_non_negative(name, cfg[name])
            for name in ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")
        ]
        check_population_balance("sum of initial compartments", initial, self.N)
        self.initial = np.array(initial, dtype=float)
        self.time = np.arange(self.days + 1, dtype=float)
        for name in STATE_NAMES:
            setattr(self, name, None)

    @staticmethod
    def no_isolation_config(config=None):
        """Return a configuration in which all isolation transitions are disabled.

        This is the "before isolation" baseline used for comparison charts.
        """
        cfg = merge_config(
            ISOLATION_SEIR_DEFAULTS, config, s_key="S0", init_keys=ISOLATION_INIT_KEYS
        )
        cfg.update({"q": 0.0, "lambda_val": 0.0, "alpha": 0.0, "deltaH": 0.0})
        return cfg

    def _derivatives(self, y):
        """Right-hand side of the seven-state system."""
        s, e, i, sq, eq, h, _r = y
        infection = self.beta * s * i / self.N
        isolate_s = self.q * s
        release_s = self.lambda_val * sq
        progression = self.sigma * e
        isolate_e = self.alpha * e
        release_e = self.deltaH * eq
        hospitalise = self.deltaI * i
        recover_i = self.gamma * i
        recover_h = self.gammaI * h
        ds = -infection - isolate_s + release_s
        de = infection - progression - isolate_e + release_e
        di = progression - hospitalise - recover_i
        dsq = isolate_s - release_s
        deq = isolate_e - release_e
        dh = hospitalise - recover_h
        dr = recover_i + recover_h
        return np.array([ds, de, di, dsq, deq, dh, dr])

    def solve_ode(self):
        """Integrate the system and store the trajectories as attributes.

        Sets the attributes S, E, I, Sq, Eq, H, R: numpy arrays with one value per day.
        """
        traj = rk4_integrate(self._derivatives, self.initial, self.days, self.dt)
        (self.S, self.E, self.I, self.Sq, self.Eq, self.H, self.R) = (
            traj[:, k].copy() for k in range(len(STATE_NAMES))
        )
