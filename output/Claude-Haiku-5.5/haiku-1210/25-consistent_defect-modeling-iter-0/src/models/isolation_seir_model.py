"""SEIR model with susceptible isolation (Sq), exposed isolation (Eq) and hospitalisation (H).

State vector: S, E, I, Sq, Eq, H, R.

Transitions (all per-day rates):
    S  -> E    beta*S*I/N          infection
    E  -> I    sigma*E             onset of infectiousness
    S  -> Sq   q*S                 susceptible isolation
    Sq -> S    alpha*Sq            release from susceptible isolation
    E  -> Eq   lambda_val*E        exposed isolation
    Eq -> I    sigma*Eq            isolated exposed progress to infection
    Eq -> S    gamma*Eq            release of isolated exposed after negative test
    I  -> H    deltaI*I            hospitalisation
    I  -> R    gammaI*I            recovery
    H  -> R    deltaH*H            recovery in hospital

A rate of 0 disables the corresponding transition.
"""

from __future__ import annotations

import time

import numpy as np

from config import ISOLATION_SEIR_PARAMS
from models.common import current_params, fill_initial_condition, merge_config, rk4_integrate
from validation import ParameterValidator, raise_on_errors

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")


class IsolationSEIRModel:
    """Seven-state SEIR model with isolation and hospital compartments."""

    name = "IsolationSEIR"
    _RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI", "lambda_val", "deltaH", "alpha")
    _INITIAL_KEYS = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")

    def __init__(self, config=None):
        self.config = merge_config(ISOLATION_SEIR_PARAMS, config)
        fill_initial_condition(
            self.config,
            config or {},
            "S0",
            "N",
            ("E0", "I0", "Sq0", "Eq0", "H0", "R0"),
        )
        for key, value in self.config.items():
            setattr(self, key, value)
        self.validate()
        self.time = None
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None

    def validate(self) -> None:
        """Raise ValueError if any parameter or initial condition is invalid."""
        keys = ("N",) + self._RATE_KEYS + self._INITIAL_KEYS + ("days", "dt")
        params = current_params(self, keys)
        errors = ParameterValidator().validate(
            params,
            rates=self._RATE_KEYS,
            initial=self._INITIAL_KEYS,
        )
        raise_on_errors(errors)

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        s, e, i, sq, eq, h, r = (float(v) for v in y)
        infection = self.beta * s * i / self.N
        s_to_sq = self.q * s
        sq_to_s = self.alpha * sq
        e_to_eq = self.lambda_val * e
        eq_to_i = self.sigma * eq
        eq_to_s = self.gamma * eq
        e_to_i = self.sigma * e
        i_to_h = self.deltaI * i
        i_to_r = self.gammaI * i
        h_to_r = self.deltaH * h

        ds = -infection - s_to_sq + sq_to_s + eq_to_s
        de = infection - e_to_i - e_to_eq
        di = e_to_i + eq_to_i - i_to_h - i_to_r
        dsq = s_to_sq - sq_to_s
        deq = e_to_eq - eq_to_i - eq_to_s
        dh = i_to_h - h_to_r
        dr = i_to_r + h_to_r
        return np.array([ds, de, di, dsq, deq, dh, dr])

    def solve_ode(self) -> None:
        """Integrate the model and set attributes S, E, I, Sq, Eq, H, R and time."""
        self.validate()
        days = int(self.days)
        y0 = [getattr(self, name + "0") for name in self._STATE_INITIAL]
        traj = rk4_integrate(self._rhs, y0, days, self.dt)
        self.time = np.arange(days + 1)
        for idx, name in enumerate(STATE_NAMES):
            setattr(self, name, traj[:, idx].copy())

    _STATE_INITIAL = ("S", "E", "I", "Sq", "Eq", "H", "R")

    def get_results(self) -> dict:
        """Return the last solved trajectories as a dict of numpy arrays."""
        if self.S is None:
            self.solve_ode()
        results = {"time": self.time}
        for name in STATE_NAMES:
            results[name] = getattr(self, name)
        return results

    def run_simulation(self) -> dict:
        """Solve and return results together with the runtime."""
        start = time.perf_counter()
        self.solve_ode()
        results = self.get_results()
        results["runtime_seconds"] = time.perf_counter() - start
        return results
