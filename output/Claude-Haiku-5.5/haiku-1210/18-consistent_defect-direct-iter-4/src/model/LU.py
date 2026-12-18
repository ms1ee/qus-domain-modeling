"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization of A with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where
      - P is a permutation matrix (m x m),
      - L is unit lower trapezoidal (m x k), k = min(m, n),
      - U is upper trapezoidal (k x n).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = A.shape
    k = min(m, n)

    U = A.copy()
    L = np.zeros((m, k))
    P = np.eye(m)

    for j in range(k):
        # Partial pivoting: choose the largest magnitude entry in column j.
        p = j + int(np.argmax(np.abs(U[j:, j])))
        if p != j:
            U[[j, p], :] = U[[p, j], :]
            P[[j, p], :] = P[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]

        L[j, j] = 1.0
        pivot = U[j, j]
        if pivot != 0.0:
            for i in range(j + 1, m):
                L[i, j] = U[i, j] / pivot
                U[i, j:] -= L[i, j] * U[j, j:]
                U[i, j] = 0.0

    return L, U[:k, :], P
