"""Orthogonal reduction based on Givens rotations."""
import numpy as np


def givens_rotation(A):
    """Full QR decomposition A = Q @ R using Givens rotations.

    Q is m x m orthogonal, R is m x n upper triangular.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Givens reduction requires a 2-D matrix.")
    m, n = R.shape
    Q = np.eye(m, dtype=float)

    for j in range(n):
        for i in range(m - 1, j, -1):
            a = R[i - 1, j]
            b = R[i, j]
            r = np.hypot(a, b)
            if r == 0.0:
                continue
            c = a / r
            s = b / r
            # Apply G = [[c, s], [-s, c]] to rows (i-1, i) of R
            row_p = R[i - 1, :].copy()
            row_q = R[i, :].copy()
            R[i - 1, :] = c * row_p + s * row_q
            R[i, :] = -s * row_p + c * row_q
            R[i, j] = 0.0
            # Accumulate Q <- Q G^T on columns (i-1, i)
            col_p = Q[:, i - 1].copy()
            col_q = Q[:, i].copy()
            Q[:, i - 1] = c * col_p + s * col_q
            Q[:, i] = -s * col_p + c * col_q

    R = np.triu(R)
    return Q, R
