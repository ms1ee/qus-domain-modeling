"""Susceptible-Infectious-Recovered (SIR) model with validation and edge-case handling."""

import logging

import numpy as np

from config import DEFAULT_PARAMS, merge_config
from models._integrator import rk4_integrate
from validation import ParameterValidator

logger = logging.getLogger(__name__)


def basic_reproduction_number(beta, gamma):
    """Return R0 = beta / gamma without ever dividing by zero.

    gamma == 0 means nobody recovers: the model degenerates into the SI model
    and R0 is infinite (beta > 0).  With beta == 0 and gamma == 0 there is no
    transmission and R0 is reported as 0.0.
    """
    if gamma == 0:
        if beta > 0:
            logger.warning(
                "gamma=0: recovery rate is zero, the SIR model reduces to the SI model; "
                "R0 is infinite"
            )
            return float("inf")
        logger.warning("beta=0 and gamma=0: no transmission, R0 set to 0.0")
        return 0.0
    return float(beta) / float(gamma)


class SIRModel:
    """SIR model: dS = -beta*S*I/N, dI = beta*S*I/N - gamma*I, dR = gamma*I.

    Configuration keys: N, beta, gamma, S0, I0, R0 (initial recovered count),
    days, dt.
    """

    MODEL_TYPE = "SIR"

    def __init__(self, config=None):
        self.config = merge_config(DEFAULT_PARAMS["SIR"], config)
        self._validate()
        c = self.config
        self.N = int(c["N"])
        self.beta = float(c["beta"])
        self.gamma = float(c["gamma"])
        self.S0 = int(c["S0"])
        self.I0 = int(c["I0"])
        self.R_init = int(c["R0"])
        self.days = int(c["days"])
        self.dt = float(c["dt"])
        self.basic_reproduction_number = basic_reproduction_number(self.beta, self.gamma)
        if self.gamma == 0:
            self.edge_case_note = (
                "gamma=0: recovery disabled, the model behaves as SI and R0 is infinite"
            )
        else:
            self.edge_case_note = ""

    def _validate(self):
        ParameterValidator("SIR_rules").validate(self.config, self.MODEL_TYPE)

    def _derivatives(self, y):
        S, I, _ = y
        infection = self.beta * S * I / self.N
        recovery = self.gamma * I
        return np.array([-infection, infection - recovery, recovery])

    def run_simulation(self):
        """Integrate the model.

        Returns a dict with "time", "S", "I", "R" arrays of length days + 1.
        Parameter errors raise ValidationError (a ValueError).
        """
        self._validate()
        states = rk4_integrate(
            self._derivatives, [self.S0, self.I0, self.R_init], self.days, self.dt
        )
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": states[:, 0],
            "I": states[:, 1],
            "R": states[:, 2],
        }
