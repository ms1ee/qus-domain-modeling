"""Orthogonal reduction based on Householder reflections: A = Q @ R."""

import numpy as np


def _as_matrix(A):
    arr = np.asarray(A, dtype=float)
    if arr.ndim != 2 or arr.size == 0:
        raise ValueError("A must be a non-empty 2-D matrix")
    return arr


def householder_reflection(A):
    """Return (Q, R) with A = Q @ R, Q m x m orthogonal, R m x n upper-trapezoidal."""
    A = _as_matrix(A)
    m, n = A.shape
    R = A.copy()
    Q = np.eye(m)

    for k in range(min(m - 1, n)):
        x = R[k:, k].copy()
        normx = float(np.linalg.norm(x))
        if normx == 0.0:
            continue
        sign = 1.0 if x[0] >= 0.0 else -1.0
        v = x.copy()
        v[0] += sign * normx
        vnorm = float(np.linalg.norm(v))
        if vnorm == 0.0:
            continue
        v /= vnorm

        # H = I - 2 v v^T applied to the trailing block of R and to Q
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        R[k + 1:, k] = 0.0
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)

    return Q, R
