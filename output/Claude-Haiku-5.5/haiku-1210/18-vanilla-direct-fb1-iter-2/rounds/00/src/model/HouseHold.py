"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Compute the full QR decomposition of A using Householder reflections.

    Returns (Q, R) with Q of shape (m, m) orthogonal, R of shape (m, n)
    upper trapezoidal, and A = Q @ R.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Householder reduction requires a 2-D matrix")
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

        # Apply H = I - 2 v v^T / (v^T v) from the left to R.
        R[k:, k:] -= np.outer(v, (2.0 / vv) * (v @ R[k:, k:]))
        # Accumulate Q = Q H.
        Q[:, k:] -= np.outer((2.0 / vv) * (Q[:, k:] @ v), v)

    R = np.triu(R)
    return Q, R
