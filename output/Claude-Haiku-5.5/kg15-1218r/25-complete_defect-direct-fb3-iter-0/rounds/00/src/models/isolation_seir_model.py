"""SEIR model extended with isolation and hospitalisation (seven states).

States: S (susceptible), E (exposed), I (infectious), Sq (susceptible in
isolation), Eq (exposed in isolation), H (hospitalised), R (removed).

Transitions:
    S  -> E   beta*S*I/N          infection by infectious individuals
    S  -> Sq  q*S                 susceptible isolation
    Sq -> S   alpha*Sq            release from susceptible isolation
    E  -> I   sigma*E             progression to infectiousness
    E  -> Eq  lambda_val*E        exposed isolation
    Eq -> I   sigma*Eq            quarantined exposed become infectious
    Eq -> R   gamma*Eq            quarantined exposed clear the infection
    I  -> H   deltaI*I            hospitalisation
    I  -> R   gammaI*I            recovery outside hospital
    H  -> R   deltaH*H            recovery in hospital
Isolated individuals (Sq, Eq) do not transmit or receive infection through
the S-I contact term, which is how isolation reduces transmission.
"""

import numpy as np

from models.common import (check_population, get_count, get_number,
                           merge_config, resolve_susceptible)
from models.integrators import integrate_daily, steps_per_day

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.3,
    "sigma": 0.2,
    "gamma": 0.05,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.05,
    "alpha": 0.1,
    "S0": None,   # None -> N minus the other initial compartments
    "E0": 5,
    "I0": 5,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}


class IsolationSEIRModel:
    """Seven-state SEIR model with isolation and hospital treatment."""

    STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = get_number(cfg, "N", positive=True)
        self.beta = get_number(cfg, "beta")
        self.sigma = get_number(cfg, "sigma")
        self.gamma = get_number(cfg, "gamma")
        self.q = get_number(cfg, "q")
        self.deltaI = get_number(cfg, "deltaI")
        self.gammaI = get_number(cfg, "gammaI")
        self.lambda_val = get_number(cfg, "lambda_val")
        self.deltaH = get_number(cfg, "deltaH")
        self.alpha = get_number(cfg, "alpha")
        self.E0 = get_number(cfg, "E0")
        self.I0 = get_number(cfg, "I0")
        self.Sq0 = get_number(cfg, "Sq0")
        self.Eq0 = get_number(cfg, "Eq0")
        self.H0 = get_number(cfg, "H0")
        self.R0 = get_number(cfg, "R0")
        self.S0 = resolve_susceptible(cfg, self.N,
                                      ["E0", "I0", "Sq0", "Eq0", "H0", "R0"])
        self.days = get_count(cfg, "days", minimum=1)
        self.dt = get_number(cfg, "dt", positive=True)
        steps_per_day(self.dt)
        check_population(self.N, dict(zip(self.STATE_NAMES, self._initial_state())))

        # Solution attributes filled by solve_ode().
        self.time = None
        self.S = None
        self.E = None
        self.I = None
        self.Sq = None
        self.Eq = None
        self.H = None
        self.R = None

    def _initial_state(self):
        """Initial state vector in STATE_NAMES order."""
        return [self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0]

    def _rhs(self, y):
        """Right-hand side of the seven-state system."""
        s, e, i, sq, eq, h, r = y
        infection = self.beta * s * i / self.N
        susceptible_isolation = self.q * s
        release = self.alpha * sq
        exposed_isolation = self.lambda_val * e
        exposed_progression = self.sigma * e
        quarantined_progression = self.sigma * eq
        quarantined_recovery = self.gamma * eq
        hospitalisation = self.deltaI * i
        recovery = self.gammaI * i
        hospital_recovery = self.deltaH * h

        ds = -infection - susceptible_isolation + release
        de = infection - exposed_progression - exposed_isolation
        di = exposed_progression + quarantined_progression - hospitalisation - recovery
        dsq = susceptible_isolation - release
        deq = exposed_isolation - quarantined_progression - quarantined_recovery
        dh = hospitalisation - hospital_recovery
        dr = recovery + hospital_recovery + quarantined_recovery
        return np.array([ds, de, di, dsq, deq, dh, dr])

    def solve_ode(self):
        """Integrate the system and store daily arrays in the attributes S..R."""
        traj = integrate_daily(self._rhs, self._initial_state(), self.days, self.dt)
        self.time = np.arange(self.days + 1)
        self.S = traj[:, 0].copy()
        self.E = traj[:, 1].copy()
        self.I = traj[:, 2].copy()
        self.Sq = traj[:, 3].copy()
        self.Eq = traj[:, 4].copy()
        self.H = traj[:, 5].copy()
        self.R = traj[:, 6].copy()
