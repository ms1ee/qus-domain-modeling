"""QR decomposition based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Compute a full QR factorization of A using Householder reflections.

    Returns (Q, R) with A = Q @ R, where Q is m x m orthogonal and R is
    m x n upper triangular.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = R.shape
    Q = np.eye(m, dtype=float)

    for k in range(min(m - 1, n)):
        x = R[k:, k]
        if np.linalg.norm(x[1:]) == 0.0:
            # Column already has zeros below the diagonal.
            continue
        normx = np.linalg.norm(x)
        sign = 1.0 if x[0] >= 0 else -1.0
        alpha = -sign * normx
        v = x.copy()
        v[0] -= alpha
        nv = np.linalg.norm(v)
        if nv == 0.0:
            continue
        v /= nv
        # Apply H = I - 2 v v^T to R from the left (rows k:).
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        # Accumulate Q = Q @ H (columns k:).
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)
        R[k + 1:, k] = 0.0

    R = np.triu(R)
    return Q, R
