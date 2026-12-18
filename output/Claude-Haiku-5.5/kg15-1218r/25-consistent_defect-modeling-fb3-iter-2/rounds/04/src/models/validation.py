"""Parameter validation shared by the epidemic models.

``ParameterValidator`` collects human-readable error messages for:

* negative values (rates, counts, populations),
* out-of-range parameters (rates above ``MAX_DAILY_RATE``, probabilities, dt),
* abnormal initial conditions (components not summing to N, values above N),
* incorrect time parameters (negative or non-integer day counts, dt outside (0, 1]),
* abnormal population values (non-integer or non-positive N).

``validate_sir`` accepts partial configurations (missing keys take the SIR
defaults), raises ``ValueError`` listing every error, and returns True when the
configuration is valid. The other ``validate_*`` methods record errors; call
``raise_if_invalid`` to raise.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import List, Mapping, Optional

from models.common import MAX_DAILY_RATE, is_number

#: Defaults used when validate_sir receives a partial configuration.
SIR_VALIDATION_DEFAULTS = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 1.0,
}


@dataclass
class ModelParameters:
    """Container mirroring the ModelParameters entity of the domain model."""

    population_size: int = 10000
    transmission_rate: float = 0.01
    contact_rate: float = 10.0
    recovery_rate: float = 0.1
    incubation_rate: float = 0.1
    isolation_rate: float = 1e-6
    hospitalization_rate: float = 0.13
    simulation_days: int = 200
    initial_susceptible: int = 9999
    initial_infectious: int = 1

    def to_dict(self) -> dict:
        """Return the parameters as a plain dictionary."""
        return asdict(self)


def is_integer_like(value) -> bool:
    """True if ``value`` is a finite number with an integral value."""
    if not is_number(value):
        return False
    number = float(value)
    return math.isfinite(number) and number.is_integer()


class ParameterValidator:
    """Collects validation errors for one model configuration at a time."""

    def __init__(self) -> None:
        self.rule_set: List[str] = []
        self.error_messages: List[str] = []

    # ------------------------------------------------------------------ helpers
    def reset(self) -> None:
        """Clear previous results."""
        self.rule_set = []
        self.error_messages = []

    def _add_rule(self, name: str) -> None:
        if name not in self.rule_set:
            self.rule_set.append(name)

    def _fail(self, message: str) -> None:
        self.error_messages.append(message)

    def is_valid(self) -> bool:
        """True when no error has been recorded."""
        return not self.error_messages

    def _check_finite(self, name: str, value) -> bool:
        self._add_rule("numeric type")
        if not is_number(value):
            self._fail(f"{name} must be a numeric value, got {value!r}")
            return False
        if not math.isfinite(float(value)):
            self._fail(f"{name} must be finite, got {value}")
            return False
        return True

    # ------------------------------------------------------------ elementary rules
    def check_range(self, name: str, value, low: float, high: float) -> bool:
        """Check ``low <= value <= high``; values below 0 are reported as negative."""
        self._add_rule("out-of-range parameters")
        if not self._check_finite(name, value):
            return False
        if value < low:
            if low == 0.0:
                self._fail(f"negative value detected: {name} = {value} (must be >= 0)")
            else:
                self._fail(f"{name} = {value} is out of range [{low}, {high}]")
            return False
        if value > high:
            self._fail(f"{name} = {value} is out of range [{low}, {high}]")
            return False
        return True

    def check_rate(self, name: str, value) -> bool:
        """Check a per-day rate: non-negative and not absurdly large."""
        return self.check_range(name, value, 0.0, MAX_DAILY_RATE)

    def check_population(self, population) -> bool:
        """Check that the population size is a positive integer."""
        self._add_rule("abnormal population")
        if not is_integer_like(population) or population <= 0:
            self._fail(f"population size N must be a positive integer, got {population!r}")
            return False
        return True

    def check_initial_conditions(self, population, components: Mapping[str, object]) -> bool:
        """Check that every initial compartment is non-negative, <= N, and sums to N."""
        self._add_rule("abnormal initial conditions")
        population_ok = is_integer_like(population) and population > 0
        ok = True
        for name, value in components.items():
            if not self._check_finite(name, value):
                ok = False
                continue
            if value < 0:
                self._fail(f"negative initial condition: {name} = {value}")
                ok = False
            elif population_ok and value > population:
                self._fail(f"initial condition {name} = {value} exceeds population N = {population}")
                ok = False
        if ok and population_ok:
            total = sum(float(v) for v in components.values())
            if abs(total - float(population)) > 1e-6:
                self._fail(
                    f"initial conditions sum to {total:g} but population N = {population}"
                )
                ok = False
        return ok

    def check_time(self, days, dt) -> bool:
        """Check the simulation length (non-negative integer; 0 returns the initial state)
        and the time step (0 < dt <= 1)."""
        self._add_rule("incorrect time parameters")
        ok = True
        if not is_integer_like(days) or days < 0:
            self._fail(f"simulation days must be a non-negative integer, got {days!r}")
            ok = False
        if not self._check_finite("time step dt", dt):
            return False
        if not (0 < dt <= 1):
            self._fail(f"time step dt must satisfy 0 < dt <= 1 day, got {dt}")
            ok = False
        return ok

    # ---------------------------------------------------------- model-level rules
    def _check_common(self, cfg: Mapping, rates, components) -> bool:
        self.reset()
        self.check_population(cfg["N"])
        for name in rates:
            self.check_rate(name, cfg[name])
        self.check_initial_conditions(cfg["N"], {k: cfg[k] for k in components})
        self.check_time(cfg["days"], cfg["dt"])
        return self.is_valid()

    def validate_si(self, cfg: Mapping) -> bool:
        """Validate SI model parameters."""
        return self._check_common(cfg, ["beta", "r"], ["S0", "I0"])

    def validate_sir(self, cfg: Optional[Mapping] = None) -> bool:
        """Validate SIR model parameters. gamma = 0 is valid (SIR reduces to SI).

        Missing keys take the SIR defaults. Returns True when valid; raises
        ValueError listing every detected problem (non-mapping input, negative
        values, out-of-range rates, abnormal initial conditions, incorrect time
        parameters, abnormal population) otherwise.
        """
        if cfg is None:
            cfg = {}
        if not isinstance(cfg, Mapping):
            raise ValueError(
                f"SIR model: configuration must be a mapping, got {type(cfg).__name__}"
            )
        merged = dict(SIR_VALIDATION_DEFAULTS)
        merged.update(cfg)
        ok = self._check_common(merged, ["beta", "gamma"], ["S0", "I0", "R0"])
        if not ok:
            raise ValueError("SIR model: invalid parameters: " + " | ".join(self.error_messages))
        return True

    def validate_seir(self, cfg: Mapping) -> bool:
        """Validate SEIR model parameters."""
        return self._check_common(
            cfg, ["beta", "sigma", "gamma", "r"], ["S0", "E0", "I0", "R0"]
        )

    def validate_isolation(self, cfg: Mapping) -> bool:
        """Validate the seven-state isolation SEIR model parameters."""
        rates = [
            "beta", "sigma", "gamma", "q", "deltaI", "gammaI",
            "lambda_val", "deltaH", "alpha",
        ]
        components = ["S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0"]
        return self._check_common(cfg, rates, components)

    def validate_spatial(self, cfg: Mapping) -> bool:
        """Validate the spatial Brownian SEIR model parameters."""
        self.reset()
        self._add_rule("spatial geometry")
        for name in ("grid_size", "num_individuals"):
            if not is_integer_like(cfg[name]) or cfg[name] <= 0:
                self._fail(f"{name} must be a positive integer, got {cfg[name]!r}")
        self.check_range("sigma", cfg["sigma"], 0.0, MAX_DAILY_RATE)
        self.check_range("beta", cfg["beta"], 0.0, 1.0)
        if self.check_range("transmission_distance", cfg["transmission_distance"], 0.0, 1e6):
            if cfg["transmission_distance"] == 0:
                self._fail("transmission_distance must be greater than 0")
        self.check_rate("sigma_rate", cfg["sigma_rate"])
        self.check_rate("gamma", cfg["gamma"])
        self.check_range("v1", cfg["v1"], 0.0, 1.0)
        self.check_range("v2", cfg["v2"], 0.0, 1.0)
        self.check_range("isolation_duration", cfg["isolation_duration"], 0.0, 1000.0)
        num = cfg["num_individuals"]
        if is_integer_like(num) and num > 0:
            infected = cfg["initial_infected"]
            if not is_integer_like(infected) or not (0 <= infected <= num):
                self._fail(
                    f"initial_infected must be an integer in [0, {int(num)}], got {infected!r}"
                )
        self.check_time(cfg["days"], cfg["dt"])
        return self.is_valid()

    def raise_if_invalid(self, context: str = "") -> None:
        """Raise ``ValueError`` listing every recorded error, if any."""
        if self.error_messages:
            raise ValueError(context + "invalid parameters: " + " | ".join(self.error_messages))
