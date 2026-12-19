"""Orthogonal reduction based on Householder reflections: A = Q @ R."""

import numpy as np

_TOL = 1e-14


def householder_reflection(A):
    """Return (Q, R) with A = Q @ R.

    Q is m x m orthogonal and R is m x n upper trapezoidal.
    """
    A = np.array(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("Householder reduction requires a 2-D matrix.")
    m, n = A.shape
    R = A.copy()
    Q = np.eye(m)

    for k in range(min(m - 1, n)):
        x = R[k:, k]
        norm_x = np.linalg.norm(x)
        if norm_x < _TOL:
            R[k + 1:, k] = 0.0
            continue
        sign = 1.0 if x[0] >= 0 else -1.0
        alpha = -sign * norm_x
        v = x.copy()
        v[0] -= alpha
        vnorm = np.linalg.norm(v)
        if vnorm < _TOL:
            R[k + 1:, k] = 0.0
            continue
        v /= vnorm

        # Apply H = I - 2 v v^T to the remaining rows of R.
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        # Accumulate Q = Q @ H on the relevant columns.
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)

        R[k + 1:, k] = 0.0

    return Q, R
