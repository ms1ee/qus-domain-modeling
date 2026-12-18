"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Return (Q, R) with A = Q @ R, Q orthogonal (m x m), R upper trapezoidal (m x n)."""
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = R.shape
    Q = np.eye(m)

    for k in range(min(m - 1, n)):
        x = R[k:, k]
        norm_x = float(np.linalg.norm(x))
        if norm_x == 0.0:
            continue
        sign = 1.0 if x[0] >= 0 else -1.0
        alpha = -sign * norm_x
        v = x.copy()
        v[0] -= alpha
        vv = float(v @ v)
        if vv == 0.0:
            continue

        # Apply H = I - 2 v v^T / (v^T v) to R from the left.
        R[k:, k:] -= np.outer(v, 2.0 * (v @ R[k:, k:]) / vv)
        # Accumulate Q = Q @ H.
        Q[:, k:] -= np.outer(2.0 * (Q[:, k:] @ v) / vv, v)
        R[k + 1:, k] = 0.0

    return Q, R
