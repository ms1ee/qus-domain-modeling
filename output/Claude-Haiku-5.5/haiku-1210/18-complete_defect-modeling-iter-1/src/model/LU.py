"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization of A with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where
      P is an m x m permutation matrix,
      L is an m x k unit lower-trapezoidal matrix (k = min(m, n)),
      U is a k x n upper-trapezoidal matrix.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("LU factorization requires a 2-D matrix.")
    m, n = A.shape
    k = min(m, n)

    U = A.copy()
    L = np.zeros((m, k), dtype=float)
    perm = np.arange(m)

    for j in range(k):
        # Partial pivoting: choose the largest absolute value in column j
        p = j + int(np.argmax(np.abs(U[j:, j])))
        if p != j:
            U[[j, p], :] = U[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]
            perm[[j, p]] = perm[[p, j]]

        pivot = U[j, j]
        if pivot != 0.0:
            for i in range(j + 1, m):
                factor = U[i, j] / pivot
                L[i, j] = factor
                U[i, :] -= factor * U[j, :]
        U[j + 1:, j] = 0.0

    for j in range(k):
        L[j, j] = 1.0

    U_out = U[:k, :].copy()

    P = np.zeros((m, m), dtype=float)
    for i in range(m):
        P[i, perm[i]] = 1.0

    return L, U_out, P
