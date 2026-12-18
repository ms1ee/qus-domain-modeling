"""Orthogonal reduction based on Givens rotations."""

import numpy as np

_EPS = 1e-12


def givens_rotation(A):
    """Compute A = Q @ R using Givens rotations.

    Parameters
    ----------
    A : array_like, shape (m, n)

    Returns
    -------
    Q : ndarray, shape (m, m)  orthogonal
    R : ndarray, shape (m, n)  upper trapezoidal
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("givens_rotation expects a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for j in range(min(m, n)):
        for i in range(m - 1, j, -1):
            b = R[i, j]
            if abs(b) <= _EPS:
                R[i, j] = 0.0
                continue
            a = R[i - 1, j]
            r = np.hypot(a, b)
            c = a / r
            s = b / r
            G = np.array([[c, s], [-s, c]])
            R[[i - 1, i], :] = G @ R[[i - 1, i], :]
            R[i, j] = 0.0
            Q[:, [i - 1, i]] = Q[:, [i - 1, i]] @ G.T

    return Q, np.triu(R)
