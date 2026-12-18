"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where:
      - L is unit lower triangular (m x m),
      - U is upper trapezoidal (m x n),
      - P is a permutation matrix (m x m).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("LU factorization requires a 2-D matrix")
    m, n = A.shape

    U = A.copy()
    L = np.eye(m, dtype=float)
    P = np.eye(m, dtype=float)

    for k in range(min(m, n)):
        # Choose the pivot row with the largest absolute value in column k.
        p = k + int(np.argmax(np.abs(U[k:, k])))
        if p != k:
            U[[k, p], :] = U[[p, k], :]
            P[[k, p], :] = P[[p, k], :]
            # Swap already-computed multipliers of L.
            if k > 0:
                L[[k, p], :k] = L[[p, k], :k]

        pivot = U[k, k]
        if pivot == 0.0:
            # Column is zero below the diagonal; nothing to eliminate.
            continue

        for i in range(k + 1, m):
            factor = U[i, k] / pivot
            L[i, k] = factor
            U[i, k:] -= factor * U[k, k:]
            U[i, k] = 0.0

    return L, U, P
