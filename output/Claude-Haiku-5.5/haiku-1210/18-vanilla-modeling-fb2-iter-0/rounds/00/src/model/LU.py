"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization of A with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where
      L is unit lower triangular (m x m),
      U is upper triangular (m x n),
      P is a permutation matrix (m x m).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Input must be a 2-D matrix.")
    m, n = A.shape

    U = A
    L = np.eye(m, dtype=float)
    P = np.eye(m, dtype=float)

    for k in range(min(m, n)):
        # Choose the row with the largest absolute pivot candidate.
        p = k + int(np.argmax(np.abs(U[k:, k])))
        if p != k:
            U[[k, p], :] = U[[p, k], :]
            P[[k, p], :] = P[[p, k], :]
            if k > 0:
                L[[k, p], :k] = L[[p, k], :k]

        if U[k, k] == 0.0:
            continue

        for i in range(k + 1, m):
            L[i, k] = U[i, k] / U[k, k]
            U[i, :] -= L[i, k] * U[k, :]
            U[i, k] = 0.0

    return L, U, P
