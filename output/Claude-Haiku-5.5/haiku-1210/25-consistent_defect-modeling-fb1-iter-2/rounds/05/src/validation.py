"""Parameter validation and result-consistency checks.

Anomaly categories detected:
    missing_parameter, invalid_type, negative_value, out_of_range,
    abnormal_initial_condition, incorrect_time_parameter, abnormal_population,
    unknown_model
"""

import math

import numpy as np


class ValidationError(ValueError):
    """Parameter error carrying an anomaly category and a readable message."""

    def __init__(self, anomalyType, message):
        super().__init__(message)
        self.anomalyType = anomalyType
        self.message = message


# Parameters that must be present for each compartmental model.
MODEL_SPECS = {
    "SI": {"rates": ["beta", "r"], "initial": ["S0", "I0"]},
    "SIR": {"rates": ["beta", "gamma"], "initial": ["S0", "I0", "R0"]},
    "SEIR": {
        "rates": ["beta", "sigma", "gamma", "r", "epsilon"],
        "initial": ["S0", "E0", "I0", "R0"],
    },
    "ISOLATION_SEIR": {
        "rates": [
            "beta", "sigma", "gamma", "q", "deltaI", "gammaI",
            "lambda_val", "deltaH", "alpha",
        ],
        "initial": ["S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0"],
    },
}

# Per-day transition rates that are interpreted as probabilities per day and
# therefore must not exceed 1.
PER_DAY_RATES = {"sigma", "gamma", "q", "deltaI", "gammaI", "lambda_val", "deltaH", "alpha"}


def is_number(value):
    """True for real numeric scalars (booleans are rejected)."""
    return isinstance(value, (int, float, np.integer, np.floating)) and not isinstance(
        value, bool
    )


def is_integral(value):
    """True for finite numbers that represent whole numbers."""
    return is_number(value) and math.isfinite(value) and float(value).is_integer()


