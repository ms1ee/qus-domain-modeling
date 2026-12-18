"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute P @ A = L @ U using Doolittle elimination with partial pivoting.

    Args:
        A: 2-D array-like of real numbers (m x n).

    Returns:
        (L, U, P): L is unit lower triangular (m x m), U is upper triangular
        (m x n), P is a permutation matrix (m x m) such that P @ A = L @ U.
    """
    U = np.array(A, dtype=float, copy=True)
    if U.ndim != 2:
        raise ValueError("LU decomposition requires a 2-D matrix")
    m, n = U.shape
    L = np.zeros((m, m), dtype=float)
    P = np.eye(m, dtype=float)

    for k in range(min(m, n)):
        # Partial pivoting: choose the largest magnitude entry in column k.
        p = k + int(np.argmax(np.abs(U[k:, k])))
        if p != k:
            U[[k, p], :] = U[[p, k], :]
            P[[k, p], :] = P[[p, k], :]
            L[[k, p], :k] = L[[p, k], :k]

        pivot = U[k, k]
        if pivot == 0.0:
            continue

        for i in range(k + 1, m):
            factor = U[i, k] / pivot
            L[i, k] = factor
            U[i, k:] -= factor * U[k, k:]
            U[i, k] = 0.0

    np.fill_diagonal(L, 1.0)
    U = np.triu(U)
    return L, U, P
