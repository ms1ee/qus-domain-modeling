"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization of A with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where
      P is an m x m permutation matrix,
      L is an m x k unit lower-triangular matrix (k = min(m, n)),
      U is a k x n upper-triangular matrix (k = min(m, n)).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Input must be a 2-D matrix.")
    m, n = A.shape
    k = min(m, n)

    U = A.copy()
    L = np.zeros((m, k), dtype=float)
    P = np.eye(m, dtype=float)

    for j in range(k):
        # Choose the pivot row with the largest absolute value in column j.
        p = j + int(np.argmax(np.abs(U[j:, j])))
        if p != j:
            U[[j, p], :] = U[[p, j], :]
            P[[j, p], :] = P[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]

        L[j, j] = 1.0
        if U[j, j] != 0.0:
            for i in range(j + 1, m):
                L[i, j] = U[i, j] / U[j, j]
                U[i, :] -= L[i, j] * U[j, :]
                U[i, j] = 0.0

    U_out = U[:k, :].copy()
    return L, U_out, P
