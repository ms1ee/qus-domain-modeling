import numpy as np


def givens_rotation(A):
    """QR decomposition via Givens rotations.

    Returns (Q, R) with Q an m x m orthogonal matrix, R an m x n upper
    triangular matrix, and A = Q @ R.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Givens reduction requires a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for j in range(n):
        # Zero out entries below the diagonal in column j, bottom-up
        for i in range(m - 1, j, -1):
            a = R[i - 1, j]
            b = R[i, j]
            if b == 0.0:
                continue
            r = np.hypot(a, b)
            c = a / r
            s = b / r
            G = np.array([[c, s], [-s, c]])
            rows = [i - 1, i]
            R[rows, :] = G @ R[rows, :]
            R[i, j] = 0.0
            Q[:, rows] = Q[:, rows] @ G.T

    return Q, np.triu(R)
