"""Seven-compartment SEIR model with isolation (quarantine) and hospitalisation.

Compartments: S, E, I, Sq (isolated susceptible), Eq (isolated exposed),
H (hospitalised infectious) and R (removed).

Transitions (rates per day):
    S  -> E   beta*S*I/N          infection
    S  -> Sq  q*S                 susceptible isolation
    Sq -> S   gamma*Sq            release from susceptible isolation
    E  -> I   sigma*E             onset of infectiousness
    E  -> Eq  lambda_val*E        isolation of exposed individuals
    I  -> H   deltaI*I            hospitalisation
    I  -> R   gammaI*I            recovery without hospitalisation
    H  -> R   deltaH*H            discharge from hospital
    Eq -> R   alpha*Eq            clearance of isolated exposed individuals

A rate of zero disables the corresponding transition.
"""

import numpy as np
from scipy.integrate import solve_ivp

from config import ISOLATION_CONFIG
from models.base import (
    check_initial_conditions,
    check_nonnegative,
    check_population,
    check_rate,
    check_time_parameters,
    merge_config,
)


class IsolationSEIRModel:
    """Isolation SEIR model solved with ``scipy.integrate.solve_ivp``."""

    def __init__(self, config=None):
        cfg = merge_config(ISOLATION_CONFIG, config)
        self.N = check_population(cfg["N"])
        self.beta = check_rate("beta", cfg["beta"])
        self.sigma = check_rate("sigma", cfg["sigma"])
        self.gamma = check_rate("gamma", cfg["gamma"])
        self.q = check_rate("q", cfg["q"])
        self.deltaI = check_rate("deltaI", cfg["deltaI"])
        self.gammaI = check_rate("gammaI", cfg["gammaI"])
        self.lambda_val = check_rate("lambda_val", cfg["lambda_val"])
        self.deltaH = check_rate("deltaH", cfg["deltaH"])
        self.alpha = check_rate("alpha", cfg["alpha"])

        init = {}
        for name, key in (("E0", "E0"), ("I0", "I0"), ("Sq0", "Sq0"),
                          ("Eq0", "Eq0"), ("H0", "H0"), ("R0", "R0")):
            init[name] = check_nonnegative(key, cfg[key])
        s0 = cfg["S0"] if cfg["S0"] is not None else self.N - sum(init.values())
        init["S0"] = check_nonnegative("S0", s0)
        self.initial_conditions = check_initial_conditions(self.N, init)
        self.days, self.dt = check_time_parameters(cfg["days"], cfg["dt"])

        self.time = None
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None

    def _rhs(self, t, y):
        """Right-hand side of the seven-state ODE system (t is unused)."""
        S, E, I, Sq, Eq, H, R = y
        infection = self.beta * S * I / self.N
        s_isolate = self.q * S
        sq_release = self.gamma * Sq
        e_onset = self.sigma * E
        e_isolate = self.lambda_val * E
        i_hosp = self.deltaI * I
        i_recover = self.gammaI * I
        h_discharge = self.deltaH * H
        eq_clear = self.alpha * Eq
        return np.array([
            -infection - s_isolate + sq_release,
            infection - e_onset - e_isolate,
            e_onset - i_hosp - i_recover,
            s_isolate - sq_release,
            e_isolate - eq_clear,
            i_hosp - h_discharge,
            i_recover + h_discharge + eq_clear,
        ])

    def solve_ode(self):
        """Solve the system and set the attributes S, E, I, Sq, Eq, H, R and time.

        Each attribute is a numpy array with one value per day (day 0 .. days).
        Returns the results dictionary for convenience.
        """
        ic = self.initial_conditions
        y0 = [ic["S0"], ic["E0"], ic["I0"], ic["Sq0"], ic["Eq0"], ic["H0"], ic["R0"]]
        t_eval = np.arange(self.days + 1, dtype=float)
        sol = solve_ivp(self._rhs, (0.0, float(self.days)), y0, t_eval=t_eval,
                        method="LSODA", max_step=self.dt, rtol=1e-8, atol=1e-10)
        if not sol.success:
            raise RuntimeError(f"ODE solver failed: {sol.message}")
        y = np.maximum(sol.y, 0.0)
        self.time = t_eval
        self.S, self.E, self.I, self.Sq, self.Eq, self.H, self.R = y
        return self.results()

    def results(self):
        """Return the solved trajectories as a dictionary (call solve_ode first)."""
        if self.time is None:
            raise RuntimeError("solve_ode() must be called before results()")
        return {"time": self.time, "S": self.S, "E": self.E, "I": self.I,
                "Sq": self.Sq, "Eq": self.Eq, "H": self.H, "R": self.R}
