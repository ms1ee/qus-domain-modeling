"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Compute the full QR decomposition of A using Householder reflections.

    Returns (Q, R) with Q of shape m x m orthogonal, R of shape m x n
    upper triangular, and A = Q @ R.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("householder_reflection expects a 2-D matrix.")
    m, n = A.shape
    if m == 0 or n == 0:
        raise ValueError("householder_reflection requires a non-empty matrix.")

    R = A.copy()
    Q = np.eye(m)

    for k in range(min(m, n)):
        x = R[k:, k]
        norm_x = np.linalg.norm(x)
        if norm_x == 0.0:
            continue
        alpha = -norm_x if x[0] >= 0 else norm_x
        v = x.copy()
        v[0] -= alpha
        norm_v = np.linalg.norm(v)
        if norm_v == 0.0:
            continue
        v /= norm_v
        # Apply H = I - 2 v v^T to the trailing block of R from the left.
        R[k:, k:] -= 2.0 * np.outer(v, v @ R[k:, k:])
        # Accumulate Q = Q @ H.
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)

    R = np.triu(R)
    return Q, R