class ParameterValidator:
    """Collects all parameter problems for a model configuration."""

    def __init__(self, ruleName="default_rules"):
        self.ruleName = ruleName
        self.last_errors = []

    def collect_errors(self, config, model_type):
        """Return a list of ValidationError objects (empty when valid)."""
        if model_type == "SPATIAL":
            errors = self._check_spatial(config)
        elif model_type in MODEL_SPECS:
            errors = self._check_compartmental(config, model_type)
        else:
            errors = [
                ValidationError("unknown_model", f"unknown model type '{model_type}'")
            ]
        self.last_errors = errors
        return errors

    def validate(self, config, model_type):
        """Raise ValidationError listing all problems, or return True."""
        errors = self.collect_errors(config, model_type)
        if errors:
            raise ValidationError(
                errors[0].anomalyType,
                f"[{self.ruleName}] " + "; ".join(e.message for e in errors),
            )
        return True

    # ------------------------------------------------------------------
    # Compartmental models (SI, SIR, SEIR, isolation SEIR)
    # ------------------------------------------------------------------
    def _check_compartmental(self, config, model_type):
        spec = MODEL_SPECS[model_type]
        errors = []
        required = ["N"] + spec["rates"] + spec["initial"] + ["days", "dt"]
        for key in required:
            value = config.get(key)
            if value is None:
                errors.append(
                    ValidationError(
                        "missing_parameter",
                        f"{model_type}: missing required parameter '{key}'",
                    )
                )
            elif not is_number(value):
                errors.append(
                    ValidationError(
                        "invalid_type",
                        f"{model_type}: parameter '{key}' must be a number, got {value!r}",
                    )
                )
        if errors:
            return errors

        population = config["N"]
        population_ok = is_integral(population) and population > 0
        if not population_ok:
            errors.append(
                ValidationError(
                    "abnormal_population",
                    f"{model_type}: population N must be a positive integer, got {population}",
                )
            )

        for key in spec["rates"]:
            value = float(config[key])
            if not math.isfinite(value):
                errors.append(
                    ValidationError(
                        "out_of_range",
                        f"{model_type}: rate '{key}' must be finite, got {value}",
                    )
                )
            elif value < 0:
                errors.append(
                    ValidationError(
                        "negative_value",
                        f"{model_type}: rate '{key}' must be non-negative, got {value}",
                    )
                )
            elif key in PER_DAY_RATES and value > 1.0:
                errors.append(
                    ValidationError(
                        "out_of_range",
                        f"{model_type}: per-day rate '{key}' must not exceed 1, got {value}",
                    )
                )
            elif key == "epsilon" and value > 1.0:
                errors.append(
                    ValidationError(
                        "out_of_range",
                        f"{model_type}: relative infectiousness 'epsilon' must lie in [0, 1], got {value}",
                    )
                )

        initial_ok = True
        for key in spec["initial"]:
            value = float(config[key])
            if not math.isfinite(value):
                errors.append(
                    ValidationError(
                        "out_of_range",
                        f"{model_type}: initial value '{key}' must be finite, got {value}",
                    )
                )
                initial_ok = False
            elif value < 0:
                errors.append(
                    ValidationError(
                        "negative_value",
                        f"{model_type}: initial value '{key}' must be non-negative, got {value}",
                    )
                )
                initial_ok = False
            elif population_ok and value > population:
                errors.append(
                    ValidationError(
                        "out_of_range",
                        f"{model_type}: initial value '{key}'={value:g} exceeds population N={population}",
                    )
                )
                initial_ok = False

        if population_ok and initial_ok:
            total = sum(float(config[key]) for key in spec["initial"])
            if abs(total - population) > 1e-6:
                errors.append(
                    ValidationError(
                        "abnormal_initial_condition",
                        f"{model_type}: initial compartments sum to {total:g}, expected N={population}",
                    )
                )

        errors.extend(self._check_time(config["days"], config["dt"], model_type))
        return errors

    # ------------------------------------------------------------------
    # Spatial Brownian model
    # ------------------------------------------------------------------
    def _check_spatial(self, config):
        errors = []
        numeric_keys = [
            "grid_size", "num_individuals", "sigma", "beta", "distance_threshold",
            "sigma_rate", "gamma", "v1", "v2", "isolation_duration", "days", "dt",
            "initial_infected",
        ]
        for key in numeric_keys:
            value = config.get(key)
            if value is None:
                errors.append(
                    ValidationError("missing_parameter", f"SPATIAL: missing required parameter '{key}'")
                )
            elif not is_number(value):
                errors.append(
                    ValidationError("invalid_type", f"SPATIAL: parameter '{key}' must be a number, got {value!r}")
                )
        if errors:
            return errors

        for key in ("grid_size", "num_individuals"):
            if not is_integral(config[key]) or config[key] <= 0:
                kind = "abnormal_population" if key == "num_individuals" else "out_of_range"
                errors.append(
                    ValidationError(kind, f"SPATIAL: '{key}' must be a positive integer, got {config[key]}")
                )
        if not is_integral(config["initial_infected"]) or config["initial_infected"] < 0:
            errors.append(
                ValidationError(
                    "negative_value",
                    f"SPATIAL: 'initial_infected' must be a non-negative integer, got {config['initial_infected']}",
                )
            )
        elif is_integral(config["num_individuals"]) and config["initial_infected"] > config["num_individuals"]:
            errors.append(
                ValidationError(
                    "abnormal_initial_condition",
                    f"SPATIAL: initial_infected={config['initial_infected']} exceeds num_individuals={config['num_individuals']}",
                )
            )
        for key in ("sigma", "sigma_rate", "gamma", "v1", "v2"):
            if config[key] < 0:
                errors.append(
                    ValidationError("negative_value", f"SPATIAL: '{key}' must be non-negative, got {config[key]}")
                )
        if not (0.0 <= config["beta"] <= 1.0):
            errors.append(
                ValidationError(
                    "out_of_range",
                    f"SPATIAL: transmission probability 'beta' must lie in [0, 1], got {config['beta']}",
                )
            )
        for key in ("v1", "v2"):
            if config[key] > 1.0:
                errors.append(
                    ValidationError("out_of_range", f"SPATIAL: isolation rate '{key}' must not exceed 1, got {config[key]}")
                )
        if config["distance_threshold"] <= 0:
            errors.append(
                ValidationError(
                    "out_of_range",
                    f"SPATIAL: 'distance_threshold' must be positive, got {config['distance_threshold']}",
                )
            )
        if config["isolation_duration"] < 0 or not is_integral(config["isolation_duration"]):
            errors.append(
                ValidationError(
                    "incorrect_time_parameter",
                    f"SPATIAL: 'isolation_duration' must be a non-negative integer of days, got {config['isolation_duration']}",
                )
            )
        errors.extend(self._check_time(config["days"], config["dt"], "SPATIAL"))
        return errors

    @staticmethod
    def _check_time(days, dt, model_type):
        errors = []
        if not is_integral(days) or days < 1:
            errors.append(
                ValidationError(
                    "incorrect_time_parameter",
                    f"{model_type}: simulation days must be a positive integer, got {days}",
                )
            )
        if not math.isfinite(dt) or not (0.0 < dt <= 1.0):
            errors.append(
                ValidationError(
                    "incorrect_time_parameter",
                    f"{model_type}: time step dt must satisfy 0 < dt <= 1, got {dt}",
                )
            )
        return errors


def check_result_consistency(result, N, compartments=None, tolerance=1e-6):
    """Check simulation output for finiteness, non-negativity and conservation.

    Returns a list of issue strings; an empty list means the result is consistent.
    """
    issues = []
    keys = compartments or [k for k in ("S", "E", "I", "R", "Sq", "Eq", "H") if k in result]
    if not keys:
        return ["no compartments found in result"]
    arrays = {k: np.asarray(result[k], dtype=float) for k in keys}
    for key, arr in arrays.items():
        if not np.all(np.isfinite(arr)):
            issues.append(f"{key} contains non-finite values")
        elif arr.min() < -tolerance * max(N, 1):
            issues.append(f"{key} has negative values (min {arr.min():.6g})")
    total = np.sum(list(arrays.values()), axis=0)
    max_dev = float(np.max(np.abs(total - N)))
    if max_dev > max(tolerance * N, 1e-6) * 10:
        issues.append(f"compartments do not sum to N (max deviation {max_dev:.6g})")
    return issues
