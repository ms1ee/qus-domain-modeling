"""Shared helpers for the epidemic models: numerical integration and parameter validation.

The validation helpers return lists of ``(issue_type, message)`` tuples so that
every model can report all detected anomalies at once.
"""

import math

import numpy as np


def is_number(value):
    """Return True when *value* is a real number (booleans are rejected)."""
    return isinstance(value, (int, float, np.integer, np.floating)) and not isinstance(value, bool)


def is_finite_number(value):
    """Return True when *value* is a finite real number."""
    return is_number(value) and math.isfinite(float(value))


def is_positive_int(value):
    """Return True when *value* is a finite, strictly positive integer-valued number."""
    return is_finite_number(value) and float(value).is_integer() and value > 0


def steps_per_day(dt):
    """Return the number of Runge-Kutta sub-steps per simulated day.

    The effective sub-step is 1 / steps_per_day days.  A dt larger than one day
    is integrated with a single step per day.
    """
    if not is_finite_number(dt) or dt <= 0:
        raise ValueError(f"time step dt must be a positive number, got {dt!r}")
    return max(1, int(round(1.0 / float(dt))))


def rk4_integrate(deriv, y0, days, dt=1.0):
    """Integrate dy/dt = deriv(y) with classical RK4 and sample the state once per day.

    Parameters
    ----------
    deriv : callable
        Function returning the derivative (numpy array) for a state vector.
    y0 : sequence of float
        Initial state.
    days : int
        Number of simulated days.
    dt : float
        Time step in days used to build the integration grid.

    Returns
    -------
    numpy.ndarray
        Array of shape (days + 1, len(y0)); row k is the state at day k.
        Negative values produced by numerical error are clipped to zero.
    """
    days = int(days)
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    y = np.asarray(y0, dtype=float).copy()
    traj = np.empty((days + 1, y.size), dtype=float)
    traj[0] = y
    for day in range(1, days + 1):
        for _ in range(n_sub):
            k1 = deriv(y)
            k2 = deriv(y + 0.5 * h * k1)
            k3 = deriv(y + 0.5 * h * k2)
            k4 = deriv(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
        y = np.maximum(y, 0.0)
        traj[day] = y
    return traj


def time_parameter_issues(days, dt):
    """Check the simulation length and time step; return a list of issues."""
    issues = []
    days_ok = is_positive_int(days)
    if not days_ok:
        issues.append(("incorrect_time_parameter",
                       f"simulation days must be a positive integer, got {days!r}"))
    if not is_finite_number(dt) or dt <= 0:
        issues.append(("incorrect_time_parameter",
                       f"time step dt must be a positive number, got {dt!r}"))
    elif days_ok and dt > days:
        issues.append(("incorrect_time_parameter",
                       f"time step dt={dt} exceeds the simulation length days={days}"))
    return issues


def population_issues(population, compartments):
    """Check the population size and initial compartment values.

    Parameters
    ----------
    population : number
        Total population N.
    compartments : dict
        Mapping of compartment name -> initial count.
    """
    issues = []
    if not is_finite_number(population) or population <= 0:
        issues.append(("abnormal_population",
                       f"population size N must be a positive finite number, got {population!r}"))
        return issues
    all_ok = True
    for name, value in compartments.items():
        if not is_finite_number(value):
            all_ok = False
            issues.append(("abnormal_initial_condition",
                           f"initial value {name} must be a finite number, got {value!r}"))
        elif value < 0:
            all_ok = False
            issues.append(("abnormal_initial_condition",
                           f"initial value {name}={value} is negative"))
    if all_ok:
        total = float(sum(compartments.values()))
        if not math.isclose(total, float(population), rel_tol=1e-9, abs_tol=1e-6):
            issues.append(("abnormal_initial_condition",
                           f"initial compartments sum to {total:g} but population N={float(population):g}"))
    return issues


def nonnegative_issues(params):
    """Check that every named parameter is a finite, non-negative number."""
    issues = []
    for name, value in params.items():
        if not is_finite_number(value):
            issues.append(("invalid_parameter",
                           f"{name} must be a finite number, got {value!r}"))
        elif value < 0:
            issues.append(("negative_parameter",
                           f"{name}={value} is negative; {name} must be >= 0"))
    return issues


def raise_if_invalid(issues, model_name):
    """Raise ValueError with all issue messages when the list is not empty."""
    if issues:
        raise ValueError(f"Invalid {model_name} parameters: "
                         + "; ".join(message for _, message in issues))
