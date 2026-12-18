"""QR decomposition via Householder reflections: A = Q @ R."""

import numpy as np


_TOL = 1e-12


def householder_reflection(A):
    """Return (Q, R) with A = Q @ R.

    Q is an m x m orthogonal matrix and R is an m x n upper triangular matrix.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("input must be a 2-D matrix")
    m, n = A.shape

    R = A
    Q = np.eye(m)

    for k in range(min(m - 1, n)):
        x = R[k:, k]
        nx = np.linalg.norm(x)
        if nx < _TOL:
            continue
        alpha = -np.sign(x[0]) * nx if x[0] != 0 else -nx
        v = x.copy()
        v[0] -= alpha
        nv = np.linalg.norm(v)
        if nv < _TOL:
            continue
        v /= nv

        # Apply H = I - 2 v v^T from the left to R, and accumulate into Q.
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)

        R[k + 1:, k] = 0.0

    R = np.triu(R)
    return Q, R
