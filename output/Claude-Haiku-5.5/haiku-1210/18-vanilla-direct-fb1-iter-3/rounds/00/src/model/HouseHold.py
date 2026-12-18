"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Full QR decomposition via Householder reflections.

    Returns (Q, R) with Q orthogonal (m x m), R upper trapezoidal (m x n),
    and A = Q @ R.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("input must be a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m, dtype=float)

    for k in range(min(m - 1, n)):
        x = R[k:, k]
        sign = 1.0 if x[0] >= 0 else -1.0
        alpha = -sign * float(np.linalg.norm(x))
        v = x.copy()
        v[0] -= alpha
        vnorm = float(np.linalg.norm(v))
        if vnorm < 1e-300:
            continue
        v /= vnorm

        # Apply H = I - 2 v v^T to R from the left.
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        R[k + 1:, k] = 0.0
        # Accumulate Q = Q @ H.
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)

    return Q, np.triu(R)
