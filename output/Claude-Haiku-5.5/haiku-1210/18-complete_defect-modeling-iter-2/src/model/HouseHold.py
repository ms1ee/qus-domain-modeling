import numpy as np


def householder_reflection(A):
    """Orthogonal reduction via Householder reflections.

    Returns (Q, R) with Q an m x m orthogonal matrix, R an m x n upper
    triangular matrix and A = Q @ R.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Householder reduction requires a two-dimensional matrix")
    m, n = R.shape
    Q = np.eye(m)

    for k in range(min(m - 1, n)):
        x = R[k:, k].copy()
        normx = np.linalg.norm(x)
        if normx == 0.0:
            continue
        sign = 1.0 if x[0] >= 0 else -1.0
        v = x.copy()
        v[0] += sign * normx
        vn = np.linalg.norm(v)
        if vn == 0.0:
            continue
        v /= vn

        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)
        R[k + 1:, k] = 0.0

    return Q, np.triu(R)
