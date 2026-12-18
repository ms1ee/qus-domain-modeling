"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute P @ A = L @ U.

    Works for rectangular matrices of shape (m, n).
    Returns:
        L: (m, k) unit lower trapezoidal, k = min(m, n)
        U: (k, n) upper trapezoidal
        P: (m, m) permutation matrix
    """
    U = np.array(A, dtype=float, copy=True)
    if U.ndim != 2:
        raise ValueError("LU_factorization expects a 2-D matrix.")
    m, n = U.shape
    k = min(m, n)
    L = np.zeros((m, k), dtype=float)
    perm = np.arange(m)

    for j in range(k):
        # Partial pivoting: largest magnitude in column j at or below row j
        p = j + int(np.argmax(np.abs(U[j:, j])))
        if p != j:
            U[[j, p], :] = U[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]
            perm[[j, p]] = perm[[p, j]]

        pivot = U[j, j]
        if pivot != 0.0 and j + 1 < m:
            f = U[j + 1:, j] / pivot
            L[j + 1:, j] = f
            U[j + 1:, j:] -= np.outer(f, U[j, j:])
            U[j + 1:, j] = 0.0
        L[j, j] = 1.0

    U = np.triu(U[:k, :])

    P = np.zeros((m, m), dtype=float)
    P[np.arange(m), perm] = 1.0
    return L, U, P
