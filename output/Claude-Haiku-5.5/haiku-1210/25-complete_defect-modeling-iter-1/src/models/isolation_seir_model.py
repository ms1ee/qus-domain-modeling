"""Improved SEIR model with isolation and hospitalisation (seven compartments).

Compartments: S, E, I, Sq (isolated susceptibles), Eq (isolated exposed),
H (hospitalised), R (removed).

Transitions and rates:
    S  -> E   : beta*S*I/N        (infection)
    S  -> Sq  : q*S               (susceptible isolation)
    Sq -> S   : alpha*Sq          (release from isolation)
    E  -> I   : sigma*E           (onset of infectiousness)
    E  -> Eq  : lambda_val*E      (exposed isolation)
    Eq -> I   : deltaH*Eq         (isolated exposed become infectious)
    I  -> H   : deltaI*I          (hospitalisation)
    I  -> R   : gammaI*I          (recovery without hospitalisation)
    H  -> R   : gamma*H           (recovery in hospital)
A rate of 0 disables the corresponding transition.
"""

import numpy as np

from models._integrators import integrate_daily
from settings import (
    ISOLATION_SEIR_CONFIG,
    check_compartments,
    check_days,
    check_nonnegative,
    check_positive,
    check_time_step,
    merge_config,
)

STATE_LABELS = ("S", "E", "I", "Sq", "Eq", "H", "R")


class IsolationSEIRModel:
    """SEIR model extended with isolation and hospital compartments."""

    def __init__(self, config):
        """Create the model.

        config keys: N, beta, sigma, gamma, q, deltaI, gammaI, lambda_val,
        deltaH, alpha, S0, E0, I0, Sq0, Eq0, H0, R0, days, dt.
        Missing keys take the defaults in settings.ISOLATION_SEIR_CONFIG.
        """
        cfg = merge_config(ISOLATION_SEIR_CONFIG, config)
        self.N = check_positive("N", cfg["N"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.sigma = check_nonnegative("sigma", cfg["sigma"])
        self.gamma = check_nonnegative("gamma", cfg["gamma"])
        self.q = check_nonnegative("q", cfg["q"])
        self.deltaI = check_nonnegative("deltaI", cfg["deltaI"])
        self.gammaI = check_nonnegative("gammaI", cfg["gammaI"])
        self.lambda_val = check_nonnegative("lambda_val", cfg["lambda_val"])
        self.deltaH = check_nonnegative("deltaH", cfg["deltaH"])
        self.alpha = check_nonnegative("alpha", cfg["alpha"])
        self.days = check_days(cfg["days"])
        self.dt = check_time_step(cfg["dt"])
        initial_values = {
            "S": cfg["S0"],
            "E": cfg["E0"],
            "I": cfg["I0"],
            "Sq": cfg["Sq0"],
            "Eq": cfg["Eq0"],
            "H": cfg["H0"],
            "R": cfg["R0"],
        }
        self.initial = check_compartments(self.N, initial_values)

        # Filled by solve_ode().
        self.S = None
        self.E = None
        self.I = None
        self.Sq = None
        self.Eq = None
        self.H = None
        self.R = None
        self.time = None

    def _derivatives(self, y):
        """Right-hand side of the seven-compartment system."""
        s, e, i, sq, eq, h, r = y
        infection = self.beta * s * i / self.N
        quarantine_in = self.q * s
        release = self.alpha * sq
        onset = self.sigma * e
        exposed_isolation = self.lambda_val * e
        eq_onset = self.deltaH * eq
        hospitalisation = self.deltaI * i
        recovery_i = self.gammaI * i
        recovery_h = self.gamma * h
        return np.array(
            [
                -infection - quarantine_in + release,          # S
                infection - onset - exposed_isolation,          # E
                onset + eq_onset - hospitalisation - recovery_i,  # I
                quarantine_in - release,                        # Sq
                exposed_isolation - eq_onset,                   # Eq
                hospitalisation - recovery_h,                   # H
                recovery_i + recovery_h,                        # R
            ]
        )

    def solve_ode(self):
        """Integrate the system and set the attributes S, E, I, Sq, Eq, H, R.

        Each attribute is a numpy array with one value per day (length days + 1).
        """
        initial_state = [self.initial[label] for label in STATE_LABELS]
        trajectory = integrate_daily(self._derivatives, initial_state, self.days, self.dt)
        self.S = trajectory[:, 0].copy()
        self.E = trajectory[:, 1].copy()
        self.I = trajectory[:, 2].copy()
        self.Sq = trajectory[:, 3].copy()
        self.Eq = trajectory[:, 4].copy()
        self.H = trajectory[:, 5].copy()
        self.R = trajectory[:, 6].copy()
        self.time = np.arange(self.days + 1, dtype=float)

    def results(self):
        """Return the solved trajectories as a dict; call solve_ode() first."""
        if self.S is None:
            raise RuntimeError("call solve_ode() before results()")
        return {
            "time": self.time,
            "S": self.S,
            "E": self.E,
            "I": self.I,
            "Sq": self.Sq,
            "Eq": self.Eq,
            "H": self.H,
            "R": self.R,
        }
