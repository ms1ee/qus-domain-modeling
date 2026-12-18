"""Orthogonal reduction based on Householder reflections."""
import numpy as np


def householder_reflection(A):
    """Return (Q, R) with A = Q @ R, Q square orthogonal, R upper trapezoidal."""
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Householder reduction requires a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for k in range(min(m - 1, n)):
        x = R[k:, k].copy()
        norm_x = np.linalg.norm(x)
        if norm_x == 0.0:
            continue
        sign = 1.0 if x[0] >= 0 else -1.0
        v = x.copy()
        v[0] += sign * norm_x  # avoids cancellation
        vv = float(v @ v)
        if vv == 0.0:
            continue
        R[k:, k:] -= (2.0 / vv) * np.outer(v, v @ R[k:, k:])
        Q[:, k:] -= (2.0 / vv) * np.outer(Q[:, k:] @ v, v)
        R[k + 1:, k] = 0.0

    R = np.triu(R)
    return Q, R
