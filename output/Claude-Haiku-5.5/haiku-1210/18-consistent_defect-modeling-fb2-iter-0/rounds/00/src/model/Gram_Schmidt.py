"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np


_EPS = 1e-12


def gram_schmidt(A):
    """Compute the reduced QR decomposition A = Q @ R using modified Gram-Schmidt.

    Returns (Q, R) with Q of shape (m, n) and R of shape (n, n).
    Columns that are numerically dependent yield a zero column in Q.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("gram_schmidt requires a 2-D matrix")
    m, n = A.shape
    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    V = A.copy()

    for j in range(n):
        norm = np.linalg.norm(V[:, j])
        R[j, j] = norm
        if norm > _EPS:
            Q[:, j] = V[:, j] / norm
        else:
            Q[:, j] = 0.0
        for k in range(j + 1, n):
            R[j, k] = float(Q[:, j] @ V[:, k])
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
