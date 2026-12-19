"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where
      - L is unit lower triangular (m x m),
      - U is upper trapezoidal (m x n),
      - P is a permutation matrix (m x m).
    """
    U = np.array(A, dtype=float, copy=True)
    if U.ndim != 2:
        raise ValueError("LU_factorization expects a 2-D matrix")
    m, n = U.shape
    L = np.eye(m)
    P = np.eye(m)

    for k in range(min(m, n)):
        # Choose the pivot with the largest absolute value in column k.
        p = k + int(np.argmax(np.abs(U[k:, k])))
        if p != k:
            U[[k, p], :] = U[[p, k], :]
            P[[k, p], :] = P[[p, k], :]
            L[[k, p], :k] = L[[p, k], :k]

        pivot = U[k, k]
        if pivot == 0.0:
            continue

        for i in range(k + 1, m):
            L[i, k] = U[i, k] / pivot
            U[i, k:] -= L[i, k] * U[k, k:]
            U[i, k] = 0.0

    return L, U, P
