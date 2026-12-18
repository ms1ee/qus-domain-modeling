"""Improved SEIR model with isolation (quarantine) and hospital treatment.

Seven compartments are tracked: S, E, I, Sq (isolated susceptible), Eq (isolated
exposed), H (hospitalised) and R. Transitions (per-day rates):

    S  -> E   beta * S * I / N     infection
    S  -> Sq  q * S                susceptible isolation
    Sq -> S   lambda_val * Sq      release from susceptible isolation
    E  -> I   sigma * E            onset of infectiousness
    E  -> Eq  alpha * E            exposed isolation
    Eq -> H   deltaH * Eq          isolated exposed case moved to hospital
    I  -> H   deltaI * I           hospitalisation of infectious cases
    I  -> R   gammaI * I           recovery without hospitalisation
    H  -> R   gamma * H            recovery of hospitalised patients

A rate of 0 disables the corresponding transition (q, lambda_val, alpha, deltaH).
"""

from models.base_model import EpidemicModel, infer_susceptible, merge_config
from parameter_validator import ParameterValidator


class IsolationSEIRModel(EpidemicModel):
    """Seven-state SEIR model with isolation measures."""

    DEFAULTS = {
        "N": 58_500_000, "beta": 0.2, "sigma": 0.2, "gamma": 0.1, "q": 1e-6,
        "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.05, "deltaH": 0.1,
        "alpha": 0.2, "S0": None, "E0": 20, "I0": 10, "Sq0": 0, "Eq0": 0,
        "H0": 0, "R0": 0, "days": 70, "dt": 1.0,
    }

    def __init__(self, config=None):
        cfg = merge_config(self.DEFAULTS, config)
        infer_susceptible(cfg, ["E0", "I0", "Sq0", "Eq0", "H0", "R0"])
        ParameterValidator().validate_isolation(cfg)
        super().__init__("IsolationSEIR", cfg["days"], cfg["dt"])
        self.N = cfg["N"]
        self.beta = float(cfg["beta"])
        self.sigma = float(cfg["sigma"])
        self.gamma = float(cfg["gamma"])
        self.q = float(cfg["q"])
        self.deltaI = float(cfg["deltaI"])
        self.gammaI = float(cfg["gammaI"])
        self.lambda_val = float(cfg["lambda_val"])
        self.deltaH = float(cfg["deltaH"])
        self.alpha = float(cfg["alpha"])
        self.S0 = cfg["S0"]
        self.E0 = cfg["E0"]
        self.I0 = cfg["I0"]
        self.Sq0 = cfg["Sq0"]
        self.Eq0 = cfg["Eq0"]
        self.H0 = cfg["H0"]
        self.R0 = cfg["R0"]
        # Result arrays, filled by solve_ode().
        self.time = None
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None

    def _rhs(self, t, y):
        """Right-hand side of the seven-state system."""
        S, E, I, Sq, Eq, H, R = y
        infection = self.beta * S * I / self.N
        s_to_sq = self.q * S
        sq_to_s = self.lambda_val * Sq
        e_to_i = self.sigma * E
        e_to_eq = self.alpha * E
        eq_to_h = self.deltaH * Eq
        i_to_h = self.deltaI * I
        i_to_r = self.gammaI * I
        h_to_r = self.gamma * H
        dS = -infection - s_to_sq + sq_to_s
        dE = infection - e_to_i - e_to_eq
        dI = e_to_i - i_to_h - i_to_r
        dSq = s_to_sq - sq_to_s
        dEq = e_to_eq - eq_to_h
        dH = i_to_h + eq_to_h - h_to_r
        dR = i_to_r + h_to_r
        return [dS, dE, dI, dSq, dEq, dH, dR]

    def solve_ode(self):
        """Integrate the system and store one value per day in the attributes S, E, I, Sq, Eq, H, R."""
        y0 = [self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0]
        y = self.integrate(self._rhs, y0)
        self.time = self.time_points()
        self.S = y[:, 0].copy()
        self.E = y[:, 1].copy()
        self.I = y[:, 2].copy()
        self.Sq = y[:, 3].copy()
        self.Eq = y[:, 4].copy()
        self.H = y[:, 5].copy()
        self.R = y[:, 6].copy()

    def run_simulation(self):
        """Solve the system and return all compartments as a dictionary."""
        self.solve_ode()
        return {"time": self.time, "S": self.S, "E": self.E, "I": self.I,
                "Sq": self.Sq, "Eq": self.Eq, "H": self.H, "R": self.R}
