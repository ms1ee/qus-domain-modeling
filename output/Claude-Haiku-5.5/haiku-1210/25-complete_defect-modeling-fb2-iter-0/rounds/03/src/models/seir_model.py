"""Susceptible-Exposed-Infectious-Recovered (SEIR) model as a daily Markov chain.

Each day every compartment makes transitions with the probability implied by
the rates of a continuous-time Markov chain over one day:

    p_SE = 1 - exp(-beta * (I + eps * E) / N)   (susceptible -> exposed)
    p_EI = 1 - exp(-sigma)                       (exposed -> infectious)
    p_IR = 1 - exp(-gamma)                       (infectious -> recovered)

The expected numbers of transitions are used to update the state, so the
total population S + E + I + R is conserved exactly and no compartment can
become negative. eps is the relative infectiousness of exposed individuals
(eps = 0 is the standard SEIR model).
"""

import numpy as np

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
    "dt": 1.0,
    "exposed_infectiousness": 0.0,
}


class SEIRModel:
    """SEIR model advanced day by day as a Markov chain (expected values)."""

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

    def run_simulation(self):
        """Run the simulation with one Markov transition step per day.

        Returns:
            dict: Keys "time", "S", "E", "I", "R" (numpy arrays, one value per
            day from day 0 to day ``days``) and "R0_basic" (float, beta / gamma).
        """
        p_ei = 1.0 - np.exp(-self.sigma)
        p_ir = 1.0 - np.exp(-self.gamma)
        trajectory = np.zeros((self.days + 1, 4))
        susceptible, exposed = self.S0, self.E0
        infectious, recovered = self.I0, self.initial_recovered
        trajectory[0] = [susceptible, exposed, infectious, recovered]
        for day in range(1, self.days + 1):
            p_se = 1.0 - np.exp(-self.beta * (infectious
                                              + self.exposed_infectiousness * exposed)
                                / self.N)
            new_exposed = susceptible * p_se
            new_infectious = exposed * p_ei
            new_recovered = infectious * p_ir
            susceptible -= new_exposed
            exposed += new_exposed - new_infectious
            infectious += new_infectious - new_recovered
            recovered += new_recovered
            trajectory[day] = [susceptible, exposed, infectious, recovered]
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": trajectory[:, 0].copy(),
            "E": trajectory[:, 1].copy(),
            "I": trajectory[:, 2].copy(),
            "R": trajectory[:, 3].copy(),
            "R0_basic": float(self.R0_basic),
        }
