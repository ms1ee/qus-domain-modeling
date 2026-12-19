"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where
      P is a permutation matrix, L is unit lower triangular (m x m),
      and U is upper triangular (m x n).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("LU_factorization expects a 2-D matrix")
    m, n = A.shape

    U = A
    L = np.eye(m)
    P = np.eye(m)

    for k in range(min(m, n)):
        # Choose the row with the largest absolute pivot in column k.
        p = k + int(np.argmax(np.abs(U[k:, k])))
        if U[p, k] != 0.0 and p != k:
            # Swap rows of the working matrix and the permutation matrix.
            U[[k, p], :] = U[[p, k], :]
            P[[k, p], :] = P[[p, k], :]
            # Swap the already computed multipliers of L.
            L[[k, p], :k] = L[[p, k], :k]

        if U[k, k] == 0.0:
            # Column is zero below the diagonal; nothing to eliminate.
            continue

        for i in range(k + 1, m):
            factor = U[i, k] / U[k, k]
            L[i, k] = factor
            U[i, k:] -= factor * U[k, k:]
            U[i, k] = 0.0

    return L, U, P
