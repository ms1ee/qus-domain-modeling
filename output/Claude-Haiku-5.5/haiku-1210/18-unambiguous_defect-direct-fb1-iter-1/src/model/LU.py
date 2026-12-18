"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization of a square matrix with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where
      L is unit lower triangular, U is upper triangular and
      P is a permutation matrix.
    """
    A = np.array(A, dtype=float)
    if A.ndim != 2 or A.shape[0] != A.shape[1]:
        raise ValueError("LU decomposition requires a square matrix, got shape %s" % (A.shape,))
    n = A.shape[0]

    U = A.copy()
    L = np.eye(n)
    P = np.eye(n)

    for k in range(n - 1):
        # Partial pivoting: choose the row with the largest absolute value in column k.
        pivot = k + int(np.argmax(np.abs(U[k:, k])))
        if pivot != k:
            U[[k, pivot], :] = U[[pivot, k], :]
            P[[k, pivot], :] = P[[pivot, k], :]
            # Swap already-computed multipliers (columns before k) of L.
            L[[k, pivot], :k] = L[[pivot, k], :k]

        if U[k, k] != 0.0:
            factor = U[k + 1:, k] / U[k, k]
            L[k + 1:, k] = factor
            U[k + 1:, :] -= np.outer(factor, U[k, :])
        U[k + 1:, k] = 0.0

    return L, np.triu(U), P
