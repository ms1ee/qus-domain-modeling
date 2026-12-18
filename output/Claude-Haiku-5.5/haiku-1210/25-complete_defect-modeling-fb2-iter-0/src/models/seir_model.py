"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

Standard SEIR equations with frequency-dependent transmission:

    dS/dt = -beta * (I + eps * E) * S / N
    dE/dt =  beta * (I + eps * E) * S / N - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I

eps is the relative infectiousness of exposed (latent) individuals. eps = 0
gives the standard SEIR model. The equations are integrated with
``scipy.integrate.solve_ivp`` (RK45, tight tolerances) and sampled once per day.
The basic reproduction number is R0 = beta / gamma (PRD definition).
"""

import numpy as np
from scipy.integrate import solve_ivp

from models._ode import merge_config
from validation import (check_non_negative, check_population, check_positive,
                        check_positive_int, check_time_step)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 0.1,
    "exposed_infectiousness": 0.0,
}


class SEIRModel:
    """Deterministic SEIR model with optional infectiousness of exposed individuals."""

    def __init__(self, config=None):
        """Create the model.

        Args:
            config: Optional dictionary. Missing keys take the PRD values
                (N=10000, beta=0.03, sigma=0.1, gamma=0.1, E0=0, I0=1, R0=0,
                160 days). S0 defaults to N - E0 - I0 - R0 (= N - 1).

        Raises:
            ValueError: If a parameter is invalid.
        """
        user_config = config if config is not None else {}
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = check_positive("N", cfg["N"])
        self.beta = check_non_negative("beta", cfg["beta"])
        self.sigma = check_positive("sigma", cfg["sigma"])
        self.gamma = check_positive("gamma", cfg["gamma"])
        self.E0 = check_non_negative("E0", cfg["E0"])
        self.I0 = check_non_negative("I0", cfg["I0"])
        self.initial_recovered = check_non_negative("R0", cfg["R0"])
        if "S0" in user_config:
            s0 = user_config["S0"]
        else:
            s0 = self.N - self.E0 - self.I0 - self.initial_recovered
        self.S0 = check_non_negative("S0", s0)
        self.N = check_population(
            self.N,
            {"S0": self.S0, "E0": self.E0, "I0": self.I0,
             "R0": self.initial_recovered},
        )
        self.exposed_infectiousness = check_non_negative(
            "exposed_infectiousness", cfg["exposed_infectiousness"]
        )
        self.days = check_positive_int("days", cfg["days"])
        self.dt = check_time_step(cfg["dt"])
        self.R0_basic = self.beta / self.gamma

    def _rhs(self, t, y):
        """Right-hand side of the SEIR equations (solve_ivp convention)."""
        susceptible, exposed, infectious, _ = y
        force = self.beta * (infectious + self.exposed_infectiousness * exposed) / self.N
        new_exposed = force * susceptible
        progression = self.sigma * exposed
        recoveries = self.gamma * infectious
        return [-new_exposed, new_exposed - progression,
                progression - recoveries, recoveries]

    def run_simulation(self):
        """Run the simulation.

        Returns:
            dict: Keys "time", "S", "E", "I", "R" (numpy arrays, one value per
            day from day 0 to day ``days``) and "R0_basic" (float, beta / gamma).

        Raises:
            RuntimeError: If the integrator fails.
        """
        y0 = [self.S0, self.E0, self.I0, self.initial_recovered]
        t_eval = np.arange(self.days + 1, dtype=float)
        solution = solve_ivp(self._rhs, (0.0, float(self.days)), y0,
                             method="RK45", t_eval=t_eval,
                             rtol=1e-10, atol=1e-10)
        if not solution.success or solution.y.shape[1] != self.days + 1:
            raise RuntimeError(f"SEIR integration failed: {solution.message}")
        values = np.clip(solution.y, 0.0, None)
        return {
            "time": t_eval.copy(),
            "S": values[0].copy(),
            "E": values[1].copy(),
            "I": values[2].copy(),
            "R": values[3].copy(),
            "R0_basic": float(self.R0_basic),
        }
