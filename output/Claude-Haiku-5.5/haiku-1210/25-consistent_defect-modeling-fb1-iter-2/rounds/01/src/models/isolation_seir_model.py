"""Improved SEIR model with isolation of susceptible and exposed people and hospital treatment.

Compartments: S, E, I, Sq (susceptible in isolation), Eq (exposed in isolation),
H (hospitalised), R.

Transition flows (rate x source compartment):
    S  -> E   beta * S * I / N        infection
    E  -> I   sigma * E               onset of infectiousness
    I  -> R   gamma * I               natural recovery
    S  -> Sq  q * S                   isolation of susceptibles
    Sq -> S   lambda_val * Sq         release from isolation
    E  -> Eq  alpha * E               isolation of exposed people
    Eq -> H   deltaH * Eq             isolated exposed people transferred to hospital
    I  -> H   deltaI * I              hospitalisation of infectious people
    H  -> R   gammaI * H              recovery in hospital

A rate of 0 disables the corresponding flow.
"""

import numpy as np

from config import DEFAULT_PARAMS, merge_config
from models._integrator import rk4_integrate
from validation import ParameterValidator


class IsolationSEIRModel:
    """Seven-compartment SEIR model with isolation measures."""

    MODEL_TYPE = "ISOLATION_SEIR"
    STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")

    def __init__(self, config=None):
        self.config = merge_config(DEFAULT_PARAMS["ISOLATION_SEIR"], config)
        ParameterValidator("ISOLATION_SEIR_rules").validate(self.config, self.MODEL_TYPE)
        c = self.config
        self.N = int(c["N"])
        self.beta = float(c["beta"])
        self.sigma = float(c["sigma"])
        self.gamma = float(c["gamma"])
        self.q = float(c["q"])
        self.deltaI = float(c["deltaI"])
        self.gammaI = float(c["gammaI"])
        self.lambda_val = float(c["lambda_val"])
        self.deltaH = float(c["deltaH"])
        self.alpha = float(c["alpha"])
        self.days = int(c["days"])
        self.dt = float(c["dt"])
        self.initial_state = np.array(
            [c["S0"], c["E0"], c["I0"], c["Sq0"], c["Eq0"], c["H0"], c["R0"]],
            dtype=float,
        )
        self.time = None
        for name in self.STATE_NAMES:
            setattr(self, name, None)

    def _derivatives(self, y):
        S, E, I, Sq, Eq, H, R = y
        new_exposed = self.beta * S * I / self.N   # S -> E
        progression = self.sigma * E                # E -> I
        recovery = self.gamma * I                   # I -> R
        isolate_s = self.q * S                      # S -> Sq
        release_s = self.lambda_val * Sq            # Sq -> S
        isolate_e = self.alpha * E                  # E -> Eq
        hospital_i = self.deltaI * I                # I -> H
        hospital_e = self.deltaH * Eq               # Eq -> H
        recover_h = self.gammaI * H                 # H -> R

        dS = -new_exposed - isolate_s + release_s
        dE = new_exposed - progression - isolate_e
        dI = progression - recovery - hospital_i
        dSq = isolate_s - release_s
        dEq = isolate_e - hospital_e
        dH = hospital_i + hospital_e - recover_h
        dR = recovery + recover_h
        return np.array([dS, dE, dI, dSq, dEq, dH, dR])

    def solve_ode(self):
        """Integrate the model and store per-day arrays as attributes.

        Sets S, E, I, Sq, Eq, H, R and time.  Returns the same content as a dict.
        """
        states = rk4_integrate(self._derivatives, self.initial_state, self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        for index, name in enumerate(self.STATE_NAMES):
            setattr(self, name, states[:, index])
        return self.as_dict()

    def as_dict(self):
        """Return the solved trajectories as a dictionary."""
        result = {"time": self.time}
        for name in self.STATE_NAMES:
            result[name] = getattr(self, name)
        return result
