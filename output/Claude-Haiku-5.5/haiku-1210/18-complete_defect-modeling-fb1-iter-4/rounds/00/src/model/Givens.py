"""Orthogonal reduction based on Givens rotations."""
import numpy as np


def givens_rotation(A):
    """Full QR factorization A = Q @ R using Givens rotations.

    Q is m x m orthogonal; R is m x n upper triangular.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Givens reduction requires a 2-D matrix")
    m, n = A.shape
    R = A
    Q = np.eye(m)

    for j in range(min(m - 1, n)):
        for i in range(m - 1, j, -1):
            a = R[i - 1, j]
            b = R[i, j]
            if b == 0.0:
                continue
            r = float(np.hypot(a, b))
            c = a / r
            s = b / r
            G = np.array([[c, s], [-s, c]])
            idx = [i - 1, i]
            R[idx, :] = G @ R[idx, :]
            R[i, j] = 0.0
            Q[:, idx] = Q[:, idx] @ G.T

    return Q, np.triu(R)
