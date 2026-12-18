"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization of a square matrix with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where
      L is unit lower triangular,
      U is upper triangular,
      P is a permutation matrix.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("LU factorization requires a 2-D matrix")
    n, m = A.shape
    if n != m:
        raise ValueError("LU factorization requires a square matrix")

    U = A.copy()
    L = np.eye(n)
    P = np.eye(n)

    for k in range(n):
        pivot = k + int(np.argmax(np.abs(U[k:, k])))
        if pivot != k:
            U[[k, pivot], :] = U[[pivot, k], :]
            P[[k, pivot], :] = P[[pivot, k], :]
            if k > 0:
                L[[k, pivot], :k] = L[[pivot, k], :k]

        if U[k, k] == 0.0:
            # Entire column below the pivot is zero; nothing to eliminate.
            continue

        for i in range(k + 1, n):
            L[i, k] = U[i, k] / U[k, k]
            U[i, k:] -= L[i, k] * U[k, k:]

    U = np.triu(U)
    return L, U, P
