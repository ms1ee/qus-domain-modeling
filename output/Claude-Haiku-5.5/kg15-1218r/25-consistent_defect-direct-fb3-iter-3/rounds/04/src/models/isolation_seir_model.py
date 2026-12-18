"""Seven-state SEIR model with isolation and hospitalisation.

States: S (susceptible), E (exposed), I (infectious), Sq (susceptible in
isolation), Eq (exposed in isolation), H (hospitalised), R (removed).

Transitions (rates are per day):
    S  -> E   beta * S * I / N            (infection, only I transmits)
    S  -> Sq  q * S                       (isolation of susceptibles)
    Sq -> S   lambda_val * Sq             (release from isolation)
    E  -> I   sigma * E                   (onset of infectiousness)
    E  -> Eq  alpha * E                   (isolation of exposed individuals)
    I  -> H   deltaI * I                  (hospitalisation)
    I  -> R   gammaI * I                  (recovery without hospitalisation)
    H  -> R   deltaH * H                  (recovery in hospital)
    Eq -> R   gamma * Eq                  (recovery of isolated exposed)
A rate of 0 disables the corresponding transition.
"""

import numpy as np

from models.utils import (default_susceptible, merge_config, raise_on_errors,
                          rk4_integrate, validate_initial_conditions,
                          validate_population, validate_rates,
                          validate_time_parameters)

DEFAULT_CONFIG = {
    "N": 10000, "beta": 0.3, "sigma": 0.2, "gamma": 0.1, "q": 1e-6,
    "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.0, "deltaH": 0.05,
    "alpha": 0.1, "E0": 0, "I0": 1, "Sq0": 0, "Eq0": 0, "H0": 0, "R0": 0,
    "days": 70, "dt": 1.0,
}


class IsolationSEIRModel:
    """SEIR model extended with isolation and hospital compartments."""

    def __init__(self, config):
        cfg = merge_config(DEFAULT_CONFIG, config)
        explicit_s0 = config is not None and "S0" in config
        if not explicit_s0:
            cfg["S0"] = default_susceptible(
                cfg["N"], [cfg["E0"], cfg["I0"], cfg["Sq0"], cfg["Eq0"], cfg["H0"], cfg["R0"]]
            )
        self.config = cfg
        for key, value in cfg.items():
            setattr(self, key, value)
        self.time = None
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None
        self._validate()

    def _validate(self):
        """Raise ValueError if any parameter or initial condition is invalid."""
        errors = []
        errors += validate_population(self.N)
        errors += validate_rates({
            "beta": self.beta, "sigma": self.sigma, "gamma": self.gamma,
            "q": self.q, "deltaI": self.deltaI, "gammaI": self.gammaI,
            "lambda_val": self.lambda_val, "deltaH": self.deltaH, "alpha": self.alpha,
        })
        errors += validate_initial_conditions(self.N, {
            "S0": self.S0, "E0": self.E0, "I0": self.I0, "Sq0": self.Sq0,
            "Eq0": self.Eq0, "H0": self.H0, "R0": self.R0,
        })
        errors += validate_time_parameters(self.days, self.dt)
        raise_on_errors(errors)

    def _derivatives(self, y):
        """Right-hand side of the seven-state ODE system."""
        S, E, I, Sq, Eq, H, R = y
        N = float(self.N)
        force = float(self.beta) * S * I / N
        dS = -force - float(self.q) * S + float(self.lambda_val) * Sq
        dE = force - (float(self.sigma) + float(self.alpha)) * E
        dI = float(self.sigma) * E - (float(self.deltaI) + float(self.gammaI)) * I
        dSq = float(self.q) * S - float(self.lambda_val) * Sq
        dEq = float(self.alpha) * E - float(self.gamma) * Eq
        dH = float(self.deltaI) * I - float(self.deltaH) * H
        dR = (float(self.gammaI) * I + float(self.deltaH) * H
              + float(self.gamma) * Eq)
        return np.array([dS, dE, dI, dSq, dEq, dH, dR])

    def solve_ode(self):
        """Integrate the model and set attributes S, E, I, Sq, Eq, H, R, time."""
        self._validate()
        y0 = [float(self.S0), float(self.E0), float(self.I0), float(self.Sq0),
              float(self.Eq0), float(self.H0), float(self.R0)]
        traj = rk4_integrate(self._derivatives, y0, int(self.days), float(self.dt))
        self.time = np.arange(traj.shape[0], dtype=float)
        self.S = traj[:, 0]
        self.E = traj[:, 1]
        self.I = traj[:, 2]
        self.Sq = traj[:, 3]
        self.Eq = traj[:, 4]
        self.H = traj[:, 5]
        self.R = traj[:, 6]
