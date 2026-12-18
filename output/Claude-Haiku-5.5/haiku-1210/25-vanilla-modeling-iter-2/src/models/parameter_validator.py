"""Parameter anomaly detection for the SIR family of models."""

import math


class ParameterAnomaly:
    """A single detected parameter problem."""

    def __init__(self, anomalyType, parameterName, errorMessage):
        self.anomalyType = anomalyType
        self.parameterName = parameterName
        self.errorMessage = errorMessage

    def __str__(self):
        return f"[{self.anomalyType}] {self.parameterName}: {self.errorMessage}"

    def __repr__(self):
        return f"ParameterAnomaly({self.anomalyType!r}, {self.parameterName!r})"


class ParameterValidator:
    """Detects anomalies in SIR parameter sets and reports them as ParameterAnomaly objects.

    Detected anomaly types: invalid_type, negative_value, division_by_zero,
    out_of_range, incorrect_time_parameter, abnormal_population,
    abnormal_initial_condition.
    """

    RATE_UPPER_LIMIT = 10.0  # per-day rates above this value are considered out of range

    def __init__(self, checksEnabled=True):
        self.checksEnabled = bool(checksEnabled)
        self.anomalies = []

    @staticmethod
    def _as_number(value):
        """Return ``value`` as a finite float, or None when it is not a usable number."""
        if value is None or isinstance(value, bool):
            return None
        try:
            number = float(value)
        except (TypeError, ValueError):
            return None
        return number if math.isfinite(number) else None

    def validate_sir(self, cfg):
        """Check a full SIR configuration dict and return the list of anomalies found."""
        found = []

        def add(kind, name, message):
            found.append(ParameterAnomaly(kind, name, message))

        if not self.checksEnabled:
            self.anomalies = []
            return []

        keys = ("N", "beta", "gamma", "S0", "I0", "R0", "days", "dt")
        num = {}
        for key in keys:
            value = cfg.get(key)
            number = self._as_number(value)
            if number is None:
                add("invalid_type", key, f"{key} must be a finite number, got {value!r}")
            num[key] = number

        # Population checks
        population = num["N"]
        if population is not None:
            if population <= 0:
                add("abnormal_population", "N",
                    f"total population must be positive, got {cfg['N']!r}")
            elif population != math.floor(population):
                add("abnormal_population", "N",
                    f"total population must be an integer, got {cfg['N']!r}")

        # Negative values
        for key in ("beta", "gamma", "S0", "I0", "R0"):
            if num[key] is not None and num[key] < 0:
                add("negative_value", key, f"{key} must be non-negative, got {cfg[key]!r}")

        # Division by zero in R0 = beta / gamma
        gamma = num["gamma"]
        if gamma is not None and gamma == 0:
            add("division_by_zero", "gamma",
                "recovery rate gamma must be > 0 because R0 = beta/gamma is undefined")

        # Out-of-range rates
        for key in ("beta", "gamma"):
            value = num[key]
            if value is not None and value > self.RATE_UPPER_LIMIT:
                add("out_of_range", key,
                    f"{key}={cfg[key]!r} exceeds the plausible per-day limit "
                    f"{self.RATE_UPPER_LIMIT}")

        # Time parameters
        days = num["days"]
        if days is not None and (days < 1 or days != math.floor(days)):
            add("incorrect_time_parameter", "days",
                f"simulation length must be a positive integer, got {cfg['days']!r}")
        dt = num["dt"]
        if dt is not None and not (0.0 < dt <= 1.0):
            add("incorrect_time_parameter", "dt",
                f"time step dt must satisfy 0 < dt <= 1, got {cfg['dt']!r}")

        # Initial conditions
        s0, i0, r0 = num["S0"], num["I0"], num["R0"]
        if population is not None and i0 is not None and i0 > population:
            add("abnormal_initial_condition", "I0",
                f"initial infected I0={cfg['I0']!r} exceeds population N={cfg['N']!r}")
        if None not in (population, s0, i0, r0):
            total = s0 + i0 + r0
            if total != population:
                add("abnormal_initial_condition", "S0+I0+R0",
                    f"S0+I0+R0={total:g} must equal N={population:g}")

        self.anomalies = found
        return found

    @staticmethod
    def raise_if_invalid(anomalies):
        """Raise ValueError listing every anomaly when ``anomalies`` is not empty."""
        if anomalies:
            raise ValueError("Invalid SIR parameters: "
                             + "; ".join(str(item) for item in anomalies))
