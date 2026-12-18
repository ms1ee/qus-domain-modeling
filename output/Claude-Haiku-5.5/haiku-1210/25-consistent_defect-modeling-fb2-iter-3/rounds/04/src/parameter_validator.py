"""Parameter, initial-condition, time and result validation.

``ParameterValidator`` collects every anomaly it finds so that all problems
are reported together. The anomaly classes detected are:

1. negative values (rates, initial counts)
2. out-of-range parameters (rates above their upper bound, time step outside (0, 1])
3. abnormal initial conditions (S0 + I0 + R0 != N, counts larger than N)
4. incorrect time parameters (days not a positive integer, dt <= 0, dt > days)
5. abnormal population values (non-integer, non-positive or huge N)
6. non-numeric or non-finite values

Edge cases that are legal but unusual (for example gamma = 0 in the SIR model)
are reported as warnings instead of errors.
"""

import math
import numbers

import numpy as np

MAX_RATE = 10.0
MAX_CONTACT_RATE = 1000.0
MAX_POPULATION = 1e10
MAX_TIME_STEP = 1.0


class ParameterValidator:
    """Collects error messages and warnings for model configurations."""

    def __init__(self):
        self.errorMessages = []
        self.warnings = []
        self.isValid = True

    # ------------------------------------------------------------------
    # bookkeeping helpers
    # ------------------------------------------------------------------
    def reset(self):
        """Clear all previously collected messages."""
        self.errorMessages = []
        self.warnings = []
        self.isValid = True

    def add_error(self, message):
        """Record an error and mark the configuration as invalid."""
        self.errorMessages.append(message)
        self.isValid = False

    def add_warning(self, message):
        """Record a non-fatal warning."""
        self.warnings.append(message)

    def message(self):
        """Return all error messages joined into one string."""
        return "; ".join(self.errorMessages)

    @staticmethod
    def is_number(value):
        """True for finite real numbers (booleans are rejected)."""
        if isinstance(value, bool) or not isinstance(value, numbers.Real):
            return False
        return math.isfinite(float(value))

    # ------------------------------------------------------------------
    # primitive checks
    # ------------------------------------------------------------------
    def check_number(self, name, value):
        """Ensure ``value`` is a finite real number."""
        if self.is_number(value):
            return True
        self.add_error(f"non-numeric or non-finite value: {name}={value!r}")
        return False

    def check_population(self, value, name="N"):
        """Ensure a population size is a positive integer within limits."""
        if not self.check_number(name, value):
            return False
        if value <= 0:
            self.add_error(f"abnormal population value: {name}={value} must be positive")
            return False
        if float(value) != int(value):
            self.add_error(f"abnormal population value: {name}={value} must be an integer")
            return False
        if value > MAX_POPULATION:
            self.add_error(
                f"out-of-range population: {name}={value} exceeds {MAX_POPULATION:g}"
            )
            return False
        return True

    def check_rate(self, name, value, upper=MAX_RATE):
        """Ensure a rate is non-negative and not above ``upper``."""
        if not self.check_number(name, value):
            return False
        if value < 0:
            self.add_error(f"negative value: {name}={value} must be non-negative")
            return False
        if value > upper:
            self.add_error(
                f"out-of-range parameter: {name}={value} exceeds upper bound {upper:g}"
            )
            return False
        return True

    def check_positive(self, name, value):
        """Ensure a value is strictly positive."""
        if not self.check_number(name, value):
            return False
        if value <= 0:
            self.add_error(f"invalid parameter: {name}={value} must be positive")
            return False
        return True

    def check_integer(self, name, value, minimum=0):
        """Ensure a value is an integer greater than or equal to ``minimum``."""
        if not self.check_number(name, value):
            return False
        if float(value) != int(value) or value < minimum:
            self.add_error(f"invalid parameter: {name}={value} must be an integer >= {minimum}")
            return False
        return True

    def check_initial_conditions(self, population, initial):
        """Check compartment initial counts against the population.

        ``initial`` maps compartment names (e.g. ``"S"``) to initial counts.
        """
        population_ok = self.is_number(population)
        all_numeric = True
        for name, value in initial.items():
            if not self.check_number(f"{name}0", value):
                all_numeric = False
                continue
            if value < 0:
                self.add_error(f"negative value: initial {name}0={value} must be non-negative")
            elif population_ok and value > population:
                self.add_error(
                    f"abnormal initial condition: {name}0={value} exceeds population N={population}"
                )
        if population_ok and all_numeric:
            total = float(sum(initial.values()))
            tolerance = max(1e-6, 1e-9 * abs(float(population)))
            if abs(total - float(population)) > tolerance:
                parts = " + ".join(f"{name}0" for name in initial)
                self.add_error(
                    f"abnormal initial condition: {parts} = {total:g} "
                    f"does not equal N={population}"
                )

    def check_time(self, days, dt):
        """Check the simulation length and time step."""
        days_ok = self.check_number("days", days)
        if days_ok and (float(days) != int(days) or days < 1):
            self.add_error(f"incorrect time parameter: days={days} must be a positive integer")
            days_ok = False

        dt_ok = self.check_number("dt", dt)
        if dt_ok and dt <= 0:
            self.add_error(f"incorrect time parameter: dt={dt} must be positive")
            dt_ok = False
        elif dt_ok and dt > MAX_TIME_STEP:
            self.add_error(
                f"out-of-range parameter: dt={dt} must lie in (0, {MAX_TIME_STEP:g}] days"
            )
            dt_ok = False

        if days_ok and dt_ok and dt > days:
            self.add_error(f"incorrect time parameter: dt={dt} exceeds simulation length days={days}")

    # ------------------------------------------------------------------
    # model-level validation
    # ------------------------------------------------------------------
    def validate_si(self, cfg):
        """Validate the SI model configuration."""
        self.reset()
        self.check_population(cfg["N"])
        self.check_rate("beta", cfg["beta"])
        self.check_rate("r", cfg["r"], upper=MAX_CONTACT_RATE)
        self.check_initial_conditions(cfg["N"], {"S": cfg["S0"], "I": cfg["I0"]})
        self.check_time(cfg["days"], cfg["dt"])
        return self.isValid

    def validate_sir(self, cfg):
        """Validate the SIR model configuration.

        gamma = 0 is legal: the model then reduces to the SI model and the
        basic reproduction number is infinite. A warning is recorded.
        """
        self.reset()
        self.check_population(cfg["N"])
        self.check_rate("beta", cfg["beta"])
        self.check_rate("gamma", cfg["gamma"])
        self.check_initial_conditions(
            cfg["N"], {"S": cfg["S0"], "I": cfg["I0"], "R": cfg["R0"]}
        )
        self.check_time(cfg["days"], cfg["dt"])
        if self.isValid and cfg["gamma"] == 0:
            self.add_warning(
                "gamma=0: recovery is disabled, the SIR model reduces to the SI model "
                "and the basic reproduction number R0 = beta/gamma is infinite"
            )
        return self.isValid

    def validate_seir(self, cfg):
        """Validate the SEIR model configuration."""
        self.reset()
        self.check_population(cfg["N"])
        self.check_rate("beta", cfg["beta"])
        self.check_rate("sigma", cfg["sigma"])
        self.check_rate("gamma", cfg["gamma"])
        self.check_rate("r", cfg["r"], upper=MAX_CONTACT_RATE)
        self.check_rate("latent_infectiousness", cfg["latent_infectiousness"], upper=1.0)
        self.check_initial_conditions(
            cfg["N"],
            {"S": cfg["S0"], "E": cfg["E0"], "I": cfg["I0"], "R": cfg["R0"]},
        )
        self.check_time(cfg["days"], cfg["dt"])
        return self.isValid

    def validate_isolation(self, cfg):
        """Validate the seven-state isolation SEIR configuration."""
        self.reset()
        self.check_population(cfg["N"])
        for name in ("beta", "sigma", "gamma", "q", "deltaI", "gammaI",
                     "lambda_val", "deltaH", "alpha"):
            self.check_rate(name, cfg[name])
        self.check_initial_conditions(
            cfg["N"],
            {
                "S": cfg["S0"], "E": cfg["E0"], "I": cfg["I0"], "Sq": cfg["Sq0"],
                "Eq": cfg["Eq0"], "H": cfg["H0"], "R": cfg["R0"],
            },
        )
        self.check_time(cfg["days"], cfg["dt"])
        return self.isValid

    def validate_spatial(self, cfg):
        """Validate the spatial Brownian SEIR configuration."""
        self.reset()
        self.check_integer("grid_size", cfg["grid_size"], minimum=1)
        self.check_population(cfg["num_individuals"], name="num_individuals")
        self.check_integer("initial_infected", cfg["initial_infected"], minimum=0)
        if (self.is_number(cfg["initial_infected"]) and self.is_number(cfg["num_individuals"])
                and cfg["initial_infected"] > cfg["num_individuals"]):
            self.add_error(
                f"abnormal population value: initial_infected={cfg['initial_infected']} "
                f"exceeds num_individuals={cfg['num_individuals']}"
            )
        self.check_rate("sigma", cfg["sigma"])
        self.check_rate("beta", cfg["beta"], upper=1.0)
        self.check_rate("sigma_rate", cfg["sigma_rate"])
        self.check_rate("gamma", cfg["gamma"])
        self.check_rate("v1", cfg["v1"])
        self.check_rate("v2", cfg["v2"])
        self.check_integer("isolation_duration", cfg["isolation_duration"], minimum=0)
        self.check_positive("distance_threshold", cfg["distance_threshold"])
        self.check_time(cfg["days"], cfg["dt"])
        return self.isValid

    # ------------------------------------------------------------------
    # result checks
    # ------------------------------------------------------------------
    def check_result_consistency(self, result, population, keys):
        """Check simulation output for finiteness, non-negativity and mass balance.

        Returns a list of issue descriptions (empty when the result is consistent).
        The validator's error state is not modified.
        """
        issues = []
        arrays = {}
        for key in keys:
            array = np.asarray(result[key], dtype=float)
            arrays[key] = array
            if not np.all(np.isfinite(array)):
                issues.append(f"non-finite values in series {key}")
            if np.any(array < -1e-6 * population):
                issues.append(f"negative values in series {key}")
        if arrays:
            lengths = {array.size for array in arrays.values()}
            if len(lengths) > 1:
                issues.append("series have inconsistent lengths")
            else:
                total = sum(arrays.values())
                deviation = float(np.max(np.abs(total - population)))
                if deviation > 1e-5 * population:
                    issues.append(
                        f"compartments do not sum to N={population}: "
                        f"max deviation {deviation:.4g}"
                    )
        return issues
