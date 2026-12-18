"""LU decomposition with partial pivoting: P @ A = L @ U."""

import numpy as np


def LU_factorization(A):
    """Return (L, U, P) such that P @ A = L @ U.

    L is unit lower triangular (m x m), U is upper trapezoidal (m x n),
    and P is a permutation matrix (m x m).
    """
    U = np.array(A, dtype=float, copy=True)
    if U.ndim != 2:
        raise ValueError("LU decomposition requires a two-dimensional matrix")
    m, n = U.shape
    L = np.eye(m)
    P = np.eye(m)

    for k in range(min(m, n)):
        pivot = k + int(np.argmax(np.abs(U[k:, k])))
        if pivot != k:
            U[[k, pivot], :] = U[[pivot, k], :]
            P[[k, pivot], :] = P[[pivot, k], :]
            if k > 0:
                L[[k, pivot], :k] = L[[pivot, k], :k]
        if U[k, k] != 0.0:
            for i in range(k + 1, m):
                L[i, k] = U[i, k] / U[k, k]
                U[i, k:] -= L[i, k] * U[k, k:]
                U[i, k] = 0.0

    U = np.triu(U)
    return L, U, P
