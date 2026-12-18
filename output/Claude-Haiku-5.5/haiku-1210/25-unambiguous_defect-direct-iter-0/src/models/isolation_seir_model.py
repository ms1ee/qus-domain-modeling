"""Seven-transition SEIR model with isolation of susceptible and exposed people.

Compartments: S, E, I, Sq (isolated susceptible), Eq (isolated exposed),
H (hospitalised), R (removed).

Core transitions (seven):
    S  -> E   beta * S * I / N         (infection)
    E  -> I   sigma * E                (onset of infectiousness)
    I  -> R   gammaI * I               (recovery of infectious people)
    I  -> H   deltaI * I               (hospitalisation)
    H  -> R   gamma * H                (recovery of hospitalised people)
    S  -> Sq  q * S * I                (isolation of susceptibles, contact driven)
    E  -> Eq  q * E * I                (isolation of exposed, contact driven)

Other transitions (rates of 0 disable them):
    Sq -> S   lambda_val * Sq          (release from isolation)
    Eq -> E   alpha * Eq               (release of isolated exposed back to E)
    Eq -> I   deltaH * Eq              (isolated exposed become infectious)

Isolated people do not take part in transmission.
"""

import numpy as np

from models.integrators import rk4_integrate
from validation import require_nonnegative, require_positive, require_sum_equal

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.6,          # effective transmission (PRD beta=0.03 times contact r=20)
    "sigma": 0.1,
    "gamma": 0.1,         # H -> R recovery rate of hospitalised patients
    "q": 0.000001,        # isolation rate
    "deltaI": 0.13,       # hospitalisation rate
    "gammaI": 0.007,      # recovery rate of infectious people
    "lambda_val": 1.0 / 14.0,
    "deltaH": 0.0,
    "alpha": 1.0 / 14.0,
    "S0": 9990,
    "E0": 0,
    "I0": 10,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}

RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI",
             "lambda_val", "deltaH", "alpha")
STATE_KEYS = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")


class IsolationSEIRModel:
    """SEIR model with isolation states and hospitalisation."""

    def __init__(self, config):
        self.config = dict(DEFAULT_CONFIG)
        self.config.update(config or {})
        for key, value in self.config.items():
            setattr(self, key, value)
        self._validate()
        self.time = None
        self.S = self.E = self.I = None
        self.Sq = self.Eq = self.H = self.R = None
        self.results = None

    def _validate(self):
        """Raise ``ValueError`` for invalid rates, states or time settings."""
        require_positive("N", self.N)
        for key in RATE_KEYS:
            require_nonnegative(key, getattr(self, key))
        for key in STATE_KEYS:
            require_nonnegative(key, getattr(self, key))
        require_sum_equal("N", self.N, {key: getattr(self, key) for key in STATE_KEYS})
        require_positive("days", self.days)
        require_positive("dt", self.dt)

    def _rhs(self):
        """Build the derivative function from the current parameters."""
        beta, sigma, gamma = float(self.beta), float(self.sigma), float(self.gamma)
        q, delta_i, gamma_i = float(self.q), float(self.deltaI), float(self.gammaI)
        lam, delta_h, alpha = float(self.lambda_val), float(self.deltaH), float(self.alpha)
        population = float(self.N)

        def rhs(y):
            s_c, e_c, i_c, sq_c, eq_c, h_c, _ = y
            f_inf = beta * s_c * i_c / population   # S -> E
            f_sym = sigma * e_c                     # E -> I
            f_rec = gamma_i * i_c                   # I -> R
            f_hosp = delta_i * i_c                  # I -> H
            f_dis = gamma * h_c                     # H -> R
            f_iso_s = q * s_c * i_c                 # S -> Sq
            f_iso_e = q * e_c * i_c                 # E -> Eq
            f_rel_s = lam * sq_c                    # Sq -> S
            f_rel_e = alpha * eq_c                  # Eq -> E
            f_eq_i = delta_h * eq_c                 # Eq -> I
            return np.array([
                -f_inf + f_rel_s - f_iso_s,                  # S
                f_inf - f_sym - f_iso_e + f_rel_e,           # E
                f_sym - f_rec - f_hosp + f_eq_i,             # I
                f_iso_s - f_rel_s,                           # Sq
                f_iso_e - f_rel_e - f_eq_i,                  # Eq
                f_hosp - f_dis,                              # H
                f_rec + f_dis,                               # R
            ])

        return rhs

    def solve_ode(self):
        """Integrate the model and set the attributes S, E, I, Sq, Eq, H, R, time.

        Each attribute is a numpy array with one value per day (day 0 to ``days``).
        The full dictionary is also stored in ``self.results``.
        """
        self._validate()
        y0 = [self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0]
        traj = rk4_integrate(self._rhs(), y0, self.days, self.dt)
        self.time = np.arange(traj.shape[0])
        self.S = traj[:, 0]
        self.E = traj[:, 1]
        self.I = traj[:, 2]
        self.Sq = traj[:, 3]
        self.Eq = traj[:, 4]
        self.H = traj[:, 5]
        self.R = traj[:, 6]
        self.results = {
            "time": self.time, "S": self.S, "E": self.E, "I": self.I,
            "Sq": self.Sq, "Eq": self.Eq, "H": self.H, "R": self.R,
        }
        return None
