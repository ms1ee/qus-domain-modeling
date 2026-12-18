"""Parameter validation for all epidemic models.

The validator detects several anomaly types and reports every problem with a
specific message:

1. negative values (rates, initial conditions)
2. out-of-range parameters (rates above plausible bounds, probabilities outside [0, 1])
3. abnormal initial conditions (negative compartments or sums not equal to N)
4. incorrect time parameters (non-positive or non-integer days, bad time step)
5. abnormal population values (non-integer, non-positive or excessive N)
6. division-by-zero edge cases (gamma = 0 makes R0 = beta/gamma undefined)
"""

import math
from numbers import Real

MAX_RATE = 10.0            # upper bound of per-day rate parameters
MAX_CONTACT_RATE = 100.0   # upper bound of contact rates
MAX_POPULATION = 1.0e10    # upper bound of the total population
TOLERANCE = 1e-6           # tolerance for sums of initial conditions


def _is_number(value):
    """Return True for finite real numbers (bool is rejected)."""
    return (isinstance(value, Real) and not isinstance(value, bool)
            and math.isfinite(value))


class ParameterValidator:
    """Runs anomaly checks and raises ValueError listing every failure found."""

    def __init__(self):
        self.anomalyChecksCount = 0  # number of individual checks performed
        self.errors = []

    # ----------------------------------------------------------------- helpers
    def _begin(self):
        self.errors = []

    def _finish(self):
        if self.errors:
            raise ValueError("Invalid model parameters: " + "; ".join(self.errors))

    def _count(self):
        self.anomalyChecksCount += 1

    def _fail(self, message):
        self.errors.append(message)

    # ---------------------------------------------------------- primitive checks
    def check_finite(self, name, value):
        """Verify that a parameter is a finite number."""
        self._count()
        if _is_number(value):
            return True
        self._fail(f"Invalid value: parameter '{name}' must be a finite number, got {value!r}")
        return False

    def check_rate(self, name, value, upper=MAX_RATE):
        """Non-negative rate; flags negative values and values above `upper`."""
        if not self.check_finite(name, value):
            return
        self._count()
        if value < 0:
            self._fail(f"Negative value: parameter '{name}' must be >= 0, got {value}")
        elif value > upper:
            self._fail(f"Out-of-range parameter: '{name}' = {value} exceeds the upper bound {upper}")

    def check_probability(self, name, value):
        """Value must lie in [0, 1]."""
        if not self.check_finite(name, value):
            return
        self._count()
        if not 0.0 <= value <= 1.0:
            self._fail(f"Out-of-range parameter: '{name}' must lie in [0, 1], got {value}")

    def check_integer(self, name, value, minimum):
        """Value must be an integer not smaller than `minimum`."""
        if not self.check_finite(name, value):
            return
        self._count()
        if not float(value).is_integer() or value < minimum:
            self._fail(f"Invalid value: parameter '{name}' must be an integer >= {minimum}, got {value}")

    def check_positive(self, name, value):
        """Value must be strictly positive."""
        if not self.check_finite(name, value):
            return
        self._count()
        if value <= 0:
            self._fail(f"Invalid value: parameter '{name}' must be > 0, got {value}")

    def check_population(self, population):
        """Population must be a positive integer not exceeding MAX_POPULATION."""
        if not self.check_finite("N", population):
            return
        self._count()
        if not float(population).is_integer() or population <= 0:
            self._fail(f"Abnormal population: N must be a positive integer, got {population}")
        elif population > MAX_POPULATION:
            self._fail(f"Out-of-range population: N = {population} exceeds {MAX_POPULATION:g}")

    def check_initial_conditions(self, population, values):
        """Initial compartments must be non-negative and sum to N."""
        valid = True
        for name, value in values.items():
            if not self.check_finite(name, value):
                valid = False
                continue
            self._count()
            if value < 0:
                self._fail(f"Negative value: initial condition '{name}' must be >= 0, got {value}")
                valid = False
        if valid and _is_number(population):
            self._count()
            total = sum(values.values())
            if abs(total - population) > TOLERANCE:
                names = " + ".join(values)
                self._fail(f"Abnormal initial conditions: {names} = {total} but N = {population}")

    def check_time(self, days, dt):
        """Simulation length must be a positive integer; the time step must be in (0, days]."""
        days_ok = self.check_finite("days", days)
        if days_ok:
            self._count()
            if not float(days).is_integer() or days <= 0:
                self._fail(f"Incorrect time parameter: days must be a positive integer, got {days}")
                days_ok = False
        dt_ok = self.check_finite("dt", dt)
        if dt_ok:
            self._count()
            if dt <= 0:
                self._fail(f"Incorrect time parameter: time step dt must be > 0, got {dt}")
                dt_ok = False
        if days_ok and dt_ok:
            self._count()
            if dt > days:
                self._fail(f"Incorrect time parameter: time step dt={dt} is larger than days={days}")

    def check_gamma_nonzero(self, gamma):
        """gamma = 0 makes R0 = beta/gamma undefined (division by zero)."""
        if _is_number(gamma):
            self._count()
            if gamma == 0:
                self._fail("Division by zero: gamma = 0 makes the basic reproduction number "
                           "R0 = beta/gamma undefined; use gamma > 0")

    # ------------------------------------------------------- model-level checks
    def validate_si(self, cfg):
        """Validate an SI configuration dictionary."""
        self._begin()
        self.check_population(cfg["N"])
        self.check_rate("beta", cfg["beta"])
        self.check_rate("r", cfg["r"], MAX_CONTACT_RATE)
        self.check_initial_conditions(cfg["N"], {"S0": cfg["S0"], "I0": cfg["I0"]})
        self.check_time(cfg["days"], cfg["dt"])
        self._finish()

    def validate_sir(self, cfg):
        """Validate an SIR configuration dictionary (R0 key = initial recovered)."""
        self._begin()
        self.check_population(cfg["N"])
        self.check_rate("beta", cfg["beta"])
        self.check_rate("gamma", cfg["gamma"])
        self.check_gamma_nonzero(cfg["gamma"])
        self.check_initial_conditions(cfg["N"], {"S0": cfg["S0"], "I0": cfg["I0"], "R0": cfg["R0"]})
        self.check_time(cfg["days"], cfg["dt"])
        self._finish()

    def validate_seir(self, cfg):
        """Validate an SEIR configuration dictionary."""
        self._begin()
        self.check_population(cfg["N"])
        self.check_rate("beta", cfg["beta"])
        self.check_rate("sigma", cfg["sigma"])
        self.check_rate("gamma", cfg["gamma"])
        self.check_rate("r", cfg["r"], MAX_CONTACT_RATE)
        self.check_gamma_nonzero(cfg["gamma"])
        self.check_initial_conditions(cfg["N"], {"S0": cfg["S0"], "E0": cfg["E0"],
                                                 "I0": cfg["I0"], "R0": cfg["R0"]})
        self.check_time(cfg["days"], cfg["dt"])
        self._finish()

    def validate_isolation(self, cfg):
        """Validate the seven-state isolation SEIR configuration."""
        self._begin()
        self.check_population(cfg["N"])
        for name in ("beta", "sigma", "gamma", "q", "deltaI", "gammaI",
                     "lambda_val", "deltaH", "alpha"):
            self.check_rate(name, cfg[name])
        self.check_initial_conditions(cfg["N"], {
            "S0": cfg["S0"], "E0": cfg["E0"], "I0": cfg["I0"], "Sq0": cfg["Sq0"],
            "Eq0": cfg["Eq0"], "H0": cfg["H0"], "R0": cfg["R0"]})
        self.check_time(cfg["days"], cfg["dt"])
        self._finish()

    def validate_spatial(self, cfg):
        """Validate the spatial Brownian SEIR configuration."""
        self._begin()
        self.check_integer("grid_size", cfg["grid_size"], 1)
        self.check_integer("num_individuals", cfg["num_individuals"], 1)
        self.check_integer("initial_infected", cfg["initial_infected"], 0)
        if (_is_number(cfg["initial_infected"]) and _is_number(cfg["num_individuals"])
                and cfg["initial_infected"] > cfg["num_individuals"]):
            self._fail(f"Abnormal initial conditions: initial_infected={cfg['initial_infected']} "
                       f"exceeds num_individuals={cfg['num_individuals']}")
        self.check_rate("sigma", cfg["sigma"])
        self.check_probability("beta", cfg["beta"])
        self.check_rate("sigma_rate", cfg["sigma_rate"])
        self.check_rate("gamma", cfg["gamma"])
        self.check_probability("v1", cfg["v1"])
        self.check_probability("v2", cfg["v2"])
        self.check_integer("isolation_duration", cfg["isolation_duration"], 0)
        self.check_positive("distance_threshold", cfg["distance_threshold"])
        self.check_time(cfg["days"], cfg["dt"])
        if _is_number(cfg["dt"]) and cfg["dt"] > 1.0:
            self._fail(f"Incorrect time parameter: the spatial model requires dt <= 1 day, got {cfg['dt']}")
        self._finish()
