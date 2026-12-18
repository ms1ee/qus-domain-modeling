"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization of a square matrix with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where L is unit lower
    triangular, U is upper triangular and P is a permutation matrix.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2 or A.shape[0] != A.shape[1]:
        raise ValueError("LU decomposition requires a square matrix")
    n = A.shape[0]

    U = A.copy()
    L = np.zeros((n, n), dtype=float)
    P = np.eye(n, dtype=float)

    for k in range(n):
        # Partial pivoting: choose the row with the largest absolute value.
        pivot = k + int(np.argmax(np.abs(U[k:, k])))
        if pivot != k:
            U[[k, pivot], :] = U[[pivot, k], :]
            P[[k, pivot], :] = P[[pivot, k], :]
            L[[k, pivot], :k] = L[[pivot, k], :k]

        if U[k, k] == 0.0:
            # Singular column: nothing to eliminate below the pivot.
            continue

        for i in range(k + 1, n):
            factor = U[i, k] / U[k, k]
            L[i, k] = factor
            U[i, k:] -= factor * U[k, k:]
            U[i, k] = 0.0

    np.fill_diagonal(L, 1.0)
    return L, U, P
