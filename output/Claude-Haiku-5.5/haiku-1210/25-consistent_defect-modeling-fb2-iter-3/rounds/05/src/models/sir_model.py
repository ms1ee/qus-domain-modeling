"""Susceptible-Infectious-Recovered (SIR) model with parameter validation.

Equations, advanced with an explicit time-step update of length dt:
    dS/dt = -beta * S * I / N
    dI/dt = beta * S * I / N - gamma * I
    dR/dt = gamma * I

Edge cases:
    gamma = 0 makes the basic reproduction number R0 = beta / gamma undefined
    (division by zero). It is rejected with a clear ValueError message that
    explains the problem and the required fix (use the SI model for gamma = 0).
    Negative or out-of-range parameters raise ValueError with specific messages.
"""

import math

from models.base import EpidemicModel, build_config, euler_daily, raise_on_invalid
from parameter_validator import ParameterValidator

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 1.0,
}

GAMMA_ZERO_MESSAGE = (
    "invalid parameter: gamma=0 makes the basic reproduction number R0 = beta/gamma "
    "undefined (division by zero) and recovery never occurs; use gamma > 0 for the SIR "
    "model, or use the SI model for a no-recovery scenario"
)


def _check_gamma(gamma):
    """Raise ValueError with a clear message when gamma is zero."""
    if gamma == 0:
        raise ValueError(GAMMA_ZERO_MESSAGE)


class SIRModel(EpidemicModel):
    """SIR model; ``R0`` in the config is the initial recovered count."""

    def __init__(self, config=None):
        """Create the model, validating every parameter.

        Raises
        ------
        ValueError
            If any parameter is invalid; the message lists every problem.
        """
        cfg = build_config(DEFAULT_CONFIG, config, ("S0", ["I0", "R0"]))
        validator = ParameterValidator()
        validator.validate_sir(cfg)
        raise_on_invalid(validator)
        _check_gamma(float(cfg["gamma"]))

        super().__init__("SIR", cfg["days"], cfg["dt"])
        self.N = cfg["N"]
        self.beta = float(cfg["beta"])
        self.gamma = float(cfg["gamma"])
        self.S0 = cfg["S0"]
        self.I0 = cfg["I0"]
        self.R0 = cfg["R0"]
        self.basic_reproduction_number = self.compute_basic_reproduction_number(
            self.beta, self.gamma
        )
        self.result = None

    # ------------------------------------------------------------------
    # camelCase aliases matching the domain model
    # ------------------------------------------------------------------
    @property
    def transmissionRate(self):
        """Transmission rate beta (alias)."""
        return self.beta

    @property
    def recoveryRate(self):
        """Recovery rate gamma (alias)."""
        return self.gamma

    @property
    def basicReproductionNumber(self):
        """Basic reproduction number R0 = beta / gamma (alias)."""
        return self.basic_reproduction_number

    @staticmethod
    def compute_basic_reproduction_number(beta, gamma):
        """Compute R0 = beta / gamma.

        Raises
        ------
        ValueError
            If gamma is zero (R0 undefined).
        """
        _check_gamma(gamma)
        return beta / gamma

    def _revalidate(self):
        """Re-check the current attribute values before running.

        Parameters may have been changed after construction, so the same
        checks used by the constructor are repeated here. Raises ValueError
        with the collected messages if anything is invalid.
        """
        cfg = {
            "N": self.N,
            "beta": self.beta,
            "gamma": self.gamma,
            "S0": self.S0,
            "I0": self.I0,
            "R0": self.R0,
            "days": self.simulation_days,
            "dt": self.time_step_days,
        }
        validator = ParameterValidator()
        validator.validate_sir(cfg)
        raise_on_invalid(validator)
        _check_gamma(self.gamma)
        self.basic_reproduction_number = self.compute_basic_reproduction_number(
            self.beta, self.gamma
        )

    def _rhs(self):
        """Return the derivative function of the SIR equations."""
        population = float(self.N)
        beta = self.beta
        gamma = self.gamma

        def rhs(_t, y):
            s_val, i_val, _r_val = y
            new_infections = beta * s_val * i_val / population
            recoveries = gamma * i_val
            return [-new_infections, new_infections - recoveries, recoveries]

        return rhs

    def run_simulation(self):
        """Run the time-step simulation.

        Raises
        ------
        ValueError
            If the parameters are invalid at the time of the call.

        Returns
        -------
        dict
            ``"S"``, ``"I"``, ``"R"``: numpy arrays with one value per day.
        """
        self._revalidate()
        trajectory = euler_daily(
            self._rhs(), [self.S0, self.I0, self.R0], self.simulation_days, self.time_step_days
        )
        self.result = {
            "S": trajectory[:, 0],
            "I": trajectory[:, 1],
            "R": trajectory[:, 2],
        }
        return self.result
