"""Seven-state SEIR model with susceptible isolation, exposed isolation and hospital treatment."""
import numpy as np

from config import ISOLATION_DEFAULTS
from models.common import (check_nonnegative_keys, check_population, check_time_parameters,
                           initial_sum_issue, integrate_rk4, is_finite_number, merge_config)

RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI", "lambda_val", "deltaH", "alpha")
INITIAL_KEYS = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")


class IsolationSEIRModel:
    """Seven-state model (S, E, I, Sq, Eq, H, R) with isolation mechanisms.

    Transitions:
      S  -> E  : beta*S*I/N      (infection)
      S  -> Sq : q*S             (susceptible isolation)
      Sq -> S  : alpha*Sq        (release from isolation)
      E  -> I  : sigma*E         (onset of infectiousness)
      E  -> Eq : lambda_val*E    (exposed isolation)
      Eq -> R  : gamma*Eq        (recovery of isolated exposed)
      I  -> H  : deltaI*I        (hospitalisation)
      I  -> R  : gammaI*I        (recovery)
      H  -> R  : deltaH*H        (discharge after treatment)
    A rate of 0 disables the corresponding transition.
    """

    STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")

    def __init__(self, config):
        self.config = merge_config(ISOLATION_DEFAULTS, config)
        issues = self.check_parameters(self.config)
        if issues:
            raise ValueError("Invalid isolation SEIR parameters: " + "; ".join(issues))
        c = self.config
        self.N = check_population(c["N"])
        for key in RATE_KEYS:
            setattr(self, key, float(c[key]))
        for key in INITIAL_KEYS:
            setattr(self, key, float(c[key]))
        self.days, _ = check_time_parameters(c["days"], c["dt"])
        self.dt = float(c["dt"])
        self.time = None
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None

    @staticmethod
    def check_parameters(config):
        """Return a list of parameter problems (empty if valid)."""
        issues = []
        N = config.get("N")
        if not is_finite_number(N) or N <= 0:
            issues.append(f"abnormal population value: N must be positive, got {N!r}")
        issues += check_nonnegative_keys(config, RATE_KEYS, label="rate")
        issues += check_nonnegative_keys(config, INITIAL_KEYS, label="initial condition")
        if not issues and is_finite_number(N) and N > 0:
            init = {k: float(config[k]) for k in INITIAL_KEYS}
            issue = initial_sum_issue(float(N), init)
            if issue:
                issues.append(issue)
        try:
            check_time_parameters(config.get("days"), config.get("dt"))
        except ValueError as exc:
            issues.append(str(exc))
        return issues

    def _rhs(self, y):
        """Right-hand side of the seven-state ODE system."""
        S, E, I, Sq, Eq, H, R = y
        infection = self.beta * S * I / self.N
        q_out = self.q * S
        release = self.alpha * Sq
        exposed_iso = self.lambda_val * E
        dS = -infection - q_out + release
        dE = infection - self.sigma * E - exposed_iso
        dI = self.sigma * E - (self.deltaI + self.gammaI) * I
        dSq = q_out - release
        dEq = exposed_iso - self.gamma * Eq
        dH = self.deltaI * I - self.deltaH * H
        dR = self.gammaI * I + self.deltaH * H + self.gamma * Eq
        return np.array([dS, dE, dI, dSq, dEq, dH, dR])

    def solve_ode(self):
        """Integrate the system; sets attributes S, E, I, Sq, Eq, H, R and time."""
        y0 = [getattr(self, key) for key in ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")]
        traj = integrate_rk4(self._rhs, y0, self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = traj[:, 0]
        self.E = traj[:, 1]
        self.I = traj[:, 2]
        self.Sq = traj[:, 3]
        self.Eq = traj[:, 4]
        self.H = traj[:, 5]
        self.R = traj[:, 6]
