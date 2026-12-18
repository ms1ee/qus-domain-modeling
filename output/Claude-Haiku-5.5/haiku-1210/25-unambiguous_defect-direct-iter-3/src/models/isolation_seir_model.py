"""Seven-state SEIR model with isolation and hospital treatment.

States: S (susceptible), E (exposed), I (infectious), Sq (isolated
susceptible), Eq (isolated exposed), H (hospitalised), R (removed).

Transitions (rate constants in parentheses):
    S  -> E   beta * S * I / N         (infection)
    S  -> Sq  q * S                    (isolation of susceptibles)
    Sq -> S   lambda_val * Sq          (release from isolation)
    E  -> I   sigma * E                (onset of infectiousness)
    E  -> Eq  alpha * E                (isolation of exposed)
    I  -> H   deltaI * I               (hospitalisation)
    I  -> R   gammaI * I               (recovery without hospitalisation)
    H  -> R   deltaH * H               (discharge)
    Eq -> R   gamma * Eq               (end of exposed isolation)
A rate of zero disables the corresponding transition.
"""

import numpy as np

from models.numerics import (
    check_number,
    check_population,
    check_time_settings,
    rk4_integrate,
)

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
    "E0": 0,
    "I0": 10,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 1.0,
}


class IsolationSEIRModel:
    """SEIR model extended with isolation and hospital compartments."""

    def __init__(self, config=None):
        """Create the model and validate all parameters.

        Raises:
            ValueError: On invalid rates or inconsistent initial values.
        """
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.config = cfg
        self.N = check_number("N", cfg["N"], minimum=0, strict=True)
        self.beta = check_number("beta", cfg["beta"], minimum=0)
        self.sigma = check_number("sigma", cfg["sigma"], minimum=0)
        self.gamma = check_number("gamma", cfg["gamma"], minimum=0)
        self.q = check_number("q", cfg["q"], minimum=0)
        self.deltaI = check_number("deltaI", cfg["deltaI"], minimum=0)
        self.gammaI = check_number("gammaI", cfg["gammaI"], minimum=0)
        self.lambda_val = check_number("lambda_val", cfg["lambda_val"], minimum=0)
        self.deltaH = check_number("deltaH", cfg["deltaH"], minimum=0)
        self.alpha = check_number("alpha", cfg["alpha"], minimum=0)

        self.E0 = check_number("E0", cfg["E0"], minimum=0)
        self.I0 = check_number("I0", cfg["I0"], minimum=0)
        self.Sq0 = check_number("Sq0", cfg["Sq0"], minimum=0)
        self.Eq0 = check_number("Eq0", cfg["Eq0"], minimum=0)
        self.H0 = check_number("H0", cfg["H0"], minimum=0)
        self.R0 = check_number("R0", cfg["R0"], minimum=0)
        if cfg["S0"] is None:
            self.S0 = self.N - (self.E0 + self.I0 + self.Sq0 + self.Eq0 + self.H0 + self.R0)
        else:
            self.S0 = check_number("S0", cfg["S0"], minimum=0)
        check_population(
            self.N, self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0
        )
        self.days, self.dt = check_time_settings(cfg["days"], cfg["dt"])

        self.S = None
        self.E = None
        self.I = None
        self.Sq = None
        self.Eq = None
        self.H = None
        self.R = None
        self.time = None

    def _deriv(self, t, y):
        """Right-hand side of the seven-state system."""
        S, E, I, Sq, Eq, H, _ = y
        infection = self.beta * S * I / self.N
        isolate_s = self.q * S
        release_s = self.lambda_val * Sq
        onset = self.sigma * E
        isolate_e = self.alpha * E
        release_e = self.gamma * Eq
        hospitalise = self.deltaI * I
        recover_i = self.gammaI * I
        discharge = self.deltaH * H
        return np.array([
            -infection - isolate_s + release_s,
            infection - onset - isolate_e,
            onset - hospitalise - recover_i,
            isolate_s - release_s,
            isolate_e - release_e,
            hospitalise - discharge,
            recover_i + discharge + release_e,
        ])

    def solve_ode(self):
        """Integrate the model and set the state attributes.

        Sets attributes S, E, I, Sq, Eq, H, R (arrays, one value per day) and time.

        Returns:
            dict with the same arrays and key "time".
        """
        y0 = [self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0]
        traj = rk4_integrate(self._deriv, y0, self.days, self.dt)
        self.S = traj[:, 0]
        self.E = traj[:, 1]
        self.I = traj[:, 2]
        self.Sq = traj[:, 3]
        self.Eq = traj[:, 4]
        self.H = traj[:, 5]
        self.R = traj[:, 6]
        self.time = np.arange(self.days + 1, dtype=float)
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
