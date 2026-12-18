"""Susceptible-Exposed-Infectious-Recovered (SEIR) model."""

from __future__ import annotations

from models.integrator import integrate_ode
from validation import ValidationResult, check_model_parameters, raise_on_invalid

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20.0,
    "S0": 9999,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 1.0,
    # Fraction of the infectiousness of an exposed individual relative to an
    # infectious one (0 = no transmission during the latent period).
    "latent_infectiousness": 0.0,
}


def seir_rhs(y, t, k, sigma, gamma, N, eps):
    """Right-hand side of the SEIR model.

    The force of infection is k * (I + eps * E) / N with k = beta * r.
    """
    S, E, I, R = y
    new_exposures = k * S * (I + eps * E) / N
    return [
        -new_exposures,
        new_exposures - sigma * E,
        sigma * E - gamma * I,
        gamma * I,
    ]


class SEIRModel:
    """SEIR model with contact rate r.

    Basic reproduction number: R0 = beta * r / gamma.
    """

    def __init__(self, config=None):
        user_cfg = dict(config) if config else {}
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(user_cfg)
        if "S0" not in user_cfg:
            try:
                cfg["S0"] = cfg["N"] - cfg["E0"] - cfg["I0"] - cfg["R0"]
            except TypeError:
                pass  # validation below reports the non-numeric value

        problems = check_model_parameters(
            N=cfg["N"],
            rates={
                "beta": cfg["beta"],
                "sigma": cfg["sigma"],
                "gamma": cfg["gamma"],
                "r": cfg["r"],
            },
            initial={
                "S0": cfg["S0"],
                "E0": cfg["E0"],
                "I0": cfg["I0"],
                "R0": cfg["R0"],
            },
            days=cfg["days"],
            dt=cfg["dt"],
            divisor_keys=("gamma",),
        )
        eps = cfg["latent_infectiousness"]
        if not (isinstance(eps, (int, float)) and 0.0 <= float(eps) <= 1.0):
            problems.append(
                ValidationResult(
                    "out_of_range",
                    f"latent_infectiousness must be within [0, 1], got {eps!r}",
                    False,
                )
            )
        raise_on_invalid(problems)

        self.config = cfg
        self.N = cfg["N"]
        self.beta = float(cfg["beta"])
        self.sigma = float(cfg["sigma"])
        self.gamma = float(cfg["gamma"])
        self.r = float(cfg["r"])
        self.S0 = float(cfg["S0"])
        self.E0 = float(cfg["E0"])
        self.I0 = float(cfg["I0"])
        self.R0_initial = float(cfg["R0"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.latent_infectiousness = float(eps)
        # gamma > 0 is guaranteed by validation.
        self.R0_basic = self.beta * self.r / self.gamma

    def run_simulation(self) -> dict:
        """Run the SEIR simulation.

        Returns
        -------
        dict
            ``"S"``, ``"E"``, ``"I"``, ``"R"``, ``"time"``: numpy arrays (day 0..days);
            ``"R0_basic"``: float basic reproduction number.
        """
        out = integrate_ode(
            seir_rhs,
            [self.S0, self.E0, self.I0, self.R0_initial],
            self.days,
            self.dt,
            args=(
                self.beta * self.r,
                self.sigma,
                self.gamma,
                float(self.N),
                self.latent_infectiousness,
            ),
        )
        return {
            "S": out[:, 0],
            "E": out[:, 1],
            "I": out[:, 2],
            "R": out[:, 3],
            "time": out.shape[0] and _time_axis(self.days),
            "R0_basic": self.R0_basic,
        }


def _time_axis(days: int):
    """Return the integer day axis 0..days."""
    import numpy as np

    return np.arange(days + 1)
