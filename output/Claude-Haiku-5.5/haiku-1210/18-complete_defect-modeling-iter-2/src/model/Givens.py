import numpy as np


def givens_rotation(A):
    """Orthogonal reduction via Givens rotations.

    Returns (Q, R) with Q an m x m orthogonal matrix, R an m x n upper
    triangular matrix and A = Q @ R.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Givens reduction requires a two-dimensional matrix")
    m, n = R.shape
    Q = np.eye(m)

    for j in range(min(m - 1, n)):
        for i in range(m - 1, j, -1):
            if R[i, j] == 0.0:
                continue
            a = R[i - 1, j]
            b = R[i, j]
            r = np.hypot(a, b)
            c = a / r
            s = b / r
            G = np.array([[c, s], [-s, c]])
            R[[i - 1, i], :] = G @ R[[i - 1, i], :]
            Q[:, [i - 1, i]] = Q[:, [i - 1, i]] @ G.T
            R[i, j] = 0.0

    return Q, np.triu(R)
