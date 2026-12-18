"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Compute A = Q @ R with Q orthogonal (m x m) and R upper triangular (m x n)."""
    A = np.asarray(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("Householder reduction requires a 2-D matrix")
    m, n = A.shape

    R = A.copy()
    Q = np.eye(m)

    for k in range(min(m - 1, n)):
        x = R[k:, k]
        normx = float(np.linalg.norm(x))
        if normx == 0.0:
            continue
        sign = 1.0 if x[0] >= 0 else -1.0
        v = x.copy()
        v[0] += sign * normx
        nv = float(np.linalg.norm(v))
        if nv == 0.0:
            continue
        v /= nv

        # Apply H = I - 2 v v^T from the left to R and from the right to Q.
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        R[k + 1:, k] = 0.0
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)

    return Q, R
