"""Seven-state SEIR model with isolation (Sq, Eq) and hospitalisation (H)."""

import numpy as np

from .common import (
    collect_initial_conditions,
    collect_population,
    collect_rate,
    collect_time,
    integrate_daily,
    raise_on_errors,
)

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")

RATE_LABELS = {
    "beta": "transmission rate beta",
    "sigma": "incubation-to-infection rate sigma",
    "gamma": "recovery rate gamma (isolated exposed recovery)",
    "q": "isolation rate q (susceptible isolation)",
    "deltaI": "hospitalisation rate deltaI",
    "gammaI": "recovery rate gammaI (infectious, not hospitalised)",
    "lambda_val": "exposed isolation rate lambda_val",
    "deltaH": "discharge rate deltaH (from hospital)",
    "alpha": "release rate alpha (isolated susceptible back to S)",
}

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.3,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.05,
    "alpha": 0.02,
    "S0": 9990,
    "E0": 0,
    "I0": 10,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 1.0,
}


class IsolationSEIRModel:
    """SEIR model extended with isolation and hospital states.

    Transitions (rates are per day; a zero rate disables a transition):
        S  -> E   : beta*S*I/N           (only infectious individuals transmit)
        S  -> Sq  : q*S                  (susceptible isolation)
        Sq -> S   : alpha*Sq             (release from isolation)
        E  -> I   : sigma*E              (onset of infectiousness)
        E  -> Eq  : lambda_val*E         (exposed isolation)
        Eq -> R   : gamma*Eq             (isolated exposed recover)
        I  -> H   : deltaI*I             (hospitalisation)
        I  -> R   : gammaI*I             (recovery without hospitalisation)
        H  -> R   : deltaH*H             (discharge)

    Call ``solve_ode()`` to compute trajectories; results are stored as
    attributes S, E, I, Sq, Eq, H, R and time.
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
        errors = []
        N = collect_population(cfg["N"], errors)
        rates = {}
        for key, label in RATE_LABELS.items():
            rates[key] = collect_rate(label, cfg[key], errors)
        init = collect_initial_conditions(
            N, {name: cfg[name + "0"] for name in STATE_NAMES}, errors
        )
        days, dt = collect_time(cfg["days"], cfg["dt"], errors)
        raise_on_errors("isolation SEIR", errors)

        self.N = N
        self.beta = rates["beta"]
        self.sigma = rates["sigma"]
        self.gamma = rates["gamma"]
        self.q = rates["q"]
        self.deltaI = rates["deltaI"]
        self.gammaI = rates["gammaI"]
        self.lambda_val = rates["lambda_val"]
        self.deltaH = rates["deltaH"]
        self.alpha = rates["alpha"]
        self.initial_state = {name: init[name] for name in STATE_NAMES}
        self.days = days
        self.dt = dt

        self.time = None
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None

    def _derivatives(self, y):
        """Right-hand side of the seven-state system."""
        S, E, I, Sq, Eq, H, R = y
        new_inf = self.beta * S * I / self.N
        s_to_sq = self.q * S
        sq_to_s = self.alpha * Sq
        e_to_i = self.sigma * E
        e_to_eq = self.lambda_val * E
        eq_to_r = self.gamma * Eq
        i_to_h = self.deltaI * I
        i_to_r = self.gammaI * I
        h_to_r = self.deltaH * H
        return np.array([
            -new_inf - s_to_sq + sq_to_s,          # S
            new_inf - e_to_i - e_to_eq,            # E
            e_to_i - i_to_h - i_to_r,              # I
            s_to_sq - sq_to_s,                     # Sq
            e_to_eq - eq_to_r,                     # Eq
            i_to_h - h_to_r,                       # H
            i_to_r + h_to_r + eq_to_r,             # R
        ])

    def solve_ode(self):
        """Integrate the system; sets attributes S, E, I, Sq, Eq, H, R and time."""
        y0 = [self.initial_state[name] for name in STATE_NAMES]
        traj = integrate_daily(self._derivatives, y0, self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = traj[:, 0].copy()
        self.E = traj[:, 1].copy()
        self.I = traj[:, 2].copy()
        self.Sq = traj[:, 3].copy()
        self.Eq = traj[:, 4].copy()
        self.H = traj[:, 5].copy()
        self.R = traj[:, 6].copy()

    def check_consistency(self):
        """Return the maximum absolute deviation of the state sum from N.

        Must be called after solve_ode(). A value near zero means the
        result data is internally consistent.
        """
        if self.S is None:
            raise RuntimeError("solve_ode() must be called before check_consistency()")
        total = self.S + self.E + self.I + self.Sq + self.Eq + self.H + self.R
        return float(np.max(np.abs(total - self.N)))
