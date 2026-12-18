"""Orthogonal reduction based on Householder reflections."""

import numpy as np


_TOLERANCE = 1e-14


def householder_reflection(A):
    """Return (Q, R) such that A = Q @ R.

    Args:
        A: array-like matrix of shape (m, n).

    Returns:
        Q: orthogonal numpy array of shape (m, m).
        R: upper trapezoidal numpy array of shape (m, n).
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Householder reduction requires a two-dimensional matrix.")
    m, n = R.shape
    Q = np.eye(m)

    for k in range(min(m - 1, n)):
        x = R[k:, k]
        x_norm = np.linalg.norm(x)
        if x_norm < _TOLERANCE:
            continue
        alpha = -x_norm if x[0] >= 0 else x_norm
        v = x.copy()
        v[0] -= alpha
        v_norm = np.linalg.norm(v)
        if v_norm < _TOLERANCE:
            continue
        v /= v_norm

        # R <- H R, where H = I - 2 v v^T acts on rows k..m-1.
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        # Q <- Q H accumulates the reflections.
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)
        R[k + 1:, k] = 0.0
        R[k, k] = alpha if x_norm >= _TOLERANCE else R[k, k]

    return Q, R
