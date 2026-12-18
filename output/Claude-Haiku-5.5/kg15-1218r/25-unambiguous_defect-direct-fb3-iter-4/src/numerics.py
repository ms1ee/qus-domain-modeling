"""Fixed-step fourth-order Runge-Kutta integrator shared by the ODE models."""

import numpy as np

from validation import check_days, check_dt


def steps_per_day(dt):
    """Return the number of integration sub-steps per simulated day.

    The effective step is 1 / round(1 / dt) so that every day boundary is hit exactly.
    """
    dt = check_dt(dt)
    return max(1, int(round(1.0 / dt)))


def rk4_integrate(derivatives, initial_state, days, dt=1.0):
    """Integrate an ODE system and sample the state at every whole day.

    Args:
        derivatives: callable mapping a state array to the derivative array.
        initial_state: initial values, one per state variable.
        days: number of simulated days (positive integer).
        dt: step size in days, 0 < dt <= 1.

    Returns:
        numpy array of shape (days + 1, n_states).

    Compartment values are clipped at zero after every step so that numerical
    round-off can never produce negative populations.
    """
    days = check_days(days)
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    state = np.array(initial_state, dtype=float).ravel()
    if not np.all(np.isfinite(state)):
        raise ValueError("initial state contains non-finite values")
    trajectory = np.empty((days + 1, state.size), dtype=float)
    trajectory[0] = state
    for day in range(days):
        for _ in range(n_sub):
            k1 = derivatives(state)
            k2 = derivatives(state + 0.5 * h * k1)
            k3 = derivatives(state + 0.5 * h * k2)
            k4 = derivatives(state + h * k3)
            state = state + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            state = np.maximum(state, 0.0)
        trajectory[day + 1] = state
    return trajectory
