"""Orthogonal reduction based on Givens rotations."""

import numpy as np


def givens_rotation(A):
    """Compute the full QR decomposition A = Q @ R using Givens rotations.

    Returns Q (m x m, orthogonal) and R (m x n, upper trapezoidal).
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Givens reduction requires a 2-D matrix")

    m, n = R.shape
    Q = np.eye(m, dtype=float)

    for j in range(min(m - 1, n)):
        for i in range(m - 1, j, -1):
            a = R[i - 1, j]
            b = R[i, j]
            if b == 0.0:
                continue
            r = np.hypot(a, b)
            c = a / r
            s = b / r

            # Apply G = [[c, s], [-s, c]] to rows i-1 and i of R.
            rows = R[[i - 1, i], :]
            R[[i - 1, i], :] = np.array([[c, s], [-s, c]]) @ rows
            R[i, j] = 0.0

            # Accumulate Q <- Q G^T on columns i-1 and i.
            cols = Q[:, [i - 1, i]]
            Q[:, [i - 1, i]] = cols @ np.array([[c, -s], [s, c]])

    return Q, R
