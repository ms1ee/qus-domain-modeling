"""Susceptible-Infectious-Recovered (SIR) model with parameter validation."""

from __future__ import annotations

from models.integrator import integrate_ode
from validation import check_model_parameters, raise_on_invalid

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 1.0,
}


def sir_rhs(y, t, beta, gamma, N):
    """Right-hand side of the SIR model."""
    S, I, R = y
    infection = beta * S * I / N
    recovery = gamma * I
    return [-infection, infection - recovery, recovery]


class SIRModel:
    """SIR model.

    Config keys: N, beta, gamma, S0, I0, R0 (initial recovered count), days, dt.
    Parameter problems raise ``ValueError`` with specific messages.
    """

    def __init__(self, config=None):
        user_cfg = dict(config) if config else {}
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(user_cfg)
        if "S0" not in user_cfg:
            try:
                cfg["S0"] = cfg["N"] - cfg["I0"] - cfg["R0"]
            except TypeError:
                pass  # validation below reports the non-numeric value

        problems = check_model_parameters(
            N=cfg["N"],
            rates={"beta": cfg["beta"], "gamma": cfg["gamma"]},
            initial={"S0": cfg["S0"], "I0": cfg["I0"], "R0": cfg["R0"]},
            days=cfg["days"],
            dt=cfg["dt"],
            divisor_keys=("gamma",),
        )
        raise_on_invalid(problems)

        self.config = cfg
        self.N = cfg["N"]
        self.beta = float(cfg["beta"])
        self.gamma = float(cfg["gamma"])
        self.S0 = float(cfg["S0"])
        self.I0 = float(cfg["I0"])
        self.initial_recovered = float(cfg["R0"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        # gamma > 0 is guaranteed by validation, so this division is safe.
        self.basic_reproduction_number = self.beta / self.gamma

    def run_simulation(self) -> dict:
        """Run the SIR simulation.

        Returns
        -------
        dict
            ``"S"``, ``"I"``, ``"R"``: numpy arrays with one value per day (day 0..days).
        """
        out = integrate_ode(
            sir_rhs,
            [self.S0, self.I0, self.initial_recovered],
            self.days,
            self.dt,
            args=(self.beta, self.gamma, float(self.N)),
        )
        return {"S": out[:, 0], "I": out[:, 1], "R": out[:, 2]}
