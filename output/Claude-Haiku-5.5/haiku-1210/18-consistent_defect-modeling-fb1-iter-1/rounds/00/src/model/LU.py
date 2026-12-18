"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Return (L, U, P) such that P @ A = L @ U.

    L is unit lower triangular (m x m), U is upper trapezoidal (m x n),
    and P is a permutation matrix (m x m).
    """
    U = np.array(A, dtype=float, copy=True)
    if U.ndim != 2:
        raise ValueError("A must be a 2-D matrix")
    m, n = U.shape
    L = np.eye(m)
    P = np.eye(m)

    for k in range(min(m, n)):
        p = k + int(np.argmax(np.abs(U[k:, k])))
        if p != k:
            U[[k, p], :] = U[[p, k], :]
            P[[k, p], :] = P[[p, k], :]
            L[[k, p], :k] = L[[p, k], :k]
        if U[k, k] == 0.0:
            continue
        for i in range(k + 1, m):
            L[i, k] = U[i, k] / U[k, k]
            U[i, :] -= L[i, k] * U[k, :]
            U[i, k] = 0.0

    return L, np.triu(U), P
