"""Orthogonal reduction based on Givens rotations."""

import numpy as np

_EPS = 1e-12


def givens_rotation(A):
    """Compute A = Q @ R using Givens rotations.

    Returns the orthogonal Q (m x m) and upper triangular R (m x n).
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("input must be a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for j in range(min(n, m)):
        for i in range(m - 1, j, -1):
            b = R[i, j]
            if abs(b) < _EPS:
                R[i, j] = 0.0
                continue
            a = R[i - 1, j]
            r = np.hypot(a, b)
            c = a / r
            s = b / r
            rot = np.array([[c, s], [-s, c]])
            R[[i - 1, i], :] = rot @ R[[i - 1, i], :]
            Q[:, [i - 1, i]] = Q[:, [i - 1, i]] @ rot.T
            R[i, j] = 0.0

    R[np.abs(R) < _EPS] = 0.0
    return Q, R
