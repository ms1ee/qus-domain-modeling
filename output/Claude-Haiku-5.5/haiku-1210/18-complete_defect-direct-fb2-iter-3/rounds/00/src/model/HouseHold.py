"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_vector(x):
    """Return the normalized Householder vector v such that (I - 2 v v^T) x = alpha e1.

    The caller must ensure x is not zero and that x is not already aligned with e1
    (in that case no reflection is needed).
    """
    x = np.asarray(x, dtype=float)
    alpha = -np.copysign(np.linalg.norm(x), x[0])
    v = x.copy()
    v[0] -= alpha
    nv = np.linalg.norm(v)
    if nv == 0.0:
        return v
    return v / nv


def householder_reflection(A):
    """Compute the full QR decomposition A = Q @ R using Householder reflections.

    Returns (Q, R) where Q is m x m orthogonal and R is m x n upper trapezoidal.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2 or R.size == 0:
        raise ValueError("Householder QR requires a non-empty 2-D matrix.")

    m, n = R.shape
    Q = np.eye(m)

    for k in range(min(m - 1, n)):
        x = R[k:, k]
        if np.all(x[1:] == 0.0):
            # Already upper triangular in this column.
            continue
        v = householder_vector(x)
        R[k:, k:] -= 2.0 * np.outer(v, v @ R[k:, k:])
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)
        R[k + 1:, k] = 0.0

    return Q, R
