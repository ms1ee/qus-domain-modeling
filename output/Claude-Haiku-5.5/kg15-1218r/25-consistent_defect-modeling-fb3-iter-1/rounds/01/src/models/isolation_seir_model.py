"""Seven-compartment SEIR model with isolation mechanisms (PRD section 2.3).

Compartments: S, E, I, Sq (isolated susceptible), Eq (isolated exposed),
H (hospitalised), R (removed).

Transitions (rates per day):
    S  -> E    beta * S * I / N         (infection)
    E  -> I    sigma * E                (incubation ends)
    S  -> Sq   q * S                    (isolation of susceptibles)
    Sq -> S    lambda_val * Sq          (release of isolated susceptibles)
    E  -> Eq   alpha * E                (isolation of exposed individuals)
    Eq -> R    gamma * Eq               (isolated exposed clear the infection)
    I  -> H    deltaI * I               (hospitalisation)
    I  -> R    gammaI * I               (recovery of infectious individuals)
    H  -> R    deltaH * H               (recovery of hospitalised individuals)

lambda_val, deltaH and alpha are optional; a rate of 0 disables that transition.
"""

import numpy as np

from models.common import integrate_rk4, sample_daily
from models.parameter_validator import ParameterValidator, is_real

DEFAULT_PARAMETERS = {
    "N": 10000,
    "beta": 0.3,
    "sigma": 0.1,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.0,
    "deltaH": 0.0,
    "alpha": 0.0,
    "S0": 9999,
    "E0": 0,
    "I0": 1,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}


class IsolationSEIRModel:
    """SEIR model extended with susceptible isolation, exposed isolation and hospitalisation."""

    def __init__(self, config=None):
        provided = dict(config or {})
        params = dict(DEFAULT_PARAMETERS)
        params.update(provided)
        if "S0" not in provided and all(is_real(params[k]) for k in ("N", "E0", "I0", "Sq0", "Eq0", "H0", "R0")):
            params["S0"] = params["N"] - params["E0"] - params["I0"] - params["Sq0"] - params["Eq0"] - params["H0"] - params["R0"]

        self.N = params["N"]
        self.population = self.N
        self.beta = params["beta"]
        self.sigma = params["sigma"]
        self.gamma = params["gamma"]
        self.q = params["q"]
        self.deltaI = params["deltaI"]
        self.gammaI = params["gammaI"]
        self.lambda_val = params["lambda_val"]
        self.deltaH = params["deltaH"]
        self.alpha = params["alpha"]
        self.isolationRate = self.q
        self.hospitalizationRate = self.deltaI
        self.recoveryRate = self.gammaI
        self.S0 = params["S0"]
        self.E0 = params["E0"]
        self.I0 = params["I0"]
        self.Sq0 = params["Sq0"]
        self.Eq0 = params["Eq0"]
        self.H0 = params["H0"]
        self.R0 = params["R0"]
        self.days = params["days"]
        self.simulationDays = self.days
        self.dt = params["dt"]

        # Result arrays, filled by solve_ode()
        self.time = None
        self.S = None
        self.E = None
        self.I = None
        self.Sq = None
        self.Eq = None
        self.H = None
        self.R = None
        self._validate()

    def _validate(self):
        """Raise ValueError if any parameter is anomalous."""
        rates = {
            "beta": self.beta, "sigma": self.sigma, "gamma": self.gamma, "q": self.q,
            "deltaI": self.deltaI, "gammaI": self.gammaI, "lambda_val": self.lambda_val,
            "deltaH": self.deltaH, "alpha": self.alpha,
        }
        initial = {"S": self.S0, "E": self.E0, "I": self.I0, "Sq": self.Sq0,
                   "Eq": self.Eq0, "H": self.H0, "R": self.R0}
        errors = ParameterValidator().validate("IsolationSEIR", self.N, rates, initial,
                                               self.days, self.dt)
        ParameterValidator.raise_if_invalid("IsolationSEIR", errors)

    def _rhs(self, y):
        """Right-hand side of the seven-compartment system."""
        s, e, i, sq, eq, h, _r = y
        n_pop = self.N
        infection = self.beta * s * i / n_pop
        s_iso = self.q * s            # S -> Sq
        s_rel = self.lambda_val * sq  # Sq -> S
        e_prog = self.sigma * e       # E -> I
        e_iso = self.alpha * e        # E -> Eq
        eq_rec = self.gamma * eq      # Eq -> R
        i_hosp = self.deltaI * i      # I -> H
        i_rec = self.gammaI * i       # I -> R
        h_rec = self.deltaH * h       # H -> R

        d_s = -infection - s_iso + s_rel
        d_e = infection - e_prog - e_iso
        d_i = e_prog - i_hosp - i_rec
        d_sq = s_iso - s_rel
        d_eq = e_iso - eq_rec
        d_h = i_hosp - h_rec
        d_r = i_rec + h_rec + eq_rec
        return np.array([d_s, d_e, d_i, d_sq, d_eq, d_h, d_r])

    def solve_ode(self):
        """Integrate the system and store daily arrays in S, E, I, Sq, Eq, H, R and time."""
        self._validate()
        y0 = [self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0]
        trajectory, steps = integrate_rk4(self._rhs, y0, self.days, self.dt)
        daily = sample_daily(trajectory, self.days, steps)
        self.time = np.arange(int(self.days) + 1)
        self.S = daily[:, 0].copy()
        self.E = daily[:, 1].copy()
        self.I = daily[:, 2].copy()
        self.Sq = daily[:, 3].copy()
        self.Eq = daily[:, 4].copy()
        self.H = daily[:, 5].copy()
        self.R = daily[:, 6].copy()
