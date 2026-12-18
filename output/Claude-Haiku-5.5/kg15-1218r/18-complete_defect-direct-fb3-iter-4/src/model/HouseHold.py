"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Compute the full QR decomposition A = Q @ R using Householder reflections.

    Returns Q (m x m, orthogonal) and R (m x n, upper triangular).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Householder reduction requires a 2-D matrix.")
    m, n = A.shape

    Q = np.eye(m)
    R = A

    for k in range(min(m - 1, n)):
        x = R[k:, k]
        norm_x = float(np.linalg.norm(x))
        if norm_x == 0.0:
            continue
        s = 1.0 if x[0] >= 0 else -1.0
        alpha = -s * norm_x

        v = x.copy()
        v[0] -= alpha
        v_norm = float(np.linalg.norm(v))
        if v_norm == 0.0:
            continue
        v /= v_norm

        # Apply H = I - 2 v v^T to the remaining rows of R.
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        R[k + 1:, k] = 0.0
        # Accumulate Q = Q @ H.
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)

    return Q, np.triu(R)
