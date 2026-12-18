"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization of A with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where P is a permutation matrix,
    L is unit lower triangular and U is upper triangular.
    Works for rectangular matrices as well (L is m x m, U is m x n).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("LU_factorization expects a 2-D matrix")
    m, n = A.shape

    U = A.copy()
    L = np.zeros((m, m), dtype=float)
    P = np.eye(m, dtype=float)

    for j in range(min(m, n)):
        # Partial pivoting: choose the largest magnitude entry in column j
        p = j + int(np.argmax(np.abs(U[j:, j])))
        if p != j:
            U[[j, p], :] = U[[p, j], :]
            P[[j, p], :] = P[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]

        pivot = U[j, j]
        if pivot != 0.0:
            for i in range(j + 1, m):
                factor = U[i, j] / pivot
                L[i, j] = factor
                U[i, :] -= factor * U[j, :]
                U[i, j] = 0.0

    np.fill_diagonal(L, 1.0)
    U = np.triu(U)
    return L, U, P
